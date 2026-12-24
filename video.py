"""Video downloads (YouTube and other sites, HLS/DASH streams) with yt-dlp.

yt-dlp extracts the media, downloads it (resuming .part files) and merges
separate video and audio with ffmpeg. On Windows both tools are downloaded
once, on first use, from their official GitHub releases into
%LOCALAPPDATA%\\DSDownloaderV2\\tools and checked against the published
SHA-256 sums. DRM-protected media is refused by yt-dlp itself.

VideoManager exposes jobs in the same shape as aria2 status items so the
card list, mini panel, history and actions treat them like any download.
"""
import hashlib, json, os, re, shutil, subprocess, threading, time, uuid, zipfile
from pathlib import Path
from urllib.parse import urlsplit

import updater
import diagnostics
from bridge import DATA, DuplicateDownload, atomic_json, url_key, valid_url

TOOLS = DATA / 'tools'
LOGS = DATA / 'video-logs'
COOKIES = DATA / 'video-cookies'   # per-job cookie files, only while yt-dlp runs
STATE = DATA / 'video-jobs.json'
YTDLP_BASE = 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/'
FFMPEG_BASE = 'https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/'
FFMPEG_ZIP = 'ffmpeg-master-latest-win64-gpl-shared.zip'
YTDLP_ZIP = 'yt-dlp_win.zip'
DENO_BASE = 'https://github.com/denoland/deno/releases/latest/download/'
DENO_ZIP = 'deno-x86_64-pc-windows-msvc.zip'
MAX_TOOL = 300 * 1024 * 1024
UPDATE_EVERY = 3 * 86400

QUALITIES = {
    'best': ['-f', 'bv*+ba/b', '-S', 'res,ext:mp4:m4a', '--merge-output-format', 'mp4'],
    '1080': ['-f', 'bv*[height<=1080]+ba/b[height<=1080]/b', '-S', 'res,ext:mp4:m4a', '--merge-output-format', 'mp4'],
    '720': ['-f', 'bv*[height<=720]+ba/b[height<=720]/b', '-S', 'res,ext:mp4:m4a', '--merge-output-format', 'mp4'],
    'audio': ['-f', 'ba[ext=m4a]/ba/b', '-x', '--audio-format', 'm4a'],
}
QUALITY_LABELS = {'best': 'En iyi kalite', '1080': '1080p', '720': '720p', 'audio': 'Sadece ses'}

PROGRESS = ('download:DSPROG|%(progress.status)s|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|'
            '%(progress.total_bytes_estimate)s|%(progress.speed)s|%(info.format_id)s')

class ToolError(Exception):
    pass


VIDEO_HOSTS = ('youtube.com', 'youtu.be', 'youtube-nocookie.com', 'vimeo.com', 'dailymotion.com', 'twitch.tv',
               'x.com', 'twitter.com', 'instagram.com', 'tiktok.com', 'facebook.com', 'fb.watch', 'reddit.com',
               'bilibili.com', 'soundcloud.com')


def is_video_page(url):
    """True for links that need yt-dlp: known video sites and stream playlists."""
    try:
        u = urlsplit(url)
    except ValueError:
        return False
    host = (u.hostname or '').lower()
    if any(host == h or host.endswith('.' + h) for h in VIDEO_HOSTS):
        return True
    return u.path.lower().endswith(('.m3u8', '.mpd'))


STEPS = [
    ('Solving JS challenges', 'YouTube doğrulaması çözülüyor…'),
    ('Extracting URL', 'Video bilgileri alınıyor…'),
    ('Downloading webpage', 'Video bilgileri alınıyor…'),
    ('Downloading player', 'Video bilgileri alınıyor…'),
    ('Downloading m3u8 information', 'Video bilgileri alınıyor…'),
    ('Downloading 1 format', 'İndirme başlıyor…'),
    ('[Merger]', 'Görüntü ve ses birleştiriliyor…'),
    ('[ExtractAudio]', 'Ses dosyası hazırlanıyor…'),
    ('[Fixup', 'Dosya hazırlanıyor…'),
    ('[VideoConvertor]', 'Dosya hazırlanıyor…'),
]
AFTER_DOWNLOAD = {'Görüntü ve ses birleştiriliyor…', 'Ses dosyası hazırlanıyor…', 'Dosya hazırlanıyor…'}


def step_note(line):
    for needle, text in STEPS:
        if needle in line:
            return text
    return ''


def friendly(message):
    """One-line Turkish message for a single yt-dlp error line."""
    return diagnostics.classify([message])[2]


def _num(text):
    try:
        return float(text) if text not in ('NA', 'None', '') else 0.0
    except ValueError:
        return 0.0


# ---------------------------------------------------------------------------
# yt-dlp and ffmpeg
# ---------------------------------------------------------------------------
class Tools:
    """Finds yt-dlp, Deno and ffmpeg; on Windows installs and updates them in the tools folder.

    yt-dlp uses its unpacked Windows build (yt-dlp_win.zip): the single-file
    yt-dlp.exe unpacks itself to a temp folder on every start, which is slow
    (and slower still while antivirus scans the files). Deno solves YouTube's
    JavaScript challenges; without it yt-dlp falls back to a very slow built-in
    interpreter, may miss formats and YouTube may throttle the download.
    """

    def __init__(self, folder=TOOLS):
        self.folder = Path(folder)
        self.lock = threading.Lock()
        self.status = ''          # text shown on waiting cards while installing
        self.error = ''
        self.installing = False
        self.next_ready = (self.folder / 'yt-dlp.next' / 'yt-dlp.exe').is_file()

    # Paths --------------------------------------------------------------
    def ytdlp(self):
        if os.name == 'nt':
            for exe in (self.folder / 'yt-dlp' / 'yt-dlp.exe', self.folder / 'yt-dlp.exe'):  # unpacked, then 5.8.0 single file
                if exe.is_file():
                    return [str(exe)]
            return None
        if os.getenv('DS_YTDLP'):
            return os.environ['DS_YTDLP'].split()
        found = shutil.which('yt-dlp')
        return [found] if found else None

    def deno(self):
        if os.name == 'nt':
            exe = self.folder / 'deno' / 'deno.exe'
            return str(exe) if exe.is_file() else None
        return shutil.which('deno')

    def ffmpeg_dir(self):
        bin_dir = self.folder / 'ffmpeg' / 'bin'
        if os.name == 'nt':
            return str(bin_dir) if (bin_dir / 'ffmpeg.exe').is_file() else None
        found = shutil.which('ffmpeg')
        return str(Path(found).parent) if found else None

    def ready(self):
        if os.name == 'nt':  # all three, in the current layout
            return bool((self.folder / 'yt-dlp' / 'yt-dlp.exe').is_file() and self.deno() and self.ffmpeg_dir())
        return bool(self.ytdlp() and self.ffmpeg_dir())

    # Installation (Windows) ---------------------------------------------
    def install_async(self, done=None):
        with self.lock:
            if self.installing:
                return
            self.installing = True; self.error = ''
        def run():
            try:
                self.install()
            except Exception as e:
                self.error = str(e) if isinstance(e, (ToolError, updater.UpdateError)) else \
                    'Video bileşenleri indirilemedi. İnternet bağlantısını kontrol edip yeniden deneyin.'
            finally:
                self.installing = False; self.status = ''
                if done:
                    done()
        threading.Thread(target=run, daemon=True, name='video-tools').start()

    def install(self, opener=None):
        if os.name != 'nt' and opener is None:
            raise ToolError('yt-dlp ve ffmpeg bulunamadı. Bu sistemde PATH üzerine kurun.')
        opener = opener or updater._opener()
        self.folder.mkdir(parents=True, exist_ok=True)
        if not (self.folder / 'yt-dlp' / 'yt-dlp.exe').is_file():
            self._install_ytdlp(self.folder / 'yt-dlp', opener, 'Video bileşenleri indiriliyor (yt-dlp, ilk kullanım)', 0, 15)
            (self.folder / 'yt-dlp.exe').unlink(missing_ok=True)  # old single-file build
        # Installs check the tools folder itself, not PATH: these are the copies the app runs on Windows.
        if not (self.folder / 'deno' / 'deno.exe').is_file():
            sums = self._sums(DENO_BASE + DENO_ZIP + '.sha256sum', opener, single=DENO_ZIP)
            zip_path = self.folder / 'deno.zip'
            self._fetch(DENO_BASE + DENO_ZIP, zip_path, sums.get(DENO_ZIP), opener,
                        'Video bileşenleri indiriliyor (Deno, ilk kullanım)', 15, 40)
            self.status = 'Video bileşenleri kuruluyor…'
            self._extract(zip_path, self.folder / 'deno', lambda parts: parts == ['deno.exe'], need='deno.exe')
            zip_path.unlink(missing_ok=True)
        if not (self.folder / 'ffmpeg' / 'bin' / 'ffmpeg.exe').is_file():
            for attempt in (1, 2):  # 'latest' assets and their sums are replaced together; retry a race once
                sums = self._sums(FFMPEG_BASE + 'checksums.sha256', opener)
                zip_path = self.folder / 'ffmpeg.zip'
                try:
                    self._fetch(FFMPEG_BASE + FFMPEG_ZIP, zip_path, sums.get(FFMPEG_ZIP), opener,
                                'Video bileşenleri indiriliyor (ffmpeg, ilk kullanım)', 40, 95)
                    break
                except ToolError:
                    if attempt == 2:
                        raise
            self.status = 'Video bileşenleri kuruluyor…'
            # Only <root>/bin/<file>.exe|.dll, flattened into ffmpeg/bin.
            self._extract(zip_path, self.folder / 'ffmpeg' / 'bin',
                          lambda parts: len(parts) == 3 and parts[1] == 'bin' and parts[2].lower().endswith(('.exe', '.dll'))
                          and parts[2].lower() != 'ffplay.exe', flatten=True, need='ffmpeg.exe')
            zip_path.unlink(missing_ok=True)
        (self.folder / 'last-update').write_text(str(time.time()))

    def _install_ytdlp(self, target, opener, label, start, end):
        tag = self.latest_ytdlp(opener)
        sums = self._sums(YTDLP_BASE + 'SHA2-256SUMS', opener)
        zip_path = self.folder / 'yt-dlp_win.zip'
        self._fetch(YTDLP_BASE + YTDLP_ZIP, zip_path, sums.get(YTDLP_ZIP), opener, label, start, end)
        self._extract(zip_path, target, lambda parts: True, need='yt-dlp.exe')
        zip_path.unlink(missing_ok=True)
        (target / 'VERSION').write_text(tag)

    def latest_ytdlp(self, opener):
        """Tag of the newest yt-dlp release, from the redirect of /releases/latest."""
        try:
            with updater._get('https://github.com/yt-dlp/yt-dlp/releases/latest', opener, accept='text/html') as r:
                tag = r.geturl().rstrip('/').rsplit('/', 1)[-1]
            return tag if re.fullmatch(r'[\w.-]{4,40}', tag) else ''
        except Exception:
            return ''

    def _sums(self, url, opener, single=None):
        with updater._get(url, opener, accept='application/octet-stream') as r:
            text = r.read(200_000).decode('utf-8', 'replace')
        if single:  # one file's digest, in any layout (Deno publishes PowerShell Get-FileHash output)
            m = re.search(r'\b[0-9a-fA-F]{64}\b', text)
            return {single: m.group(0).lower()} if m else {}
        sums = {}
        for line in text.splitlines():
            parts = line.split()
            if len(parts) == 2 and re.fullmatch(r'[0-9a-fA-F]{64}', parts[0]):
                sums[parts[1].lstrip('*')] = parts[0].lower()
        return sums

    def _fetch(self, url, target, sha256, opener, label, start, end):
        if not sha256:
            raise ToolError('Video bileşeni doğrulanamadı (SHA-256 özeti yok).')
        part = target.with_name(target.name + '.part'); h = hashlib.sha256(); done = 0
        try:
            with updater._get(url, opener, accept='application/octet-stream', timeout=60) as r, open(part, 'wb') as f:
                total = int(r.headers.get('Content-Length') or 0)
                while chunk := r.read(512 * 1024):
                    done += len(chunk)
                    if done > MAX_TOOL:
                        raise ToolError('Video bileşeni beklenenden büyük.')
                    f.write(chunk); h.update(chunk)
                    pct = start + (end - start) * done / total if total else start
                    self.status = f'{label} %{pct:.0f}'
            if h.hexdigest() != sha256:
                raise ToolError('Video bileşeni doğrulanamadı (SHA-256 uyuşmuyor).')
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)

    def _extract(self, zip_path, dest, keep, flatten=False, need=None):
        """Unpack selected entries into dest (replaced atomically); nothing may land outside it."""
        dest = Path(dest); tmp = dest.with_name(dest.name + '.tmp')
        shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
        root = tmp.resolve()
        try:
            with zipfile.ZipFile(zip_path) as z:
                for info in z.infolist():
                    parts = [p for p in info.filename.replace('\\', '/').split('/') if p]
                    if not parts or info.is_dir() or not keep(parts):
                        continue
                    if any(p in ('.', '..') or ':' in p for p in parts):
                        raise ToolError('Video bileşeni paketinde geçersiz dosya yolu var.')
                    out = (root / (parts[-1] if flatten else Path(*parts))).resolve()
                    if root not in out.parents:
                        raise ToolError('Video bileşeni paketinde geçersiz dosya yolu var.')
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, open(out, 'wb') as f:
                        shutil.copyfileobj(src, f)
        except zipfile.BadZipFile:
            shutil.rmtree(tmp, ignore_errors=True)
            raise ToolError('Video bileşeni paketi bozuk.')
        if need and not (tmp / need).is_file():
            shutil.rmtree(tmp, ignore_errors=True)
            raise ToolError(f'Video bileşeni paketinde {need} bulunamadı.')
        shutil.rmtree(dest, ignore_errors=True); dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, dest)

    # Updates ---------------------------------------------------------------
    def update_ytdlp_async(self, force=False, done=None):
        """Keep yt-dlp current (sites, YouTube above all, change often).

        The unpacked build cannot update itself, so the new release is
        downloaded and verified into yt-dlp.next; apply_update() swaps it in
        when no video is downloading. force=True ignores the 3-day timer so the
        user can update right away when YouTube changes.
        """
        stamp = self.folder / 'last-update'
        if os.name != 'nt' or not (self.folder / 'yt-dlp' / 'yt-dlp.exe').is_file() or self.next_ready:
            if done:
                done(False, 'guncel' if os.name == 'nt' else 'desteklenmiyor')
            return
        if not force:
            try:
                if time.time() - float(stamp.read_text()) < UPDATE_EVERY:
                    return
            except (OSError, ValueError):
                pass
        def run():
            updated, note = False, ''
            try:
                opener = updater._opener(); tag = self.latest_ytdlp(opener)
                try:
                    installed = (self.folder / 'yt-dlp' / 'VERSION').read_text().strip()
                except OSError:
                    installed = ''
                if tag and tag != installed:
                    self._install_ytdlp(self.folder / 'yt-dlp.next', opener, 'yt-dlp güncelleniyor', 0, 100)
                    self.next_ready = True; updated = True; note = tag
                else:
                    note = installed or tag
                stamp.write_text(str(time.time()))
            except Exception as e:
                shutil.rmtree(self.folder / 'yt-dlp.next', ignore_errors=True)
                note = 'hata'
            finally:
                self.status = ''
                if done:
                    done(updated, note)
        threading.Thread(target=run, daemon=True, name='yt-dlp-update').start()

    def apply_update(self):
        """Swap in a downloaded yt-dlp; call only while no yt-dlp process runs."""
        if not self.next_ready:
            return False
        current, nxt, old = self.folder / 'yt-dlp', self.folder / 'yt-dlp.next', self.folder / 'yt-dlp.old'
        try:
            shutil.rmtree(old, ignore_errors=True)
            if current.exists():
                os.replace(current, old)
            os.replace(nxt, current)
            shutil.rmtree(old, ignore_errors=True)
            return True
        except OSError:
            if not current.exists() and old.exists():
                os.replace(old, current)
            return False
        finally:
            self.next_ready = (nxt / 'yt-dlp.exe').is_file()


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------
class Job:
    # Saved to video-jobs.json. Cookies are deliberately not: they stay in memory only.
    FIELDS = ('gid', 'url', 'media', 'quality', 'folder', 'status', 'title', 'path', 'planned', 'error', 'created', 'candidate',
              'user_agent', 'referer', 'error_kind')

    def __init__(self, **kw):
        self.gid = kw['gid']; self.url = kw['url']; self.media = list(kw.get('media') or [])
        self.quality = kw.get('quality', 'best'); self.folder = kw['folder']; self.status = kw.get('status', 'waiting')
        self.title = kw.get('title', ''); self.path = kw.get('path', ''); self.planned = kw.get('planned', '')
        self.error = kw.get('error', ''); self.created = kw.get('created', time.time()); self.candidate = kw.get('candidate', 0)
        self.user_agent = kw.get('user_agent', ''); self.referer = kw.get('referer', ''); self.cookies = kw.get('cookies') or []
        self.error_kind = kw.get('error_kind', '')
        self.proc = None; self.done = {}; self.total = {}; self.speed = 0.0; self.note = ''; self.log = []; self.errors = []
        self.stop_as = None  # status to set when a deliberately killed process exits

    def candidates(self):
        return [self.url] + [m for m in self.media if m != self.url]

    def state(self):
        return {k: getattr(self, k) for k in self.FIELDS}


class VideoManager:
    def __init__(self, tools=None, state=STATE, parallel=2):
        self.tools = tools or Tools(); self.diagnostics = False; self.state_path = Path(state); self.parallel = parallel
        self.jobs = {}; self.lock = threading.RLock(); self._dirty = False
        try:
            for raw in json.loads(self.state_path.read_text(encoding='utf-8')):
                job = Job(**raw)
                # Jobs that were running when the app closed continue automatically.
                if job.status == 'active':
                    job.status = 'waiting'
                self.jobs[job.gid] = job
        except (OSError, ValueError, TypeError, KeyError):
            pass
        shutil.rmtree(COOKIES, ignore_errors=True)  # left over only if the app crashed mid-download
        self.tools.update_ytdlp_async()

    # API used by the worker --------------------------------------------------
    def owns(self, gid):
        return gid in self.jobs

    def duplicate(self, url):
        key = url_key(url)
        with self.lock:
            for job in self.jobs.values():
                if url_key(job.url) != key:
                    continue
                if job.status in ('active', 'waiting', 'paused'):
                    raise DuplicateDownload(job.gid, job.status)
                if job.status == 'complete' and job.path and Path(job.path).is_file():
                    raise DuplicateDownload(job.gid, 'complete')

    def add(self, url, folder, quality='best', media=(), title='', user_agent='', referer='', cookies=None):
        valid_url(url)
        media = [valid_url(m) for m in media][:5]
        if quality not in QUALITIES:
            raise ValueError('Bilinmeyen video kalitesi.')
        self.duplicate(url)
        Path(folder).mkdir(parents=True, exist_ok=True)
        with self.lock:
            gid = uuid.uuid4().hex[:16]
            while gid in self.jobs:
                gid = uuid.uuid4().hex[:16]
            self.jobs[gid] = Job(gid=gid, url=url, media=media, quality=quality, folder=str(Path(folder).resolve()),
                                 title=(title or '')[:300], user_agent=user_agent or '', referer=referer or '',
                                 cookies=list(cookies or []))
            self._dirty = True
        self.save()
        return gid

    def action(self, action, gid, delete_path=None):
        with self.lock:
            job = self.jobs.get(gid)
            if job is None:
                raise ValueError('İndirme bulunamadı.')
            if action == 'pause':
                if job.status == 'active':
                    self._stop(job, 'paused')
                elif job.status == 'waiting':
                    job.status = 'paused'
            elif action == 'resume':
                if job.status in ('paused', 'error'):
                    job.status = 'waiting'; job.error = ''; job.error_kind = ''; job.candidate = 0
            elif action == 'cancel':
                if job.status == 'active':
                    self._stop(job, 'removed')
                job.status = 'removed'; job.cookies = []
                if delete_path:
                    self._wait_stopped(job); self._delete_partial(job)
            elif action == 'clear':
                if job.status == 'active':
                    self._stop(job, 'removed'); self._wait_stopped(job)
                self.jobs.pop(gid, None)
            else:
                raise ValueError('Bilinmeyen işlem.')
            self._dirty = True
        self.save()

    def forget(self, gid):
        with self.lock:
            job = self.jobs.pop(gid, None)
        if job:
            self._wait_stopped(job); self.save()

    def tick(self):
        """Start queued jobs, collect finished ones. Called about once a second."""
        with self.lock:
            if self.tools.next_ready and not any(j.proc is not None for j in self.jobs.values()):
                self.tools.apply_update()  # new yt-dlp downloaded in the background
            waiting = [j for j in self.jobs.values() if j.status == 'waiting']
            if waiting and not self.tools.ready():
                if os.name == 'nt' and not self.tools.error:
                    self.tools.install_async()
                elif not self.tools.installing:
                    message = self.tools.error or 'yt-dlp ve ffmpeg bulunamadı.'
                    for j in waiting:
                        j.status = 'error'; j.error = message
                    self.tools.error = ''; self._dirty = True
            elif waiting:
                running = sum(j.status == 'active' for j in self.jobs.values())
                for job in sorted(waiting, key=lambda j: j.created)[:max(0, self.parallel - running)]:
                    self._start(job)
            for job in self.jobs.values():
                if job.proc is not None and job.proc.poll() is not None:
                    self._finished(job)
        if self._dirty:
            self.save()

    def snapshot(self):
        with self.lock:
            return {gid: self._item(j) for gid, j in self.jobs.items()}

    def close(self):
        with self.lock:
            for job in self.jobs.values():
                if job.status == 'active':
                    self._stop(job, 'waiting')  # continue after restart
            for job in self.jobs.values():
                self._wait_stopped(job)
                if job.stop_as:
                    job.status = job.stop_as; job.stop_as = None
            self._dirty = True
        self.save()

    def save(self):
        with self.lock:
            data = [j.state() for j in self.jobs.values() if j.status != 'removed']
            self._dirty = False
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(self.state_path, data)
        except OSError:
            pass

    # Internals -----------------------------------------------------------------
    def _command(self, job, target):
        cmd = list(self.tools.ytdlp()) + [
            # Not --quiet: the [youtube]/[Merger] lines tell which step is running.
            '--newline', '--progress', '--no-simulate', '--no-color', '--encoding', 'utf-8',
            '--print', 'before_dl:DSINFO|%(title)s|%(filename)s',
            '--print', 'after_move:DSFILE|%(filepath)s',
            '--progress-template', PROGRESS,
            '--windows-filenames', '--no-playlist', '--no-mtime', '--no-overwrites', '--retries', '10',
            '--fragment-retries', '10', '--concurrent-fragments', '4',
            '--ffmpeg-location', self.tools.ffmpeg_dir(),
            '-P', job.folder, '-o', '%(title).150B [%(id)s].%(ext)s',
        ] + QUALITIES[job.quality]
        deno = self.tools.deno()
        if deno:  # fast, reliable YouTube challenge solving
            cmd += ['--js-runtimes', 'deno:' + deno]
        # The browser's identity for this video: same User-Agent and Referer, and (if the user
        # allowed it in the extension) the session cookies of the video's own sites.
        if job.user_agent:
            cmd += ['--add-headers', 'User-Agent:' + job.user_agent]
        if job.referer:
            cmd += ['--referer', job.referer]
        cookie_file = self._write_cookies(job)
        if cookie_file:
            cmd += ['--cookies', str(cookie_file)]
        return cmd + ['--', target]

    def _start(self, job):
        targets = job.candidates()
        if job.candidate >= len(targets):
            job.candidate = 0
        job.done = {}; job.total = {}; job.speed = 0.0; job.log = []; job.note = 'Video bilgileri alınıyor…'; job.stop_as = None
        env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
        try:
            job.proc = subprocess.Popen(self._command(job, targets[job.candidate]), stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=job.folder,
                                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError as e:
            job.status = 'error'; job.error = f'yt-dlp başlatılamadı: {e}'; self._dirty = True; return
        job.status = 'active'; self._dirty = True
        threading.Thread(target=self._read, args=(job, job.proc), daemon=True, name='video-' + job.gid).start()

    def _read(self, job, proc):
        for raw in proc.stdout:
            line = raw.decode('utf-8', 'replace').rstrip('\r\n')
            if not line:
                continue
            if line.startswith('DSPROG|'):
                parts = line.split('|')
                if len(parts) >= 7:
                    status, done, total, estimate, speed, fmt = parts[1:7]
                    with self.lock:
                        job.done[fmt] = _num(done)
                        job.total[fmt] = _num(total) or _num(estimate) or job.total.get(fmt, 0)
                        job.speed = _num(speed) if status == 'downloading' else 0.0
                        job.note = ''
            elif line.startswith('DSINFO|'):
                _, title, planned = (line.split('|', 2) + ['', ''])[:3]
                with self.lock:
                    job.title = title or job.title; job.planned = planned or job.planned
            elif line.startswith('DSFILE|'):
                with self.lock:
                    job.path = line[7:]; job.note = ''
            else:
                with self.lock:
                    job.log = (job.log + [line])[-400:]
                    note = step_note(line)
                    if note:
                        job.note = note
                        if note in AFTER_DOWNLOAD:
                            job.speed = 0.0

    def _finished(self, job):
        code = job.proc.returncode; job.proc = None; job.speed = 0.0; self._dirty = True
        self._drop_cookie_file(job)
        if job.stop_as:
            job.status = job.stop_as; job.stop_as = None; job.note = ''; return
        if code == 0 and (job.path or job.planned):
            job.path = job.path or job.planned
            job.status = 'complete'; job.note = ''; job.error = ''; job.cookies = []; return
        target = job.candidates()[job.candidate] if job.candidate < len(job.candidates()) else job.url
        job.errors.append((target, list(job.log), sum(job.done.values())))
        self._write_log(job, target, code)
        if not sum(job.done.values()) and job.candidate + 1 < len(job.candidates()):
            job.candidate += 1; job.status = 'waiting'; job.note = 'Başka bir video kaynağı deneniyor…'; return
        # Report the attempt that got furthest; on a tie the page itself (first try), whose
        # error is usually the meaningful one (stream links captured from the page often expire).
        best = max(enumerate(job.errors), key=lambda e: (e[1][2], -e[0]))[1]
        kind, _stage, msg = diagnostics.classify(best[1])
        job.status = 'error'; job.error = msg; job.error_kind = kind; job.note = ''; job.errors = []

    @staticmethod
    def cookie_text(cookies):
        """Netscape cookie file, the format yt-dlp reads (HttpOnly cookies carry the #HttpOnly_ prefix)."""
        lines = ['# Netscape HTTP Cookie File', '# DS Downloader: deleted when the download stops']
        for c in cookies:
            domain = c['domain'] if not c.get('hostOnly') else c['domain'].lstrip('.')
            sub = 'FALSE' if c.get('hostOnly') else 'TRUE'
            if sub == 'TRUE' and not domain.startswith('.'):
                domain = '.' + domain
            prefix = '#HttpOnly_' if c.get('httpOnly') else ''
            lines.append('\t'.join((prefix + domain, sub, c['path'], 'TRUE' if c.get('secure') else 'FALSE',
                                     str(int(c.get('expires') or 0)), c['name'], c['value'])))
        return '\n'.join(lines) + '\n'

    def _write_cookies(self, job):
        self._drop_cookie_file(job)
        if not job.cookies:
            return None
        COOKIES.mkdir(parents=True, exist_ok=True)
        path = COOKIES / f'{job.gid}.txt'
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(self.cookie_text(job.cookies))
        return path

    @staticmethod
    def _drop_cookie_file(job):
        try:
            (COOKIES / f'{job.gid}.txt').unlink()
        except OSError:
            pass

    def _write_log(self, job, target, code):
        """Scrubbed yt-dlp output of a failed attempt, for troubleshooting.

        Cookie, authorization and query-token values are redacted so no session
        secret is ever written to disk. In diagnostics mode a read-only header
        probe is appended in the background.
        """
        try:
            LOGS.mkdir(parents=True, exist_ok=True)
            logs = sorted(LOGS.glob('*.txt'), key=lambda p: p.stat().st_mtime)
            for old in logs[:-30]:
                old.unlink(missing_ok=True)
            kind, stage, _ = diagnostics.classify(job.log)
            head = (f'{time.strftime("%Y-%m-%d %H:%M:%S")}  kod={code}  kalite={job.quality}  '
                    f'tur={kind}  asama={stage or "-"}\nkaynak: {diagnostics.scrub(target)}\n\n')
            path = LOGS / f'{job.gid}-{job.candidate}.txt'
            path.write_text(head + diagnostics.scrub('\n'.join(job.log)), encoding='utf-8')
            if self.diagnostics and kind in ('cloudflare', 'forbidden', 'expired', 'notfound'):
                threading.Thread(target=self._probe_into, args=(path, target, job.user_agent, job.referer),
                                 daemon=True, name='video-probe').start()
        except OSError:
            pass

    @staticmethod
    def _probe_into(path, target, user_agent, referer):
        try:
            line = diagnostics.format_probe(diagnostics.probe_headers(target, user_agent, referer))
            with open(path, 'a', encoding='utf-8') as f:
                f.write('\n\n' + line + '\n')
        except OSError:
            pass

    def versions(self):
        """Installed engine versions/paths for the diagnostics screen."""
        info = {}
        try:
            info['yt-dlp'] = (self.tools.folder / 'yt-dlp' / 'VERSION').read_text().strip()
        except OSError:
            info['yt-dlp'] = 'kurulu' if self.tools.ytdlp() else 'yok'
        info['deno'] = 'kurulu' if self.tools.deno() else 'yok'
        info['ffmpeg'] = 'kurulu' if self.tools.ffmpeg_dir() else 'yok'
        return info

    def _stop(self, job, status):
        proc = job.proc
        if proc is None or proc.poll() is not None:
            return
        job.stop_as = status
        try:
            if os.name == 'nt':  # also stop ffmpeg started by yt-dlp
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            else:
                proc.terminate()
        except OSError:
            pass

    def _wait_stopped(self, job):
        proc = job.proc
        if proc is None:
            self._drop_cookie_file(job)
            return
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait()
        job.proc = None
        self._drop_cookie_file(job)

    def _delete_partial(self, job):
        """Remove this job's temporary files (.part, .ytdl, .fNNN.*); never a finished file."""
        planned = Path(job.planned) if job.planned else None
        if not planned:
            return
        stem = planned.stem; final = Path(job.path) if job.path else None
        for p in planned.parent.glob('*'):
            rest = p.name[len(stem):] if p.name.startswith(stem) else None
            if rest is None or p == final:
                continue
            # name.part, name.mp4.ytdl, name.f137.mp4(.part), name.part-Frag12(.part), name.temp.mp4
            temporary = ('.part' in rest or '.ytdl' in rest or rest.startswith('.temp.')
                         or re.fullmatch(r'\.f[\w-]+\.\w+', rest))
            if temporary:
                try:
                    p.unlink()
                except OSError:
                    pass

    def _item(self, job):
        done = sum(job.done.values()); total = sum(job.total.values())
        if job.status == 'complete':
            try:
                size = Path(job.path).stat().st_size
            except OSError:
                size = done or total
            done = total = size
        total = max(total, done)
        ext = '.m4a' if job.quality == 'audio' else '.mp4'
        name = job.path or job.planned or str(Path(job.folder) / ((job.title or urlsplit(job.url).hostname or 'video') + ext))
        note = job.note
        if job.status == 'waiting' and self.tools.installing:
            note = self.tools.status or 'Video bileşenleri hazırlanıyor…'
        elif job.status == 'waiting' and not note:
            note = 'Sırada'
        return {'gid': job.gid, 'status': job.status, 'totalLength': str(int(total)), 'completedLength': str(int(done)),
                'downloadSpeed': str(int(job.speed)), 'connections': '0',
                'files': [{'path': name, 'uris': [{'uri': job.url}]}],
                'errorMessage': job.error, 'dsKind': 'video', 'dsNote': note, 'dsErrorKind': job.error_kind,
                'dsQuality': QUALITY_LABELS.get(job.quality, job.quality)}

"""In-app updates from GitHub Releases.

Flow: check() finds the newest release (pre-releases included, since DS
Downloader ships betas) -> download() fetches its ZIP over HTTPS from GitHub
only and checks size and SHA-256 -> extract() unpacks it safely ->
prepare_install() writes a small script that waits for the app to exit and
runs the new Kurulum.bat, which rebuilds the EXEs and restarts the app.
User data (%LOCALAPPDATA%\\DSDownloaderV2) is never touched.
"""
import hashlib, json, os, re, shutil, subprocess, zipfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler

from bridge import DATA
from version import VERSION

REPO = 'doganersrm/DS-Downloader'
API_URL = f'https://api.github.com/repos/{REPO}/releases?per_page=15'
ALLOWED_HOSTS = {'api.github.com', 'github.com', 'codeload.github.com', 'objects.githubusercontent.com',
                 'release-assets.githubusercontent.com', 'github-releases.githubusercontent.com'}
MAX_ZIP = 100 * 1024 * 1024
MAX_UNPACKED = 300 * 1024 * 1024
UPDATES = DATA / 'updates'
USER_AGENT = f'DSDownloader/{VERSION} (+https://github.com/{REPO})'


class UpdateError(Exception):
    pass


@dataclass
class Release:
    version: tuple
    tag: str
    name: str
    notes: str
    page_url: str
    asset_name: str
    asset_url: str
    size: int
    sha256: str
    prerelease: bool

    @property
    def label(self):
        return '.'.join(map(str, self.version[:2] if self.version[2] == 0 else self.version))


def parse_version(text):
    """'v5.7-beta' / 'v5_7beta' -> (5, 7, 0); None when no version number is present."""
    # Dots or underscores: 'v5.8.2-beta' and 'v5_8_2beta' are the same version.
    m = re.search(r'(\d+)[._](\d+)(?:[._](\d+))?', text or '')
    return tuple(int(x or 0) for x in m.groups()) if m else None


def _check_url(url):
    u = urlsplit(url)
    if u.scheme != 'https' or (u.hostname or '').lower() not in ALLOWED_HOSTS:
        raise UpdateError('Güncelleme yalnızca GitHub üzerinden indirilebilir.')
    return url


class _GitHubOnlyRedirects(HTTPRedirectHandler):
    # Every redirect hop must stay on HTTPS GitHub hosts.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
    return build_opener(HTTPSHandler(), _GitHubOnlyRedirects())


def _get(url, opener, accept='application/vnd.github+json', timeout=15):
    req = Request(_check_url(url), headers={'Accept': accept, 'User-Agent': USER_AGENT})
    r = opener.open(req, timeout=timeout)
    _check_url(r.geturl())
    return r


def releases(opener=None):
    """All usable releases, newest version first."""
    opener = opener or _opener()
    with _get(API_URL, opener) as r:
        data = json.loads(r.read(2_000_000).decode('utf-8'))
    found = []
    for rel in data if isinstance(data, list) else []:
        if rel.get('draft'):
            continue
        version = parse_version(rel.get('tag_name', '')) or parse_version(rel.get('name', ''))
        assets = [a for a in rel.get('assets') or [] if str(a.get('name', '')).lower().endswith('.zip')]
        if not version or not assets:
            continue
        a = assets[0]; digest = str(a.get('digest') or '')
        found.append(Release(
            version=version, tag=rel.get('tag_name', ''), name=rel.get('name') or rel.get('tag_name', ''),
            notes=plain_notes(rel.get('body')), page_url=rel.get('html_url', f'https://github.com/{REPO}/releases'),
            asset_name=a['name'], asset_url=a['browser_download_url'], size=int(a.get('size') or 0),
            sha256=digest[7:].lower() if digest.startswith('sha256:') else '', prerelease=bool(rel.get('prerelease'))))
    return sorted(found, key=lambda r: r.version, reverse=True)


def plain_notes(md):
    """GitHub release notes (Markdown) as plain text for a Tk label."""
    out = []
    for line in (md or '').replace('\r', '').split('\n'):
        line = re.sub(r'^\s{0,3}#{1,6}\s*', '', line)           # headings
        line = re.sub(r'^(\s*)[*+]\s+', r'\1- ', line)          # bullets
        line = re.sub(r'(\*\*|__|`)', '', line)                  # bold, code
        line = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', line)       # links -> text
        out.append(line.rstrip())
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(out)).strip()


def check(current=VERSION, opener=None):
    """Newest release that is newer than current, or None."""
    now = parse_version(current) or (0, 0, 0)
    for rel in releases(opener):
        return rel if rel.version > now else None
    return None


def download(rel, progress=None, opener=None, folder=None):
    """Fetch the release ZIP into the updates folder; verify size and SHA-256."""
    if rel.size and rel.size > MAX_ZIP:
        raise UpdateError('Güncelleme paketi beklenenden büyük.')
    folder = Path(folder or UPDATES); folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'DS_Downloader_{".".join(map(str, rel.version))}.zip'; part = target.with_suffix('.part')
    h = hashlib.sha256(); done = 0
    try:
        with _get(rel.asset_url, opener or _opener(), accept='application/octet-stream', timeout=30) as r, open(part, 'wb') as f:
            total = rel.size or int(r.headers.get('Content-Length') or 0)
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_ZIP:
                    raise UpdateError('Güncelleme paketi beklenenden büyük.')
                f.write(chunk); h.update(chunk)
                if progress and total:
                    progress(min(100.0, 100.0 * done / total))
        if rel.size and done != rel.size:
            raise UpdateError('Güncelleme paketi eksik indi. Tekrar deneyin.')
        if rel.sha256 and h.hexdigest() != rel.sha256:
            raise UpdateError('Güncelleme paketi doğrulanamadı (SHA-256 uyuşmuyor).')
        os.replace(part, target)
        return target
    finally:
        part.unlink(missing_ok=True)


def extract(zip_path, dest=None):
    """Unpack safely and return the folder that contains Kurulum.bat."""
    dest = Path(dest or Path(zip_path).with_suffix(''))
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    root = dest.resolve()
    try:
        with zipfile.ZipFile(zip_path) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise UpdateError('Güncelleme paketi beklenenden büyük.')
            for info in z.infolist():
                name = info.filename.replace('\\', '/')
                target = (root / name).resolve()
                # Zip-slip guard: nothing may land outside the destination folder.
                if name.startswith('/') or ':' in name or (target != root and root not in target.parents):
                    raise UpdateError('Güncelleme paketinde geçersiz dosya yolu var.')
            z.extractall(root)
    except zipfile.BadZipFile:
        raise UpdateError('Güncelleme paketi bozuk.')
    candidates = [p for p in [root / 'Kurulum.bat', *root.glob('*/Kurulum.bat')] if p.is_file()]
    if len(candidates) != 1:
        raise UpdateError('Güncelleme paketinde Kurulum.bat bulunamadı.')
    src = candidates[0].parent
    for required in ('app.py', 'native_host.py', 'extension/manifest.json'):
        if not (src / required).is_file():
            raise UpdateError('Güncelleme paketi eksik: ' + required)
    return src


def prepare_install(src, pid):
    """Write the script that waits for this process to exit and runs Kurulum.bat.

    cmd.exe reads .cmd files in the OEM code page, so the script holds no
    absolute path (the user folder may contain e.g. 'ğ'); it finds Kurulum.bat
    relative to its own location with %~dp0.
    """
    src = Path(src); script = src.parent / 'guncelle.cmd'
    rel = src.name
    if not rel.isascii() or any(c in rel for c in '"%^&|<>'):
        raise UpdateError('Güncelleme klasör adı desteklenmiyor.')
    pid = int(pid)
    script.write_bytes((
        '@echo off\r\n'
        'title DS Downloader - Guncelleniyor\r\n'
        'echo DS Downloader guncelleniyor. Bu pencere islem bitince kapanir.\r\n'
        'set /a n=0\r\n'
        ':wait\r\n'
        f'tasklist /fi "PID eq {pid}" 2>nul | find "{pid}" >nul\r\n'
        'if errorlevel 1 goto run\r\n'
        'set /a n+=1\r\n'
        'if %n% geq 60 goto run\r\n'
        'ping -n 2 127.0.0.1 >nul\r\n'
        'goto wait\r\n'
        ':run\r\n'
        f'call "%~dp0{rel}\\Kurulum.bat"\r\n'
    ).encode('ascii'))
    return script


def clean_environment(environ=None):
    """Environment for the installer without this frozen app's private variables.

    PyInstaller sets TCL_LIBRARY/TK_LIBRARY to its temporary folder (deleted when the
    app exits) and _PYI_* bookkeeping variables. Inherited by the installer they make
    the new build leave out tkinter ("No module named 'tkinter'") or confuse the new EXE.
    """
    env = dict(os.environ if environ is None else environ)
    for key in list(env):
        upper = key.upper()
        if upper.startswith('_PYI_') or upper in ('TCL_LIBRARY', 'TK_LIBRARY', 'TKPATH', 'PYTHONHOME',
                                                  'PYTHONPATH', '_MEIPASS2'):
            del env[key]
    return env


def can_install():
    return os.name == 'nt'


def launch(script):
    if not can_install():
        raise UpdateError('Otomatik kurulum Windows üzerinde çalışır.')
    subprocess.Popen(['cmd.exe', '/c', str(script)], cwd=str(Path(script).parent), env=clean_environment(),
                     creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0), close_fds=True)


def cleanup(keep=None):
    """Remove old downloaded packages; keep the one being installed."""
    if not UPDATES.exists():
        return
    for p in UPDATES.iterdir():
        if keep and Path(keep) in (p, *Path(keep).parents):
            continue
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        except OSError:
            pass

"""Video jobs with real yt-dlp + ffmpeg against a local, throttled HLS stream.

Covers: merge of separate video/audio, pause/resume (.part kept), restart
resume, cancel with cleanup, fallback to the media URL when the page has no
video, duplicates, friendly errors, and the tools download check.
Skipped when yt-dlp or ffmpeg is not installed.
"""
import functools, http.server, io, json, os, shutil, subprocess, sys, tempfile, threading, time, zipfile, hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
_TEMP=tempfile.TemporaryDirectory();os.environ['LOCALAPPDATA']=_TEMP.name
import video, updater
from bridge import DuplicateDownload

assert video.friendly('ERROR: [youtube] abc: Sign in to confirm you’re not a bot').startswith('Bu içerik oturum')
assert video.friendly('ERROR: This video is DRM protected')=='Bu içerik DRM ile korunuyor; indirilemez.'
assert 'something odd' in video.friendly('ERROR: [generic] something odd')

# Tools download: only verified files are kept; packages are unpacked safely.
def zipof(entries):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for name,data in entries.items():z.writestr(name,data)
    return b.getvalue()
def tools_check():
    yt=zipof({'yt-dlp.exe':'MZ yt','_internal/python314.dll':'x','_internal/yt_dlp/__init__.pyc':'x'})
    deno=zipof({'deno.exe':'MZ deno'})
    ff=zipof({'ffmpeg-x/bin/ffmpeg.exe':'MZ','ffmpeg-x/bin/avcodec-61.dll':'x','ffmpeg-x/bin/ffplay.exe':'x','ffmpeg-x/bin/../../evil.exe':'x','ffmpeg-x/doc/readme.txt':'x'})
    sha=lambda d:hashlib.sha256(d).hexdigest()
    files={'SHA2-256SUMS':f'{sha(b"other")}  yt-dlp.exe\n{sha(yt)}  yt-dlp_win.zip\n'.encode(),'yt-dlp_win.zip':yt,
           video.DENO_ZIP+'.sha256sum':f'\r\nAlgorithm : SHA256\r\nHash      : {sha(deno).upper()}\r\nPath      : x\r\n'.encode(),video.DENO_ZIP:deno,
           'checksums.sha256':f'{sha(ff)}  {video.FFMPEG_ZIP}\n'.encode(),video.FFMPEG_ZIP:ff}
    tag={'v':'2026.12.01'}
    class R(io.BytesIO):
        def __init__(s,d,u):super().__init__(d);s.u=u;s.headers={'Content-Length':str(len(d))}
        def geturl(s):return s.u
    class Op:
        def open(s,req,timeout=None):
            name=req.full_url.rsplit('/',1)[1]
            if name=='latest':return R(b'<html>','https://github.com/yt-dlp/yt-dlp/releases/tag/'+tag['v'])
            return R(files[name],'https://release-assets.githubusercontent.com/x')
    t=video.Tools(Path(_TEMP.name)/'tools-test');t.install(opener=Op())
    f=t.folder
    assert (f/'yt-dlp'/'yt-dlp.exe').read_bytes()==b'MZ yt' and (f/'yt-dlp'/'_internal'/'yt_dlp'/'__init__.pyc').is_file()
    assert (f/'yt-dlp'/'VERSION').read_text()=='2026.12.01' and (f/'deno'/'deno.exe').read_bytes()==b'MZ deno'
    assert sorted(p.name for p in (f/'ffmpeg'/'bin').iterdir())==['avcodec-61.dll','ffmpeg.exe']   # no ffplay, no escape
    assert not (f/'evil.exe').exists() and not list(f.glob('*.zip')) and not list(f.glob('*.tmp'))
    # Background update: new release unpacked beside the current one, swapped in later.
    tag['v']='2026.12.09';yt2=zipof({'yt-dlp.exe':'MZ yt2','_internal/a':'x'});files['yt-dlp_win.zip']=yt2
    files['SHA2-256SUMS']=f'{sha(yt2)}  yt-dlp_win.zip\n'.encode()
    t._install_ytdlp(f/'yt-dlp.next',Op(),'',0,100);t.next_ready=True
    assert t.apply_update() and (f/'yt-dlp'/'yt-dlp.exe').read_bytes()==b'MZ yt2' and (f/'yt-dlp'/'VERSION').read_text()=='2026.12.09'
    assert not (f/'yt-dlp.next').exists() and not (f/'yt-dlp.old').exists() and not t.next_ready
    # Tampered download is rejected and leaves nothing behind.
    t2=video.Tools(Path(_TEMP.name)/'tools-bad');files['yt-dlp_win.zip']=b'tampered'
    try:t2.install(opener=Op());raise AssertionError('tampered tool accepted')
    except video.ToolError as e:assert 'SHA-256' in str(e)
    assert not (t2.folder/'yt-dlp').exists()
    # Unsafe paths inside a package are refused.
    bad=Path(_TEMP.name)/'bad.zip';bad.write_bytes(zipof({'../escape.exe':'x','yt-dlp.exe':'x'}))
    try:t2._extract(bad,t2.folder/'x',lambda parts:True);raise AssertionError('zip-slip accepted')
    except video.ToolError:pass
    assert not (t2.folder.parent/'escape.exe').exists()
tools_check()
assert video.step_note('[youtube] [jsc:deno] Solving JS challenges using deno')=='YouTube doğrulaması çözülüyor…'
text=video.VideoManager.cookie_text([{'name':'a','value':'1','domain':'.example.com','path':'/','secure':True,'httpOnly':False,'hostOnly':False,'expires':1999999999},
                                     {'name':'b','value':'2','domain':'www.example.com','path':'/v','secure':False,'httpOnly':True,'hostOnly':True,'expires':0}])
assert text.splitlines()[2:]==['.example.com\tTRUE\t/\tTRUE\t1999999999\ta\t1','#HttpOnly_www.example.com\tFALSE\t/v\tFALSE\t0\tb\t2'],text
assert video.step_note('[Merger] Merging formats into "a.mp4"')=='Görüntü ve ses birleştiriliyor…' and video.step_note('[download] 5%')==''

if not (shutil.which('yt-dlp') or os.getenv('DS_YTDLP')) or not shutil.which('ffmpeg'):
    print('Video tool checks passed; yt-dlp/ffmpeg not installed, download tests skipped');sys.exit(0)

root=Path(_TEMP.name);www=root/'www';(www/'v').mkdir(parents=True);(www/'a').mkdir()
run=lambda *a:subprocess.run(a,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
run('ffmpeg','-y','-f','lavfi','-i','testsrc=size=640x360:rate=25','-t','16','-c:v','libx264','-b:v','1500k','-g','50','-hls_time','2','-hls_playlist_type','vod','-hls_segment_filename',str(www/'v'/'s%03d.ts'),str(www/'v'/'index.m3u8'))
run('ffmpeg','-y','-f','lavfi','-i','sine=frequency=440','-t','16','-c:a','aac','-hls_time','2','-hls_playlist_type','vod','-hls_segment_filename',str(www/'a'/'s%03d.ts'),str(www/'a'/'index.m3u8'))
(www/'master.m3u8').write_text('#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="tr",DEFAULT=YES,AUTOSELECT=YES,URI="a/index.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=1600000,RESOLUTION=640x360,CODECS="avc1.64001e,mp4a.40.2",AUDIO="aud"\nv/index.m3u8\n')
(www/'page.html').write_text('<html><body><p>no video here</p></body></html>')
delay={'s':0.0};REF={'url':''}
class Slow(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
    def send_head(self):
        if self.path.startswith('/cf/'):                              # mimic a Cloudflare challenge
            body=b'<html><head><title>Just a moment...</title></head><body>challenge-platform</body></html>'
            self.send_response_only(403);self.send_header('Server','cloudflare');self.send_header('cf-ray','9ab12cd34ef-IST')
            self.send_header('cf-mitigated','challenge');self.send_header('Content-Length',str(len(body)));self.end_headers()
            self.wfile.write(body);return None
        # /private/...: like a site that serves its player only to its own visitors.
        if self.path.startswith('/private/'):
            h=self.headers
            if not ('sid=s3cret' in (h.get('Cookie') or '') and h.get('User-Agent')=='DS-Test-UA/1.0' and (h.get('Referer') or '').startswith(REF['url'])):
                self.send_error(403);return None
            self.path=self.path[len('/private'):]
        return super().send_head()
    def copyfile(self,src,dst):
        while chunk:=src.read(16384):
            dst.write(chunk);time.sleep(delay['s'])
    def handle(self):
        try:super().handle()
        except (BrokenPipeError,ConnectionResetError):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Slow,directory=str(www)))
threading.Thread(target=srv.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{srv.server_port}';REF['url']=base+'/article'
out=root/'out';state=root/'jobs.json'

def until(m,gid,cond,t=60):
    end=time.time()+t
    while time.time()<end:
        m.tick();d=m.snapshot().get(gid)
        if d and cond(d):return d
        time.sleep(.1)
    raise AssertionError(('timeout',m.snapshot().get(gid),m.jobs[gid].log[-3:] if gid in m.jobs else None))
streams=lambda p:subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type','-of','csv=p=0',str(p)],capture_output=True,text=True).stdout.split()

try:
    # 1) Fast: merged mp4 with video and audio; duplicate refused.
    m=video.VideoManager(state=state);g=m.add(base+'/master.m3u8',str(out/'fast'))
    d=until(m,g,lambda d:d['status'] in ('complete','error'));assert d['status']=='complete',d
    assert sorted(streams(d['files'][0]['path']))==['audio','video'] and d['dsKind']=='video'
    try:m.add(base+'/master.m3u8',str(out/'fast'));raise AssertionError('duplicate accepted')
    except DuplicateDownload:pass
    m.action('clear',g);assert g not in m.snapshot()

    # 2) Slow: pause keeps partial data, resume finishes; app restart continues.
    delay['s']=0.03;g=m.add(base+'/master.m3u8?slow',str(out/'slow'))
    until(m,g,lambda d:d['status']=='active' and int(d['completedLength'])>0)
    m.action('pause',g);d=until(m,g,lambda d:d['status']=='paused');partial=int(d['completedLength'])
    assert partial>0 and any('.part' in p.name or '.ytdl' in p.name for p in (out/'slow').iterdir())
    m.action('resume',g);until(m,g,lambda d:d['status']=='active' and int(d['completedLength'])>0)
    m.close();assert json.loads(state.read_text())[0]['status']=='waiting'   # "app closed" mid-download
    m=video.VideoManager(state=state);assert m.snapshot()[g]['status']=='waiting'
    delay['s']=0.0;d=until(m,g,lambda d:d['status'] in ('complete','error'),90);assert d['status']=='complete',d
    assert sorted(streams(d['files'][0]['path']))==['audio','video']
    assert not any('.part' in p.name or '.ytdl' in p.name for p in (out/'slow').iterdir())

    # 3) Cancel with cleanup removes temporary files only.
    delay['s']=0.03;keep=out/'cancel'/'unrelated.mp4';keep.parent.mkdir(parents=True);keep.write_bytes(b'mine')
    g=m.add(base+'/master.m3u8?cancel',str(out/'cancel'))
    until(m,g,lambda d:d['status']=='active' and int(d['completedLength'])>0)
    m.action('cancel',g,delete_path=m.snapshot()[g]['files'][0]['path']);delay['s']=0.0
    assert m.snapshot()[g]['status']=='removed' and [p.name for p in (out/'cancel').iterdir()]==['unrelated.mp4']

    # 4) Page without a video: falls back to the media URL the extension saw.
    g=m.add(base+'/page.html',str(out/'fallback'),media=[base+'/master.m3u8?media'])
    d=until(m,g,lambda d:d['status'] in ('complete','error'));assert d['status']=='complete',d

    # 4b) Page fails, captured stream link has expired (404): the page's error is reported, not the 404.
    g=m.add(base+'/page.html?y',str(out/'expired'),media=[base+'/gone.m3u8'])
    d=until(m,g,lambda d:d['status']=='error');assert d['dsErrorKind']=='unsupported' and '404' not in d['errorMessage'],(d['dsErrorKind'],d['errorMessage'])
    # 5) Nothing playable: friendly error, resumable from the card.
    g=m.add(base+'/page.html?x',str(out/'err'));d=until(m,g,lambda d:d['status']=='error')
    assert d['errorMessage'].startswith('Bu sayfada indirilebilir bir video bulunamadı.') and d['dsErrorKind']=='unsupported',d['errorMessage']
    assert list(video.LOGS.glob(g+'-*.txt')),'failure log written'
    m.action('resume',g);assert m.snapshot()[g]['status']=='waiting';m.action('clear',g)

    # 6) Site that checks the browser's cookie, User-Agent and Referer.
    g=m.add(base+'/private/master.m3u8',str(out/'private-no'));d=until(m,g,lambda d:d['status']=='error')
    assert '403' in d['errorMessage'] and d['dsErrorKind'] in ('forbidden','cloudflare'),(d['dsErrorKind'],d['errorMessage'])
    cookie={'name':'sid','value':'s3cret','domain':'127.0.0.1','path':'/','secure':False,'httpOnly':True,'hostOnly':True,'expires':0}
    delay['s']=0.02
    g=m.add(base+'/private/master.m3u8?ok',str(out/'private'),user_agent='DS-Test-UA/1.0',referer=base+'/article',cookies=[cookie])
    until(m,g,lambda d:d['status']=='active' and int(d['completedLength'])>0)
    assert (video.COOKIES/f'{g}.txt').is_file()                           # exists only while yt-dlp runs
    assert 's3cret' not in state.read_text()                               # never saved with the job list
    delay['s']=0.0;d=until(m,g,lambda d:d['status'] in ('complete','error'));assert d['status']=='complete',d
    assert sorted(streams(d['files'][0]['path']))==['audio','video']
    assert not (video.COOKIES/f'{g}.txt').exists() and m.jobs[g].cookies==[] and 's3cret' not in state.read_text()
    saved=json.loads(state.read_text());assert any(j['user_agent']=='DS-Test-UA/1.0' and j['referer']==base+'/article' for j in saved)
    m.action('clear',g)

    # 7) Cloudflare challenge: classified distinctly, message points to the browser; log scrubbed + probed (diagnostics on).
    m.diagnostics=True
    g=m.add(base+'/cf/master.m3u8',str(out/'cf'),user_agent='DS-Test-UA/1.0',referer=base+'/watch',
            cookies=[{'name':'sid','value':'SEKRET','domain':'127.0.0.1','path':'/','secure':False,'httpOnly':False,'hostOnly':True,'expires':0}])
    d=until(m,g,lambda d:d['status']=='error')
    assert d['dsErrorKind']=='cloudflare' and 'tarayıcıda' in d['errorMessage'].lower(),(d['dsErrorKind'],d['errorMessage'])
    log=next(iter(video.LOGS.glob(g+'-*.txt')))
    assert 'SEKRET' not in log.read_text(encoding='utf-8'),'cookie value leaked into log'   # sensitive data never logged
    for _ in range(60):                                                                      # probe runs in the background
        if 'TANI ' in log.read_text(encoding='utf-8'):break
        time.sleep(.1)
    text=log.read_text(encoding='utf-8');assert 'cf-ray=9ab12cd34ef-IST' in text and 'Cloudflare=evet' in text,text[-300:]
    m.close()
    print('Video: merge, pause/resume, restart resume, cancel cleanup, media fallback, errors and tool checks passed')
finally:
    srv.shutdown()

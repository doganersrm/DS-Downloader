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

assert video.friendly('ERROR: [youtube] abc: Sign in to confirm you’re not a bot').startswith('Site oturum')
assert video.friendly('ERROR: This video is DRM protected')=='Bu video DRM ile korunuyor; indirilemez.'
assert video.friendly('ERROR: [generic] something odd')=='something odd'

# Tools download: only verified files are kept, ffmpeg bin is extracted safely.
def tools_check():
    exe=b'MZ fake yt-dlp';zb=io.BytesIO()
    with zipfile.ZipFile(zb,'w') as z:
        z.writestr('ffmpeg-x/bin/ffmpeg.exe','MZ');z.writestr('ffmpeg-x/bin/avcodec-61.dll','x');z.writestr('ffmpeg-x/bin/../../evil.exe','x');z.writestr('ffmpeg-x/doc/readme.txt','x')
    zdata=zb.getvalue()
    files={'SHA2-256SUMS':f'{hashlib.sha256(exe).hexdigest()}  yt-dlp.exe\n'.encode(),'yt-dlp.exe':exe,
           'checksums.sha256':f'{hashlib.sha256(zdata).hexdigest()}  {video.FFMPEG_ZIP}\n'.encode(),video.FFMPEG_ZIP:zdata}
    class R(io.BytesIO):
        def __init__(s,d,u):super().__init__(d);s.u=u;s.headers={'Content-Length':str(len(d))}
        def geturl(s):return s.u
    class Op:
        def open(s,req,timeout=None):return R(files[req.full_url.rsplit('/',1)[1]],'https://release-assets.githubusercontent.com/x')
    t=video.Tools(Path(_TEMP.name)/'tools-test');t.install(opener=Op())
    assert (t.folder/'yt-dlp.exe').read_bytes()==exe and sorted(p.name for p in (t.folder/'ffmpeg'/'bin').iterdir())==['avcodec-61.dll','ffmpeg.exe']
    assert not (t.folder/'evil.exe').exists() and not (t.folder/'ffmpeg.zip').exists()
    t2=video.Tools(Path(_TEMP.name)/'tools-bad');files['yt-dlp.exe']=b'tampered'
    try:t2.install(opener=Op());raise AssertionError('tampered tool accepted')
    except video.ToolError as e:assert 'SHA-256' in str(e)
    assert not (t2.folder/'yt-dlp.exe').exists()
tools_check()

if not (shutil.which('yt-dlp') or os.getenv('DS_YTDLP')) or not shutil.which('ffmpeg'):
    print('Video tool checks passed; yt-dlp/ffmpeg not installed, download tests skipped');sys.exit(0)

root=Path(_TEMP.name);www=root/'www';(www/'v').mkdir(parents=True);(www/'a').mkdir()
run=lambda *a:subprocess.run(a,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
run('ffmpeg','-y','-f','lavfi','-i','testsrc=size=640x360:rate=25','-t','16','-c:v','libx264','-b:v','1500k','-g','50','-hls_time','2','-hls_playlist_type','vod','-hls_segment_filename',str(www/'v'/'s%03d.ts'),str(www/'v'/'index.m3u8'))
run('ffmpeg','-y','-f','lavfi','-i','sine=frequency=440','-t','16','-c:a','aac','-hls_time','2','-hls_playlist_type','vod','-hls_segment_filename',str(www/'a'/'s%03d.ts'),str(www/'a'/'index.m3u8'))
(www/'master.m3u8').write_text('#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="tr",DEFAULT=YES,AUTOSELECT=YES,URI="a/index.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=1600000,RESOLUTION=640x360,CODECS="avc1.64001e,mp4a.40.2",AUDIO="aud"\nv/index.m3u8\n')
(www/'page.html').write_text('<html><body><p>no video here</p></body></html>')
delay={'s':0.0}
class Slow(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
    def copyfile(self,src,dst):
        while chunk:=src.read(16384):
            dst.write(chunk);time.sleep(delay['s'])
    def handle(self):
        try:super().handle()
        except (BrokenPipeError,ConnectionResetError):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Slow,directory=str(www)))
threading.Thread(target=srv.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{srv.server_port}'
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

    # 5) Nothing playable: friendly error, resumable from the card.
    g=m.add(base+'/page.html?x',str(out/'err'));d=until(m,g,lambda d:d['status']=='error')
    assert d['errorMessage']=='Bu sayfada indirilebilir bir video bulunamadı.',d['errorMessage']
    m.action('resume',g);assert m.snapshot()[g]['status']=='waiting'
    m.close()
    print('Video: merge, pause/resume, restart resume, cancel cleanup, media fallback, errors and tool checks passed')
finally:
    srv.shutdown()

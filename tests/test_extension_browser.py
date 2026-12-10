"""Real Chromium with the unpacked extension: the video bar appears inside a
cross-origin embedded player and sends the embed address, the <video> file and
the embedding page. Skipped without Playwright's Chromium (and a display).
"""
import functools, http.server, json, os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print('Playwright not installed; skipped');sys.exit(0)
if not shutil.which('ffmpeg') or not (os.environ.get('DISPLAY') or os.name=='nt'):
    print('ffmpeg or display missing; skipped');sys.exit(0)

work=Path(tempfile.mkdtemp());top=work/'top';emb=work/'emb';(emb/'embed').mkdir(parents=True);top.mkdir()
subprocess.run(['ffmpeg','-y','-f','lavfi','-i','testsrc2=size=640x360:rate=25','-t','3','-c:v','libx264','-pix_fmt','yuv420p',str(emb/'clip.mp4')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
    def guess_type(self,path):return 'text/html; charset=utf-8' if path.endswith(('/abc','.html')) else super().guess_type(path)
servers=[]
for d in (top,emb):
    s=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(H,directory=str(d)));threading.Thread(target=s.serve_forever,daemon=True).start();servers.append(s)
tp,ep=(s.server_port for s in servers)
# localhost vs 127.0.0.1: two different origins, like a player embedded from another site.
(top/'index.html').write_text(f'<!doctype html><meta charset="utf-8"><title>Haber</title><iframe id="f" src="http://localhost:{ep}/embed/abc" style="width:800px;height:450px;border:0"></iframe>',encoding='utf-8')
(emb/'embed'/'abc').write_text('<!doctype html><meta charset="utf-8"><title>Gömülü klip</title><body style="margin:0"><video src="/clip.mp4" muted loop autoplay style="width:100%;height:100vh;display:block"></video>',encoding='utf-8')
ext=work/'ext';shutil.copytree(ROOT/'extension',ext)
try:
    with sync_playwright() as p:
        ctx=p.chromium.launch_persistent_context(str(work/'profile'),headless=False,viewport={'width':860,'height':520},
            args=[f'--disable-extensions-except={ext}',f'--load-extension={ext}','--autoplay-policy=no-user-gesture-required'])
        sw=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker',timeout=15000)
        sw.evaluate("()=>{globalThis.__sent=[];chrome.runtime.sendNativeMessage=async(h,m)=>{globalThis.__sent.push(m);return {ok:true,gid:'00000000000000aa'};};}")
        pg=ctx.new_page();pg.goto(f'http://127.0.0.1:{tp}/');pg.wait_for_timeout(1500)
        f=pg.locator('#f').bounding_box()
        pg.mouse.move(f['x']+300,f['y']+250);pg.wait_for_timeout(150);pg.mouse.move(f['x']+320,f['y']+260);pg.wait_for_timeout(600)
        pg.mouse.click(f['x']+f['width']-82,f['y']+28);pg.wait_for_timeout(400)          # open the bar's menu
        pg.mouse.click(f['x']+f['width']-82,f['y']+12+33+6+28+16);pg.wait_for_timeout(800)  # first item: best quality
        sent=sw.evaluate('globalThis.__sent')
        frames=sw.evaluate("""async()=>{const [tab]=await chrome.tabs.query({url:'http://127.0.0.1/*'});
          const r=await chrome.scripting.executeScript({target:{tabId:tab.id,allFrames:true},func:()=>(window!==top&&document.querySelector('video')?location.href:null)});
          return r.map(x=>x.result).filter(Boolean);}""")
        ctx.close()
    assert len(sent)==1,sent;m=sent[0]
    assert m['op']=='video' and m['url']==f'http://localhost:{ep}/embed/abc' and m['quality']=='best',m
    assert m['media']==[f'http://localhost:{ep}/clip.mp4',f'http://127.0.0.1:{tp}/'] and m['title']=='Gömülü klip',m
    assert frames==[f'http://localhost:{ep}/embed/abc'],frames
    print('Real browser: video bar in a cross-origin embedded player, popup frame discovery passed')
finally:
    for s in servers:s.shutdown()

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
    def guess_type(self,path):return 'text/html; charset=utf-8' if path.endswith(('/abc','/small','.html')) else super().guess_type(path)
    def end_headers(self):
        if self.path.endswith('news.html'):self.send_header('Set-Cookie','sid=s3cret; Path=/; HttpOnly')   # the site's session
        super().end_headers()
servers=[]
for d in (top,emb):
    s=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(H,directory=str(d)));threading.Thread(target=s.serve_forever,daemon=True).start();servers.append(s)
tp,ep=(s.server_port for s in servers)
# localhost vs 127.0.0.1: two different origins, like a player embedded from another site.
(top/'index.html').write_text(f'<!doctype html><meta charset="utf-8"><title>Haber</title><iframe id="f" src="http://localhost:{ep}/embed/abc" style="width:800px;height:450px;border:0"></iframe>',encoding='utf-8')
# A news page with a player widget (video inside a shadow root, covered by a control layer) and a small side player.
(top/'news.html').write_text(f'''<!doctype html><meta charset="utf-8"><title>Haber 2</title><body style="margin:0"><div style="display:flex;gap:20px;padding:20px">
<news-player></news-player><iframe id="s" src="http://localhost:{ep}/embed/small" style="width:270px;height:150px;border:0"></iframe></div>
<script>customElements.define('news-player',class extends HTMLElement{{constructor(){{super();this.attachShadow({{mode:'open'}}).innerHTML='<div style="position:relative;width:520px;height:292px"><video src="http://localhost:{ep}/clip.mp4" muted loop autoplay style="width:100%;height:100%"></video><div style="position:absolute;inset:0"></div></div>';}}}});</script>''',encoding='utf-8')
(emb/'embed'/'small').write_text('<!doctype html><meta charset="utf-8"><title>Yan klip</title><body style="margin:0;background:#000"><video src="/clip.mp4" muted loop autoplay style="width:100%;height:120px;display:block"></video>',encoding='utf-8')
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
        def hover_pick(box,menu_x,menu_y):
            pg.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2);pg.wait_for_timeout(150)
            pg.mouse.move(box['x']+box['width']/2+10,box['y']+box['height']/2+5);pg.wait_for_timeout(600)
            pg.mouse.click(box['x']+box['width']-12-18,box['y']+12+15);pg.wait_for_timeout(400)   # compact or full bar: right end
            pg.mouse.click(box['x']+menu_x,box['y']+menu_y);pg.wait_for_timeout(900)
        frames_page=None
        pg.goto(f'http://127.0.0.1:{tp}/news.html');pg.wait_for_timeout(1500)
        hover_pick(pg.locator('news-player').bounding_box(),520-82,12+33+6+28+16)   # full menu, first item
        pg.mouse.move(5,400);pg.wait_for_timeout(1300)
        hover_pick(pg.locator('#s').bounding_box(),67,67)                          # small player: 2x2 menu, first cell
        sent=sw.evaluate('globalThis.__sent')
        pg.goto(f'http://127.0.0.1:{tp}/');pg.wait_for_timeout(1200)
        frames=sw.evaluate("""async()=>{const [tab]=await chrome.tabs.query({url:'http://127.0.0.1/*'});
          const r=await chrome.scripting.executeScript({target:{tabId:tab.id,allFrames:true},func:()=>(window!==top&&document.querySelector('video')?location.href:null)});
          return r.map(x=>x.result).filter(Boolean);}""")
        ctx.close()
    assert len(sent)==3,sent;m=sent[0]
    assert m['op']=='video' and m['url']==f'http://localhost:{ep}/embed/abc' and m['quality']=='best',m
    assert m['media']==[f'http://localhost:{ep}/clip.mp4',f'http://127.0.0.1:{tp}/'] and m['title']=='Gömülü klip',m
    assert frames==[f'http://localhost:{ep}/embed/abc'],frames
    shadow,small=sent[1],sent[2]
    # Same identity as the browser: its User-Agent, the page as Referer, and the site's session cookie.
    assert 'Chrome' in shadow['headers']['User-Agent'] and shadow['headers']['Referer']==f'http://127.0.0.1:{tp}/news.html',shadow['headers']
    assert [(c['name'],c['value'],c['httpOnly']) for c in shadow['cookies']]==[('sid','s3cret',True)],shadow['cookies']
    assert small['headers']['Referer']==f'http://127.0.0.1:{tp}/news.html'
    assert shadow['url']==f'http://127.0.0.1:{tp}/news.html' and shadow['media']==[f'http://localhost:{ep}/clip.mp4'],shadow
    assert small['url']==f'http://localhost:{ep}/embed/small' and small['media'][-1]==f'http://127.0.0.1:{tp}/news.html' and small['quality']=='best',small
    print('Real browser: embedded, shadow DOM and small players get the video bar; popup frame discovery passed')
finally:
    for s in servers:s.shutdown()

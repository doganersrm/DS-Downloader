"""End to end: browser 'video' message -> inbox -> app worker -> yt-dlp -> card list.

Uses the real App worker (aria2 + video manager). Skipped without aria2c, yt-dlp or ffmpeg.
"""
import functools, http.server, os, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
_TEMP=tempfile.TemporaryDirectory();os.environ['LOCALAPPDATA']=_TEMP.name
import bridge
# Message validation for the new operation.
v=bridge.validate({'op':'video','url':'https://www.youtube.com/watch?v=abc','media':['https://cdn.example.com/a.m3u8','javascript:x'][:1],'quality':'720','title':'Başlık\nx'})
assert v=={'op':'video','url':'https://www.youtube.com/watch?v=abc','media':['https://cdn.example.com/a.m3u8'],'quality':'720','title':'Başlıkx'},v
assert bridge.validate({'op':'video','url':'https://a.com/v','quality':'8k'})['quality']=='best'
for bad in ({'op':'video','url':'file:///c:/x'},{'op':'video','url':'https://a.com','media':['ftp://x']}):
    try:bridge.validate(bad);raise AssertionError(bad)
    except ValueError:pass
# Headers and cookies: validated, then passed through the inbox to the video manager unchanged.
ck={'name':'sid','value':'v','domain':'.a.com','path':'/','secure':True,'httpOnly':True,'hostOnly':False,'expires':0}
msg={'op':'video','url':'https://a.com/w','headers':{'User-Agent':'Mozilla/5.0 Test','Referer':'https://a.com/w'},'cookies':[ck]}
v=bridge.validate(msg);assert v['user_agent']=='Mozilla/5.0 Test' and v['referer']=='https://a.com/w' and v['cookies']==[ck],v
for bad in ({'User-Agent':'x\r\nX-Evil: 1'},{'Referer':'javascript:alert(1)'}):
    try:assert 'user_agent' not in bridge.validate({**msg,'headers':bad,'cookies':[]})
    except ValueError:pass
# Cookies are best-effort: a bad, oversized or huge cookie set must NOT fail the video request
# (this is what made logged-in YouTube report "Aktarılamadı").
bad_set=[ck,{'name':'LOGIN_INFO','value':'A'*6000,'domain':'.youtube.com','path':'/'},   # large but kept
         {'name':'x','value':'y','domain':'not a domain','path':'bad'},                   # invalid -> skipped
         'notadict',{'name':'z'}]                                                          # junk -> skipped
v=bridge.validate({**msg,'cookies':bad_set})
assert v.get('user_agent')=='Mozilla/5.0 Test' and [c['name'] for c in v.get('cookies',[])]==['sid','LOGIN_INFO'],v.get('cookies')
huge=[dict(ck,name=f'c{i}',value='v'*800) for i in range(400)]
v=bridge.validate({**msg,'cookies':huge});assert 0<len(v['cookies'])<=200,len(v['cookies'])
# A cookie-heavy message that used to exceed the old 64 KB cap is now accepted.
assert bridge.MAX_MESSAGE>=1024*1024
import handoff,time as _t
class FakeVideos:
    def add(self,*a,**k):self.args=(a,k);return '00000000000000ab'
fv=FakeVideos();r=handoff.handle(msg,None,None,'/tmp',4,_t.time()+10,fv)
assert r=={'ok':True,'gid':'00000000000000ab'} and fv.args[1]=={'user_agent':'Mozilla/5.0 Test','referer':'https://a.com/w','cookies':[ck]},fv.args
if not all(shutil.which(t) for t in ('aria2c','yt-dlp','ffmpeg')):print('Video message checks passed; tools missing, app test skipped');sys.exit(0)

import app
root=Path(_TEMP.name);www=root/'www';www.mkdir()
subprocess.run(['ffmpeg','-y','-f','lavfi','-i','testsrc=size=320x240:rate=25','-f','lavfi','-i','sine','-t','4','-c:v','libx264','-c:a','aac','-hls_time','1','-hls_playlist_type','vod',str(www/'clip.m3u8')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Q,directory=str(www)));threading.Thread(target=srv.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{srv.server_port}/clip.m3u8'
a=app.App();a.browser_folder=str(root/'dl')
result={}
threading.Thread(target=lambda:result.update(bridge.submit({'op':'video','url':url,'quality':'best'})),daemon=True).start()
try:
    end=time.time()+90;gid=None
    while time.time()<end:
        a.update();time.sleep(.05)
        gid=result.get('gid') or gid
        d=a.items.get(gid) if gid else None
        if d and d.get('status') in ('complete','error'):break
    assert result.get('ok'),result
    assert d and d['status']=='complete',(d,result)
    assert d['dsKind']=='video' and Path(d['files'][0]['path']).is_file()
    info=a.describe(d);assert info['status']=='Tamamlandı' and info['name'].endswith('.mp4'),info
    # Temizle removes the finished row through the real worker; the file stays.
    path=Path(d['files'][0]['path']);a.clean(a.finished_items());end=time.time()+20
    while gid in a.items and time.time()<end:a.update();time.sleep(.05)
    assert gid not in a.items and path.is_file(),(gid in a.items,path)
    # Pasting a video page link in the app routes to yt-dlp, a file link to aria2.
    sent=[]
    a.commands.put=lambda c:sent.append(c[0])
    for link in ('https://www.youtube.com/watch?v=abc','https://example.com/a.zip'):
        a.url.set(link);a.add()
    assert sent==['video','add'],sent
    print('Browser video request -> app -> yt-dlp -> card list passed')
finally:
    a.commands.put=type(a.commands).put.__get__(a.commands);a.on_close()
    end=time.time()+20
    while time.time()<end:  # let the worker stop aria2 and the video manager
        try:a.update()
        except Exception:break  # window destroyed: shutdown finished
        time.sleep(.05)
    srv.shutdown()

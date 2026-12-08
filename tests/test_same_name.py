"""A different file with the same name must not be treated as already downloaded.

Regression: addUri used continue=true, so aria2 treated any existing same-named
file as a partial copy (equal size -> 'complete' without downloading; smaller ->
appended, corrupt). Now the new file is saved as name.1.ext and the old one is kept.
Needs aria2c on PATH (skipped otherwise).
"""
import os, shutil, sys, tempfile, threading, time, http.server, functools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
_TEMP=tempfile.TemporaryDirectory();os.environ['LOCALAPPDATA']=_TEMP.name
if not shutil.which('aria2c'):print('aria2c not found; skipped');sys.exit(0)
import app

root=Path(_TEMP.name);srv=root/'srv';srv.mkdir();out=root/'out';out.mkdir()
new=os.urandom(300_000);(srv/'abc.zip').write_bytes(new)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
    def handle(self):
        try:super().handle()
        except (BrokenPipeError,ConnectionResetError):pass
handler=functools.partial(Quiet,directory=str(srv))
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler);threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/abc.zip'
e=app.Engine();e.start()
def wait(gid):
    for _ in range(100):
        d=e.snapshot().get(gid,{})
        if d.get('status') in ('complete','error'):return d
        time.sleep(.1)
    raise AssertionError('timeout')
try:
    for case,old in (('same size',os.urandom(len(new))),('smaller',os.urandom(1000)),('larger',os.urandom(len(new)*2))):
        folder=out/case.replace(' ','_');folder.mkdir();(folder/'abc.zip').write_bytes(old)
        d=wait(e.add(url,str(folder),4))
        assert d['status']=='complete',(case,d.get('errorMessage'))
        saved=Path(d['files'][0]['path'])
        assert saved.name=='abc.1.zip' and saved.read_bytes()==new,(case,saved)
        assert (folder/'abc.zip').read_bytes()==old,(case,'old file changed')
        e.rpc('removeDownloadResult',d['gid'])
    print('Same-named files kept; new downloads saved as abc.1.zip (3 cases)')
finally:
    e.close();server.shutdown()

import io, json, os, struct, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
_TEMP=tempfile.TemporaryDirectory();os.environ['LOCALAPPDATA']=_TEMP.name
import bridge, native_host, handoff, integration
from app import Engine
from history import History
class FakeEngine:
    def __init__(self): self.items={}; self.n=0; self.urls={}
    def duplicate(self,url,aliases=()):
        keys={bridge.url_key(x) for x in (url,*aliases)}
        for gid,known in self.urls.items():
            if self.items[gid] in ('active','waiting','paused') and keys & known:
                raise bridge.DuplicateDownload(gid,self.items[gid])
    def add(self,url,folder,count,paused=False,aliases=()):
        self.duplicate(url,aliases)
        self.n+=1;gid=f'{self.n:016x}';self.items[gid]='paused' if paused else 'active';self.urls[gid]={bridge.url_key(x) for x in (url,*aliases)};return gid
    def action(self,op,gid): self.items[gid]={'resume':'active','cancel':'removed'}[op]
class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(206);self.send_header('Content-Type','application/octet-stream' if self.path!='/html' else 'text/html');self.send_header('Content-Range','bytes 0-0/123');self.send_header('Content-Length','1');self.end_headers();self.wfile.write(b'x')
    def log_message(self,*args): pass
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=ThreadingHTTPServer(('127.0.0.1',0),Server);threading.Thread(target=cls.s.serve_forever,daemon=True).start();cls.url=f'http://127.0.0.1:{cls.s.server_port}'
    @classmethod
    def tearDownClass(cls): cls.s.shutdown();cls.s.server_close()
    def setUp(self): self.e=FakeEngine();self.h=History(':memory:')
    def tearDown(self): self.h.close()
    def handle(self,msg): return handoff.handle(msg,self.e,self.h,'/tmp',16,time.time()+20)
    def test_fixed_extension_id_and_ping(self):
        self.assertRegex(integration.extension_id(),r'^[a-p]{32}$')
        self.assertEqual(integration.extension_id(),'fgdkjdomhpdloajhofnfiaecinbjodid')
        self.assertEqual(bridge.validate({'op':'ping','browser':'edge'}),{'op':'ping','browser':'edge'})
        with self.assertRaises(ValueError):bridge.validate({'op':'ping','browser':'unknown'})
    def test_native_frame(self):
        b=io.BytesIO();native_host.write_message(b,{'url':'https://example.com/ç.zip'});b.seek(0);self.assertEqual(native_host.read_message(b)['url'],'https://example.com/ç.zip')
        with self.assertRaises(ValueError): native_host.read_message(io.BytesIO(struct.pack('<I',999999)))
    def test_validation(self):
        for url in ['file:///a','javascript:alert(1)','https://a:b@example.com/a','https://a.com/\n']:
            with self.assertRaises(ValueError): bridge.validate({'op':'add','url':url})
        self.assertEqual(bridge.validate({'op':'add','url':'https://example.com/a','folder':'C:/bad'})['op'],'add')
        self.assertNotIn('folder',bridge.validate({'op':'add','url':'https://example.com/a','folder':'C:/bad'}))
    def test_stage_commit_abort(self):
        g=self.handle({'op':'stage','url':self.url+'/bin','size':123,'mime':'application/octet-stream'})['gid'];self.assertEqual(self.e.items[g],'paused');self.handle({'op':'commit','gid':g});self.assertEqual(self.e.items[g],'active')
        g=self.handle({'op':'stage','url':self.url+'/other','size':123})['gid'];self.handle({'op':'abort','gid':g});self.assertEqual(self.e.items[g],'removed')
    def test_duplicate_handoff_and_alias(self):
        url=self.url+'/bin';g=self.handle({'op':'add','url':url})['gid']
        for op in ('add','stage'):
            r=self.handle({'op':op,'url':url+'#same'});self.assertTrue(r['duplicate']);self.assertTrue(r['safe_to_cancel']);self.assertEqual(r['gid'],g)
        r=self.handle({'op':'stage','url':self.url+'/redirected','originalUrl':url});self.assertTrue(r['duplicate'])
        self.assertEqual(self.e.n,1);self.assertEqual(self.e.items[g],'active')
    def test_duplicate_staged_not_cancelled(self):
        url=self.url+'/bin';g=self.handle({'op':'stage','url':url,'size':123})['gid']
        r=self.handle({'op':'add','url':url});self.assertTrue(r['duplicate']);self.assertFalse(r['safe_to_cancel'])
        self.assertEqual(self.e.n,1);self.assertEqual(self.e.items[g],'paused')
        self.handle({'op':'commit','gid':g});self.assertEqual(self.e.items[g],'active')
    def test_engine_duplicate(self):
        e=Engine();items={};calls=[]
        def rpc(method,*args):
            if method=='addUri':
                g=f'{len(calls)+1:016x}';calls.append(args[0][0]);items[g]={'gid':g,'status':'active','files':[{'uris':[{'uri':args[0][0]}]}]};return g
            if method=='tellActive':return [d for d in items.values() if d['status']=='active']
            if method=='tellWaiting':return [d for d in items.values() if d['status'] in ('waiting','paused')]
            if method=='tellStopped':return [d for d in items.values() if d['status'] in ('complete','removed','error')]
            if method=='saveSession':return 'OK'
            raise AssertionError(method)
        e.rpc=rpc;url='https://example.com/file.zip?q=1'
        with tempfile.TemporaryDirectory() as folder:
            g=e.add(url,folder,16)
            for state in ('active','waiting','paused'):
                items[g]['status']=state
                with self.assertRaises(bridge.DuplicateDownload):e.add(url+'#fragment',folder,16)
            e.add(url.replace('q=1','q=2'),folder,16)
            items[g]['status']='removed';e.add(url,folder,16)
            self.assertEqual(len(calls),3)
    def test_simultaneous_engine_add(self):
        e=Engine();items={};calls=[];out=[];barrier=threading.Barrier(2)
        def rpc(method,*args):
            if method=='tellActive':return list(items.values())
            if method in ('tellWaiting','tellStopped'):return []
            if method=='saveSession':return 'OK'
            if method=='addUri':
                calls.append(args[0][0]);time.sleep(.05);g='0000000000000001'
                items[g]={'gid':g,'status':'active','files':[{'uris':[{'uri':args[0][0]}]}]};return g
            raise AssertionError(method)
        e.rpc=rpc
        with tempfile.TemporaryDirectory() as folder:
            def add():
                barrier.wait()
                try:out.append(e.add('https://example.com/file.iso',folder,16))
                except bridge.DuplicateDownload:out.append('duplicate')
            threads=[threading.Thread(target=add) for _ in range(2)]
            for t in threads:t.start()
            for t in threads:t.join()
            self.assertEqual(len(calls),1);self.assertCountEqual(out,['0000000000000001','duplicate'])
    def test_probe_rejects_html_and_wrong_size(self):
        for path,size in [('/html',123),('/bin',999)]:
            with self.assertRaises(ValueError): self.handle({'op':'stage','url':self.url+path,'size':size,'mime':'application/octet-stream'})
        self.assertFalse(self.e.items)
    def test_history_no_url(self):
        self.h.update({'abcd':{'gid':'abcd','status':'complete','files':[{'path':'test.zip','uris':[{'uri':'https://example.com/?secret=1'}]}]}});self.assertNotIn('secret',json.dumps(self.h.all()));self.h.remove('abcd');self.assertEqual(self.h.all(),{})
    def test_inbox_roundtrip(self):
        result=[]
        t=threading.Thread(target=lambda:result.append(bridge.submit({'op':'add','url':self.url+'/bin'},timeout=3)));t.start()
        deadline=time.time()+2
        while t.is_alive() and time.time()<deadline:
            handoff.process_inbox(self.e,self.h,'/tmp',16);time.sleep(.05)
        t.join();self.assertTrue(result[0]['ok']);self.assertEqual(self.e.items[result[0]['gid']],'active')
if __name__=='__main__':unittest.main(verbosity=2)

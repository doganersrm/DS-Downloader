import sys,tempfile,unittest,os,queue,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Engine,App
from history import History
from unittest.mock import patch

class CleanupRegression(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'file.iso';self.path.write_bytes(b'data')
        self.control=Path(str(self.path)+'.aria2');self.control.write_bytes(b'control')
        self.e=Engine();self.state='active';self.replace_data=False;self.other={};self.calls=[]
        self.e.snapshot=lambda:{'g':self.job(),**self.other} if self.state!='forgotten' else self.other
        self.e.rpc=self.rpc
    def job(self):return {'gid':'g','status':self.state,'completedLength':'4','files':[{'path':str(self.path)}]}
    def replace(self,path):
        tmp=path.with_name(path.name+'.new');tmp.write_bytes(b'replaced');os.replace(tmp,path)
    def rpc(self,method,*args):
        self.calls.append(method)
        if method=='tellStatus':return self.job()
        if method=='forcePause':self.state='paused';self.replace(self.control);return 'g'
        if method=='forceRemove':
            self.state='removed';self.replace(self.control)
            if self.replace_data:self.replace(self.path)
            return 'g'
        if method=='removeDownloadResult':self.state='forgotten';return 'OK'
        if method=='saveSession':return 'OK'
        raise AssertionError(method)
    def test_sidecar_rewritten_by_pause_and_cancel(self):
        self.e.cancel_with_cleanup('g',str(self.path));self.assertFalse(self.path.exists());self.assertFalse(self.control.exists());self.assertLess(self.calls.index('forcePause'),self.calls.index('forceRemove'))
    def test_data_replaced_is_not_deleted(self):
        self.replace_data=True
        with self.assertRaisesRegex(RuntimeError,'Ana dosya değişti'):self.e.cancel_with_cleanup('g',str(self.path))
        self.assertEqual(self.path.read_bytes(),b'replaced');self.assertTrue(self.control.exists())
    def test_locked_control_retries(self):
        unlink=Path.unlink;attempt=[0]
        def locked(p,*a,**kw):
            if p==self.control and attempt[0]<2:attempt[0]+=1;raise PermissionError('sharing violation')
            return unlink(p,*a,**kw)
        with patch.object(Path,'unlink',locked):self.e.cancel_with_cleanup('g',str(self.path))
        self.assertEqual(attempt[0],2);self.assertFalse(self.control.exists())
    def test_success_forgets_engine_result_and_history(self):
        h=History(':memory:');self.addCleanup(h.close)
        self.e.action('cancel','g');h.update(self.e.snapshot());self.assertIn('g',h.all())
        self.e.forget_result('g');h.remove('g');h.update(self.e.snapshot());self.assertNotIn('g',h.all());self.assertNotIn('g',self.e.snapshot());self.assertTrue(self.path.exists())
    def test_browser_guidance(self):
        c=App.browser_instructions('chrome');e=App.browser_instructions('edge')
        for text,b in [(c,'chrome'),(e,'edge')]:
            for token in (b+'://extensions','Geliştirici modu','Paketlenmemiş öğe yükle','Ctrl+V','Klasör Seç','Yenile','Test'):self.assertIn(token,text)
        self.assertIn('sağ üst',c);self.assertIn('sol menü',e)

if __name__=='__main__':unittest.main()

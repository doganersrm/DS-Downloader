import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Engine

class Cleanup(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'partial.iso';self.path.write_bytes(b'partial')
        self.control=Path(str(self.path)+'.aria2');self.control.write_bytes(b'control')
        self.engine=Engine();self.job={'gid':'g','status':'paused','completedLength':'7','files':[{'path':str(self.path)}]};self.other={};self.fail=False
        self.engine.snapshot=lambda:{'g':self.job,**self.other}
        def rpc(method,*args):
            if method=='tellStatus':return self.job.copy()
            if method=='forceRemove':
                if self.fail:raise TimeoutError('timeout')
                self.job['status']='removed';return 'g'
            if method=='saveSession':return 'OK'
            raise AssertionError(method)
        self.engine.rpc=rpc
    def test_keep(self):
        self.engine.action('cancel','g');self.assertTrue(self.path.exists());self.assertTrue(self.control.exists())
    def test_delete(self):
        self.engine.cancel_with_cleanup('g',str(self.path));self.assertEqual(self.job['status'],'removed');self.assertFalse(self.path.exists());self.assertFalse(self.control.exists())
    def test_failure_keeps(self):
        self.fail=True
        with self.assertRaises(TimeoutError):self.engine.cancel_with_cleanup('g',str(self.path))
        self.assertTrue(self.path.exists())
    def test_completed_keeps(self):
        self.job['status']='complete'
        with self.assertRaises(ValueError):self.engine.cancel_with_cleanup('g',str(self.path))
        self.assertTrue(self.path.exists())
    def test_other_job_keeps(self):
        self.other={'other':{'status':'active','files':[{'path':str(self.path)}]}}
        with self.assertRaisesRegex(RuntimeError,'iptal edildi'):self.engine.cancel_with_cleanup('g',str(self.path))
        self.assertTrue(self.path.exists())
    def test_mismatch_keeps(self):
        with self.assertRaises(ValueError):self.engine.cancel_with_cleanup('g',str(self.path)+'x')
        self.assertTrue(self.path.exists())
    def test_unowned_keeps(self):
        self.job['completedLength']='0';self.control.unlink()
        with self.assertRaisesRegex(RuntimeError,'iptal edildi'):self.engine.cancel_with_cleanup('g',str(self.path))
        self.assertTrue(self.path.exists())
if __name__=='__main__':unittest.main()

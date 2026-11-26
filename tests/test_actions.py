import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Engine

class TestActions(unittest.TestCase):
    def test_already_paused_is_noop(self):
        engine=Engine(); calls=[]
        def rpc(method,*args):
            calls.append(method)
            if method=='tellStatus':return {'status':'paused'}
            raise AssertionError(method)
        engine.rpc=rpc;engine.action('pause','gid');self.assertEqual(calls,['tellStatus'])
    def test_timeout_after_mutation_is_reconciled(self):
        engine=Engine(); state='active'; calls=[]
        def rpc(method,*args):
            nonlocal state
            calls.append(method)
            if method=='tellStatus':return {'status':state}
            if method=='forcePause':state='paused';raise TimeoutError('timed out')
            if method=='saveSession':return 'OK'
            raise AssertionError(method)
        engine.rpc=rpc;engine.action('pause','gid');self.assertEqual(state,'paused');self.assertEqual(calls.count('forcePause'),1)
    def test_timeout_without_mutation_is_reported(self):
        engine=Engine(); calls=[]
        def rpc(method,*args):
            calls.append(method)
            if method=='tellStatus':return {'status':'active'}
            if method=='forcePause':raise TimeoutError('timed out')
            raise AssertionError(method)
        engine.rpc=rpc
        with self.assertRaises(TimeoutError):engine.action('pause','gid')
        self.assertEqual(calls.count('forcePause'),1)
    def test_invalid_state_no_mutation(self):
        engine=Engine();calls=[]
        def rpc(method,*args):
            calls.append(method);return {'status':'complete'}
        engine.rpc=rpc
        with self.assertRaises(ValueError):engine.action('pause','gid')
        self.assertEqual(calls,['tellStatus'])
if __name__=='__main__':unittest.main(verbosity=2)

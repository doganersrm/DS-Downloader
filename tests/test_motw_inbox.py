import os, sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
_TEMP=tempfile.TemporaryDirectory();os.environ['LOCALAPPDATA']=_TEMP.name
import motw, handoff, bridge
from version import VERSION, SHORT_VERSION
import json

class Motw(unittest.TestCase):
    def test_zone_identifier_strips_secrets(self):
        z=motw.zone_identifier('https://user:pw@Example.com:8443/a/b.iso?sig=1#frag')
        self.assertIn('ZoneId=3',z)
        self.assertIn('HostUrl=https://example.com:8443/a/b.iso?sig=1',z)
        self.assertNotIn('pw',z);self.assertNotIn('frag',z)
        self.assertNotIn('HostUrl',motw.zone_identifier('ftp://x/y'))
        self.assertTrue(z.endswith('\r\n'))
    def test_marker_marks_each_complete_job_once(self):
        calls=[]
        m=motw.Marker(writer=lambda p,u:calls.append((p,u)) or True)
        items={'a'*16:{'status':'complete','files':[{'path':'C:/d/x.exe','uris':[{'uri':'https://h/x.exe'}]}]},
               'b'*16:{'status':'active','files':[{'path':'C:/d/y.exe'}]}}
        self.assertEqual(m.update(items),['C:/d/x.exe'])
        self.assertEqual(m.update(items),[])
        items['b'*16]['status']='complete'
        m.update(items)
        self.assertEqual(calls,[('C:/d/x.exe','https://h/x.exe'),('C:/d/y.exe','')])
    def test_mark_is_noop_off_windows_and_never_raises(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'a.bin';f.write_bytes(b'x')
            if os.name!='nt':self.assertFalse(motw.mark(f,'https://h/a'))
            self.assertFalse(motw.mark(Path(d)/'missing','https://h/a',force_windows=True))
            self.assertFalse(motw.mark('relative.bin','',force_windows=True))

class InboxOrder(unittest.TestCase):
    def test_oldest_request_first(self):
        bridge.INBOX.mkdir(parents=True,exist_ok=True)
        names=['f'*32,'0'*32,'8'*32]  # name order differs from arrival order
        for i,n in enumerate(names):
            p=bridge.INBOX/(n+'.request');p.write_text('{}');os.utime(p,(1000+i,1000+i))
        self.assertEqual([p.stem for p in handoff.oldest_requests(3)],names)
        for p in bridge.INBOX.glob('*.request'):p.unlink()

class Version(unittest.TestCase):
    def test_manifest_matches(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(json.loads((root/'extension/manifest.json').read_text(encoding='utf-8'))['version'],VERSION)
        self.assertEqual(SHORT_VERSION,VERSION[:-2] if VERSION.endswith('.0') else VERSION)

if __name__=='__main__':unittest.main()

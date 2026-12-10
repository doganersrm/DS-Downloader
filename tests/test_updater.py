"""Updater: release selection, download checks, safe unpacking, install script, UI banner."""
import hashlib, io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
_TEMP=tempfile.TemporaryDirectory();os.environ['LOCALAPPDATA']=_TEMP.name
import updater

def make_zip(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for name,data in files.items():z.writestr(name,data)
    return b.getvalue()
GOOD=make_zip({'DS_Downloader_v5_8/Kurulum.bat':'@echo off','DS_Downloader_v5_8/app.py':'#','DS_Downloader_v5_8/native_host.py':'#','DS_Downloader_v5_8/extension/manifest.json':'{}'})
ASSET='https://github.com/doganersrm/DS-Downloader/releases/download/v5.8/DS.zip'
def release(tag,zipdata=GOOD,draft=False,pre=False,digest=True,size=None):
    return {'tag_name':tag,'name':tag,'draft':draft,'prerelease':pre,'body':'Notlar','html_url':'https://github.com/x',
            'assets':[{'name':'DS.zip','size':len(zipdata) if size is None else size,'browser_download_url':ASSET,
                       'digest':('sha256:'+hashlib.sha256(zipdata).hexdigest()) if digest else None}]}
class Resp(io.BytesIO):
    def __init__(self,data,url):super().__init__(data);self.url=url;self.headers={'Content-Length':str(len(data))}
    def geturl(self):return self.url
class Opener:
    def __init__(self,rels,asset=GOOD,final=None):self.rels=rels;self.asset=asset;self.final=final
    def open(self,req,timeout=None):
        if req.full_url==updater.API_URL:return Resp(json.dumps(self.rels).encode(),req.full_url)
        return Resp(self.asset,self.final or 'https://release-assets.githubusercontent.com/x')

class Selection(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(updater.parse_version('v5.7-beta'),(5,7,0));self.assertEqual(updater.parse_version('5.10.2'),(5,10,2));self.assertIsNone(updater.parse_version('beta'));self.assertEqual(updater.parse_version('v5_8_2beta'),(5,8,2));self.assertEqual(updater.parse_version('DS Downloader v5.8.2 Beta'),(5,8,2))
    def test_newest_non_draft_including_prerelease(self):
        op=Opener([release('v5.6-beta',pre=True),release('v6.0',draft=True),release('v5.8-beta',pre=True),release('v5.7')])
        r=updater.check('5.7.0',op);self.assertEqual((r.version,r.prerelease,r.label),((5,8,0),True,'5.8'))
        self.assertIsNone(updater.check('5.8.0',op));self.assertIsNone(updater.check('5.9',op))
    def test_release_without_zip_is_ignored(self):
        rel=release('v9.0');rel['assets']=[]
        self.assertIsNone(updater.check('5.7.0',Opener([rel])))

class Download(unittest.TestCase):
    def get(self,**kw):
        op=Opener([release('v5.8',**{k:v for k,v in kw.items() if k in ('digest','size')})],**{k:v for k,v in kw.items() if k in ('asset','final')})
        return updater.download(updater.check('5.7.0',op),opener=op,folder=tempfile.mkdtemp())
    def test_ok_and_extract(self):
        src=updater.extract(self.get());self.assertTrue((src/'Kurulum.bat').is_file())
        script=updater.prepare_install(src,4321).read_bytes().decode('ascii')
        self.assertIn('PID eq 4321',script);self.assertIn('call "%~dp0DS_Downloader_v5_8\\Kurulum.bat"',script);self.assertNotIn(':\\',script)
    def test_tampered_or_truncated(self):
        with self.assertRaisesRegex(updater.UpdateError,'SHA-256'):self.get(asset=GOOD[:-1]+b'!',size=len(GOOD))
        with self.assertRaisesRegex(updater.UpdateError,'eksik'):self.get(asset=GOOD[:100],digest=False,size=len(GOOD))
    def test_only_github_https(self):
        with self.assertRaises(updater.UpdateError):self.get(final='https://evil.example.com/x.zip')
        with self.assertRaises(updater.UpdateError):updater._check_url('http://github.com/x')
        handler=updater._GitHubOnlyRedirects()
        with self.assertRaises(updater.UpdateError):handler.redirect_request(None,None,302,'',{},'https://evil.example.com/a')
    def test_bad_packages(self):
        d=Path(tempfile.mkdtemp())
        (d/'slip.zip').write_bytes(make_zip({'../../evil.bat':'x','a/Kurulum.bat':'x'}))
        with self.assertRaisesRegex(updater.UpdateError,'geçersiz'):updater.extract(d/'slip.zip')
        (d/'nobat.zip').write_bytes(make_zip({'a/app.py':'x'}))
        with self.assertRaisesRegex(updater.UpdateError,'Kurulum.bat'):updater.extract(d/'nobat.zip')
        (d/'junk.zip').write_bytes(b'not a zip')
        with self.assertRaisesRegex(updater.UpdateError,'bozuk'):updater.extract(d/'junk.zip')
    def test_non_ascii_folder_rejected_for_cmd(self):
        d=Path(tempfile.mkdtemp())/'güncel';d.mkdir()
        with self.assertRaises(updater.UpdateError):updater.prepare_install(d,1)

class InstallerEnvironment(unittest.TestCase):
    # Regression (5.7.0 -> 5.7.1): the frozen app's TCL_LIBRARY/TK_LIBRARY reached the
    # installer, PyInstaller left tkinter out and the new EXE failed to start.
    def test_frozen_app_variables_removed(self):
        env=updater.clean_environment({'PATH':'C:\\Windows','TCL_LIBRARY':'C:\\T\\_MEI1\\_tcl_data','TK_LIBRARY':'x',
            '_PYI_ARCHIVE_FILE':'a','_pyi_parent_process_level':'1','_MEIPASS2':'m','PYTHONHOME':'h','LOCALAPPDATA':'L'})
        self.assertEqual(env,{'PATH':'C:\\Windows','LOCALAPPDATA':'L'})
    def test_launch_uses_clean_environment(self):
        from unittest.mock import patch
        with patch.dict(os.environ,{'TCL_LIBRARY':'gone','_PYI_ARCHIVE_FILE':'a'}),patch('updater.can_install',return_value=True),patch('updater.subprocess.Popen') as popen:
            updater.launch(Path('guncelle.cmd'))
        env=popen.call_args.kwargs['env'];self.assertNotIn('TCL_LIBRARY',env);self.assertNotIn('_PYI_ARCHIVE_FILE',env)
    def test_kurulum_cleans_environment_and_checks_tk(self):
        bat=(Path(__file__).resolve().parents[1]/'Kurulum.bat').read_bytes().decode('ascii')
        for line in ('set "TCL_LIBRARY="','set "TK_LIBRARY="',"for /f \"delims==\" %%V in ('set _PYI_ 2^>nul') do set \"%%V=\""):
            self.assertIn(line,bat)
        self.assertLess(bat.index('set "TCL_LIBRARY="'),bat.index('-m PyInstaller'))
        self.assertLess(bat.index('tkinter.Tcl()'),bat.index('--name DSDownloader'))
        self.assertNotIn('\n',bat.replace('\r\n',''))  # CRLF only: cmd.exe misreads LF-only batch files


class Banner(unittest.TestCase):
    def test_banner_and_confirm(self):
        import app
        from unittest.mock import patch
        app.App.worker=lambda self:self.events.put(('ready',None))
        a=app.App();a.update();a.ready=True
        try:
            rel=updater.check('5.7.0',Opener([release('v5.8-beta',pre=True)]))
            a.events.put(('update_found',(rel,False)));a.consume();a.update()
            self.assertTrue(a.update_banner.winfo_ismapped());self.assertIn('5.8 hazır (beta)',a.update_text.cget('text'))
            a.confirm_update();a.update();self.assertTrue(a._dialog._confirm)
            with patch('app.updater.can_install',return_value=True),patch('app.updater.download',return_value='z.zip'),patch('app.updater.extract',return_value='src'),\
                 patch('app.updater.prepare_install',return_value='guncelle.cmd'),patch('app.updater.launch') as launch,patch('app.updater.cleanup'),patch.object(a,'on_close') as close:
                a.start_update();self.assertTrue(a.update_busy);self.assertEqual(a.update_btn._state,'disabled')
                for _ in range(50):
                    a.consume();a.update()
                    if launch.called:break
                    import time;time.sleep(.05)
                launch.assert_called_once_with('guncelle.cmd');close.assert_called_once()
            # Failure keeps the app running and re-enables the button.
            a.update_busy=True;a.events.put(('update_failed','Paket bozuk'));a.consume();a.update()
            self.assertFalse(a.update_busy);self.assertEqual(a.update_btn._state,'normal');self.assertIn('5.8',a.update_text.cget('text'))
            a._dialog.destroy();a._dialog=None
            # Manual check with no update says so.
            a.events.put(('update_found',(None,True)));a.consume();a.update();self.assertIn('En güncel',''.join(c.cget('text') for c in a._dialog.winfo_children()[0].winfo_children()[0].winfo_children() if isinstance(c,app.tk.Label)))
        finally:a.destroy()

if __name__=='__main__':unittest.main()

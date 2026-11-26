"""Fixed Chromium public key -> stable extension ID, per-user registration."""
import base64, hashlib, json, os, sys, subprocess
from pathlib import Path
from bridge import DATA, atomic_json
ROOT = Path(sys.executable).resolve().parent.parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
HOST='com.ds.downloader'
BROWSERS={'chrome':r'Software\Google\Chrome\NativeMessagingHosts\com.ds.downloader','edge':r'Software\Microsoft\Edge\NativeMessagingHosts\com.ds.downloader'}
def extension_id(root=ROOT):
    key=json.loads((root/'extension'/'manifest.json').read_text(encoding='utf-8'))['key']
    return ''.join(chr(97+int(c,16)) for c in hashlib.sha256(base64.b64decode(key)).hexdigest()[:32])
def register(root=ROOT):
    if os.name!='nt': raise RuntimeError('Tarayıcı kaydı Windows üzerinde yapılır.')
    import winreg
    host=root/'Windows'/'DSNativeHost.exe'
    if not host.is_file(): raise RuntimeError('Önce Kurulum.bat ile EXE dosyalarını oluşturun.')
    path=DATA/'NativeMessaging'/(HOST+'.json');path.parent.mkdir(parents=True,exist_ok=True)
    atomic_json(path,{'name':HOST,'description':'DS Downloader Native Host','path':str(host),'type':'stdio','allowed_origins':[f'chrome-extension://{extension_id(root)}/']})
    for reg in BROWSERS.values():
        for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,reg,0,winreg.KEY_WRITE|view) as k: winreg.SetValueEx(k,'',0,winreg.REG_SZ,str(path))
    return extension_id(root)
def registrations():
    result={x:False for x in BROWSERS}
    if os.name!='nt': return result
    import winreg
    for browser,reg in BROWSERS.items():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,reg) as k: path=Path(winreg.QueryValueEx(k,'')[0])
            d=json.loads(path.read_text(encoding='utf-8'));result[browser]=Path(d['path']).is_file() and d['allowed_origins']==[f'chrome-extension://{extension_id()}/']
        except (OSError,ValueError,KeyError): pass
    return result
def open_extensions(browser):
    if browser not in BROWSERS: raise ValueError('Bilinmeyen tarayıcı.')
    if os.name!='nt': raise RuntimeError('Bu işlem Windows içindir.')
    import winreg
    exe='chrome.exe' if browser=='chrome' else 'msedge.exe'; candidates=[]
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive,rf'Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}') as k: candidates.append(Path(winreg.QueryValueEx(k,'')[0]))
        except OSError: pass
    for v in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        if os.getenv(v): candidates.append(Path(os.environ[v])/('Google/Chrome/Application/chrome.exe' if browser=='chrome' else 'Microsoft/Edge/Application/msedge.exe'))
    for p in candidates:
        if p.is_file(): subprocess.Popen([str(p),f'{browser}://extensions']);return
    raise RuntimeError(f'{browser} bulunamadı. Tarayıcıdan {browser}://extensions adresini açın.')
if __name__=='__main__': print('Chrome / Edge kaydı hazır. ID:',register())

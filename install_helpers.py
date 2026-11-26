"""Windows install checks and stable application registration."""
import ctypes, os, shutil, sys, subprocess, json, struct
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def check():
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenMutexW.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_wchar_p];k.OpenMutexW.restype=ctypes.c_void_p
    k.CloseHandle.argtypes=[ctypes.c_void_p]
    h=k.OpenMutexW(0x100000,False,'Local\\DSDownloaderV2-SingleInstance')
    if h:
        k.CloseHandle(h);raise RuntimeError('Eski DS Downloader acik. Sistem tepsisinden Cikis yapip kurulumu tekrar baslatin.')

def engine():
    dest=ROOT/'Windows'/'aria2c.exe'
    candidates=[ROOT/'aria2c.exe',Path(os.environ['LOCALAPPDATA'])/'Microsoft/WinGet/Links/aria2c.exe']
    if shutil.which('aria2c.exe'):candidates.append(Path(shutil.which('aria2c.exe')))
    for base in [Path(os.environ['LOCALAPPDATA'])/'Microsoft/WinGet/Packages',Path(os.environ.get('PROGRAMFILES','C:/Program Files'))/'WinGet/Packages']:
        if base.exists():
            for p in base.glob('aria2.aria2*'):candidates.extend(p.rglob('aria2c.exe'))
    if not dest.is_file():
        for p in candidates:
            if p.is_file():shutil.copy2(p,dest);break
    if not dest.is_file():raise RuntimeError('aria2c.exe bulunamadi. WinGet ile aria2.aria2 kurulumunu kontrol edin.')
    subprocess.run([str(dest),'--version'],check=True,stdout=subprocess.DEVNULL)

def finish():
    import integration
    integration.register()
    # Verify the installed EXE speaks native messaging before reporting success.
    host=ROOT/'Windows/DSNativeHost.exe';payload=json.dumps({'op':'ping','browser':'chrome'}).encode('utf-8')
    result=subprocess.run([str(host)],input=struct.pack('<I',len(payload))+payload,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=35,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if len(result.stdout)<4:raise RuntimeError('Native host yanit vermedi.')
    n=struct.unpack('<I',result.stdout[:4])[0]
    if n!=len(result.stdout)-4 or not json.loads(result.stdout[4:]).get('ok'):raise RuntimeError('Native host protokol testi basarisiz.')
    # The install probe is not evidence that a browser extension is installed.
    (integration.DATA/'browser-chrome.json').unlink(missing_ok=True)
    # Keep app files in stable per-user install folder; create Start menu and desktop shortcuts.
    exe=ROOT/'Windows/DSDownloader.exe'
    if not exe.is_file():raise RuntimeError('DSDownloader.exe bulunamadi.')
    env={**os.environ,'DS_EXE':str(exe)}
    ps=r'''$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $places=@([Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('DesktopDirectory')); foreach($p in $places){if($p){$s=$w.CreateShortcut((Join-Path $p 'DS Downloader.lnk')); $s.TargetPath=$env:DS_EXE; $s.WorkingDirectory=(Split-Path $env:DS_EXE); $s.IconLocation=$env:DS_EXE+',0'; $s.Save()}}'''
    subprocess.run(['powershell.exe','-NoProfile','-Command',ps],env=env,check=True)

if __name__=='__main__':
    try: {'check':check,'engine':engine,'finish':finish}[sys.argv[1]]()
    except Exception as e: print('Kurulum hatasi:',e,file=sys.stderr);sys.exit(1)

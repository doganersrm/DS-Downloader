"""Chrome/Edge native messaging entry point. stdout is binary protocol only."""
import json, os, struct, subprocess, sys
from pathlib import Path
from bridge import MAX_MESSAGE, submit, validate, DATA, atomic_json
import time
from version import VERSION

def read_message(stream):
    h=stream.read(4)
    if not h: return None
    if len(h)!=4: raise ValueError('Eksik mesaj başlığı.')
    n=struct.unpack('<I',h)[0]
    if not 0<n<=MAX_MESSAGE: raise ValueError('Mesaj boyutu geçersiz.')
    b=stream.read(n)
    if len(b)!=n: raise ValueError('Eksik mesaj.')
    return json.loads(b.decode('utf-8'))

def write_message(stream,obj):
    b=json.dumps(obj,ensure_ascii=False).encode('utf-8')
    stream.write(struct.pack('<I',len(b))+b); stream.flush()

def start_app():
    if os.name=='nt':
        import ctypes
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        k.OpenMutexW.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_wchar_p];k.OpenMutexW.restype=ctypes.c_void_p
        k.CloseHandle.argtypes=[ctypes.c_void_p]
        h=k.OpenMutexW(0x100000,False,'Local\\DSDownloaderV2-SingleInstance')
        if h: k.CloseHandle(h);return
    root=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
    if getattr(sys,'frozen',False): args=[str(root/'DSDownloader.exe')]
    else: args=[sys.executable,str(root/'app.py')]
    if not Path(args[-1]).exists(): raise RuntimeError('Masaüstü uygulaması bulunamadı.')
    subprocess.Popen(args+["--background"], cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

def main():
    # Browser enforces allowed_origins in the installed native host manifest.
    if os.name=='nt':
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(),os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(),os.O_BINARY)
    try:
        raw=read_message(sys.stdin.buffer)
        if raw is None: return
        msg=validate(raw)
        if msg['op']=='ping':
            DATA.mkdir(parents=True,exist_ok=True)
            atomic_json(DATA/('browser-'+msg['browser']+'.json'),{'seen':time.time()})
            result={'ok':True,'version':VERSION}
        else:
            start_app()
            result=submit(msg)
    except Exception as e: result={'ok':False,'error':str(e)}
    # Every reply carries the app version so the extension can reload itself after an update.
    if isinstance(result,dict):result.setdefault('version',VERSION)
    write_message(sys.stdout.buffer,result)

if __name__=='__main__': main()

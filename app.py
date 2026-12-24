import json
import logging
import faulthandler
import traceback
from collections import deque
import sys
import ctypes
import os
import queue
import secrets
import shutil
import stat
import socket
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog
from pathlib import Path
from urllib.parse import urlsplit, unquote
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

from bridge import DATA, valid_url, atomic_json, url_key, DuplicateDownload
import integration
from history import History
from handoff import process_inbox
from motw import Marker
from video import VideoManager, is_video_page
import updater
from version import VERSION, SHORT_VERSION
from ui_cards import CardList, ProgressBar, StatTile, RoundedPanel, badge, rounded_rect, file_type, duration, fit, mix, STATUS_COLORS
ROOT = Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
RESOURCE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
LOG=logging.getLogger('DSDownloader')
SAFE_MODE='--safe-mode' in sys.argv
BG='#0d1523';SIDE='#101d30';CARD='#152236';LINE='#26364d';FG='#edf4fc';MUTED='#96a9bf';ACCENT='#5be4ff'
FIELDS = ['gid','status','totalLength','completedLength','downloadSpeed','connections','files','bitfield','numPieces','errorMessage']
ACTION_STATES={'pause':('active','waiting'),'resume':('paused',),'cancel':('active','waiting','paused'),'clear':('complete','error','removed')}
ACTION_TARGETS={'pause':('paused',),'resume':('active','waiting'),'cancel':('removed',)}
ACTION_LABELS={'pause':'Duraklatılıyor…','resume':'Sürdürülüyor…','cancel':'İptal ediliyor…','clear':'Kaldırılıyor…'}
STATUS = {'active':'İndiriliyor','waiting':'Sırada','paused':'Duraklatıldı','complete':'Tamamlandı','error':'Hata','removed':'İptal edildi'}

def human(n):
    n = float(n or 0)
    for unit in ('B','KB','MB','GB','TB'):
        if n < 1024 or unit == 'TB':
            return f'{n:.1f} {unit}' if unit != 'B' else f'{n:.0f} B'
        n /= 1024

def eta(n):
    if n is None: return '—'
    n = max(0, int(n))
    return f'{n//3600:02d}:{(n//60)%60:02d}:{n%60:02d}'

def filename(d):
    files = d.get('files') or []
    if not files: return d['gid']
    f = files[0]
    if f.get('path'): return Path(f['path']).name
    uris = f.get('uris') or []
    if uris:
        return unquote(urlsplit(uris[0]['uri']).path.rsplit('/',1)[-1]) or 'Dosya'
    return 'Dosya'

class Engine:
    def __init__(self):
        self.process = None
        self.secret = secrets.token_hex(32)
        self.opener = build_opener(ProxyHandler({}))
        self._url_aliases = {}
        self._add_lock = threading.Lock()

    def rpc(self, method, *args):
        body = json.dumps({'jsonrpc':'2.0','id':'ds','method':'aria2.'+method,'params':['token:'+self.secret,*args]}).encode()
        req = Request(f'http://127.0.0.1:{self.port}/jsonrpc', body, {'Content-Type':'application/json'})
        try:
            with self.opener.open(req, timeout=8 if method in ('forcePause','unpause','forceRemove','removeDownloadResult','saveSession','tellStatus') else 4) as r: obj = json.load(r)
        except HTTPError as e:
            try: obj = json.load(e)
            except Exception: raise RuntimeError(f'RPC HTTP {e.code}') from e
        if 'error' in obj: raise RuntimeError(obj['error'].get('message','RPC hatası'))
        return obj['result']

    def start(self):
        DATA.mkdir(parents=True, exist_ok=True)
        local = ROOT / ('aria2c.exe' if os.name == 'nt' else 'aria2c')
        exe = str(local) if local.is_file() else shutil.which('aria2c')
        if not exe:
            # WinGet links may not be on PATH in the current shell.
            links = Path(os.getenv('LOCALAPPDATA','')) / 'Microsoft' / 'WinGet' / 'Links' / 'aria2c.exe'
            if os.name == 'nt' and links.is_file(): exe = str(links)
        if not exe: raise RuntimeError('aria2c bulunamadı. Kurulum.bat dosyasını çalıştırın veya aria2c.exe dosyasını uygulamanın yanına koyun.')
        with socket.socket() as s:
            s.bind(('127.0.0.1',0)); self.port = s.getsockname()[1]
        session = DATA / 'session.txt'
        session.touch(exist_ok=True)
        args = [exe,'--no-conf=true','--enable-rpc=true','--rpc-listen-all=false',f'--rpc-listen-port={self.port}',f'--rpc-secret={self.secret}', '--rpc-allow-origin-all=false',f'--input-file={session}',f'--save-session={session}','--save-session-interval=5','--max-concurrent-downloads=3','--file-allocation=none','--disk-cache=64M','--enable-http-keep-alive=true','--max-overall-download-limit=0','--auto-save-interval=5','--max-tries=8','--retry-wait=5','--check-certificate=true','--allow-overwrite=false','--follow-torrent=false','--follow-metalink=false','--auto-file-renaming=true','--max-download-result=300','--summary-interval=0','--enable-color=false']
        with (DATA / 'engine.log').open('w', encoding='utf-8') as log:
            self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        for _ in range(30):
            if self.process.poll() is not None: break
            try: self.rpc('getVersion'); return
            except Exception: time.sleep(.2)
        self.close()
        raise RuntimeError(f'İndirme motoru başlatılamadı. Günlük: {DATA / "engine.log"}')

    def duplicate(self,url,aliases=()):
        keys={url_key(u) for u in (url,*aliases)}
        for gid,d in self.snapshot().items():
            status=d.get('status')
            if status not in ('active','waiting','paused','complete'): continue
            if status=='complete' and not any(f.get('path') and Path(f['path']).is_file() for f in d.get('files',[])): continue
            known=set(self._url_aliases.get(gid,()))
            for f in d.get('files',[]):
                for uri in f.get('uris',[]):
                    try: known.add(url_key(uri['uri']))
                    except (ValueError,KeyError): pass
            if keys & known: raise DuplicateDownload(gid,status)

    def add(self, url, folder, count, paused=False, aliases=()):
        # All additions share one worker; the lock also protects any future callers.
        with self._add_lock:
            self.duplicate(url,aliases)
            return self._add(url,folder,count,paused,aliases)

    def _add(self, url, folder, count, paused, aliases):
        # No 'continue': it treated an unrelated file with the same name as a partial
        # download of this one (equal size -> 'complete' without downloading; smaller ->
        # appended, corrupt). Own unfinished jobs resume from the session and .aria2 file.
        # Same-named files are kept; the new one becomes name.1.ext.
        valid_url(url)
        if not 1 <= count <= 16: raise ValueError('Bağlantı sayısı 1–16 olmalıdır.')
        path = Path(folder).expanduser().resolve()
        path.mkdir(parents=True, exist_ok=True)
        gid = self.rpc('addUri',[url],{'dir':str(path),'split':str(count),'max-connection-per-server':str(count),'min-split-size':'1M','auto-file-renaming':'true','allow-overwrite':'false','pause':'true' if paused else 'false'})
        try: self.rpc('saveSession')
        except Exception:
            try: self.rpc('forceRemove',gid)
            except Exception: pass
            raise
        self._url_aliases[gid]={url_key(u) for u in (url,*aliases)}
        return gid

    def snapshot(self):
        waiting = self.rpc('tellWaiting',0,1000,FIELDS)
        active = self.rpc('tellActive', FIELDS)
        stopped = self.rpc('tellStopped',0,300,FIELDS)
        items={d['gid']:d for d in waiting+active+stopped}
        self._url_aliases={g:k for g,k in self._url_aliases.items() if g in items}
        return items

    def action(self, action, gid):
        if action not in ACTION_STATES: raise ValueError('Bilinmeyen işlem.')
        if action=='clear':
            self.rpc('removeDownloadResult',gid); self._url_aliases.pop(gid,None)
        else:
            current=self.rpc('tellStatus',gid,['status'])['status']
            if current in ACTION_TARGETS[action]:return
            if current not in ACTION_STATES[action]:
                raise ValueError('İndirme durumu değişti. Liste güncellendiğinde yeniden deneyin.')
            try: self.rpc({'pause':'forcePause','resume':'unpause','cancel':'forceRemove'}[action],gid)
            except Exception as original:
                # A timed-out RPC may have executed. Verify instead of blindly repeating it.
                try: observed=self.rpc('tellStatus',gid,['status'])['status']
                except Exception: raise original
                if observed not in ACTION_TARGETS[action]:raise original
        try: self.rpc('saveSession')
        except Exception: LOG.warning('Immediate session save failed; periodic save remains enabled',exc_info=True)

    def wait_status(self,gid,expected,timeout=2.0):
        deadline=time.monotonic()+timeout
        while True:
            status=self.rpc('tellStatus',gid,['status'])['status']
            if status in expected:return status
            if time.monotonic()>=deadline:raise RuntimeError('İndirme durumu henüz doğrulanamadı.')
            time.sleep(.1)

    def cancel_with_cleanup(self, gid, expected_path):
        """Cancel, then clean the exact data file and aria2's replaceable sidecar."""
        d=self.rpc('tellStatus',gid,FIELDS)
        if d.get('status') not in ACTION_STATES['cancel']:
            raise ValueError('İndirme durumu değişti; dosya silinmedi.')
        files=d.get('files') or []
        raw=files[0].get('path','') if len(files)==1 else ''
        def key(value):return os.path.normcase(os.path.abspath(value))
        if not raw or not Path(raw).is_absolute() or key(raw)!=key(expected_path):
            raise ValueError('Dosya konumu değişti; güvenlik nedeniyle dosya silinmedi.')
        path=Path(raw);control=Path(str(path)+'.aria2')
        candidates=(path,control)
        def conflicts():
            keys={key(str(p)) for p in candidates}
            for other,job in self.snapshot().items():
                if other==gid or job.get('status')=='removed':continue
                for f in job.get('files',[]):
                    if f.get('path') and key(f['path']) in keys:return True
            return False
        def identity(p):
            try:st=p.lstat()
            except FileNotFoundError:return None
            if not stat.S_ISREG(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400:
                raise ValueError('Normal dosya olmayan hedef silinmedi.')
            return (st.st_dev,st.st_ino)
        # Stop writes before capturing file identity. aria2 may atomically replace
        # its control file while pausing or removing a download (normal behavior).
        saved_data=saved_control=None; problem=None
        try:
            if conflicts():raise ValueError('Dosya başka bir indirmeye ait olabilir.')
            before=identity(path)
            if d['status'] in ('active','waiting'):
                self.action('pause',gid)
                self.wait_status(gid,('paused',))
                d=self.rpc('tellStatus',gid,FIELDS)
                if d.get('status')!='paused':raise ValueError('İndirme henüz durmadı.')
                files=d.get('files') or []
                if len(files)!=1 or not files[0].get('path') or key(files[0]['path'])!=key(raw):raise ValueError('Dosya konumu değişti.')
            saved_data=identity(path);saved_control=identity(control)
            if before is not None and saved_data!=before:raise ValueError('Ana dosya değişti.')
            if int(d.get('completedLength',0))==0 and saved_control is None and saved_data is not None:
                raise ValueError('Kısmi dosyanın bu işe ait olduğu doğrulanamadı.')
        except Exception as e:problem=e
        self.action('cancel',gid)
        try:
            self.wait_status(gid,('removed',))
            if problem:raise problem
            if conflicts():raise ValueError('Dosya başka bir indirmede kullanılıyor.')
            current_data=identity(path);current_control=identity(control)
            if current_data is not None and current_data!=saved_data:raise ValueError('Ana dosya değişti; silinmedi.')
            # Only permit sidecar replacement when the verified data file is still
            # the same. A standalone sidecar without data must retain its identity.
            if current_control is not None and current_control!=saved_control and (saved_data is None or current_data!=saved_data):
                raise ValueError('Kontrol dosyasının aidiyeti doğrulanamadı; silinmedi.')
            # Check both files before deleting either. Retry transient sharing locks.
            for p,expected in ((path,current_data),(control,current_control)):
                if expected is None:continue
                for attempt in range(8):
                    if conflicts():raise ValueError('Dosya başka bir indirmede kullanılıyor.')
                    current=identity(p)
                    if current is None:break
                    if current!=expected:raise ValueError('Dosya değişti; silinmedi.')
                    try:p.unlink();break
                    except FileNotFoundError:break
                    except PermissionError:
                        if attempt==7:raise
                        time.sleep(.15)
        except Exception as e:
            raise RuntimeError('İndirme iptal edildi ancak dosya temizliği tamamlanamadı: '+str(e)) from e

    def forget_result(self,gid):
        """Forget a terminal job; never remove a live job or its disk files."""
        try:self.action('clear',gid)
        except Exception:
            if gid in self.snapshot():raise

    def close(self):
        p = self.process
        if not p or p.poll() is not None: return
        try:
            self.rpc('saveSession')
            self.rpc('shutdown')
            p.wait(timeout=10)
        except Exception:
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=3)
                except subprocess.TimeoutExpired: p.kill(); p.wait()

# Rasterize original thin vector paths with supersampling, avoiding Tk Canvas's
# aliased line edges and dependence on symbol fonts.
def ui_scale(widget, value):
    return max(1, round(value * getattr(widget.winfo_toplevel()._root(), '_dpi_scale', 1.0)))

def enable_dpi_awareness():
    if os.name != 'nt': return
    try:
        # System-aware is deliberate: Tk 8.6 is not reliably per-monitor-v2 aware.
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try: ctypes.windll.user32.SetProcessDPIAware()
        except Exception: pass

def draw_icon(c,name,x,y,color):
    size=ui_scale(c,16);root=c._root();cache=root.__dict__.setdefault('_icon_cache',{})
    image=cache.get((name,color,size))
    if image is None:image=cache[(name,color,size)]=_icon_image(root,name,color,size)
    c._icon_image=image;c.create_image(x,y,image=image)

def _icon_image(master,name,color,size):
    from PIL import Image,ImageDraw,ImageTk
    import math
    k=4; n=size*k; im=Image.new('RGBA',(n,n)); d=ImageDraw.Draw(im)
    # Coordinates are normalized to a 24-unit grid, with generous padding.
    def xy(p): return tuple(round(v*(n-1)/24) for v in p)
    def line(*pts):
        points=[xy(p) for p in pts]; w=max(1,round(n*1.75/24));d.line(points,fill=color,width=w,joint='curve')
        for a,b in (points[0],points[-1]):d.ellipse((a-w/2,b-w/2,a+w/2,b+w/2),fill=color)
    def ring(box):d.ellipse((*xy(box[:2]),*xy(box[2:])),outline=color,width=max(1,round(n*1.65/24)))
    if name=='settings':
        pts=[]
        for i in range(24):
            a=i*math.pi/12;r=9 if i%3!=1 else 7.2;pts.append((12+r*math.cos(a),12+r*math.sin(a)))
        line(*pts,pts[0]);ring((9,9,15,15))
    elif name=='pause':line((9,5),(9,19));line((15,5),(15,19))
    elif name=='play':line((8,5),(19,12),(8,19),(8,5))
    elif name=='power':
        d.arc((*xy((4,4)),*xy((20,20))),start=305,end=595,fill=color,width=max(1,round(n*1.75/24)));line((12,3),(12,11))
    elif name=='hide':line((5,12),(19,12))
    elif name=='close':line((6,6),(18,18));line((6,18),(18,6))
    elif name=='folder':line((3,19),(3,5),(9,5),(12,8),(21,8),(21,19),(3,19))
    elif name=='window':line((4,5),(20,5),(20,19),(4,19),(4,5));line((4,9),(20,9))
    elif name=='more':
        for a in (6,12,18):d.ellipse((*xy((a-1.4,10.6)),*xy((a+1.4,13.4))),fill=color)
    elif name=='download':line((12,3),(12,15),(7,10));line((12,15),(17,10));line((4,16),(4,21),(20,21),(20,16))
    elif name=='stop':line((6,6),(18,6),(18,18),(6,18),(6,6))
    elif name=='trash':line((4,7),(20,7));line((9,7),(9,4),(15,4),(15,7));line((6,7),(7,20),(17,20),(18,7));line((10,11),(10,16));line((14,11),(14,16))
    elif name=='check':line((5,12),(10,17),(19,7))
    elif name=='paste':line((8,5),(5,5),(5,21),(19,21),(19,5),(16,5));line((8,3),(16,3),(16,8),(8,8),(8,3))
    return ImageTk.PhotoImage(im.resize((size,size),Image.Resampling.LANCZOS),master=master)

class RoundedButton(tk.Canvas):
    def __init__(self,parent,text='',command=None,width=None,style='',state='normal',icon=None,**kw):
        from tkinter.font import Font
        self._text=text;self._icon=icon;self._state=state;self._command=command;self._accent=style=='Accent.TButton';self._hover=False;self._pressed=False;self._flash=False;self._flash_timer=None;self._font=Font(family='Segoe UI',size=10,weight='bold' if self._accent else 'normal');self._minwidth=width
        super().__init__(parent,bg=parent.cget('bg'),highlightthickness=0,bd=0,height=ui_scale(parent,27),takefocus=1,**kw)
        self._resize();self.bind('<Configure>',lambda e:self.draw());self.bind('<Enter>',lambda e:self.hover(True));self.bind('<Leave>',lambda e:self.hover(False));self.bind('<ButtonPress-1>',self.press);self.bind('<ButtonRelease-1>',self.release);self.bind('<space>',lambda e:self.invoke());self.bind('<Return>',lambda e:self.invoke());self.bind('<FocusIn>',lambda e:self.draw());self.bind('<FocusOut>',lambda e:self.draw())
    def _resize(self):
        super().configure(width=max(ui_scale(self,27),self._font.measure(self._text)+ui_scale(self,18+(16 if self._icon and self._text else 0)),ui_scale(self,(self._minwidth or 0)*7+6)))
    def configure(self,cnf=None,**kw):
        if not kw:return super().configure(cnf) if cnf is not None else super().configure()
        changed='text' in kw or 'icon' in kw
        if 'text' in kw:self._text=kw.pop('text');self._resize()
        if 'state' in kw:
            state=kw.pop('state')
            if state==self._state and not kw and not changed:return
            self._state=state
            if state=='disabled':self._pressed=False;super().configure(cursor='arrow')
            elif self._hover:super().configure(cursor='hand2')
        if 'icon' in kw:self._icon=kw.pop('icon');self._resize()
        if kw:super().configure(**kw)
        self.draw()
    config=configure
    def hover(self,val):
        self._hover=val;super().configure(cursor='hand2' if val and self._state!='disabled' else 'arrow');self.draw()
    def press(self,event=None):
        if self._state=='disabled':return
        self._pressed=True;self.draw()
    def release(self,event):
        was=self._pressed;self._pressed=False;self.draw()
        if was and 0<=event.x<self.winfo_width() and 0<=event.y<self.winfo_height():self.invoke()
    def end_flash(self):
        self._flash=False;self._flash_timer=None
        if self.winfo_exists():self.draw()
    def invoke(self):
        if self._state!='disabled' and self._command:
            self._flash=True;self.draw()
            if self._flash_timer is not None:self.after_cancel(self._flash_timer)
            self._flash_timer=self.after(160,self.end_flash)
            self._command()
    def draw(self):
        self.delete('all');w=self.winfo_width();h=self.winfo_height();r=8
        if w<2 or h<2:return
        color=('#24354b' if self._state=='disabled' else ('#91efff' if self._hover else ACCENT) if self._accent else '#21334a' if self._hover else CARD if self._text else self.cget('bg'))
        if self._state!='disabled' and (self._pressed or self._flash):color='#36b7d2' if self._accent else '#34536b'
        fg=MUTED if self._state=='disabled' else '#071725' if self._accent else ACCENT if self._hover or self._pressed or self._flash else FG if self._text else MUTED
        self.create_polygon(r,1,w-r,1,w-1,1,w-1,r,w-1,h-r,w-1,h-1,w-r,h-1,r,h-1,1,h-1,1,h-r,1,r,1,1,r,1,smooth=True,splinesteps=16,fill=color,outline=ACCENT if self.focus_get()==self else '')
        if self._icon:
            x=w/2 if not self._text else (w-self._font.measure(self._text)-ui_scale(self,19))/2+ui_scale(self,7)
            draw_icon(self,self._icon,x,h/2,fg)
        if self._text:self.create_text(w/2+(ui_scale(self,8) if self._icon else 0),h/2,text=self._text,font=self._font,fill=fg)

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        LOG.info('Tk initialized; safe mode=%s',SAFE_MODE)
        self._dpi_scale=max(1.0,min(2.0,self.winfo_fpixels('1i')/96)) if os.name=='nt' else 1.0
        self.title('DS Downloader'); self.geometry(f'{ui_scale(self,820)}x{ui_scale(self,540)}'); self.minsize(ui_scale(self,740),ui_scale(self,440)); self.samples=deque(maxlen=45); self.drag_origin=None; self.mini=None; self.hidden=False; self.mini_rows=None
        self.tray=None;self.tray_ready=False;self._click_timer=None;self._last_click=0;self._mini_timer=None;self._mini_anim=None;self._context=None;self._mini_auto=False;self._mini_focus_timer=None;self._mini_focus_seen=False;self._recent_browser=[];self.filter='all';self.last_completed=None;self._balloon=None
        try:self.iconbitmap(str(RESOURCE/'assets/lightning.ico'))
        except tk.TclError:pass
        self.engine = Engine(); self.commands = queue.Queue(); self.events = queue.Queue()
        self.items = {}; self.ready = False; self.closing = False; self.pending_actions={};self._dialog=None;self._mini_message='';self._mini_message_until=0;self._mini_buttons={};self._minimized_to_taskbar=False
        self.browser_folder=str(Path.home()/'Downloads'); self.browser_count=16
        try:
            cfg=json.loads((DATA/'settings-v3.json').read_text());self.browser_folder=str(cfg['folder']);self.browser_count=max(1,min(16,int(cfg['count'])))
        except Exception:pass
        self.auto_update=tk.BooleanVar(master=self,value=True);self.update_release=None;self.update_busy=False;self._update_notified=None
        self.diagnostics=tk.BooleanVar(master=self,value=False);self._diag=False
        try:
            _cfg=json.loads((DATA/'settings-v3.json').read_text())
            self.auto_update.set(bool(_cfg.get('auto_update',True)));self._diag=bool(_cfg.get('diagnostics',False));self.diagnostics.set(self._diag)
        except Exception:pass
        self.url = tk.StringVar(); self.folder = tk.StringVar(value=self.browser_folder); self.count = tk.IntVar(value=self.browser_count)
        self.status = tk.StringVar(value='İndirme motoru başlatılıyor…'); self.detail = tk.StringVar(value='Bir indirme seçin.')
        self.build(); LOG.info('UI built'); self.frameless(self); self.bind('<Map>',self.on_map); self.folder.trace_add('write',self.sync_settings); self.count.trace_add('write',self.sync_settings); self.protocol('WM_DELETE_WINDOW',self.on_close if SAFE_MODE else self.hide_window)
        # First paint must not wait for Windows native calls, engine, or the tray.
        self.after(100,self.consume)
        self.after(200,self.start_services)

    def start_services(self):
        LOG.info('UI event loop running; starting services')
        try: faulthandler.cancel_dump_traceback_later()
        except Exception: pass
        threading.Thread(target=self.worker,daemon=True,name='download-engine').start()
        if not SAFE_MODE:self._update_timer=self.after(15000,self.scheduled_update_check)
        if not SAFE_MODE and os.name=='nt':
            self.init_tray()
            if '--background' in sys.argv:
                self.withdraw(); self.hidden=True; self.after(4000,self.tray_fallback)

    def report_callback_exception(self,exc,value,tb):
        LOG.error('UI callback failed',exc_info=(exc,value,tb))
        try: self.status.set('Arayüz hatası — startup.log dosyasına kaydedildi.')
        except Exception: pass

    def sync_settings(self,*_):
        try:
            if self.folder.get().strip(): self.browser_folder=self.folder.get().strip()
            if 1<=self.count.get()<=16: self.browser_count=self.count.get()
            self._diag=bool(self.diagnostics.get())
            if getattr(self,'videos',None) is not None: self.videos.diagnostics=self._diag
        except (tk.TclError,ValueError): pass

    def frameless(self,w):
        # Do NOT use SetWindowRgn in a Configure callback: it can trigger another
        # native window-position event, causing a configure storm on Windows.
        if SAFE_MODE:return
        if not w.overrideredirect():w.overrideredirect(True)
        if os.name!='nt':return
        def corners():
            try:
                if not w.winfo_exists() or not w.winfo_ismapped():return
                from ctypes import wintypes
                u=ctypes.windll.user32;d=ctypes.windll.dwmapi
                u.GetParent.argtypes=[wintypes.HWND];u.GetParent.restype=wintypes.HWND
                hwnd=u.GetParent(w.winfo_id()) or w.winfo_id()
                if getattr(w,'_corner_hwnd',None)==hwnd:return
                w._corner_hwnd=hwnd
                # Best effort: Windows 11 DWM rounding preference. No region clipping.
                d.DwmSetWindowAttribute.argtypes=[wintypes.HWND,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD]
                d.DwmSetWindowAttribute.restype=ctypes.c_long
                preference=ctypes.c_int(2)
                hr=d.DwmSetWindowAttribute(hwnd,33,ctypes.byref(preference),ctypes.sizeof(preference))
                LOG.info('DWM corner preference result=%s',hr)
            except Exception:LOG.debug('Optional DWM rounding unavailable',exc_info=True)
        w.after(300,corners)
    def drag(self,widget,window):
        def down(e):self.drag_origin=(e.x_root-window.winfo_x(),e.y_root-window.winfo_y())
        def move(e):
            if self.drag_origin:
                x,y=self.drag_origin;window.geometry(f'{e.x_root-x:+d}{e.y_root-y:+d}')
        widget.bind('<ButtonPress-1>',down);widget.bind('<B1-Motion>',move)
    def graph(self,canvas):
        canvas.delete('all');W=max(2,canvas.winfo_width());H=max(2,canvas.winfo_height());data=list(self.samples)
        if getattr(canvas,'_tile',False):
            # Rounded tile; graph drawn inside an inset area so corners stay clean.
            rounded_rect(canvas,0,0,W,H,ui_scale(self,9),fill=CARD,outline='');pad=ui_scale(self,6)
            canvas.create_text(ui_scale(self,11),ui_scale(self,12),text='Son 45 sn',anchor='w',fill=MUTED,font=('Segoe UI',8))
            canvas.create_text(W-ui_scale(self,11),ui_scale(self,12),text='zirve '+human(max(data or [0]))+'/s',anchor='e',fill=MUTED,font=('Segoe UI',8))
            ox,oy=pad,ui_scale(self,20);w,h=W-2*pad,H-oy-pad//2
        else:ox,oy,w,h=0,0,W,H
        for y in (h*.3,h*.65):canvas.create_line(ox,oy+y,ox+w,oy+y,fill=LINE)
        if not data:data=[0]
        if len(data)==1:data=[data[0],data[0]]
        peak=max(1,max(data));points=[]
        for i,v in enumerate(data):points.extend((ox+i*(w-4)/(len(data)-1)+2,oy+h-5-(h-10)*v/peak))
        canvas.create_polygon(ox+2,oy+h,*points,ox+w-2,oy+h,fill='#17394b',outline='',smooth=False)
        canvas.create_line(*points,fill=ACCENT,width=2,smooth=True,splinesteps=14)
    def rounded_styles(self,style):
        from PIL import Image,ImageDraw,ImageTk
        self._style_images=[]
        def make(fill,outline=None,radius=8):
            scale=3;size=26
            im=Image.new('RGBA',(size*scale,size*scale));dr=ImageDraw.Draw(im);dr.rounded_rectangle((0,0,size*scale-1,size*scale-1),radius=radius*scale,fill=fill,outline=outline,width=scale)
            photo=ImageTk.PhotoImage(im.resize((size,size),Image.Resampling.LANCZOS));self._style_images.append(photo);return photo
        for name,normal,hover,disabled,foreground in [('TButton',CARD,'#26394f','#121e2e',FG),('Accent.TButton',ACCENT,'#9af0ff',LINE,'#071725')]:
            elem='DS.'+name+'.rounded';a,b,c=make(normal),make(hover),make(disabled)
            style.element_create(elem,'image',a,('disabled',c),('active',b),border=10,sticky='nsew')
            style.layout(name,[(elem,{'sticky':'nsew','children':[('Button.padding',{'sticky':'nsew','children':[('Button.label',{'sticky':'nsew'})]})]})]);style.configure(name,foreground=foreground,padding=(10,6))
        a,b=make(CARD,LINE),make(CARD,'#4ba2b9')
        style.element_create('DS.entry.rounded','image',a,('focus',b),border=10,sticky='nsew')
        style.layout('TEntry',[('DS.entry.rounded',{'sticky':'nsew','children':[('Entry.padding',{'sticky':'nsew','children':[('Entry.textarea',{'sticky':'nsew'})]})]})])
    def build(self):
        self.configure(bg=BG); self.option_add('*Font','{Segoe UI} 10')
        style=ttk.Style(self);style.theme_use('clam')
        style.configure('.',background=BG,foreground=FG,fieldbackground=CARD,bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,arrowcolor=FG)
        style.configure('TFrame',background=BG);style.configure('TLabel',background=BG,foreground=FG)
        style.configure('TEntry',padding=3,insertcolor=FG);style.configure('TSpinbox',padding=5,insertcolor=FG)
        style.configure('TButton',background=CARD,foreground=FG,padding=(9,6),borderwidth=0,relief='flat');style.map('TButton',background=[('active','#26394f'),('disabled',BG)],foreground=[('disabled',MUTED)])
        style.configure('Accent.TButton',background=ACCENT,foreground='#071725',font=('Segoe UI',10,'bold'));style.map('Accent.TButton',background=[('active','#9af0ff'),('disabled',LINE)],foreground=[('disabled',MUTED)])
        style.configure('Treeview',background=CARD,fieldbackground=CARD,foreground=FG,rowheight=ui_scale(self,31),borderwidth=0,font=('Segoe UI',10));style.map('Treeview',background=[('selected','#244257')],foreground=[('selected',FG)])
        style.configure('Treeview.Heading',background='#18263a',foreground=MUTED,relief='flat',padding=7,font=('Segoe UI',9,'bold'));style.map('Treeview.Heading',background=[('active','#233249')])
        style.configure('Horizontal.TProgressbar',troughcolor=LINE,background=ACCENT,borderwidth=0,lightcolor=ACCENT,darkcolor=ACCENT,thickness=5)
        style.configure('Vertical.TScrollbar',background='#35566b',troughcolor=BG,borderwidth=0,arrowsize=7,relief='flat',width=7);style.layout('Vertical.TScrollbar',[('Vertical.Scrollbar.trough',{'sticky':'ns','children':[('Vertical.Scrollbar.thumb',{'expand':True,'sticky':'nswe'})]})]);style.map('Vertical.TScrollbar',background=[('active',ACCENT)])
        self.rounded_styles(style)
        main=tk.Frame(self,bg=BG);main.pack(fill='both',expand=True,padx=12,pady=10)
        top=tk.Frame(main,bg=BG);top.pack(fill='x',pady=(0,9))
        try:
            from PIL import Image,ImageTk
            self.logo=ImageTk.PhotoImage(Image.open(RESOURCE/'assets/lightning.png').resize((ui_scale(self,24),ui_scale(self,24))))
            tk.Label(top,image=self.logo,bg=BG).pack(side='left',padx=(0,6));self.iconphoto(True,self.logo)
            self.logo_small=ImageTk.PhotoImage(Image.open(RESOURCE/'assets/lightning.png').resize((ui_scale(self,18),ui_scale(self,18))))
        except Exception: self.label(top,'⚡',size=18,color=ACCENT).pack(side='left')
        title=self.label(top,'DS Downloader',size=14,bold=True);title.pack(side='left');self.drag(top,self);self.drag(title,self)
        RoundedButton(top,icon='close',width=3,command=self.hide_window).pack(side='right',padx=(4,0))
        RoundedButton(top,icon='hide',width=3,command=self.minimize_window).pack(side='right')
        RoundedButton(top,icon='settings',width=3,command=self.preferences).pack(side='right')
        self.label(top,'v'+SHORT_VERSION,size=9,color=MUTED).pack(side='right',padx=10)
        row=tk.Frame(main,bg=BG);row.pack(fill='x',pady=(0,10))
        ent=ttk.Entry(row,textvariable=self.url);ent.pack(side='left',fill='x',expand=True,ipady=ui_scale(self,1));ent.bind('<Return>',lambda _:self.add())
        # Placeholder: a label over the empty entry; clicking it focuses the entry.
        hint=tk.Label(row,text='Bağlantıyı yapıştır veya yaz (http/https)…',bg=CARD,fg='#5f7590',font=('Segoe UI',10),anchor='w',cursor='xterm')
        def placeholder(*_):
            if self.url.get():hint.place_forget()
            else:hint.place(in_=ent,x=ui_scale(self,10),rely=.5,anchor='w')
        hint.bind('<Button-1>',lambda e:ent.focus_set());self.url.trace_add('write',placeholder);self.after_idle(placeholder)
        RoundedButton(row,icon='paste',text='',command=self.paste).pack(side='left',padx=6)
        self.startbtn=RoundedButton(row,text='İndir',icon='download',style='Accent.TButton',command=self.add,state='disabled');self.startbtn.pack(side='left')
        stats=tk.Frame(main,bg=BG);stats.pack(fill='x',pady=(0,10));self._stats_frame=stats
        self.update_banner=RoundedPanel(main,lambda v:ui_scale(self,v),fill='#11303d',pad=8);ub=self.update_banner.inner
        tk.Label(ub,text='⬆',bg='#11303d',fg=ACCENT,font=('Segoe UI',11,'bold')).pack(side='left',padx=(2,8))
        self.update_text=tk.Label(ub,text='',bg='#11303d',fg=FG,font=('Segoe UI',10),anchor='w');self.update_text.pack(side='left',fill='x',expand=True)
        RoundedButton(ub,icon='close',width=2,command=self.dismiss_update).pack(side='right',padx=(4,0))
        self.update_btn=RoundedButton(ub,text='Güncelle',icon='download',style='Accent.TButton',command=self.confirm_update);self.update_btn.pack(side='right')
        self.update_notes_btn=RoundedButton(ub,text='Neler yeni?',command=self.show_update_notes);self.update_notes_btn.pack(side='right',padx=(0,6))
        for i,weight in enumerate((3,3,3,4)):stats.grid_columnconfigure(i,weight=weight,uniform='stats')
        self.stat_speed=StatTile(stats,lambda v:ui_scale(self,v),'Toplam hız',color=ACCENT);self.stat_active=StatTile(stats,lambda v:ui_scale(self,v),'Aktif');self.stat_left=StatTile(stats,lambda v:ui_scale(self,v),'Kalan')
        for i,t in enumerate((self.stat_speed,self.stat_active,self.stat_left)):t.grid(row=0,column=i,sticky='ew',padx=(0,ui_scale(self,8)))
        self.speed_graph=tk.Canvas(stats,height=ui_scale(self,50),bg=BG,highlightthickness=0);self.speed_graph._tile=True;self.speed_graph.grid(row=0,column=3,sticky='ew');self.speed_graph.bind('<Configure>',lambda _:self.graph(self.speed_graph))
        row=tk.Frame(main,bg=BG);row.pack(fill='x',pady=(0,8));self.filter_buttons={};self.filter_names={'all':'Tümü','active':'Aktif','complete':'Bitenler'}
        for k,t in self.filter_names.items():
            btn=tk.Button(row,text=t,bg=BG,fg=MUTED,activebackground=CARD,activeforeground=FG,bd=0,highlightthickness=0,padx=11,pady=4,font=('Segoe UI',10),command=lambda k=k:self.navigate(k));btn.pack(side='left',padx=(0,2));self.filter_buttons[k]=btn;btn.configure(cursor='hand2');btn.bind('<Enter>',lambda e:e.widget.configure(bg='#21334a'));btn.bind('<Leave>',lambda e,k=k:e.widget.configure(bg=CARD if self.filter==k else BG))
        self.search=tk.StringVar();self.filter_buttons['all'].configure(bg=CARD,fg=ACCENT)
        # Kept for compatibility with code that updates a speed label.
        self.speed_label=self.label(row,'',size=9,color=MUTED);self.speed_label.pack(side='right')
        bottom=tk.Frame(main,bg=BG);bottom.pack(side='bottom',fill='x',pady=(8,0))
        self.toggle_btn=RoundedButton(bottom,text='Duraklat',icon='pause',command=self.toggle_selected);self.toggle_btn.pack(side='left')
        self.cancel_btn=RoundedButton(bottom,text='İptal',icon='stop',command=lambda:self.selected_action('cancel'),state='disabled');self.cancel_btn.pack(side='left',padx=4)
        RoundedButton(bottom,text='Klasör',icon='folder',command=self.open_default_folder).pack(side='left',padx=(0,4))
        self.clean_btn=RoundedButton(bottom,text='Temizle',icon='trash',command=self.confirm_clean);self.clean_btn.pack(side='left',padx=(0,4))
        tk.Label(bottom,textvariable=self.status,bg=BG,fg=MUTED,anchor='e',font=('Segoe UI',9)).pack(side='right',fill='x',expand=True)
        detail=tk.Frame(main,bg=BG);detail.pack(side='bottom',fill='x',pady=(6,0))
        self.blocks_label=tk.Label(detail,text='',bg=BG,fg=MUTED,font=('Segoe UI',8),anchor='w');self.blocks_label.pack(side='left')
        self.blocks=tk.Canvas(detail,height=ui_scale(self,8),highlightthickness=0,bg=BG);self.blocks.pack(side='left',fill='x',expand=True,padx=(8,0));self.blocks.bind('<Configure>',lambda _:self.show_detail())
        self.tree=CardList(main,lambda v:ui_scale(self,v),draw_icon,self.card_action,self.describe);self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',lambda _:self.show_detail());self.tree.bind('<Button-3>',self.right_click)
        ent.focus_set()

    def label(self,parent,text,size=10,bold=False,color=FG,bg=BG): return tk.Label(parent,text=text,font=('Segoe UI',size,'bold' if bold else 'normal'),fg=color,bg=bg,anchor='w')
    def navigate(self,key):
        self.filter=key
        self.style_filters();self.refresh(self.items,record=False)
    def style_filters(self):
        counts={'all':len(self.items),'active':sum(d.get('status')=='active' for d in self.items.values()),'complete':sum(d.get('status')=='complete' for d in self.items.values())}
        for k,b in self.filter_buttons.items():
            text=self.filter_names[k]+(f'  {counts[k]}' if counts[k] else '')
            b.configure(text=text,bg=CARD if k==self.filter else BG,fg=ACCENT if k==self.filter else MUTED)
    def describe(self,d):
        """Text for one card: name, status label, percent and a meta line."""
        total=int(d.get('totalLength',0));done=int(d.get('completedLength',0));speed=int(d.get('downloadSpeed',0));st=d.get('status','')
        pct=100*done/total if total else (100 if st=='complete' else 0)
        note=d.get('dsNote','')
        if d['gid'] in self.pending_actions:meta=ACTION_LABELS[self.pending_actions[d['gid']][0]]
        elif note and st in ('active','waiting'):meta=note  # video: fetching info, merging, installing tools
        elif st=='active':
            parts=[f'{human(done)} / {human(total) if total else "?"}',f'%{pct:.0f}',human(speed)+'/s']
            if total and speed:parts.append(duration((total-done)/speed)+' kaldı')
            conn=int(d.get('connections',0) or 0)
            if conn:parts.append(f'{conn} bağlantı')
            meta='  ·  '.join(parts)
        elif st=='complete':meta=human(total or done)+'  ·  '+self.folder_hint(d)
        elif st=='error':meta=d.get('errorMessage') or 'İndirme başarısız oldu.'
        elif st=='waiting':meta=f'Sırada  ·  {human(total)}' if total else 'Sırada, başlaması bekleniyor'
        else:meta=f'{human(done)} / {human(total) if total else "?"}  ·  %{pct:.0f}'
        return {'name':filename(d),'status':STATUS.get(st,st),'pct':pct,'meta':meta}
    def folder_hint(self,d):
        files=d.get('files') or [];raw=files[0].get('path','') if files else ''
        return str(Path(raw).parent) if raw else ''
    def card_action(self,gid,action):
        if action=='cancel':self.confirm_cancel(gid)
        elif action=='folder':self.open_item_folder(gid)
        else:self.request_action(action,gid)
    def open_item_folder(self,gid):
        d=self.items.get(gid,{});files=d.get('files') or [];raw=files[0].get('path','') if files else ''
        p=Path(raw) if raw else None
        try:
            if p and p.is_file() and os.name=='nt':subprocess.Popen(['explorer','/select,',str(p)]);return
            folder=p.parent if p and p.parent.is_dir() else Path(self.browser_folder)
            if os.name=='nt':os.startfile(str(folder))
            else:subprocess.Popen(['xdg-open',str(folder)])
        except Exception as e:self.status.set(str(e))
    def toggle_selected(self):
        sel=self.tree.selection()
        if sel:self.selected_action('resume' if self.items.get(sel[0],{}).get('status')=='paused' else 'pause')
    def right_click(self,event):
        gid=self.tree.identify_row(event.y)
        if gid:self.tree.selection_set(gid);self.show_context(event.x_root,event.y_root)
    def close_context(self):
        w=self._context;self._context=None
        if w is not None and w.winfo_exists():w.destroy()
    def show_context(self,x,y,tray=False):
        self.close_context();self.close_mini() if tray else None
        w=tk.Toplevel(self);self._context=w;w.withdraw();w.configure(bg='#284564');w.attributes('-topmost',True);self.frameless(w)
        menu_bg='#14243a';p=tk.Frame(w,bg=menu_bg);p.pack(fill='both',expand=True,padx=1,pady=1)
        def action(fn):self.close_context();fn()
        tk.Label(p,text='DS Downloader',bg=menu_bg,fg='#80b6ed',font=('Segoe UI',9,'bold'),anchor='w').pack(fill='x',padx=11,pady=(7,5))
        tk.Frame(p,bg='#2a4059',height=1).pack(fill='x',padx=8,pady=(0,3))
        items=[('Ana pencereyi aç',self.show_window),('Tümünü duraklat',lambda:self.bulk('pause')),('Tümünü sürdür',lambda:self.bulk('resume')),('İndirme klasörünü aç',self.open_default_folder)] if tray else [('Duraklat',lambda:self.selected_action('pause')),('Devam et',lambda:self.selected_action('resume')),('İptal et',lambda:self.selected_action('cancel')),('Listeden kaldır',lambda:self.selected_action('clear'))]
        if tray:items.append(('Çıkış',self.on_close))
        else:
            sel=self.tree.selection();gid=sel[0] if sel else None;st=self.items.get(gid,{}).get('status')
            rules={'Duraklat':'pause','Devam et':'resume','İptal et':'cancel','Listeden kaldır':'clear'}
            items=[(text,fn) for text,fn in items if text not in rules or (gid not in self.pending_actions and st in ACTION_STATES[rules[text]])]
            if any(d.get('status')=='removed' for d in self.items.values()):items.append(('İptal edilen kayıtları temizle',self.clear_cancelled))
        for text,fn in items:
            if text=='Çıkış':tk.Frame(p,bg='#2a4059',height=1).pack(fill='x',padx=8,pady=3)
            button=tk.Button(p,text=text,command=lambda fn=fn:action(fn),font=('Segoe UI',9),anchor='w',bg=menu_bg,fg=FG,activebackground='#23466a',activeforeground=FG,bd=0,highlightthickness=0,relief='flat',padx=10,pady=4,cursor='hand2')
            button.pack(fill='x',padx=3);button.bind('<Enter>',lambda e:e.widget.configure(bg='#23466a'));button.bind('<Leave>',lambda e:e.widget.configure(bg=menu_bg))
        tk.Frame(p,bg=menu_bg,height=4).pack(fill='x')
        w.update_idletasks();width=max(ui_scale(self,178),p.winfo_reqwidth()+2);height=p.winfo_reqheight()+2
        l,t,r,b=self.work_area();w.geometry(f'{width}x{height}+{max(l,min(x,r-width))}+{max(t,min(y-height,b-height))}');w.deiconify();w.lift();w.focus_force();w.bind('<Escape>',lambda e:self.close_context());w.bind('<FocusOut>',lambda e:w.after_idle(lambda:self.dismiss_if_outside(w,self.close_context)))
    def dismiss_if_outside(self,w,close):
        if not w.winfo_exists():return
        try:
            f=w.focus_displayof()
            if f is None or f.winfo_toplevel()!=w:close()
        except tk.TclError:pass
    def work_area(self):
        l,t,r,b=0,0,self.winfo_screenwidth(),self.winfo_screenheight()
        if os.name=='nt':
            try:
                from ctypes import wintypes
                rect=wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x0030,0,ctypes.byref(rect),0):l,t,r,b=rect.left,rect.top,rect.right,rect.bottom
            except Exception:pass
        return l,t,r,b
    def friendly_error(self, error):
        msg=str(error)
        if any(t in msg.lower() for t in ('timed out','timeout','zaman aşımı','zaman aşımına')):
            return 'İndirme motoru zamanında yanıt vermedi. İşlem gerçekleşmiş olabilir. Liste güncellendiğinde durumu kontrol edin.'
        return msg or 'İşlem tamamlanamadı. Günlük dosyasını kontrol edin.'

    def notify(self,title,message,kind='info',parent=None,confirm=None,delete_path=None,confirm_text='İndirmeyi iptal et'):
        # Mini panel errors stay inside the panel, rather than opening a white modal dialog.
        if parent is self.mini and self.mini is not None and confirm is None:
            self._mini_message=message;self._mini_message_until=time.monotonic()+8
            self.mini_notice.configure(text=message,fg='#ff9caa' if kind=='error' else ACCENT)
            self.mini_notice.pack(fill='x',before=self.mini_rows,pady=(0,4));self.mini_interaction()
            return
        if self.closing:return
        old=self._dialog
        if old is not None and old.winfo_exists():
            if getattr(old,'_confirm',False):self.status.set(message);return
            old.destroy()
        owner=parent or self
        w=tk.Toplevel(self);self._dialog=w;w._confirm=confirm is not None;w.withdraw();w.configure(bg=LINE);w.resizable(False,False)
        w.title(title);w.attributes('-topmost',True);self.frameless(w)
        p=tk.Frame(w,bg=BG);p.pack(fill='both',expand=True,padx=1,pady=1)
        body=tk.Frame(p,bg=BG);body.pack(fill='both',expand=True,padx=18,pady=16)
        accent={'error':'#ff8791','warning':'#f4cb7a'}.get(kind,ACCENT)
        self.label(body,'DS  /  '+('ONAY' if confirm else 'BİLDİRİM'),size=9,bold=True,color=accent).pack(anchor='w',pady=(0,8))
        self.label(body,title,size=14,bold=True).pack(anchor='w',pady=(0,8))
        tk.Label(body,text=message,fg=MUTED,bg=BG,font=('Segoe UI',10),justify='left',anchor='w',wraplength=ui_scale(self,340)).pack(fill='x',pady=(0,15))
        delete_file=tk.BooleanVar(master=w,value=False)
        if delete_path:
            tk.Checkbutton(body,text='Kısmi dosyayı da sil (kalıcı)',variable=delete_file,bg=BG,fg=FG,activebackground=BG,activeforeground=ACCENT,selectcolor=CARD,highlightthickness=0,bd=0,anchor='w',font=('Segoe UI',10),cursor='hand2').pack(fill='x',pady=(0,10))
        row=tk.Frame(body,bg=BG);row.pack(fill='x')
        def close(yes=False):
            chosen=delete_file.get()
            if self._dialog is w:self._dialog=None
            if w.winfo_exists():w.destroy()
            if yes and confirm:
                if delete_path:confirm(delete_path if chosen else None)
                else:confirm()
            if self.mini is not None:self.mini_interaction()
        if confirm:
            RoundedButton(row,text=confirm_text,style='Accent.TButton',command=lambda:close(True)).pack(side='right')
            RoundedButton(row,text='Vazgeç',command=close).pack(side='right',padx=(0,7))
        else:RoundedButton(row,text='Tamam',style='Accent.TButton',command=close).pack(side='right')
        w.protocol('WM_DELETE_WINDOW',close);w.bind('<Escape>',lambda e:close())
        w.update_idletasks();width=ui_scale(self,390);height=body.winfo_reqheight()+34
        l,t,r,b=self.work_area()
        if owner.winfo_ismapped():x=owner.winfo_rootx()+(owner.winfo_width()-width)//2;y=owner.winfo_rooty()+(owner.winfo_height()-height)//2
        else:x=r-width-18;y=b-height-18
        x=max(l,min(x,r-width));y=max(t,min(y,b-height));w.geometry(f'{width}x{height}{x:+d}{y:+d}');w.deiconify();w.lift()
        if confirm:w.focus_force();w.grab_set()

    def request_action(self,action,gid,source='main',delete_path=None):
        if not self.ready or self.closing or gid in self.pending_actions:return False
        d=self.items.get(gid,{})
        if d.get('status') not in ACTION_STATES[action]:
            self.status.set('İşlem bu durumda kullanılamıyor.');return False
        self.pending_actions[gid]=(action,source)
        self.commands.put(('action',action,gid,delete_path) if delete_path else ('action',action,gid));self.status.set(ACTION_LABELS[action]);self.show_detail();self.update_mini();return True

    def close_settings(self):
        w=getattr(self,'_settings_window',None)
        self._settings_window=None
        if w is not None and w.winfo_exists():w.destroy()

    def preferences(self):
        existing=getattr(self,'_settings_window',None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify();existing.lift();existing.focus_force();return
        # Build while withdrawn, then show once. Avoid mapping a half-built
        # transient and changing its window style after it is visible.
        self.close_context();self.close_mini()
        w=tk.Toplevel(self);w.withdraw();self._settings_window=w;w.title('Ayarlar');w.configure(bg=LINE);w.resizable(False,False)
        self.frameless(w);w.transient(self);w.protocol('WM_DELETE_WINDOW',self.close_settings);w.bind('<Escape>',lambda e:self.close_settings())
        p=tk.Frame(w,bg=BG);p.pack(fill='both',expand=True,padx=1,pady=1)
        body=tk.Frame(p,bg=BG);body.pack(fill='both',expand=True,padx=14,pady=14)
        head=tk.Frame(body,bg=BG);head.pack(fill='x',pady=(0,9));title=self.label(head,'Ayarlar',size=14,bold=True,color=ACCENT);title.pack(side='left');self.drag(head,w);self.drag(title,w);RoundedButton(head,icon='close',command=self.close_settings).pack(side='right')
        self.label(body,'Kayıt klasörü',bold=True).pack(anchor='w');row=tk.Frame(body,bg=BG);row.pack(fill='x',pady=(4,10));ttk.Entry(row,textvariable=self.folder).pack(side='left',fill='x',expand=True);RoundedButton(row,text='Seç',command=self.browse).pack(side='left',padx=(5,0))
        row=tk.Frame(body,bg=BG);row.pack(fill='x',pady=(0,12));self.label(row,'Paralel bağlantı').pack(side='left');ttk.Spinbox(row,from_=1,to=16,textvariable=self.count,width=5,state='readonly').pack(side='right')
        self.label(body,'Tarayıcı eklentisi',bold=True).pack(anchor='w');row=tk.Frame(body,bg=BG);row.pack(fill='x',pady=5)
        for b,t in [('chrome','Chrome'),('edge','Edge')]:RoundedButton(row,text=t+' ile bağlan',command=lambda b=b:self.connect_browser(b,w)).pack(side='left',padx=(0,5))
        tk.Label(body,text='Tarayıcıyı seçin. Uzantılar sayfası açılır, klasör yolu kopyalanır ve adım adım kurulum gösterilir.',font=('Segoe UI',9),fg=MUTED,bg=BG,justify='left',anchor='w',wraplength=ui_scale(self,390)).pack(fill='x',pady=(3,8))
        RoundedButton(body,text='Eklenti klasörünü aç',command=lambda:os.startfile(str(integration.ROOT/'extension')) if os.name=='nt' else None).pack(anchor='w',pady=4)
        self.label(body,'Güncellemeler',bold=True).pack(anchor='w',pady=(10,0));row=tk.Frame(body,bg=BG);row.pack(fill='x',pady=(4,4))
        tk.Checkbutton(row,text='Yeni sürümleri otomatik denetle',variable=self.auto_update,bg=BG,fg=FG,activebackground=BG,activeforeground=ACCENT,selectcolor=CARD,highlightthickness=0,bd=0,anchor='w',font=('Segoe UI',10),cursor='hand2').pack(side='left')
        RoundedButton(row,text='Şimdi denetle',command=lambda:self.check_updates(manual=True)).pack(side='right')
        tk.Label(body,text=f'Yüklü sürüm: {VERSION}. Güncelleme GitHub sürümlerinden indirilir; ayarların, geçmişin ve yarım kalan indirmelerin korunur.',font=('Segoe UI',9),fg=MUTED,bg=BG,justify='left',anchor='w',wraplength=ui_scale(self,390)).pack(fill='x',pady=(2,10))
        self.label(body,'Tanılama',bold=True).pack(anchor='w',pady=(10,0))
        row=tk.Frame(body,bg=BG);row.pack(fill='x',pady=(4,2))
        tk.Checkbutton(row,text='Gelişmiş tanılama (sorun giderme kayıtları)',variable=self.diagnostics,bg=BG,fg=FG,activebackground=BG,activeforeground=ACCENT,selectcolor=CARD,highlightthickness=0,bd=0,anchor='w',font=('Segoe UI',10),cursor='hand2').pack(side='left')
        RoundedButton(row,text='Kayıt klasörü',command=self.open_diagnostics_folder).pack(side='right')
        RoundedButton(row,text='Video araçlarını güncelle',command=self.update_video_tools).pack(side='right',padx=(0,4))
        ver=' · '.join(f'{k}: {v}' for k,v in (self.videos.versions().items() if getattr(self,'videos',None) else [('video araçları','—')]))
        tk.Label(body,text=f'İndirme motorları → {ver}. Kayıtlarda oturum bilgileri (çerez, kimlik) saklanmaz.',font=('Segoe UI',9),fg=MUTED,bg=BG,justify='left',anchor='w',wraplength=ui_scale(self,390)).pack(fill='x',pady=(2,8))
        RoundedButton(body,text='Kaydet',style='Accent.TButton',command=lambda:(self.save_settings(),self.close_settings())).pack(side='bottom',anchor='e')
        w.update_idletasks();width=ui_scale(self,440);height=max(ui_scale(self,300),p.winfo_reqheight()+2)
        l,t,r,b=self.work_area();x=self.winfo_rootx()+(self.winfo_width()-width)//2;y=self.winfo_rooty()+(self.winfo_height()-height)//2
        w.geometry(f'{width}x{height}{max(l,min(x,r-width)):+d}{max(t,min(y,b-height)):+d}');w.deiconify();w.lift();w.focus_force()

    @staticmethod
    def browser_instructions(browser):
        name='Chrome' if browser=='chrome' else 'Edge'
        location='sağ üst köşedeki' if browser=='chrome' else 'sol menüdeki (dar ekranda menüyü açın)'
        return (f'1. {name} adres çubuğuna {browser}://extensions yazın ve Enter’a basın. Bu sayfa otomatik açılır.\n'
                f'2. {location} Geliştirici modu anahtarını açın.\n'
                '3. Paketlenmemiş öğe yükle (Load unpacked) düğmesine basın.\n'
                '4. Açılan Windows klasör seçicisinde Ctrl+V yapın; Klasör Seç’e basın. Eklenti klasörü panoya kopyalandı. Adres çubuğuna yapıştırmayın.\n'
                '5. Eklenti zaten yüklüyse yeniden yüklemek yerine Yenile düğmesine basın ve açık web sayfalarını yenileyin.\n'
                '6. Tarayıcının uzantılar menüsünden DS Download Capture’ı açın, sabitleyin ve Test’e basın. Otomatik yakalamayı açın.')
    def connect_browser(self,b,parent=None):
        try:
            integration.register();self.clipboard_clear();self.clipboard_append(str(integration.ROOT/'extension'));integration.open_extensions(b)
            self.notify(('Chrome' if b=='chrome' else 'Edge')+' • Eklenti kurulumu',self.browser_instructions(b),parent=parent or self)
        except Exception as e:self.notify('Tarayıcı',self.friendly_error(e),'error',parent=parent or self)
    def save_settings(self):
        try:
            self.sync_settings();DATA.mkdir(parents=True,exist_ok=True);atomic_json(DATA/'settings-v3.json',{'folder':self.browser_folder,'count':self.browser_count,'auto_update':bool(self.auto_update.get()),'diagnostics':bool(self.diagnostics.get())});self.status.set('Ayarlar kaydedildi.')
        except Exception as e: self.status.set(str(e))
    def bulk(self,action,source='main'):
        if not self.ready or self.closing:return
        allowed=('active','waiting') if action=='pause' else ('paused',)
        for gid,d in list(self.items.items()):
            if d.get('status') in allowed:self.request_action(action,gid,source)
    def show_window(self):
        self.close_mini();self.close_context();self.hidden=False;self._minimized_to_taskbar=False
        if not SAFE_MODE and not self.overrideredirect():
            self.withdraw();self.frameless(self)
        self.deiconify();self.state('normal');self.lift();self.focus_force()
    def tray_fallback(self):
        if not self.tray_ready and self.hidden:self.show_window()
    def on_map(self,event):
        if event.widget is self and self._minimized_to_taskbar:self.after(150,self.restore_after_minimize)
    def restore_after_minimize(self):
        if self._minimized_to_taskbar and self.state()=='normal':
            self._minimized_to_taskbar=False;self.hidden=False
            if not SAFE_MODE:
                self.withdraw();self.frameless(self);self.deiconify();self.lift()
                # Some window managers deliver a late iconic state during remapping.
                self.after(150,self.ensure_restored_window)
    def ensure_restored_window(self):
        if not self.hidden and not self._minimized_to_taskbar and not self.closing and self.state()=='iconic':
            self.deiconify();self.state('normal');self.lift()
    def minimize_window(self):
        # A standard Tk top-level must be restored before using iconify;
        # override-redirect windows cannot be minimized to the taskbar directly.
        self.close_settings();self.close_mini();self.close_context();self.hidden=False
        self._minimized_to_taskbar=False
        self.withdraw();self.overrideredirect(False);self.deiconify()
        self.iconify();self._minimized_to_taskbar=True
    def hide_window(self):
        if SAFE_MODE:self.minimize_window();return
        self.close_settings();self.close_mini();self.close_context()
        if self.tray_ready:
            self._minimized_to_taskbar=False;self.hidden=True;self.withdraw()
        else:self.minimize_window()
    def close_mini(self):
        for attr in ('_mini_timer','_mini_anim','_mini_focus_timer'):
            timer=getattr(self,attr,None)
            if timer is not None:
                try:self.after_cancel(timer)
                except tk.TclError:pass
                setattr(self,attr,None)
        w=self.mini;self.mini=None;self.mini_rows=None;self._mini_key=None;self._mini_message_until=0
        if w is not None and w.winfo_exists():w.destroy()
    def mini_timeout(self):
        if self._mini_timer is not None:self.after_cancel(self._mini_timer)
        self._mini_timer=self.after(5000,self.slide_mini) if self._mini_auto else None
    def slide_mini(self):
        self._mini_timer=None;w=self.mini
        if w is None:return
        if (self._dialog is not None and getattr(self._dialog,'_confirm',False)) or any(source=='mini' for _,source in self.pending_actions.values()) or self._mini_message_until>time.monotonic():
            self.mini_timeout();return
        x,y=w.winfo_x(),w.winfo_y();height=w.winfo_height();width=w.winfo_width()
        def step(i):
            if self.mini is not w:return
            if i>=10:self.close_mini();return
            w.geometry(f'{width}x{height}{x:+d}{y+int(height*(i/10)**2):+d}')
            self._mini_anim=self.after(20,lambda:step(i+1))
        step(1)
    def mini_interaction(self,event=None):
        if self._mini_anim is not None:
            self.after_cancel(self._mini_anim);self._mini_anim=None
            if self.mini:self.mini.geometry(self._mini_geometry)
        self.mini_timeout()
    def show_mini(self,auto=False):
        if self.closing or SAFE_MODE:return
        self.close_context()
        if self.mini is not None:
            if not auto:self.close_mini();return
            self._mini_auto=True;self.update_mini();self.mini_interaction();return
        w=tk.Toplevel(self);self.mini=w;w.withdraw();w.configure(bg=LINE);w.resizable(False,False);w.attributes('-topmost',True);self.frameless(w)
        self._mini_auto=auto;w.bind('<Escape>',lambda _:self.close_mini())
        p=tk.Frame(w,bg=BG);p.pack(fill='both',expand=True,padx=1,pady=1)
        body=tk.Frame(p,bg=BG);body.pack(fill='both',expand=True,padx=10,pady=9)
        head=tk.Frame(body,bg=BG);head.pack(fill='x')
        if getattr(self,'logo_small',None):tk.Label(head,image=self.logo_small,bg=BG).pack(side='left',padx=(0,6))
        self.label(head,'DS Downloader',size=10,bold=True).pack(side='left')
        self._mini_buttons={}
        for icon,fn in [('power',self.on_close),('play',lambda:self.bulk('resume','mini')),('pause',lambda:self.bulk('pause','mini'))]:
            btn=RoundedButton(head,icon=icon,command=fn,width=2);btn.pack(side='right',padx=1);self._mini_buttons[icon]=btn
        self.mini_speed=self.label(body,'0 B/s',size=20,bold=True,color=ACCENT);self.mini_speed.pack(anchor='w',pady=(8,0));self.mini_count=self.label(body,'',size=9,color=MUTED);self.mini_count.pack(anchor='w')
        self.mini_graph=tk.Canvas(body,height=ui_scale(self,58),bg=BG,highlightthickness=0);self.mini_graph._tile=True;self.mini_graph.pack(fill='x',pady=(8,8));self.mini_graph.bind('<Configure>',lambda _:self.graph(self.mini_graph))
        row=tk.Frame(body,bg=BG);row.pack(fill='x',side='bottom',pady=(8,0));RoundedButton(row,text='İndirmeler',icon='window',command=self.show_window).pack(side='left');RoundedButton(row,icon='folder',command=self.open_default_folder).pack(side='right')
        self.mini_notice=tk.Label(body,text='',fg=ACCENT,bg=BG,font=('Segoe UI',9),justify='left',wraplength=ui_scale(self,220),anchor='w');self.mini_rows=tk.Frame(body,bg=BG);self.mini_rows.pack(fill='both',expand=True)
        self.update_mini();w.update_idletasks();l,t,r,b=self.work_area();width=ui_scale(self,256);height=max(ui_scale(self,282),body.winfo_reqheight()+20);height=min(height,b-t-20)
        self._mini_geometry=f'{width}x{height}{max(l,r-width-8):+d}{max(t,b-height-8):+d}';w.geometry(self._mini_geometry);w.deiconify();w.lift()
        # Do not steal focus from browser on automatic notifications. Manual click gets focus.
        if not auto:w.focus_force()
        def interaction(e):
            if self.mini is w:self.mini_interaction(e)
        w.bind('<ButtonPress-1>',interaction,add='+');w.bind('<MouseWheel>',interaction,add='+');w.bind('<KeyPress>',interaction,add='+')
        w.bind('<FocusOut>',lambda e:w.after_idle(lambda:self.dismiss_if_outside(w,self.close_mini)) if not self._mini_auto and not (self._dialog is not None and getattr(self._dialog,'_confirm',False)) else None)
        # An outside mouse press dismisses even an auto-opened non-focused window.
        if os.name=='nt':
            def monitor():
                if self.mini is not w:return
                if self._dialog is not None and getattr(self._dialog,'_confirm',False):
                    self._mini_focus_timer=self.after(80,monitor);return
                try:
                    down=bool(ctypes.windll.user32.GetAsyncKeyState(1)&0x8000 or ctypes.windll.user32.GetAsyncKeyState(2)&0x8000)
                    px,py=w.winfo_pointerxy();inside=w.winfo_rootx()<=px<w.winfo_rootx()+w.winfo_width() and w.winfo_rooty()<=py<w.winfo_rooty()+w.winfo_height()
                    if down and not inside:self.close_mini();return
                except Exception:pass
                self._mini_focus_timer=self.after(80,monitor)
            self._mini_focus_timer=self.after(250,monitor)
        self.mini_timeout()
    def update_mini(self):
        if self.mini_rows is None:return
        for icon,action in [('play','resume'),('pause','pause')]:
            self._mini_buttons[icon].configure(state='normal' if self.ready and any(g not in self.pending_actions and d.get('status') in ACTION_STATES[action] for g,d in self.items.items()) else 'disabled')
        pending=[ACTION_LABELS[a] for a,source in self.pending_actions.values() if source=='mini']
        if self._mini_message_until>time.monotonic():
            self.mini_notice.configure(text=self._mini_message,fg='#ff9caa');self.mini_notice.pack(fill='x',before=self.mini_rows,pady=(0,4))
        elif pending:
            self.mini_notice.configure(text=pending[0],fg=ACCENT);self.mini_notice.pack(fill='x',before=self.mini_rows,pady=(0,4))
        else:self.mini_notice.pack_forget()
        active=[d for d in self.items.values() if d.get('status') in ('active','waiting','paused')];active.sort(key=lambda d: d['status']!='active');speed=sum(int(d.get('downloadSpeed',0)) for d in active);self.mini_speed.configure(text=human(speed)+'/s');self.mini_count.configure(text=f"{sum(d['status']=='active' for d in active)} aktif · {len(active)} iş");self.graph(self.mini_graph)
        if self._mini_auto:
            recent=[self.items[g] for g in reversed(self._recent_browser) if g in self.items and self.items[g].get('status')!='removed']
            recent_ids={d['gid'] for d in recent};active=recent+[d for d in active if d['gid'] not in recent_ids]
        key=tuple((d['gid'],d['status']) for d in active[:2])+(len(active),)
        if getattr(self,'_mini_key',None)!=key:
            self._mini_key=key;self._mini_widgets={}
            for child in self.mini_rows.winfo_children():child.destroy()
            if not active:
                empty=RoundedPanel(self.mini_rows,lambda v:ui_scale(self,v),pad=12);empty.pack(fill='x')
                tk.Label(empty.inner,text='Aktif indirme yok',bg=CARD,fg=FG,font=('Segoe UI',10,'bold')).pack(anchor='w')
                tk.Label(empty.inner,text='Tarayıcıdan indirdiğin dosyalar burada görünür.',bg=CARD,fg=MUTED,font=('Segoe UI',9),wraplength=ui_scale(self,200),justify='left').pack(anchor='w')
            from tkinter.font import Font
            name_font=Font(family='Segoe UI',size=10,weight='bold')
            for d in active[:2]:
                card=RoundedPanel(self.mini_rows,lambda v:ui_scale(self,v));card.pack(fill='x',pady=(0,6));inner=card.inner
                row=tk.Frame(inner,bg=CARD);row.pack(fill='x');name=filename(d);st=d['status']
                badge(row,lambda v:ui_scale(self,v),name).pack(side='left',padx=(0,7))
                cancel=RoundedButton(row,icon='stop',width=2,command=lambda gid=d['gid']:self.confirm_cancel(gid,'mini'),state='normal' if st in ACTION_STATES['cancel'] else 'disabled');cancel.pack(side='right')
                btn=RoundedButton(row,icon='check' if st=='complete' else 'stop' if st in ('error','removed') else 'play' if st=='paused' else 'pause',width=2,state='disabled' if st not in ('active','paused','waiting') else 'normal',command=lambda gid=d['gid'],a='resume' if st=='paused' else 'pause':self.request_action(a,gid,'mini'));btn.pack(side='right')
                tk.Label(row,text=fit(name_font,name,ui_scale(self,118)),bg=CARD,fg=FG,font=name_font,anchor='w').pack(side='left',fill='x',expand=True)
                bar=ProgressBar(inner,height=ui_scale(self,4));bar.pack(fill='x',pady=(7,4))
                lbl=tk.Label(inner,text='',bg=CARD,fg=MUTED,font=('Segoe UI',9),anchor='w');lbl.pack(anchor='w');self._mini_widgets[d['gid']]=(bar,lbl,btn,cancel)
            if len(active)>2:self.label(self.mini_rows,f'+{len(active)-2} diğer indirme',size=9,color=MUTED).pack(anchor='w')
            # Size rounded cards now so the panel height below is correct.
            self.mini_rows.update_idletasks()
            for child in self.mini_rows.winfo_children():
                if isinstance(child,RoundedPanel):child._fit()
        for d in active[:2]:
            bar,lbl,btn,cancel=self._mini_widgets[d['gid']];cancel.configure(state='normal' if self.ready and d['gid'] not in self.pending_actions and d['status'] in ACTION_STATES['cancel'] else 'disabled');btn.configure(state='normal' if self.ready and d['gid'] not in self.pending_actions and d['status'] in ('active','waiting','paused') else 'disabled');total=int(d.get('totalLength',0));done=int(d.get('completedLength',0));sp=int(d.get('downloadSpeed',0));pct=100*done/total if total else 0
            bar['value']=pct;bar.set_color(STATUS_COLORS.get(d['status'],ACCENT));left=duration((total-done)/sp) if total and sp else '';lbl.configure(text=f'%{pct:.0f}  ·  {human(sp)}/s'+(f'  ·  {left}' if left else '') if d['status']=='active' else f'%{pct:.0f}  ·  {STATUS.get(d["status"],d["status"])}')
            if d['gid'] in self.pending_actions:lbl.configure(text=ACTION_LABELS[self.pending_actions[d['gid']][0]],fg=ACCENT)
            else:lbl.configure(fg=MUTED)
        # Keep the bottom anchored when an inline notice or a new row changes height.
        if self.mini and self.mini.winfo_ismapped() and self._mini_anim is None:
            self.mini.update_idletasks();l,t,r,b=self.work_area();width=ui_scale(self,256);height=min(b-t-20,max(ui_scale(self,282),self.mini.winfo_reqheight()))
            geometry=f'{width}x{height}{max(l,r-width-8):+d}{max(t,b-height-8):+d}'
            if geometry!=self._mini_geometry:self._mini_geometry=geometry;self.mini.geometry(geometry)
    # ---- updates -------------------------------------------------------------
    def scheduled_update_check(self):
        if self.closing:return
        if self.auto_update.get():self.check_updates()
        self._update_timer=self.after(6*3600*1000,self.scheduled_update_check)
    def check_updates(self,manual=False):
        if self.update_busy or self.closing:return
        if manual:self.status.set('Güncellemeler denetleniyor…')
        def run():
            try:rel=updater.check();self.events.put(('update_found',(rel,manual)))
            except Exception as e:
                LOG.info('Update check failed: %s',e)
                if manual:self.events.put(('update_found',(None,str(e) or 'Bağlantı kurulamadı.')))
        threading.Thread(target=run,daemon=True,name='update-check').start()
    def update_message(self,rel):
        return f'DS Downloader {rel.label} hazır'+(' (beta)' if rel.prerelease else '')+f'  ·  yüklü sürüm {SHORT_VERSION}'
    def on_update_found(self,rel,manual):
        if rel is None:
            if manual is True:self.status.set('');self.notify('Güncellemeler',f'En güncel sürümü kullanıyorsun ({VERSION}).')
            elif manual:self.status.set('');self.notify('Güncellemeler','Güncellemeler denetlenemedi. İnternet bağlantını kontrol edip tekrar dene.\n\n'+str(manual),'error')
            return
        self.update_release=rel;self.update_text.configure(text=self.update_message(rel))
        if not self.update_banner.winfo_ismapped():self.update_banner.pack(fill='x',pady=(0,10),before=self._stats_frame)
        if manual:self.status.set('');self.show_window();self.show_update_notes()
        elif self.tray_ready and self._update_notified!=rel.version:
            self._update_notified=rel.version
            try:self._balloon=('update',);self.tray.notify(f'DS Downloader {rel.label} hazır','Güncellemek için tıkla.')
            except Exception:pass
    def finished_items(self):
        return [gid for gid,d in self.items.items() if d.get('status') in ('complete','error','removed') and gid not in self.pending_actions]
    def confirm_clean(self):
        gids=self.finished_items()
        if not gids:self.notify('Temizle','Listede temizlenecek kayıt yok. Biten, hata veren ve iptal edilen indirmeler burada temizlenir.');return
        done=sum(self.items[g].get('status')=='complete' for g in gids);other=len(gids)-done
        parts=[f'{done} tamamlanan' if done else '',f'{other} hatalı veya iptal edilen' if other else '']
        self.notify('Liste temizlensin mi?',' ve '.join(x for x in parts if x)+' kayıt listeden kaldırılacak.\n\nİndirilen dosyalar silinmez; devam eden indirmelere dokunulmaz.',confirm=lambda:self.clean(gids),confirm_text='Temizle')
    def clean(self,gids):
        if not gids or not self.ready:return
        self.commands.put(('clear_finished',tuple(gids)));self.status.set(f'{len(gids)} kayıt temizleniyor…')
    def balloon_clicked(self):
        target,self._balloon=self._balloon,None
        if not target:return
        if target[0]=='file':self.open_item_folder(target[1])
        elif target[0]=='update':self.show_window();self.show_update_notes()
    def dismiss_update(self):
        if not self.update_busy:self.update_banner.pack_forget()
    def show_update_notes(self):
        rel=self.update_release
        if not rel:return
        notes=rel.notes or 'Bu sürüm için not yazılmamış.'
        notes=notes if len(notes)<900 else notes[:900].rsplit('\n',1)[0]+'\n…'
        self.notify(f'DS Downloader {rel.label}',notes+'\n\nGüncelleme sırasında uygulama kapanır, yeni sürüm kurulur ve kendiliğinden açılır. Yarım kalan indirmeler kaldığı yerden devam eder.',confirm=self.start_update,confirm_text='Şimdi güncelle')
    def confirm_update(self):
        if self.update_busy or not self.update_release:return
        active=sum(d.get('status') in ('active','waiting') for d in self.items.values())
        msg=('Uygulama kapanacak ve yeni sürüm kurulacak; kurulum birkaç dakika sürebilir.\n\n'
             +(f'{active} indirme şu an sürüyor. Oturum kaydedilir ve güncellemeden sonra kaldığı yerden devam eder.' if active else 'Ayarların ve geçmişin korunur.'))
        self.notify(f'DS Downloader {self.update_release.label} kurulsun mu?',msg,'warning' if active else 'info',confirm=self.start_update,confirm_text='Güncelle')
    def start_update(self):
        rel=self.update_release
        if self.update_busy or not rel:return
        if not updater.can_install():self.notify('Güncelleme','Otomatik kurulum yalnızca Windows üzerinde çalışır.','error');return
        self.update_busy=True;self.update_btn.configure(state='disabled',text='İndiriliyor…');self.update_text.configure(text='Güncelleme indiriliyor…')
        if not self.update_banner.winfo_ismapped():self.update_banner.pack(fill='x',pady=(0,10),before=self._stats_frame)
        def run():
            try:
                updater.cleanup()
                last=[-5]
                def progress(pct):
                    if pct-last[0]>=2 or pct>=100:last[0]=pct;self.events.put(('update_progress',pct))
                zip_path=updater.download(rel,progress=progress);src=updater.extract(zip_path)
                self.events.put(('update_ready',updater.prepare_install(src,os.getpid())))
            except Exception as e:
                LOG.exception('Update failed');self.events.put(('update_failed',str(e) if isinstance(e,updater.UpdateError) else 'Güncelleme indirilemedi. İnternet bağlantını kontrol edip tekrar dene.'))
        threading.Thread(target=run,daemon=True,name='update-download').start()
    def install_update(self,script):
        try:updater.launch(script)
        except Exception as e:
            self.update_busy=False;self.update_btn.configure(state='normal',text='Güncelle');self.notify('Güncelleme',str(e),'error');return
        LOG.info('Update installer started: %s',script);self.update_text.configure(text='Kurulum başlatıldı; uygulama kapanıyor…');self.on_close()
    def update_video_tools(self):
        v=getattr(self,'videos',None)
        if v is None:self.notify('Video araçları','Video motoru henüz hazır değil, birkaç saniye sonra tekrar deneyin.');return
        if os.name!='nt':self.notify('Video araçları','Bu sistemde yt-dlp PATH üzerinden kullanılır; buradan güncellenmez.');return
        self.status.set('Video araçları denetleniyor…')
        v.tools.update_ytdlp_async(force=True,done=lambda updated,note:self.events.put(('tools_update',(updated,note))))
    def open_diagnostics_folder(self):
        from video import LOGS
        try:
            LOGS.mkdir(parents=True,exist_ok=True)
            if os.name=='nt':os.startfile(str(LOGS))
            else:subprocess.Popen(['xdg-open',str(LOGS)])
        except Exception as e:self.status.set(str(e))
    def open_default_folder(self):
        try:
            p=Path(self.browser_folder);p.mkdir(parents=True,exist_ok=True)
            if os.name=='nt':os.startfile(str(p))
            else:subprocess.Popen(['xdg-open',str(p)])
        except Exception as e:self.status.set(str(e))
    def init_tray(self):
        if os.name!='nt' or SAFE_MODE:return
        def run_tray():
            try:
                import pystray
                from PIL import Image
                def cb(action):return lambda *_:self.events.put(('tray',action))
                def setup(icon):
                    try:
                        icon.visible=True;self.events.put(('tray_ready',None));LOG.info('Tray ready')
                    except Exception:
                        LOG.exception('Tray setup failed');self.events.put(('tray_failed',None))
                        icon.stop()
                menu=pystray.Menu(pystray.MenuItem('Hızlı görünüm',cb('mini'),default=True),pystray.MenuItem('Tüm indirmeler',cb('show')),pystray.MenuItem('Tümünü duraklat',cb('pause')),pystray.MenuItem('Tümünü sürdür',cb('resume')),pystray.MenuItem('İndirme klasörünü aç',cb('folder')),pystray.Menu.SEPARATOR,pystray.MenuItem('Çıkış',cb('exit')))
                # pystray 0.19.5 Windows backend hook; callbacks never call Tk from worker.
                owner=self
                class TrayIcon(pystray.Icon):
                    def _on_notify(icon,wparam,lparam):
                        code=int(lparam)&0xffff
                        if code==0x203:
                            icon._skip_up=True;owner.events.put(('tray','double'))
                        elif code==0x202:
                            if getattr(icon,'_skip_up',False):icon._skip_up=False
                            else:owner.events.put(('tray','click'))
                        elif code==0x205:owner.events.put(('tray','context'))
                        elif code==0x405:owner.events.put(('tray','balloon'))  # NIN_BALLOONUSERCLICK
                        else:super()._on_notify(wparam,lparam)
                self.tray=TrayIcon('DSDownloader',Image.open(RESOURCE/'assets/lightning.png'),'DS Downloader',menu)
                # The Windows backend supports running its own message loop in a worker.
                self.tray.run(setup=setup)
            except Exception:
                LOG.exception('Tray failed');self.events.put(('tray_failed',None))
        threading.Thread(target=run_tray,daemon=True,name='system-tray').start()

    def cancel_tray_click(self):
        if self._click_timer is not None:self.after_cancel(self._click_timer);self._click_timer=None
    def tray_click(self):
        if self._click_timer is not None:
            self.cancel_tray_click();self.show_window();return
        delay=500
        if os.name=='nt':
            try:delay=ctypes.windll.user32.GetDoubleClickTime()
            except Exception:pass
        def single():self._click_timer=None;self.show_mini()
        self._click_timer=self.after(delay,single)

    def paste(self):
        try: self.url.set(self.clipboard_get().strip())
        except tk.TclError: pass

    def browse(self):
        parent=getattr(self,'_settings_window',None) or self
        p=filedialog.askdirectory(parent=parent,initialdir=self.folder.get());
        if p: self.folder.set(p)

    def add(self):
        if not self.ready or self.closing: return
        try:
            url=self.url.get().strip(); count=self.count.get(); folder=self.folder.get().strip()
            if not folder or not url: raise ValueError('Bağlantı ve kayıt klasörü gerekli.')
            valid_url(url)
            # Video pages (YouTube etc.) and stream playlists go to yt-dlp, files to aria2.
            self.commands.put(('video',url,folder,'best') if is_video_page(url) else ('add',url,folder,count))
        except Exception as e: self.notify('İndirme',self.friendly_error(e),'error')

    def selected_action(self,action):
        if not self.ready or self.closing: return
        selected=self.tree.selection()
        if not selected: return
        gid=selected[0]; d=self.items.get(gid,{})
        if gid in self.pending_actions or d.get('status') not in ACTION_STATES[action]:return
        if action=='cancel':
            self.confirm_cancel(gid);return
        self.request_action(action,gid)

    def clear_cancelled(self):
        # Historical records only; no disk cleanup without a specific live job.
        for gid,d in list(self.items.items()):
            if d.get('status')=='removed':self.request_action('clear',gid)
    def confirm_cancel(self,gid,source='main'):
        d=self.items.get(gid,{})
        if not self.ready or self.closing or gid in self.pending_actions or d.get('status') not in ACTION_STATES['cancel']:return
        files=d.get('files') or []
        raw=files[0].get('path','') if len(files)==1 else ''
        path=raw if raw and Path(raw).is_absolute() else None
        parent=self.mini if source=='mini' else None
        if parent:self.mini_interaction()
        self.notify('İndirme iptal edilsin mi?',filename(d)+'\n\nİş listeden kaldırılır. Varsayılan olarak kısmi dosya saklanır.' if path else filename(d)+'\n\nDosya konumu henüz doğrulanamadı; yalnızca indirme iptal edilir.','warning',parent=parent,confirm=lambda delete=None:self.request_action('cancel',gid,source,delete),delete_path=path)

    def worker(self):
        try: self.engine.start(); history=History(); marker=Marker(); self.videos=videos=VideoManager(); videos.diagnostics=self._diag; LOG.info('Engine ready'); self.events.put(('ready',None))
        except Exception as e: LOG.exception('Engine startup failed'); self.engine.close(); self.events.put(('fatal',str(e))); return
        last=0
        try:
            while True:
                try: cmd=self.commands.get(timeout=.25)
                except queue.Empty: cmd=None
                action_result=None
                if cmd:
                    if cmd[0]=='close': break
                    try:
                        if cmd[0]=='add': self.engine.add(*cmd[1:]); self.events.put(('added',cmd[1]))
                        elif cmd[0]=='video': videos.add(cmd[1],cmd[2],cmd[3]); self.events.put(('added',cmd[1]))
                        elif cmd[0]=='clear_finished':
                            # Only finished rows; files on disk stay. Each id is re-checked here.
                            states={**self.engine.snapshot(),**videos.snapshot()}
                            for gid in cmd[1]:
                                status=states.get(gid,{}).get('status')
                                if status not in (None,'complete','error','removed'):continue
                                if videos.owns(gid):videos.forget(gid)
                                else:
                                    try:self.engine.forget_result(gid)
                                    except Exception:pass
                                history.remove(gid)
                            self.events.put(('cleaned',len(cmd[1])))
                        elif cmd[0]=='action':
                            action,gid=cmd[1:3];delete_path=cmd[3] if len(cmd)>3 else None
                            if videos.owns(gid):
                                # Video jobs (yt-dlp) have their own manager; same actions, same states.
                                videos.action(action,gid,delete_path)
                                if action in ('cancel','clear'):videos.forget(gid);history.remove(gid)
                            elif action=='clear':
                                # A persisted history row may no longer exist in aria2.
                                self.engine.forget_result(gid)
                                history.remove(gid)
                            else:
                                if action=='cancel' and delete_path:
                                    self.engine.cancel_with_cleanup(gid,delete_path)
                                else:self.engine.action(action,gid)
                                if action in ('resume','cancel'): history.unstage(gid)
                                if action=='cancel':
                                    self.engine.wait_status(gid,('removed',));self.engine.forget_result(gid);history.remove(gid)
                            action_result=(gid,action,None)
                    except DuplicateDownload as e: self.events.put(('duplicate',str(e)))
                    except Exception as e:
                        LOG.exception('Worker command failed')
                        if cmd[0]=='action':action_result=(cmd[2],cmd[1],str(e))
                        else:self.events.put(('error',str(e)))
                    last=0
                if time.monotonic()-last>=1:
                    try:
                        accepted=process_inbox(self.engine,history,self.browser_folder,self.browser_count,videos) if cmd is None and self.commands.empty() else []
                        videos.tick(); current={**self.engine.snapshot(),**videos.snapshot()}; history.update(current)
                        # aria2 does not add Mark-of-the-Web; without it SmartScreen never checks the file.
                        marker.update(current)
                        self.events.put(('snapshot',{**history.all(),**current}))
                        if accepted:self.events.put(('browser_added',accepted))
                    except Exception as e:
                        if self.engine.process.poll() is not None: self.events.put(('fatal','İndirme motoru kapandı.')); break
                        self.events.put(('notice',str(e)))
                    last=time.monotonic()
                if action_result is not None:self.events.put(('action_result',action_result))
        finally:
            try:
                history.update(self.engine.snapshot())
            except Exception: pass
            try: videos.close()
            except Exception: LOG.exception('Video manager close failed')
            history.close(); self.engine.close(); self.events.put(('closed',None))

    def consume(self):
        try:
            signal=DATA/'show-window'
            if signal.exists():
                signal.unlink(missing_ok=True);self.show_window()
        except OSError:pass
        try:
            for _ in range(20):
                event,data=self.events.get_nowait()
                if event=='ready':
                    self.ready=True; self.startbtn.configure(state='normal'); self.status.set('Hazır • Motor yerel olarak çalışıyor.');self.show_detail();self.update_mini()
                elif event=='added':
                    if self.url.get().strip()==data: self.url.set('')
                elif event=='snapshot':
                    self.refresh(data)
                elif event=='browser_added':
                    if not self.closing:
                        self._recent_browser=list(data);self.show_mini(auto=True)
                elif event=='tray_ready':
                    self.tray_ready=True
                    if self.hidden:self.hide_window()
                elif event=='tray_failed':
                    self.tray_ready=False
                    if self.hidden:self.show_window()
                    self.status.set('Sistem tepsisi kullanılamıyor; günlük dosyasını kontrol edin.')
                elif event=='tray':
                    if data=='click':self.tray_click()
                    elif data=='double':self.cancel_tray_click();self.show_window()
                    elif data=='context':
                        self.cancel_tray_click();x,y=self.winfo_pointerxy();self.show_context(x,y,tray=True)
                    elif data=='mini':self.show_mini()
                    elif data=='balloon':self.balloon_clicked()
                    elif data=='show':self.show_window()
                    elif data=='exit':self.on_close()
                    elif data=='folder':self.open_default_folder()
                    else:self.bulk(data)
                elif event=='notice': self.status.set('Motor: '+data)
                elif event=='action_result':
                    gid,action,error=data;source=self.pending_actions.pop(gid,('', 'main'))[1]
                    if error:
                        msg=self.friendly_error(error);self.status.set(msg)
                        self.notify('İndirme işlemi',msg,'error',parent=self.mini if source=='mini' and self.mini is not None else None)
                    else:
                        if action in ('cancel','clear'):self._recent_browser=[g for g in self._recent_browser if g!=gid]
                        self.status.set('İşlem tamamlandı.')
                    self.show_detail();self.update_mini()
                elif event=='duplicate': self.notify('Tekrarlanan indirme',data,'warning')
                elif event=='cleaned':self.status.set(f'{data} kayıt temizlendi')
                elif event=='tools_update':
                    updated,note=data
                    if note=='hata':self.notify('Video araçları','Güncelleme indirilemedi. İnternet bağlantınızı kontrol edip tekrar deneyin.','error')
                    elif updated:self.notify('Video araçları',f'Yeni yt-dlp ({note}) indirildi; aktif indirme yokken kendiliğinden devreye girecek.')
                    else:self.notify('Video araçları',f'yt-dlp zaten güncel ({note}).')
                    self.status.set('')
                elif event=='update_found':self.on_update_found(*data)
                elif event=='update_progress':
                    if self.update_busy:self.update_text.configure(text=f'Güncelleme indiriliyor… %{data:.0f}')
                elif event=='update_ready':self.install_update(data)
                elif event=='update_failed':
                    self.update_busy=False;self.update_btn.configure(state='normal',text='Güncelle')
                    if self.update_release:self.update_text.configure(text=self.update_message(self.update_release))
                    self.notify('Güncelleme',data,'error')
                elif event=='error': self.notify('İndirme',self.friendly_error(data),'error')
                elif event=='fatal':
                    self.show_window(); self.ready=False; self.startbtn.configure(state='disabled'); self.status.set(data)
                    if not self.closing: self.notify('Motor hatası',self.friendly_error(data),'error')
                elif event=='closed' and self.closing: self.finish(); return
        except queue.Empty: pass
        except Exception: LOG.exception('Event processing failed')
        if self.winfo_exists():self.after(100,self.consume)

    def refresh(self,items,record=True):
        self.items=items
        q=self.search.get().strip().casefold();mode=self.filter
        visible={gid:d for gid,d in items.items() if (mode in ('all','browser','settings') or (mode=='history' and d['status'] in ('complete','error','removed')) or d['status']==mode) and (not q or q in filename(d).casefold())}
        self.tree.set_rows(list(visible.values()),self.pending_actions,self.ready)
        active=sum(d['status']=='active' for d in items.values()); speed=sum(int(d.get('downloadSpeed',0)) for d in items.values())
        if record:self.samples.append(speed)
        self.graph(self.speed_graph);self.style_filters()
        waiting=sum(d['status']=='waiting' for d in items.values());paused=sum(d['status']=='paused' for d in items.values())
        left=sum(max(0,int(d.get('totalLength',0))-int(d.get('completedLength',0))) for d in items.values() if d['status'] in ('active','waiting','paused'))
        self.stat_speed.set(human(speed)+'/s');self.stat_active.set(str(active),', '.join(x for x in (f'{waiting} sırada' if waiting else '',f'{paused} duraklatıldı' if paused else '') if x))
        self.stat_left.set(human(left) if left else '—',duration(left/speed) if left and speed else '')
        self.status.set(f'{active} aktif  ·  {len(items)} kayıt');self.update_mini()
        done={gid for gid,d in items.items() if d['status']=='complete'}
        if self.last_completed is not None and self.tray_ready:
            new=[gid for gid in items if gid in done-self.last_completed]
            if new:
                # Clicking the notification opens the folder (with the file selected).
                if len(new)==1:title,text,self._balloon=filename(items[new[0]]),'İndirme tamamlandı · Klasörü açmak için tıkla',('file',new[0])
                else:title,text,self._balloon=f'{len(new)} indirme tamamlandı','Klasörü açmak için tıkla',('file',new[-1])
                try:self.tray.notify(title,text)
                except Exception:pass
        self.last_completed=done
        if not self.tree.selection() and visible:self.tree.selection_set(next(iter(visible)))
        self.show_detail()

    def show_detail(self):
        sel=self.tree.selection(); d=self.items.get(sel[0]) if sel else None
        self.tree.pending=self.pending_actions;self.tree.ready=self.ready;self.tree.redraw()
        self.blocks.delete('all');pending=bool(d and d['gid'] in self.pending_actions);self.cancel_btn.configure(state='normal' if self.ready and d and not pending and d['status'] in ACTION_STATES['cancel'] else 'disabled');self.toggle_btn.configure(text='Devam et' if d and d['status']=='paused' else 'Duraklat',icon='play' if d and d['status']=='paused' else 'pause',state='normal' if self.ready and d and not pending and d['status'] in ('active','waiting','paused') else 'disabled')
        if pending:self.toggle_btn.configure(text=ACTION_LABELS[self.pending_actions[d['gid']][0]])
        self.blocks_label.configure(text='')
        if not d: self.detail.set('Bir indirme seçin.'); return
        total=int(d.get('totalLength',0)); done=int(d.get('completedLength',0)); pct=100*done/total if total else (100 if d['status']=='complete' else 0)
        self.detail.set(f'{filename(d)}  |  %{pct:.2f}  |  {STATUS.get(d["status"],d["status"])}' + ('  |  '+d.get('errorMessage','') if d['status']=='error' else ''))
        # Each cell summarizes a range of actual aria2 pieces, not a TCP connection.
        pieces=int(d.get('numPieces',0)); raw=d.get('bitfield','')
        if not pieces or not raw or d['status']=='complete': return
        try: bits=bytes.fromhex(raw)
        except ValueError: return
        self.blocks_label.configure(text=f'Parçalar · {pieces}')
        cells=min(64,pieces); width=max(1,self.blocks.winfo_width()); stride=width/cells
        for i in range(cells):
            a=i*pieces//cells; b=(i+1)*pieces//cells
            completed=sum(bool(bits[j//8] & (128>>(j%8))) for j in range(a,b) if j//8<len(bits)); ratio=completed/max(1,b-a)
            x=i*stride; h=self.blocks.winfo_height(); self.blocks.create_rectangle(x,1,x+stride-2,h-1,fill=LINE,outline='')
            if ratio: self.blocks.create_rectangle(x,1,x+(stride-2)*ratio,h-1,fill=STATUS_COLORS.get(d['status'],ACCENT),outline='')

    def finish(self):
        timer=getattr(self,'_update_timer',None)
        if timer:
            try:self.after_cancel(timer)
            except Exception:pass
        if self.tray:
            def stop_tray():
                try:self.tray.stop()
                except Exception:LOG.exception('Tray shutdown failed')
            threading.Thread(target=stop_tray,daemon=True).start()
        self.destroy()

    def on_close(self):
        if self.closing: return
        self.closing=True; self.close_settings(); self.close_mini();self.close_context();self.save_settings(); self.status.set('Oturum kaydediliyor…'); self.startbtn.configure(state='disabled')
        if not self.ready and (not self.engine.process or self.engine.process.poll() is not None):
            self.commands.put(('close',)); self.after(1500,self.finish); return
        self.commands.put(('close',)); self.after(20000,lambda: self.finish() if self.winfo_exists() else None)

if __name__=='__main__':
    enable_dpi_awareness()
    if os.name=='nt':
        # Prevent native messages from starting another aria2 process for the same session.
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        k.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
        k.CreateMutexW.restype=ctypes.c_void_p
        handle=k.CreateMutexW(None,False,'Local\\DSDownloaderV2-SingleInstance')
        if not handle: sys.exit(1)
        if ctypes.get_last_error()==183:
            if '--background' not in sys.argv:
                DATA.mkdir(parents=True,exist_ok=True);(DATA/'show-window').touch()
            sys.exit(0)
    DATA.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=DATA/'startup.log',filemode='w',encoding='utf-8',level=logging.INFO,format='%(asctime)s %(threadName)s %(levelname)s %(message)s')
    LOG.info('DS Downloader %s startup; Python %s; OS %s',VERSION,sys.version,os.name)
    with (DATA/'startup-stack.log').open('w',encoding='utf-8') as stack_log:
        faulthandler.enable(file=stack_log)
        faulthandler.dump_traceback_later(15,file=stack_log)
        try:
            App().mainloop()
        except Exception:
            LOG.exception('Fatal application error');raise
        finally:
            faulthandler.cancel_dump_traceback_later();faulthandler.disable()
            LOG.info('Application exited')

"""Local native-messaging inbox. No TCP listener is exposed."""
import json, os, re, time, uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
DATA = Path(os.getenv('LOCALAPPDATA', str(Path.home()/'.local'/'share'))) / 'DSDownloaderV2'
INBOX = DATA/'inbox'
MAX_MESSAGE = 4 * 1024 * 1024

def valid_url(url):
    if not isinstance(url,str) or len(url)>16000 or any(ord(c)<32 for c in url):
        raise ValueError('Geçersiz bağlantı.')
    u=urlsplit(url)
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:
        raise ValueError('Yalnızca HTTP/HTTPS dosya bağlantıları desteklenir.')
    return url

def url_key(url):
    # Fragments are not sent over HTTP; preserve path and query (including signatures).
    u=urlsplit(valid_url(url))
    return urlunsplit((u.scheme.lower(),u.netloc.lower(),u.path or '/',u.query,''))

class DuplicateDownload(ValueError):
    def __init__(self,gid,status):
        self.gid=gid; self.status=status
        super().__init__({'active':'Bu bağlantı zaten indiriliyor.','waiting':'Bu bağlantı zaten sırada.','paused':'Bu bağlantı zaten duraklatılmış. Mevcut indirmeyi sürdürebilirsiniz.','complete':'Bu bağlantı daha önce indirildi. Mevcut kaydı kaldırarak yeniden indirebilirsiniz.'}.get(status,'Bu bağlantı zaten mevcut.'))

def atomic_json(path, obj):
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

COOKIE_DOMAIN=re.compile(r'\.?[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*')
COOKIE_BUDGET=256*1024   # keep the cookie file (and the native message) well bounded
def valid_cookies(cookies):
    """Clean browser cookies for a video request. Best-effort: invalid cookies are
    skipped, not fatal, and a single odd cookie never blocks the download."""
    if not isinstance(cookies,list): return []
    clean=[];size=0
    for c in cookies[:300]:
        if not isinstance(c,dict): continue
        name,value,domain,path=(c.get(k) for k in ('name','value','domain','path'))
        if not all(isinstance(x,str) for x in (name,value,domain,path)): continue
        if not (0<len(name)<=256 and len(value)<=8192 and 0<len(domain)<=253 and path.startswith('/') and len(path)<=1024):
            continue
        if any(ord(ch)<32 or ord(ch)==127 for ch in name+value+path) or not COOKIE_DOMAIN.fullmatch(domain):
            continue
        size+=len(name)+len(value)+len(domain)+len(path)
        if len(clean)>=200 or size>COOKIE_BUDGET: break
        expires=c.get('expires',0)
        clean.append({'name':name,'value':value,'domain':domain.lower(),'path':path,'secure':bool(c.get('secure')),
                      'httpOnly':bool(c.get('httpOnly')),'hostOnly':bool(c.get('hostOnly')),
                      'expires':int(expires) if isinstance(expires,(int,float)) and 0<=expires<2**33 else 0})
    return clean
def validate(msg):
    if not isinstance(msg,dict): raise ValueError('Geçersiz mesaj.')
    op=msg.get('op')
    if op == 'ping':
        browser=msg.get('browser','')
        if browser in ('chrome','edge'): return {'op':'ping','browser':browser}
        raise ValueError('Bilinmeyen tarayıcı.')
    if op in ('add','stage'):
        data={'op':op,'url':valid_url(msg.get('url'))}
        if op=='stage' and msg.get('originalUrl'):
            data['originalUrl']=valid_url(msg['originalUrl'])
        size=msg.get('size',0)
        if type(size) is int and 0<=size<=2**63-1: data['size']=size
        mime=msg.get('mime','')
        if isinstance(mime,str) and len(mime)<200: data['mime']=mime
        return data
    if op=='video':
        data={'op':'video','url':valid_url(msg.get('url'))}
        media=msg.get('media',[])
        if isinstance(media,list):data['media']=[valid_url(m) for m in media[:5] if isinstance(m,str)]
        quality=msg.get('quality','best')
        data['quality']=quality if quality in ('best','1080','720','audio') else 'best'
        title=msg.get('title','')
        if isinstance(title,str):data['title']=''.join(c for c in title if ord(c)>=32)[:300]
        headers=msg.get('headers') or {}
        if isinstance(headers,dict):
            ua=headers.get('User-Agent')
            if isinstance(ua,str) and 0<len(ua)<=512 and all(32<=ord(c)<127 for c in ua):data['user_agent']=ua
            if headers.get('Referer'):data['referer']=valid_url(headers['Referer'])
        try:
            cleaned=valid_cookies(msg.get('cookies')) if msg.get('cookies') is not None else []
        except Exception:
            cleaned=[]
        if cleaned:data['cookies']=cleaned
        return data
    if op in ('commit','abort'):
        gid=msg.get('gid','')
        if isinstance(gid,str) and re.fullmatch('[0-9a-f]{16}',gid): return {'op':op,'gid':gid}
    raise ValueError('Desteklenmeyen işlem.')

def submit(msg,timeout=25):
    INBOX.mkdir(parents=True,exist_ok=True)
    rid=uuid.uuid4().hex; req=INBOX/(rid+'.request'); res=INBOX/(rid+'.response')
    atomic_json(req,{'id':rid,'expires':time.time()+timeout,'message':validate(msg)})
    try:
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if res.exists(): return json.loads(res.read_text(encoding='utf-8'))
            time.sleep(.1)
        raise TimeoutError('Masaüstü uygulamasından yanıt alınamadı.')
    finally:
        req.unlink(missing_ok=True); res.unlink(missing_ok=True)

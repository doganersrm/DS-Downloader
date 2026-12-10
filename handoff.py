"""Staged browser takeover. A browser cancels only after a paused job exists."""
import json, time, re
from urllib.request import Request, urlopen
from bridge import INBOX, atomic_json, validate, valid_url, DuplicateDownload

def probe(msg):
    # Anonymous GET only: do not copy browser cookies or Authorization.
    req=Request(msg['url'],headers={'Range':'bytes=0-0','Accept-Encoding':'identity','User-Agent':'DSDownloader/2.0'})
    with urlopen(req,timeout=7) as r:
        valid_url(r.geturl())
        if r.status not in (200,206): raise ValueError('Sunucu dosyayı doğrulamadı.')
        mime=r.headers.get_content_type(); expected=msg.get('mime','').split(';')[0].lower()
        if mime in ('text/html','application/xhtml+xml') and expected not in ('text/html','application/xhtml+xml'):
            raise ValueError('Bağlantı dosya yerine web sayfası döndürüyor.')
        size=msg.get('size',0)
        cr=r.headers.get('Content-Range','')
        match=re.fullmatch(r'bytes \d+-\d+/(\d+)',cr)
        actual=int(match[1]) if match else int(r.headers.get('Content-Length','0')) if r.status==200 else 0
        if size and actual and size!=actual: raise ValueError('Dosya boyutu tarayıcıdaki ile eşleşmiyor.')
        if size and not actual: raise ValueError('Dosya boyutu doğrulanamadı.')
        if not r.read(1) and size: raise ValueError('Dosya içeriği boş.')

def handle(msg,engine,history,folder,count,expires,videos=None):
    msg=validate(msg); op=msg['op']
    if op=='video':
        if videos is None: raise ValueError('Video indirme kullanılamıyor.')
        if time.time()>=expires: raise TimeoutError('İndirme isteğinin süresi doldu.')
        try: gid=videos.add(msg['url'],folder,msg.get('quality','best'),msg.get('media',()),msg.get('title',''),
                            user_agent=msg.get('user_agent',''),referer=msg.get('referer',''),cookies=msg.get('cookies'))
        except DuplicateDownload as e:
            return {'ok':False,'duplicate':True,'gid':e.gid,'status':e.status,'error':str(e)}
        return {'ok':True,'gid':gid}
    if op in ('add','stage'):
        aliases=(msg['originalUrl'],) if msg.get('originalUrl') else ()
        try:
            engine.duplicate(msg['url'],aliases)
            if op=='stage': probe(msg)
            if time.time()>=expires: raise TimeoutError('İndirme isteğinin süresi doldu.')
            gid=engine.add(msg['url'],folder,count,paused=op=='stage',aliases=aliases)
        except DuplicateDownload as e:
            # Never commit/abort an existing job as if it belonged to this request.
            return {'ok':False,'duplicate':True,'gid':e.gid,'status':e.status,'error':str(e),
                    'safe_to_cancel':e.gid not in history.pending() and e.status in ('active','waiting','paused','complete')}
        if op=='stage':
            try: history.stage(gid,time.time()+180)
            except Exception:
                engine.action('cancel',gid); raise
        return {'ok':True,'gid':gid}
    gid=msg['gid']
    if gid not in history.pending(): raise ValueError('Bekleyen tarayıcı aktarımı bulunamadı.')
    if time.time()>=expires: raise TimeoutError('İstek zaman aşımına uğradı.')
    if op=='commit': engine.action('resume',gid)
    else: engine.action('cancel',gid)
    history.unstage(gid)
    return {'ok':True,'gid':gid}

def _mtime(p):
    try: return p.stat().st_mtime
    except FileNotFoundError: return float('inf')

def oldest_requests(limit):
    # Request names are random UUIDs; order by arrival time so none starves.
    return sorted(INBOX.glob('*.request'),key=lambda p:(_mtime(p),p.name))[:limit]

def process_inbox(engine,history,folder,count,videos=None):
    accepted=[]
    INBOX.mkdir(parents=True,exist_ok=True)
    for p in oldest_requests(1):
        rid=p.stem
        if not re.fullmatch('[0-9a-f]{32}',rid): continue
        try:
            obj=json.loads(p.read_text(encoding='utf-8'))
            if obj['id']!=rid or time.time()>=obj['expires']:
                p.unlink(missing_ok=True); continue
            result=handle(obj['message'],engine,history,folder,count,obj['expires'],videos)
            if result.get('ok') and obj['message']['op'] in ('add','commit','video'):accepted.append(result['gid'])
        except FileNotFoundError: continue
        except Exception as e: result={'ok':False,'error':str(e)}
        if p.exists():
            atomic_json(INBOX/(rid+'.response'),result)
            p.unlink(missing_ok=True)
    # An interrupted commit leaves a paused job visible for manual recovery.
    # Do not auto-cancel a staged job: browser may already have cancelled its copy.
    for gid,expiry in history.pending().items():
        if time.time()>expiry: history.unstage(gid)
    for p in INBOX.glob('*.response'):
        try:
            if time.time()-p.stat().st_mtime>300: p.unlink(missing_ok=True)
        except FileNotFoundError: pass

    return accepted

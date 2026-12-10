"""HTTP error classification, log scrubbing and a read-only header probe.

This module only *describes* why a download failed, so the user gets a clear
message and can decide what to do. It never tries to defeat a server's
protection: when it detects a Cloudflare challenge it says so and points the
user to their browser, and the probe is a plain read-only GET used for
diagnosis, with no fingerprint spoofing, retries or challenge solving.
"""
import re
from urllib.request import Request, build_opener, HTTPSHandler, HTTPHandler
from urllib.error import HTTPError, URLError

# Error kinds. The three 403-family kinds (cloudflare / expired / forbidden) are
# deliberately separate, because the user can act on each differently.
KINDS = ('cloudflare', 'expired', 'forbidden', 'auth', 'notfound', 'drm',
         'unavailable', 'format', 'unsupported', 'ffmpeg', 'network', 'other')

STAGE_LABELS = {'page': 'ana sayfa', 'manifest': 'video listesi', 'media': 'medya dosyası'}

MESSAGES = {
    'cloudflare': 'Bu site Cloudflare doğrulaması istiyor; video otomatik indirilemiyor. '
                  'Videoyu tarayıcıda açıp izleyebilirsiniz.',
    'expired': 'Bağlantının süresi dolmuş. Sayfayı tarayıcıda yenileyip yeniden deneyin.',
    'forbidden': 'Sunucu erişimi reddetti (403). Oturum gerekiyorsa tarayıcıda siteye giriş yapıp '
                 'eklentide çerez gönderimini açın.',
    'auth': 'Bu içerik oturum açmanızı gerektiriyor. Tarayıcıda siteye giriş yapıp eklentide çerez gönderimini açın.',
    'notfound': 'İçerik bulunamadı (404); kaldırılmış veya adres değişmiş olabilir.',
    'drm': 'Bu içerik DRM ile korunuyor; indirilemez.',
    'unavailable': 'Video kullanılamıyor veya kaldırılmış.',
    'format': 'Seçilen kalite bu video için yok. Başka bir kalite deneyin.',
    'unsupported': 'Bu sayfada indirilebilir bir video bulunamadı.',
    'ffmpeg': 'Görüntü ve ses birleştirilemedi (ffmpeg).',
    'network': 'Bağlantı kurulamadı. İnternet bağlantınızı kontrol edip yeniden deneyin.',
    'other': 'İndirilemedi.',
}

# Markers that a server (its body or headers) is a Cloudflare challenge, not a plain 403.
CLOUDFLARE = ('cloudflare', 'cf-mitigated', 'cf-ray', 'just a moment',
              'anti-bot', 'attention required', 'cf_chl', '__cf_chl', 'challenge-platform')


def _redact(text):
    """Remove cookie, authorization and query-token values so logs hold no session secrets."""
    if not text:
        return ''
    text = re.sub(r'(?im)^(\s*(?:set-)?cookie|authorization|x-[\w-]*auth[\w-]*)\s*:\s*.*$', r'\1: [gizlendi]', text)
    text = re.sub(r'(?i)\b(cookie|authorization)\s*[:=]\s*[^\s,;]+', r'\1=[gizlendi]', text)
    text = re.sub(r'(?i)([?&](?:token|sig|signature|key|auth|session|sid|pass|pwd|hdnts|expires|policy)=)[^&\s"\']+',
                  r'\1[gizlendi]', text)
    return text


scrub = _redact


def _last_error(lines):
    for line in reversed(lines):
        if line.startswith('ERROR'):
            return line
    return lines[-1] if lines else ''


def _stage(error_line, lines):
    low = error_line.lower()
    if 'webpage' in low or 'player' in low or 'api json' in low or 'initial data' in low:
        return 'page'
    if 'm3u8' in low or 'mpd' in low or 'manifest' in low or 'fragment' in low:
        return 'manifest'
    if 'video data' in low or 'segment' in low or 'media' in low or 'fixup' in low:
        return 'media'
    for line in reversed(lines):
        l = line.lower()
        if 'downloading webpage' in l or 'downloading' in l and 'player' in l or 'extracting url' in l:
            return 'page'
        if 'm3u8 information' in l or 'mpd manifest' in l or 'downloading format' in l:
            return 'manifest'
        if '[download]' in l or 'destination:' in l or 'fragment' in l:
            return 'media'
    return ''


def classify(lines):
    """(kind, stage, message) for a failed yt-dlp run from its output lines."""
    lines = [l for l in (lines or []) if l]
    error_line = _last_error(lines)
    low = error_line.lower()
    joined = '\n'.join(lines).lower()
    stage = _stage(error_line, lines)
    is_403 = 'http error 403' in low or 'forbidden' in low or '403:' in low or ' 403 ' in f' {low} '
    if any(m in joined for m in CLOUDFLARE) and (is_403 or 'challenge' in joined or 'just a moment' in joined):
        kind = 'cloudflare'
    elif 'drm' in low:
        kind = 'drm'
    elif 'expired' in low or 'has expired' in low or 'no longer available' in low and 'expired' in joined:
        kind = 'expired'
    elif ('sign in' in low or 'log in' in low or 'login' in low or 'http error 401' in low
          or 'members-only' in low or 'private video' in low or 'join this channel' in low
          or 'account' in low and 'confirm' in low):
        kind = 'auth'
    elif is_403:
        kind = 'forbidden'
    elif 'ffmpeg' in low or 'postprocess' in low or 'merg' in low:
        kind = 'ffmpeg'
    elif 'http error 404' in low or 'not found' in low:
        kind = 'notfound'
    elif 'requested format is not available' in low:
        kind = 'format'
    elif 'video unavailable' in low or 'has been removed' in low or 'is not available' in low:
        kind = 'unavailable'
    elif 'unsupported url' in low or 'no video' in low:
        kind = 'unsupported'
    elif 'timed out' in low or 'timeout' in low or 'connection' in low or 'temporary failure' in low \
            or 'network' in low or 'resolve host' in low or 'unreachable' in low:
        kind = 'network'
    else:
        kind = 'other'
    msg = MESSAGES[kind]
    if stage and kind in ('cloudflare', 'forbidden', 'expired', 'notfound', 'network'):
        msg += f' (hata: {STAGE_LABELS[stage]})'
    detail = _redact(re.sub(r'^ERROR:\s*(\[[^\]]+\]\s*)?', '', error_line).strip())
    if kind in ('other', 'ffmpeg') and detail:
        msg = f'{msg} ({detail[:160]})'
    return kind, stage, msg


def probe_headers(url, user_agent='', referer='', timeout=10, max_body=4096):
    """Read-only GET that reports the status and Cloudflare-relevant headers.

    For the advanced diagnostics log only. It does not solve challenges, retry,
    spoof TLS/JA3 or rotate anything; it just reads what the server returns so
    the log can show whether a 403 is a Cloudflare challenge.
    """
    headers = {'Accept': '*/*'}
    if user_agent:
        headers['User-Agent'] = user_agent
    if referer:
        headers['Referer'] = referer
    opener = build_opener(HTTPSHandler(), HTTPHandler())
    info = {'url': _redact(url), 'status': None, 'server': '', 'cf_ray': '', 'cf_mitigated': '', 'cloudflare': False}
    try:
        with opener.open(Request(url, headers=headers, method='GET'), timeout=timeout) as r:
            info['status'] = r.status
            body = r.read(max_body).decode('utf-8', 'replace').lower()
            hdrs = r.headers
    except HTTPError as e:
        info['status'] = e.code
        hdrs = e.headers or {}
        try:
            body = (e.read(max_body) or b'').decode('utf-8', 'replace').lower()
        except Exception:
            body = ''
    except (URLError, ValueError, OSError) as e:
        info['error'] = str(e)[:120]
        return info
    info['server'] = (hdrs.get('Server') or '')[:60]
    info['cf_ray'] = (hdrs.get('cf-ray') or '')[:40]
    info['cf_mitigated'] = (hdrs.get('cf-mitigated') or '')[:40]
    info['cloudflare'] = ('cloudflare' in info['server'].lower() or bool(info['cf_ray'])
                          or info['cf_mitigated'].lower() == 'challenge'
                          or any(m in body for m in ('just a moment', 'cf_chl', 'challenge-platform')))
    return info


def format_probe(info):
    parts = [f"durum={info.get('status')}", f"server={info.get('server') or '-'}"]
    if info.get('cf_ray'):
        parts.append(f"cf-ray={info['cf_ray']}")
    if info.get('cf_mitigated'):
        parts.append(f"cf-mitigated={info['cf_mitigated']}")
    parts.append('Cloudflare=' + ('evet' if info.get('cloudflare') else 'hayır'))
    if info.get('error'):
        parts.append('istek-hatası=' + info['error'])
    return 'TANI ' + info.get('url', '') + '  ->  ' + '  '.join(parts)

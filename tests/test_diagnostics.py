"""HTTP error classification, log scrubbing and the read-only header probe.

The probe runs against a local server that imitates a Cloudflare challenge
(cf-ray, cf-mitigated, a "Just a moment" body). No network and no tools needed.
"""
import functools, http.server, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import diagnostics as d

# ---- classify: the three 403 families are distinct -------------------------------
def k(lines):
    return d.classify(lines if isinstance(lines, list) else [lines])[0]
assert k('ERROR: unable to download video data: Got HTTP Error 403 caused by Cloudflare anti-bot challenge; cf-ray 1') == 'cloudflare'
assert k('ERROR: Unable to download webpage: HTTP Error 403: Forbidden') == 'forbidden'
assert k('ERROR: unable to download video data: HTTP Error 403: Link has expired') == 'expired'
assert k('ERROR: [youtube] a: Sign in to confirm your age') == 'auth'
assert k('ERROR: [youtube] a: Private video. Sign in if you have been granted access') == 'auth'
assert k('ERROR: HTTP Error 404: Not Found') == 'notfound'
assert k('ERROR: This video is DRM protected') == 'drm'
assert k('ERROR: Requested format is not available') == 'format'
assert k('ERROR: Video unavailable. This video has been removed') == 'unavailable'
assert k('ERROR: Unsupported URL: https://x/p') == 'unsupported'
assert k('ERROR: Postprocessing: ffmpeg not found') == 'ffmpeg'          # 'not found' must not win over ffmpeg
assert k('ERROR: <urlopen error [Errno -3] Temporary failure in name resolution>') == 'network'
assert k('ERROR: something entirely new') == 'other'
# plain 403 is not mislabelled as a challenge
assert k(['[generic] Downloading webpage', 'ERROR: HTTP Error 403: Forbidden']) == 'forbidden'

# stage detection names where the 403 happened
assert d.classify(['[youtube] Downloading webpage', 'ERROR: Unable to download webpage: HTTP Error 403'])[1] == 'page'
assert d.classify(['[hlsnative] Downloading m3u8 information', 'ERROR: unable to download m3u8: HTTP Error 403'])[1] == 'manifest'
assert d.classify(['[download] Destination: a.mp4', 'ERROR: unable to download video data: HTTP Error 403'])[1] == 'media'
cf_msg = d.classify(['ERROR: Got HTTP Error 403 caused by Cloudflare anti-bot challenge'])[2]
assert 'tarayıcıda' in cf_msg.lower() and 'cloudflare' in cf_msg.lower()

# ---- scrub: no session secret survives -------------------------------------------
dirty = ('Cookie: sid=secret; token=abc\nauthorization: Bearer XYZ\n'
         'https://cdn.example.com/v.mp4?hdnts=exp=1~hmac=DEADBEEF&res=720\n[download] 10%')
clean = d.scrub(dirty)
for secret in ('secret', 'abc', 'Bearer XYZ', 'DEADBEEF'):
    assert secret not in clean, (secret, clean)
assert 'res=720' in clean and '[download] 10%' in clean

# ---- probe: read-only; reports Cloudflare markers --------------------------------
class CF(http.server.BaseHTTPRequestHandler):
    seen = []
    def log_message(self, *a): pass
    def do_GET(self):
        CF.seen.append((self.path, self.headers.get('User-Agent'), self.headers.get('Referer')))
        if self.path.startswith('/cf'):
            self.send_response_only(403)                               # no auto Server/Date header
            self.send_header('Server', 'cloudflare'); self.send_header('cf-ray', '8abc1234def-IST')
            self.send_header('cf-mitigated', 'challenge'); self.send_header('Content-Type', 'text/html')
            body = b'<html><head><title>Just a moment...</title></head><body>challenge-platform</body></html>'
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        else:
            body = b'ok'
            self.send_response_only(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), CF)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{srv.server_port}'
try:
    info = d.probe_headers(base + '/cf/master.m3u8', user_agent='DS-Test-UA/1.0', referer=base + '/watch')
    assert info['status'] == 403 and info['cloudflare'] is True, info
    assert info['cf_ray'] == '8abc1234def-IST' and info['cf_mitigated'] == 'challenge', info
    assert 'cloudflare' in info['server'].lower()
    # The probe sent our UA and Referer and made exactly one request (no retries, no challenge solving).
    assert CF.seen == [('/cf/master.m3u8', 'DS-Test-UA/1.0', base + '/watch')], CF.seen
    line = d.format_probe(info)
    assert 'cf-ray=8abc1234def-IST' in line and 'Cloudflare=evet' in line
    plain = d.probe_headers(base + '/ok.bin')
    assert plain['status'] == 200 and plain['cloudflare'] is False, plain
    # A token in the probed URL is redacted in the formatted line.
    assert 'SEKRET' not in d.format_probe(d.probe_headers(base + '/ok.bin?token=SEKRET'))
finally:
    srv.shutdown()
print('Diagnostics: error classification, stage, scrub and read-only Cloudflare probe passed')

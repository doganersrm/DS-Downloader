"""Popup 'Tarayıcıyla indir' alternative: hands the URL to chrome.downloads.

Headless Chromium loads popup.html with a mocked chrome API and records the
download call. Skipped without Playwright's Chromium.
"""
import json, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print('Playwright not installed; skipped'); sys.exit(0)

work = Path(tempfile.mkdtemp()); ext = work / 'e'
shutil.copytree(ROOT / 'extension', ext)
(ext / 'mock.js').write_text("""
const files = ['https://example.org/a.zip','https://cdn.example.com/b.iso'].map(url => ({ url }));
window.__dl = [];
window.chrome = {
  runtime: { sendMessage: async m => (m.type === 'ping' ? { ok: true, version: 'test' } : { ok: true }) },
  storage: { local: { get: async d => ({ ...d }), set: async () => {} }, onChanged: { addListener() {} } },
  tabs: { query: async () => [{ id: 1, url: 'https://example.org/', title: 'x' }] },
  scripting: { executeScript: async () => [{ result: files }] },
  downloads: { download: async o => { window.__dl.push(o.url); return 1; } },
};
""", encoding='utf-8')
html = (ext / 'popup.html').read_text(encoding='utf-8').replace(
    '<script src="popup.js"></script>', '<script src="mock.js"></script><script src="popup.js"></script>')
(ext / 'popup.html').write_text(html, encoding='utf-8')

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    pg.goto((ext / 'popup.html').as_uri()); pg.wait_for_timeout(250)
    pg.click('#scan'); pg.wait_for_timeout(250)
    assert pg.locator('.item').count() == 2
    # Each row has the browser-download button first, the DS button second.
    pg.locator('.item').nth(0).locator('button').nth(0).click(); pg.wait_for_timeout(150)
    dl = pg.evaluate('window.__dl')
    assert dl == ['https://example.org/a.zip'], dl
    assert 'Tarayıcı indirmesi' in pg.inner_text('#status')
    b.close()
print('Popup browser-download alternative passed')

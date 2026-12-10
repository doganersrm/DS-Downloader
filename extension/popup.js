const $ = id => document.getElementById(id);
const status = t => { $('status').textContent = t; };

// File-type badge colours; keep in sync with ui_cards.py TYPE_GROUPS.
const TYPES = [
  ['#b3a6ff', ['iso', 'img', 'dmg', 'vhd', 'vhdx', 'wim']],
  ['#f4cb7a', ['zip', 'rar', '7z', 'tar', 'gz', 'tgz', 'bz2', 'xz', 'zst', 'cab']],
  ['#ff9f7a', ['exe', 'msi', 'msix', 'appx', 'apk', 'deb', 'rpm', 'appimage', 'bin', 'jar']],
  ['#ff8fc0', ['mp4', 'mkv', 'webm', 'avi', 'mov', 'm4v', 'mp3', 'wav', 'flac', 'm4a', 'ogg', 'aac']],
  ['#7fb4ff', ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'csv', 'txt', 'epub', 'odt']],
  ['#65dca1', ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'psd', 'raw', 'heic']],
];
function fileInfo(url) {
  let path = '', host = '';
  try { const u = new URL(url); path = decodeURIComponent(u.pathname); host = u.hostname; } catch { path = url; }
  const name = path.split('/').filter(Boolean).pop() || host || url;
  const ext = (name.match(/\.([a-z0-9]{1,8})$/i) || [, ''])[1].toLowerCase();
  const group = TYPES.find(([, exts]) => exts.includes(ext));
  return { name, host, label: ext ? ext.toUpperCase().slice(0, 4) : '•••', color: group ? group[0] : '#96a9bf' };
}
function svg(path) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  p.setAttribute('d', path); s.append(p); return s;
}
const ICON_DOWNLOAD = 'M12 4v11m-5-5 5 5 5-5M5 20h14';
const ICON_CHECK = 'm5 12 5 5 9-10';
const ICON_BROWSER = 'M4 5h16v11H4z M4 16l4-4 3 3 4-5 5 6';   // alternative: let the browser download it

async function send(url, button) {
  status('Aktarılıyor…');
  try {
    const r = await chrome.runtime.sendMessage({ type: 'download', url });
    if (r?.duplicate) { status(r.error || 'Bu bağlantı zaten mevcut.'); return; }
    if (!r?.ok) throw Error(r?.error || 'Aktarılamadı');
    status('İndirme kuyruğa eklendi.');
    if (button) { button.replaceChildren(svg(ICON_CHECK)); button.classList.add('done'); }
  } catch (e) { status(e.message); }
}

(async () => {
  const s = await chrome.storage.local.get({ auto: true, overlay: true, videoBar: true, sendCookies: true, minMB: 0 });
  $('auto').checked = s.auto; $('overlay').checked = s.overlay; $('videoBar').checked = s.videoBar; $('sendCookies').checked = s.sendCookies; $('minMB').value = String(s.minMB);
})();
for (const key of ['auto', 'overlay', 'videoBar', 'sendCookies', 'minMB'])
  $(key).addEventListener('change', () => chrome.storage.local.set({ [key]: key === 'minMB' ? Number($(key).value) : $(key).checked }));

// Alternative path for content you can already download: hand the URL to the browser's own
// download manager (chrome.downloads). Uses the browser as-is; nothing is bypassed.
async function browserDownload(url, button) {
  if (!/^https?:/i.test(url)) { status('Bu bağlantı tarayıcıyla indirilemez.'); return; }
  try {
    await chrome.downloads.download({ url });
    status('Tarayıcı indirmesi başlatıldı.');
    if (button) { button.replaceChildren(svg(ICON_CHECK)); button.classList.add('done'); }
  } catch (e) { status('Tarayıcı indirmesi başlatılamadı: ' + e.message); }
}

$('send').onclick = () => send($('url').value.trim());
$('url').addEventListener('keydown', e => { if (e.key === 'Enter') $('send').click(); });

$('pageVideo').onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!/^https?:/i.test(tab?.url || '')) { status('Bu sayfada video indirilemez.'); return; }
    status('Aktarılıyor…');
    const title = (tab.title || '').replace(/\s*[-–|]\s*YouTube$/i, '').trim();
    // Embedded players: addresses of frames (other sites included) that contain a <video>.
    let frames = [];
    try {
      const results = await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true },
        func: () => (window !== top && document.querySelector('video') ? location.href : null) });
      frames = [...new Set(results.map(r => r.result).filter(u => /^https?:/i.test(u || '')))].slice(0, 3);
    } catch { /* some frames cannot be scripted; the page address still works */ }
    const r = await chrome.runtime.sendMessage({ type: 'video', url: tab.url, tabId: tab.id, quality: 'best', media: [], frames, title });
    status(r?.duplicate ? (r.error || 'Bu video zaten listede.') : r?.ok ? 'Video kuyruğa eklendi.' : (r?.error || 'Aktarılamadı.'));
  } catch (e) { status(e.message); }
};

$('scan').onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        const ext = /\.(zip|rar|7z|iso|img|exe|msi|msix|apk|pdf|mp4|mkv|webm|mp3|wav|tar|gz|bz2|xz|deb|rpm|dmg|bin|csv|xlsx|docx|pptx)(?:$|[?#])/i;
        const links = [...document.querySelectorAll('a[href],video[src],audio[src],source[src]')]
          .map(e => ({ url: e.href || e.src, download: e.hasAttribute('download'), label: (e.textContent || '').trim().slice(0, 120) }))
          .filter(x => /^https?:/.test(x.url) && (x.download || ext.test(x.url)));
        return [...new Map(links.map(x => [x.url, x])).values()].slice(0, 150);
      },
    });
    $('list').replaceChildren();
    for (const x of result) {
      const info = fileInfo(x.url);
      const row = document.createElement('div'); row.className = 'item';
      const badge = document.createElement('span'); badge.className = 'badge';
      badge.textContent = info.label; badge.style.color = info.color; badge.style.background = info.color + '26';
      const txt = document.createElement('span'); txt.className = 'txt'; txt.title = x.url;
      const name = document.createElement('span'); name.className = 'name'; name.textContent = info.name;
      const host = document.createElement('span'); host.className = 'host'; host.textContent = info.host;
      txt.append(name, host);
      const alt = document.createElement('button'); alt.title = 'Tarayıcıyla indir'; alt.setAttribute('aria-label', alt.title);
      alt.append(svg(ICON_BROWSER)); alt.onclick = () => browserDownload(x.url, alt);
      const btn = document.createElement('button'); btn.title = 'DS Downloader ile indir'; btn.setAttribute('aria-label', btn.title);
      btn.append(svg(ICON_DOWNLOAD)); btn.onclick = () => send(x.url, btn);
      row.append(badge, txt, alt, btn); $('list').append(row);
    }
    status(result.length ? `${result.length} dosya bulundu.` : 'İndirilebilir dosya bulunamadı.');
  } catch (e) { status('Bu sayfa taranamadı: ' + e.message); }
};

async function checkConnection() {
  const el = $('connection'); el.dataset.ok = 'wait'; el.textContent = 'Kontrol ediliyor…';
  try {
    const r = await chrome.runtime.sendMessage({ type: 'ping', browser: navigator.userAgent.includes('Edg/') ? 'edge' : 'chrome' });
    if (!r?.ok) throw Error(r?.error || 'Bağlantı yok');
    el.dataset.ok = 'true'; el.textContent = 'Bağlı · ' + r.version;
  } catch (e) {
    el.dataset.ok = 'false'; el.textContent = e.message + ' — DS Downloader kurulumunu onarın.';
  }
}
$('test').onclick = checkConnection;
checkConnection();

chrome.storage.local.get({ lastCapture: 'Henüz yakalama denenmedi.' }).then(r => { $('lastText').textContent = r.lastCapture; });
chrome.storage.onChanged.addListener((c, a) => { if (a === 'local' && c.lastCapture) $('lastText').textContent = c.lastCapture.newValue; });

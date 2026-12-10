// "Videoyu indir" bar shown over playing videos (YouTube and other sites).
// Sends the page address (and the <video> source when it is a real http(s) file)
// to DS Downloader, which downloads it with yt-dlp. Nothing is sent until the user clicks.
(() => {
  if (globalThis.__dsVideoBarInstalled) return;
  globalThis.__dsVideoBarInstalled = true;

  // Small enough for side-column news players (~270x120), large enough to skip thumbnails and ads.
  const MIN_W = 160, MIN_H = 90, COMPACT_W = 320;
  const QUALITIES = [['best', 'En iyi kalite'], ['1080', '1080p'], ['720', '720p'], ['audio', 'Sadece ses (M4A)']];
  let enabled = true, current = null, hideTimer = null, menuOpen = false, busy = false, frame = 0;

  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;z-index:2147483647;display:none;top:0;left:0';
  const shadow = host.attachShadow({ mode: 'closed' });
  const css = `
.wrap{position:relative;font:600 12px 'Segoe UI',system-ui,sans-serif;color:#edf4fc}
.main{all:initial;display:inline-flex;align-items:center;gap:7px;box-sizing:border-box;border:1px solid #2f6683;border-radius:9px;background:#0d1523e6;color:#edf4fc;font:inherit;padding:6px 9px 6px 7px;cursor:pointer;box-shadow:0 4px 16px #0007;transition:background .12s,border-color .12s}
.main:hover,.main[aria-expanded=true]{background:#152236;border-color:#5be4ff}
.main:disabled{cursor:default}
.bolt{display:flex;align-items:center;justify-content:center;width:19px;height:19px;border-radius:5px;background:#5be4ff;color:#071725}
.bolt svg{width:12px;height:12px;fill:currentColor}
.chev{width:12px;height:12px;stroke:#96a9bf;fill:none;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.main[data-state=ok] .bolt{background:#65dca1}.main[data-state=bad] .bolt{background:#ff8791}
.menu{position:absolute;right:0;top:calc(100% + 6px);min-width:178px;background:#0d1523;border:1px solid #26364d;border-radius:10px;padding:5px;box-shadow:0 10px 28px #0009}
.menu[hidden]{display:none}
.menu button{all:initial;display:block;box-sizing:border-box;width:100%;padding:8px 10px;border-radius:7px;color:#edf4fc;font:500 12px 'Segoe UI',system-ui,sans-serif;cursor:pointer}
.menu button:hover,.menu button:focus-visible{background:#192a40;color:#5be4ff;outline:none}
.menu small{display:block;padding:5px 10px 3px;color:#96a9bf;font:500 10.5px 'Segoe UI',system-ui,sans-serif}
.compact .main{padding:5px 6px;gap:4px}.compact .t{display:none}
.tight .menu{display:grid;grid-template-columns:1fr 1fr;gap:3px;min-width:0;width:max-content;padding:4px}
.tight .menu[hidden]{display:none}.tight .menu small{display:none}.tight .menu button{padding:6px 9px;font-size:11.5px;white-space:nowrap}`;
  try { const sheet = new CSSStyleSheet(); sheet.replaceSync(css); shadow.adoptedStyleSheets = [sheet]; }
  catch { const st = document.createElement('style'); st.textContent = css; shadow.append(st); }

  const wrap = document.createElement('div'); wrap.className = 'wrap';
  const main = document.createElement('button'); main.className = 'main'; main.setAttribute('aria-haspopup', 'menu'); main.setAttribute('aria-expanded', 'false');
  const bolt = document.createElement('span'); bolt.className = 'bolt';
  bolt.innerHTML = '<svg viewBox="0 0 24 24"><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></svg>';
  const label = document.createElement('span'); label.className = 't'; label.textContent = 'Videoyu indir';
  main.title = 'DS Downloader ile videoyu indir';
  const chev = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); chev.setAttribute('viewBox', '0 0 24 24'); chev.classList.add('chev');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path'); path.setAttribute('d', 'm6 9 6 6 6-6'); chev.append(path);
  main.append(bolt, label, chev);
  const menu = document.createElement('div'); menu.className = 'menu'; menu.hidden = true; menu.setAttribute('role', 'menu');
  const hint = document.createElement('small'); hint.textContent = 'DS Downloader ile indir'; menu.append(hint);
  for (const [quality, text] of QUALITIES) {
    const item = document.createElement('button'); item.textContent = text; item.setAttribute('role', 'menuitem');
    item.addEventListener('click', e => { e.preventDefault(); e.stopImmediatePropagation(); if (e.isTrusted) send(quality); });
    menu.append(item);
  }
  wrap.append(main, menu); shadow.append(wrap);
  // Clicks on the bar must not reach the player (play/pause, fullscreen on double click).
  for (const type of ['click', 'pointerdown', 'pointerup', 'mousedown', 'mouseup', 'dblclick', 'contextmenu'])
    host.addEventListener(type, e => e.stopPropagation());

  function attach() {
    const fs = document.fullscreenElement;
    const parent = fs && fs.tagName !== 'VIDEO' ? fs : document.documentElement;
    if (host.parentNode !== parent) parent.append(host);
  }
  attach();
  document.addEventListener('fullscreenchange', () => { attach(); place(); });

  const setLabel = (text, state = '') => { label.textContent = text; main.dataset.state = state; };
  function openMenu(open) {
    if (open) {  // small embedded players: a 2x2 menu that fits below the bar
      const room = innerHeight - host.getBoundingClientRect().bottom - 10;
      wrap.classList.toggle('tight', room < 180);
    }
    menuOpen = open; menu.hidden = !open; main.setAttribute('aria-expanded', String(open));
  }
  function hide() { if (menuOpen || busy) return; host.style.display = 'none'; current = null; }
  function scheduleHide(ms = 900) { clearTimeout(hideTimer); hideTimer = setTimeout(hide, ms); }

  function visibleRect(v) {
    const r = v.getBoundingClientRect();
    if (r.width < MIN_W || r.height < MIN_H || r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth) return null;
    const cs = getComputedStyle(v);
    return cs.visibility === 'hidden' || cs.display === 'none' || Number(cs.opacity) === 0 ? null : r;
  }
  function videoAt(x, y) {
    // Elements under the pointer first (cheap; looks inside open shadow roots of player widgets).
    const seen = new Set();
    const scan = root => {
      for (const el of root.elementsFromPoint(x, y)) {
        if (seen.has(el)) continue; seen.add(el);
        if (el.tagName === 'VIDEO' && visibleRect(el)) return el;
        if (el.shadowRoot) { const v = scan(el.shadowRoot); if (v) return v; }
      }
      return null;
    };
    try { const v = scan(document); if (v) return v; } catch { /* old engines */ }
    let best = null;
    for (const v of document.querySelectorAll('video')) {
      const r = visibleRect(v);
      if (r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom && (!best || r.width * r.height > best.area))
        best = { v, area: r.width * r.height };
    }
    return best && best.v;
  }
  function place() {
    if (!current) return;
    const r = visibleRect(current);
    if (!r) { hide(); return; }
    host.style.display = 'block';
    wrap.classList.toggle('compact', r.width < COMPACT_W);
    const w = host.getBoundingClientRect().width || 150;
    host.style.left = Math.max(4, Math.min(innerWidth - w - 4, r.right - w - 12)) + 'px';
    host.style.top = Math.max(4, Math.min(innerHeight - 40, r.top + 12)) + 'px';
  }

  chrome.storage.local.get({ videoBar: true }).then(s => { enabled = s.videoBar; });
  chrome.storage.onChanged.addListener((c, area) => { if (area === 'local' && c.videoBar) { enabled = c.videoBar.newValue; if (!enabled) { openMenu(false); hide(); } } });

  document.addEventListener('mousemove', e => {
    if (!enabled || frame) return;
    const { clientX: x, clientY: y } = e;
    frame = requestAnimationFrame(() => {
      frame = 0;
      if (menuOpen || busy) return;
      const v = videoAt(x, y);
      if (v) { clearTimeout(hideTimer); if (v !== current) { current = v; } place(); }
      else if (current) scheduleHide();
    });
  }, { capture: true, passive: true });
  host.addEventListener('mouseenter', () => clearTimeout(hideTimer));
  host.addEventListener('mouseleave', () => { if (!menuOpen) scheduleHide(600); });
  addEventListener('scroll', () => { if (current) place(); }, { capture: true, passive: true });
  addEventListener('resize', () => { if (current) place(); });
  document.addEventListener('click', e => { if (menuOpen && !e.composedPath().includes(host)) { openMenu(false); scheduleHide(600); } }, true);
  document.addEventListener('keydown', e => { if (menuOpen && e.key === 'Escape') { openMenu(false); main.focus(); } }, true);

  main.addEventListener('click', e => { e.preventDefault(); if (!e.isTrusted || busy) return; openMenu(!menuOpen); });

  async function send(quality) {
    if (!current || busy) return;
    const src = current.currentSrc || current.src || '';
    const media = /^https?:/i.test(src) ? [src] : [];            // blob:/MediaSource streams have no address
    const title = document.title.replace(/\s*[-–|]\s*YouTube$/i, '').trim();
    openMenu(false); busy = true; main.disabled = true; setLabel('Aktarılıyor…');
    try {
      const r = await chrome.runtime.sendMessage({ type: 'video', url: location.href, media, quality, title });
      if (r?.duplicate) setLabel('Zaten listede', 'bad');
      else if (r?.ok) setLabel(quality === 'audio' ? 'Ses kuyruğa eklendi' : 'Video kuyruğa eklendi', 'ok');
      else setLabel('Aktarılamadı', 'bad');
      main.title = r?.error || '';
    } catch { setLabel('Aktarılamadı', 'bad'); }
    setTimeout(() => { busy = false; main.disabled = false; setLabel('Videoyu indir'); scheduleHide(400); }, 1800);
  }
})();

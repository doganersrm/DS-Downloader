"""Card-style download list, file-type badges and canvas progress bars.

Everything is drawn on tk.Canvas so it needs no extra dependency. The list is
virtualised (only visible rows are drawn) because history can hold 1000 rows
and the UI refreshes every second.
"""
import tkinter as tk
from pathlib import Path
from tkinter.font import Font

BG = '#0d1523'; CARD = '#152236'; LINE = '#26364d'; FG = '#edf4fc'; MUTED = '#96a9bf'; ACCENT = '#5be4ff'
HOVER = '#192a40'; SELECTED = '#1b3149'; SELECTED_LINE = '#2f6683'

STATUS_COLORS = {
    'active': ACCENT, 'waiting': '#a9b8cc', 'paused': '#f4cb7a',
    'complete': '#65dca1', 'error': '#ff8791', 'removed': MUTED,
}

TYPE_GROUPS = [
    ('#b3a6ff', ('iso', 'img', 'dmg', 'vhd', 'vhdx', 'wim')),
    ('#f4cb7a', ('zip', 'rar', '7z', 'tar', 'gz', 'tgz', 'bz2', 'xz', 'zst', 'cab')),
    ('#ff9f7a', ('exe', 'msi', 'msix', 'appx', 'apk', 'deb', 'rpm', 'appimage', 'bin', 'jar')),
    ('#ff8fc0', ('mp4', 'mkv', 'webm', 'avi', 'mov', 'm4v', 'mp3', 'wav', 'flac', 'm4a', 'ogg', 'aac')),
    ('#7fb4ff', ('pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'csv', 'txt', 'epub', 'odt')),
    ('#65dca1', ('jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'psd', 'raw', 'heic')),
]


def mix(a, b, t):
    """Blend colour a over b; t=1 gives a."""
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(x * t + y * (1 - t)):02x}' for x, y in zip(a, b))


def file_type(name):
    """(badge text, colour) for a file name."""
    suffix = Path(name).suffix.lower().lstrip('.')
    if name.lower().endswith(('.tar.gz', '.tar.xz', '.tar.bz2')):
        suffix = 'tar'
    for color, exts in TYPE_GROUPS:
        if suffix in exts:
            return suffix.upper()[:4], color
    return (suffix.upper()[:4] if 0 < len(suffix) <= 4 and suffix.isalnum() else '•••'), MUTED


def duration(seconds):
    """Human remaining time: '3 sa 12 dk', '5 dk 46 sn', '12 sn'."""
    if seconds is None:
        return ''
    s = max(0, int(seconds))
    if s >= 86400:
        return f'{s // 86400} gün {(s % 86400) // 3600} sa'
    if s >= 3600:
        return f'{s // 3600} sa {(s % 3600) // 60} dk'
    if s >= 60:
        return f'{s // 60} dk {s % 60} sn'
    return f'{s} sn'


def rounded_rect(c, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = (x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1)
    return c.create_polygon(pts, smooth=True, splinesteps=12, **kw)


def fit(font, text, width):
    """Truncate text with an ellipsis so it fits width pixels."""
    if width <= 0:
        return ''
    if font.measure(text) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if font.measure(text[:mid] + '…') <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + '…'


class ProgressBar(tk.Canvas):
    """Rounded progress bar. bar['value']=n works like ttk.Progressbar."""

    def __init__(self, parent, height=5, color=ACCENT, trough=LINE, **kw):
        super().__init__(parent, height=height, bg=parent.cget('bg'), highlightthickness=0, bd=0, **kw)
        self._value = 0.0; self._color = color; self._trough = trough
        self.bind('<Configure>', lambda e: self._draw())

    def __setitem__(self, key, value):
        if key == 'value':
            self._value = max(0.0, min(100.0, float(value))); self._draw()
        else:
            super().__setitem__(key, value)

    def __getitem__(self, key):
        return self._value if key == 'value' else super().__getitem__(key)

    def set_color(self, color):
        if color != self._color:
            self._color = color; self._draw()

    def _draw(self):
        self.delete('all'); w = self.winfo_width(); h = self.winfo_height()
        if w < 2:
            return
        rounded_rect(self, 0, 0, w, h, h / 2, fill=self._trough, outline='')
        if self._value > 0:
            rounded_rect(self, 0, 0, max(h, w * self._value / 100), h, h / 2, fill=self._color, outline='')


class CardList(tk.Frame):
    """Scrollable list of download cards with a Treeview-like selection API.

    Treeview-compatible: get_children, exists, delete, selection, selection_set,
    identify_row and the <<TreeviewSelect>> virtual event.
    """

    ROW = 64; GAP = 6; PAD = 2

    def __init__(self, parent, scale, icon, on_action, describe, **kw):
        super().__init__(parent, bg=BG, **kw)
        self.s = scale; self.icon = icon; self.on_action = on_action; self.describe = describe
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0, takefocus=1)
        self.bar = tk.Canvas(self, width=scale(6), bg=BG, highlightthickness=0, bd=0)
        self.bar.pack(side='right', fill='y', padx=(4, 0)); self.canvas.pack(side='left', fill='both', expand=True)
        self.f_name = Font(family='Segoe UI', size=10, weight='bold'); self.f_meta = Font(family='Segoe UI', size=9)
        self.f_pill = Font(family='Segoe UI', size=8, weight='bold'); self.f_badge = Font(family='Segoe UI', size=8, weight='bold')
        self.f_empty = Font(family='Segoe UI', size=11, weight='bold')
        self.order = []; self.data = {}; self.pending = {}; self.ready = False
        self.selected = None; self.hover_row = None; self.hover_btn = None; self.offset = 0; self._hits = []
        self._drag = None; self._bar_geom = None
        c = self.canvas
        c.bind('<Configure>', lambda e: self.redraw())
        c.bind('<Motion>', self._motion); c.bind('<Leave>', self._leave)
        c.bind('<ButtonPress-1>', self._click); c.bind('<Double-Button-1>', self._double)
        for seq in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            c.bind(seq, self._wheel); self.bar.bind(seq, self._wheel)
        c.bind('<Up>', lambda e: self._step(-1)); c.bind('<Down>', lambda e: self._step(1))
        self.bar.bind('<ButtonPress-1>', self._bar_press); self.bar.bind('<B1-Motion>', self._bar_drag)
        self.bar.bind('<ButtonRelease-1>', lambda e: setattr(self, '_drag', None))

    # ---- Treeview-compatible API -------------------------------------------------
    def get_children(self, item=''):
        return tuple(self.order)

    def exists(self, gid):
        return gid in self.data

    def delete(self, *gids):
        for gid in gids:
            self.data.pop(gid, None)
            if gid in self.order:
                self.order.remove(gid)
            if self.selected == gid:
                self.selected = None
        self.redraw()

    def selection(self):
        return (self.selected,) if self.selected in self.data else ()

    def selection_set(self, gid):
        gid = gid[0] if isinstance(gid, (tuple, list)) else gid
        if gid in self.data and gid != self.selected:
            self.selected = gid; self.see(gid); self.redraw(); self.event_generate('<<TreeviewSelect>>')

    def identify_row(self, y):
        y = int(y) + self.offset; step = self.s(self.ROW + self.GAP)
        i = (y - self.s(self.PAD)) // step
        if 0 <= i < len(self.order) and (y - self.s(self.PAD)) % step < self.s(self.ROW):
            return self.order[i]
        return ''

    def bind(self, sequence=None, func=None, add=None):
        # Mouse bindings belong to the canvas that receives the events.
        if sequence and sequence.startswith('<Button') or sequence in ('<Double-Button-1>',):
            return self.canvas.bind(sequence, func, add)
        return super().bind(sequence, func, add)

    # ---- data ------------------------------------------------------------------
    def set_rows(self, rows, pending, ready):
        """rows: ordered list of aria2 status dicts."""
        self.order = [d['gid'] for d in rows]; self.data = {d['gid']: d for d in rows}
        self.pending = pending; self.ready = ready
        if self.selected not in self.data:
            self.selected = None
        self.redraw()

    def see(self, gid):
        if gid not in self.order:
            return
        step = self.s(self.ROW + self.GAP); top = self.s(self.PAD) + self.order.index(gid) * step
        h = self.canvas.winfo_height()
        if h < 10:
            return  # not laid out yet; nothing to scroll
        if top < self.offset:
            self.offset = top
        elif top + self.s(self.ROW) > self.offset + h:
            self.offset = top + self.s(self.ROW) - h + self.s(self.PAD)

    def _content_height(self):
        return self.s(self.PAD) * 2 + max(0, len(self.order) * self.s(self.ROW + self.GAP) - self.s(self.GAP))

    def _clamp(self):
        self.offset = max(0, min(self.offset, self._content_height() - self.canvas.winfo_height()))

    # ---- drawing ---------------------------------------------------------------
    def actions_for(self, d):
        gid = d['gid']; st = d.get('status')
        if gid in self.pending or not self.ready:
            return []
        if st in ('active', 'waiting'):
            return [('pause', 'pause', 'Duraklat'), ('stop', 'cancel', 'İptal et')]
        if st == 'paused':
            return [('play', 'resume', 'Devam et'), ('stop', 'cancel', 'İptal et')]
        if st == 'complete':
            return [('folder', 'folder', 'Klasörde göster'), ('close', 'clear', 'Listeden kaldır')]
        return [('close', 'clear', 'Listeden kaldır')]

    def redraw(self):
        c = self.canvas; c.delete('all'); self._hits = []
        w = c.winfo_width(); h = c.winfo_height()
        if w < 10 or h < 10:
            return
        if not self.order:
            self._empty(w, h); self._scrollbar(h); return
        self._clamp()
        step = self.s(self.ROW + self.GAP); first = max(0, (self.offset - self.s(self.PAD)) // step)
        for i in range(first, len(self.order)):
            top = self.s(self.PAD) + i * step - self.offset
            if top > h:
                break
            self._row(self.data[self.order[i]], top, w)
        self._scrollbar(h)

    def _empty(self, w, h):
        c = self.canvas; cx = w / 2; cy = h / 2 - self.s(14)
        r = self.s(22)
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=mix(ACCENT, BG, .12), outline='')
        self.icon(c, 'download', cx, cy, ACCENT)
        c.create_text(cx, cy + self.s(38), text='Henüz indirme yok', fill=FG, font=self.f_empty)
        c.create_text(cx, cy + self.s(58), fill=MUTED, font=self.f_meta,
                      text='Bağlantıyı yukarıya yapıştır ya da tarayıcıda bir dosya indir.')

    def _row(self, d, top, w):
        c = self.canvas; s = self.s; gid = d['gid']; st = d.get('status', '')
        bottom = top + s(self.ROW); sel = gid == self.selected
        fill = SELECTED if sel else HOVER if gid == self.hover_row else CARD
        rounded_rect(c, 1, top, w - 1, bottom, s(10), fill=fill, outline=SELECTED_LINE if sel else '')
        info = self.describe(d)
        # badge
        text, color = file_type(info['name']); bx = s(12); bs = s(38); by = top + (s(self.ROW) - bs) / 2
        rounded_rect(c, bx, by, bx + bs, by + bs, s(9), fill=mix(color, fill, .16), outline='')
        c.create_text(bx + bs / 2, by + bs / 2, text=text, fill=color, font=self.f_badge)
        # actions on the right
        actions = self.actions_for(d); size = s(28); right = w - s(10)
        for icon, action, tip in reversed(actions):
            x2 = right; x1 = x2 - size; y1 = top + (s(self.ROW) - size) / 2
            hot = self.hover_btn == (gid, action)
            if hot:
                rounded_rect(c, x1, y1, x2, y1 + size, s(7), fill=mix(ACCENT, fill, .16), outline='')
            self.icon(c, icon, (x1 + x2) / 2, y1 + size / 2, ACCENT if hot else MUTED)
            self._hits.append((x1, y1, x2, y1 + size, gid, action))
            right = x1 - s(2)
        x0 = bx + bs + s(12); x_end = (right - s(8)) if actions else w - s(16)
        # name + status pill
        scolor = STATUS_COLORS.get(st, MUTED); label = info['status']
        pw = self.f_pill.measure(label) + s(14); ph = s(17)
        name = fit(self.f_name, info['name'], x_end - x0 - pw - s(8))
        ny = top + s(17)
        c.create_text(x0, ny, text=name, anchor='w', fill=FG, font=self.f_name)
        px = x0 + self.f_name.measure(name) + s(8)
        rounded_rect(c, px, ny - ph / 2, px + pw, ny + ph / 2, ph / 2, fill=mix(scolor, fill, .17), outline='')
        c.create_text(px + pw / 2, ny, text=label, fill=scolor, font=self.f_pill)
        # progress
        yb = top + s(31); bh = s(5)
        rounded_rect(c, x0, yb, x_end, yb + bh, bh / 2, fill=LINE, outline='')
        pct = info['pct']
        if pct > 0:
            rounded_rect(c, x0, yb, x0 + max(bh, (x_end - x0) * pct / 100), yb + bh, bh / 2,
                         fill=scolor if st != 'active' else ACCENT, outline='')
        # meta line
        meta = info['meta']
        mcolor = ACCENT if gid in self.pending else '#ff9caa' if st == 'error' else MUTED
        c.create_text(x0, top + s(49), text=fit(self.f_meta, meta, x_end - x0), anchor='w', fill=mcolor, font=self.f_meta)

    def _scrollbar(self, h):
        b = self.bar; b.delete('all'); total = self._content_height(); self._bar_geom = None
        if total <= h or h < 10:
            return
        bw = b.winfo_width() or self.s(6); size = max(self.s(28), h * h / total)
        y = (h - size) * self.offset / max(1, total - h)
        rounded_rect(b, 1, y, bw - 1, y + size, (bw - 2) / 2, fill='#35566b', outline='')
        self._bar_geom = (y, size, total)

    # ---- interaction -----------------------------------------------------------
    def _hit(self, x, y):
        for x1, y1, x2, y2, gid, action in self._hits:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return gid, action
        return None

    def _motion(self, e):
        row = self.identify_row(e.y) or None; btn = self._hit(e.x, e.y)
        self.canvas.configure(cursor='hand2' if btn else '')
        if (row, btn) != (self.hover_row, self.hover_btn):
            self.hover_row, self.hover_btn = row, btn; self.redraw()

    def _leave(self, e):
        if self.hover_row or self.hover_btn:
            self.hover_row = self.hover_btn = None; self.redraw()

    def _click(self, e):
        self.canvas.focus_set(); btn = self._hit(e.x, e.y); row = self.identify_row(e.y)
        if row:
            self.selection_set(row)
        if btn:
            self.on_action(*btn)

    def _double(self, e):
        row = self.identify_row(e.y)
        if row and not self._hit(e.x, e.y) and self.data[row].get('status') == 'complete':
            self.on_action(row, 'folder')

    def _wheel(self, e):
        delta = -1 if getattr(e, 'num', 0) == 4 or getattr(e, 'delta', 0) > 0 else 1
        self.offset += delta * self.s(self.ROW + self.GAP) // 2; self.redraw()

    def _step(self, n):
        if not self.order:
            return
        i = self.order.index(self.selected) + n if self.selected in self.order else 0
        self.selection_set(self.order[max(0, min(len(self.order) - 1, i))])

    def _bar_press(self, e):
        if self._bar_geom:
            y, size, total = self._bar_geom
            if not y <= e.y <= y + size:
                self.offset = (e.y - size / 2) * (total - self.canvas.winfo_height()) / max(1, self.canvas.winfo_height() - size)
                self.redraw(); y, size, total = self._bar_geom or (0, 0, 0)
            self._drag = (e.y, self.offset)

    def _bar_drag(self, e):
        if self._drag and self._bar_geom:
            y0, off0 = self._drag; _, size, total = self._bar_geom; h = self.canvas.winfo_height()
            self.offset = off0 + (e.y - y0) * (total - h) / max(1, h - size); self.redraw()


class StatTile(tk.Canvas):
    """Small metric tile: muted label above a large value."""

    def __init__(self, parent, scale, label, color=FG, **kw):
        super().__init__(parent, bg=parent.cget('bg'), highlightthickness=0, bd=0, height=scale(50), **kw)
        self.s = scale; self.label = label; self.value = '—'; self.sub = ''; self.color = color
        self.f_label = Font(family='Segoe UI', size=8); self.f_value = Font(family='Segoe UI', size=13, weight='bold')
        self.bind('<Configure>', lambda e: self.draw())

    def set(self, value, sub=''):
        if (value, sub) != (self.value, self.sub):
            self.value, self.sub = value, sub; self.draw()

    def draw(self):
        self.delete('all'); w = self.winfo_width(); h = self.winfo_height(); s = self.s
        if w < 4:
            return
        rounded_rect(self, 0, 0, w, h, s(9), fill=CARD, outline='')
        self.create_text(s(11), s(14), text=self.label, anchor='w', fill=MUTED, font=self.f_label)
        self.create_text(s(11), s(33), text=self.value, anchor='w', fill=self.color, font=self.f_value)
        if self.sub:
            x = s(11) + self.f_value.measure(self.value) + s(6)
            self.create_text(x, s(35), text=fit(self.f_label, self.sub, w - x - s(6)), anchor='w', fill=MUTED, font=self.f_label)


class RoundedPanel(tk.Canvas):
    """A rounded card; put child widgets in .inner (a Frame with the card colour)."""

    def __init__(self, parent, scale, fill=CARD, radius=9, pad=8):
        super().__init__(parent, bg=parent.cget('bg'), highlightthickness=0, bd=0, height=scale(20))
        self.fill = fill; self.radius = scale(radius); self.pad = scale(pad)
        self.inner = tk.Frame(self, bg=fill)
        self._win = self.create_window(self.pad, self.pad, window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', self._fit, add='+'); self.bind('<Configure>', self._fit, add='+')

    def _fit(self, e=None):
        w = self.winfo_width(); want = self.inner.winfo_reqheight() + 2 * self.pad
        if w > 2 * self.pad:
            self.itemconfigure(self._win, width=w - 2 * self.pad)
        if int(float(self.cget('height'))) != want:
            self.configure(height=want)
        self.delete('bg')
        rounded_rect(self, 0, 0, max(w, 2), want, self.radius, fill=self.fill, outline='', tags='bg')
        self.tag_lower('bg')


def badge(parent, scale, name, bg=CARD):
    """Small file-type badge canvas for compact rows."""
    text, color = file_type(name); size = scale(26)
    c = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
    rounded_rect(c, 0, 0, size, size, scale(7), fill=mix(color, bg, .16), outline='')
    c.create_text(size / 2, size / 2, text=text, fill=color, font=('Segoe UI', 7, 'bold'))
    return c

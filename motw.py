"""Mark-of-the-Web: tag completed downloads as coming from the Internet.

Browsers write a Zone.Identifier alternate data stream on every download so
SmartScreen, Office Protected View and similar checks run when the file is
opened. aria2 does not, so DS Downloader writes it after a job completes.
"""
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

INTERNET_ZONE = 3


def _clean_url(url):
    # Drop credentials and fragments; keep scheme, host, path and query.
    try:
        u = urlsplit(url)
    except ValueError:
        return ''
    if u.scheme not in ('http', 'https') or not u.hostname:
        return ''
    host = u.hostname + (f':{u.port}' if u.port else '')
    return urlunsplit((u.scheme, host, u.path, u.query, ''))


def zone_identifier(url=''):
    lines = ['[ZoneTransfer]', f'ZoneId={INTERNET_ZONE}']
    host = _clean_url(url) if url else ''
    if host and not any(c in host for c in '\r\n'):
        lines.append(f'HostUrl={host}')
    return '\r\n'.join(lines) + '\r\n'


def mark(path, url='', *, force_windows=False):
    """Write the Zone.Identifier stream. Returns True when written.

    Never raises: a failure here must not break the download loop.
    Non-NTFS volumes (FAT32/exFAT USB drives) cannot hold the stream.
    """
    if os.name != 'nt' and not force_windows:
        return False
    try:
        p = Path(path)
        if not p.is_absolute() or not p.is_file():
            return False
        with open(str(p) + ':Zone.Identifier', 'w', encoding='utf-8', newline='') as f:
            f.write(zone_identifier(url))
        return True
    except OSError:
        return False


def source_url(item):
    """Best URL for an aria2 status item (first file, first URI)."""
    for f in item.get('files') or []:
        for u in f.get('uris') or []:
            if u.get('uri'):
                return u['uri']
    return ''


class Marker:
    """Marks each completed aria2 job once per app run."""

    def __init__(self, writer=mark):
        self.done = set()
        self.writer = writer

    def update(self, items):
        marked = []
        for gid, d in items.items():
            if gid in self.done or d.get('status') != 'complete':
                continue
            self.done.add(gid)
            url = source_url(d)
            for f in d.get('files') or []:
                if f.get('path') and self.writer(f['path'], url):
                    marked.append(f['path'])
        return marked

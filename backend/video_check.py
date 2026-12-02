"""Pemeriksa video YouTube untuk bagian "Video UNIQLO".

Aplikasi menyimpan beberapa kandidat video per slot. Backend menanyakan
YouTube oEmbed (tanpa API key) untuk tiap kandidat, lalu aplikasi memakai yang
benar-benar publik dan boleh disematkan. Video privat/dihapus otomatis dilewati.

Status: 'ok' (publik & bisa disematkan), 'noembed' (privat atau embed dimatikan),
'missing' (tidak ditemukan), 'unknown' (YouTube tidak terjangkau).
"""
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ID_RE = re.compile(r'^[A-Za-z0-9_-]{11}$')
OK_TTL = 6 * 3600
UNKNOWN_TTL = 60
MAX_IDS = 60

_cache = {}
_lock = threading.Lock()


def _fetch(video_id, timeout=6):
    """Mengembalikan kode HTTP oEmbed (0 bila gagal terhubung). Dipisah agar mudah di-mock."""
    url = 'https://www.youtube.com/oembed?' + urllib.parse.urlencode(
        {'url': 'https://www.youtube.com/watch?v=' + video_id, 'format': 'json'})
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 UNIQLO-PLUS'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        return err.code
    except Exception:
        return 0


MIN_THUMB_WIDTH = 300  # placeholder abu-abu YouTube hanya 120x90
_thumbs = {}


def _download_thumb(video_id, timeout=6):
    url = 'https://i.ytimg.com/vi/%s/hqdefault.jpg' % video_id
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 UNIQLO-PLUS'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(2_000_000) if resp.status == 200 else None
    except Exception:
        return None


def jpeg_width(data):
    """Lebar JPEG dari penanda SOF; 0 bila bukan JPEG valid."""
    if not data or data[:2] != b'\xff\xd8':
        return 0
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            return (data[i + 7] << 8) | data[i + 8]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        i += 2 + ((data[i + 2] << 8) | data[i + 3])
    return 0


def get_thumb(video_id):
    """Bytes thumbnail asli, atau None bila placeholder/tidak ada. Di-cache."""
    if not ID_RE.match(video_id or ''):
        return None
    with _lock:
        if video_id in _thumbs:
            return _thumbs[video_id]
    data = _download_thumb(video_id)
    good = data if jpeg_width(data) >= MIN_THUMB_WIDTH else None
    if data is not None:  # jangan cache kegagalan jaringan
        with _lock:
            if len(_thumbs) > 200:
                _thumbs.clear()
            _thumbs[video_id] = good
    return good


def status_for(video_id):
    code = _fetch(video_id)
    if code == 200:
        return 'ok' if get_thumb(video_id) else 'nothumb'
    if code in (401, 403):
        return 'noembed'
    if code in (400, 404):
        return 'missing'
    return 'unknown'


def check(ids, now=None):
    """Periksa daftar ID. Mengembalikan dict {id: status}. Hasil di-cache beberapa jam."""
    now = time.time() if now is None else now
    ids = [i for i in dict.fromkeys(ids) if ID_RE.match(i)][:MAX_IDS]
    result, todo = {}, []
    with _lock:
        for video_id in ids:
            hit = _cache.get(video_id)
            if hit and hit[1] > now:
                result[video_id] = hit[0]
            else:
                todo.append(video_id)
    if todo:
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(status_for, todo))
        with _lock:
            for video_id, status in zip(todo, statuses):
                _cache[video_id] = (status, now + (UNKNOWN_TTL if status == 'unknown' else OK_TTL))
                result[video_id] = status
    return result

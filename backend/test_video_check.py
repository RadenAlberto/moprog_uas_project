#!/usr/bin/env python3
"""Uji pemeriksa video (tanpa internet; permintaan oEmbed di-mock)."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import server
import video_check


class VideoCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.httpd = server.make_server('127.0.0.1', 0, Path(cls.tmp.name) / 't.sqlite3')
        cls.base = 'http://127.0.0.1:%d' % cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close(); cls.tmp.cleanup()

    def test_status_mapping_and_endpoint(self):
        codes = {'AAAAAAAAAAA': 200, 'BBBBBBBBBBB': 401, 'CCCCCCCCCCC': 404, 'DDDDDDDDDDD': 0}
        video_check._cache.clear()
        original = video_check._fetch
        video_check._fetch = lambda vid, timeout=6: codes[vid]
        og_thumb = video_check.get_thumb
        video_check.get_thumb = lambda vid: b'x'
        try:
            ids = ','.join(codes) + ',bukan-id,AAAAAAAAAAA'
            with urllib.request.urlopen(self.base + '/api/videos/check?ids=' + ids) as r:
                body = json.loads(r.read())
        finally:
            video_check._fetch = original
            video_check.get_thumb = og_thumb
        self.assertEqual(body['status'], {'AAAAAAAAAAA': 'ok', 'BBBBBBBBBBB': 'noembed',
                                          'CCCCCCCCCCC': 'missing', 'DDDDDDDDDDD': 'unknown'})

    def test_jpeg_width_and_thumb_filter(self):
        def jpeg(w):  # SOI + SOF0 minimal
            return b'\xff\xd8\xff\xc0\x00\x11\x08\x01\xe0' + w.to_bytes(2, 'big') + b'\x03' + b'\x00' * 9
        self.assertEqual(video_check.jpeg_width(jpeg(480)), 480)
        self.assertEqual(video_check.jpeg_width(b'junk'), 0)
        video_check._thumbs.clear()
        original = video_check._download_thumb
        video_check._download_thumb = lambda vid, timeout=6: jpeg(120) if vid == 'AAAAAAAAAAA' else jpeg(480)
        try:
            self.assertIsNone(video_check.get_thumb('AAAAAAAAAAA'))   # placeholder
            self.assertIsNotNone(video_check.get_thumb('BBBBBBBBBBB'))
            with urllib.request.urlopen(self.base + '/api/videos/thumb/BBBBBBBBBBB') as r:
                self.assertEqual(r.headers['Content-Type'], 'image/jpeg')
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(self.base + '/api/videos/thumb/AAAAAAAAAAA')
        finally:
            video_check._download_thumb = original

    def test_results_are_cached_except_unknown(self):
        video_check._cache.clear()
        calls = []
        original = video_check._fetch
        video_check._fetch = lambda vid, timeout=6: (calls.append(vid) or (200 if vid == 'AAAAAAAAAAA' else 0))
        og_thumb = video_check.get_thumb
        video_check.get_thumb = lambda vid: b'x'
        try:
            video_check.check(['AAAAAAAAAAA', 'DDDDDDDDDDD'], now=1000)
            video_check.check(['AAAAAAAAAAA', 'DDDDDDDDDDD'], now=1120)  # 2 menit kemudian
        finally:
            video_check._fetch = original
            video_check.get_thumb = og_thumb
        self.assertEqual(calls.count('AAAAAAAAAAA'), 1)  # ok di-cache
        self.assertEqual(calls.count('DDDDDDDDDDD'), 2)  # unknown dicek lagi


if __name__ == '__main__':
    unittest.main()

#!/usr/bin/env python3
"""Uji integrasi Midtrans (tanpa internet; permintaan ke Midtrans di-mock).

Jalankan dari folder backend:  python -m unittest -v test_midtrans
"""
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

os.environ['MIDTRANS_SERVER_KEY'] = 'SB-Mid-server-TESTKEY'
import midtrans_gateway
import server


def call(base, method, path, body=None, token=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method=method)
    if body is not None:
        req.add_header('Content-Type', 'application/json')
    if token:
        req.add_header('Authorization', 'Bearer ' + token)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def notif(mid_id, status, gross='115000.00', code='200', fraud='accept', key='SB-Mid-server-TESTKEY'):
    return {'order_id': mid_id, 'status_code': code, 'gross_amount': gross,
            'transaction_status': status, 'fraud_status': fraud, 'payment_type': 'bank_transfer',
            'transaction_id': 'trx-1',
            'signature_key': midtrans_gateway.signature_for(mid_id, code, gross, key)}


class MidtransTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.httpd = server.make_server('127.0.0.1', 0, Path(cls.tmp.name) / 't.sqlite3')
        cls.base = 'http://127.0.0.1:%d' % cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        _, reg = call(cls.base, 'POST', '/api/auth/register',
                      {'name': 'Tester', 'email': 'mid@test.id', 'phone': '08123456789', 'password': 'rahasia123'})
        cls.token = reg['token']
        orders = [{'id': oid, 'createdAt': '2026-12-03T10:00:00', 'subtotal': 100000, 'total': 115000,
                   'shippingFee': 15000, 'paymentMethod': pm,
                   'gatewayRef': 'PALSU-123',  # klien tidak boleh bisa membuat Paid sendiri
                   'items': [{'productId': 'E495975-000', 'name': 'Test', 'price': 100000, 'quantity': 1, 'size': 'M'}]}
                  for oid, pm in (('ORD-1', 'Virtual Account'), ('ORD-2', 'Virtual Account'), ('ORD-COD', 'COD (Bayar di Tempat)'))]
        st, _ = call(cls.base, 'POST', '/api/member/sync',
                     {'cart': [], 'wishlist': [], 'activities': [], 'reviews': [], 'member': {}, 'orders': orders}, cls.token)
        assert st == 200
        cls.sent = []

        def fake(method, url, payload=None, timeout=20):
            cls.sent.append((method, url, payload))
            if method == 'POST':
                return 201, {'token': 'snap-token-xyz', 'redirect_url': 'https://app.sandbox.midtrans.com/snap/v4/redirection/snap-token-xyz'}
            mid = url.rsplit('/', 2)[-2]
            return 200, dict(notif(mid, 'settlement'))
        midtrans_gateway._request = fake

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close(); cls.tmp.cleanup()

    def status_of(self, oid):
        with server.Handler.store.connect() as db:
            return db.execute('SELECT payment_status FROM orders WHERE id=?', (oid,)).fetchone()[0]

    def test_01_client_gateway_ref_does_not_mark_paid(self):
        self.assertEqual(self.status_of('ORD-1'), 'Pending')

    def test_02_simulate_payment_disabled(self):
        self.assertEqual(call(self.base, 'POST', '/api/orders/ORD-1/simulate-payment', {}, self.token)[0], 403)

    def test_03_token_requires_auth_and_rejects_cod(self):
        self.assertEqual(call(self.base, 'POST', '/api/orders/ORD-1/midtrans/token', {})[0], 401)
        self.assertEqual(call(self.base, 'POST', '/api/orders/ORD-COD/midtrans/token', {}, self.token)[0], 409)

    def test_04_token_amount_comes_from_database_and_webhook_flow(self):
        code, body = call(self.base, 'POST', '/api/orders/ORD-1/midtrans/token', {'gross_amount': 1}, self.token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body['gross_amount'], 115000)
        self.assertTrue(body['redirect_url'].startswith('https://app.sandbox.midtrans.com'))
        method, url, payload = self.sent[-1]
        self.assertEqual(url, midtrans_gateway.SNAP_SANDBOX)
        self.assertEqual(payload['transaction_details']['gross_amount'], 115000)
        self.assertTrue(payload['callbacks']['finish'].endswith('/payment/finish'))
        mid = body['midtrans_order_id']
        # signature palsu ditolak
        bad = notif(mid, 'settlement'); bad['signature_key'] = 'x' * 128
        self.assertEqual(call(self.base, 'POST', '/api/midtrans/notification', bad)[0], 403)
        self.assertEqual(self.status_of('ORD-1'), 'Pending')
        # nominal tidak cocok -> tidak jadi Paid
        wrong = notif(mid, 'settlement', gross='1000.00')
        call(self.base, 'POST', '/api/midtrans/notification', wrong)
        self.assertEqual(self.status_of('ORD-1'), 'Pending')
        # pending lalu settlement
        self.assertEqual(call(self.base, 'POST', '/api/midtrans/notification', notif(mid, 'pending'))[0], 200)
        self.assertEqual(self.status_of('ORD-1'), 'Pending')
        code, res = call(self.base, 'POST', '/api/midtrans/notification', notif(mid, 'settlement'))
        self.assertEqual((code, res['payment_status']), (200, 'Paid'))
        self.assertEqual(self.status_of('ORD-1'), 'Paid')
        # notifikasi expire yang telat tidak menurunkan Paid
        call(self.base, 'POST', '/api/midtrans/notification', notif(mid, 'expire'))
        self.assertEqual(self.status_of('ORD-1'), 'Paid')
        # token ulang pada pesanan Paid
        self.assertTrue(call(self.base, 'POST', '/api/orders/ORD-1/midtrans/token', {}, self.token)[1]['already_paid'])

    def test_05_unknown_order_with_valid_signature_is_ignored(self):
        code, res = call(self.base, 'POST', '/api/midtrans/notification', notif('TIDAK-ADA-1', 'settlement'))
        self.assertEqual((code, res.get('ignored')), (200, True))

    def test_06_sync_uses_status_api(self):
        code, body = call(self.base, 'POST', '/api/orders/ORD-2/midtrans/token', {}, self.token)
        self.assertEqual(code, 200, body)
        self.assertEqual(self.status_of('ORD-2'), 'Pending')
        code, res = call(self.base, 'POST', '/api/orders/ORD-2/midtrans/sync', {}, self.token)
        self.assertEqual((code, res['payment_status']), (200, 'Paid'))
        self.assertEqual(self.status_of('ORD-2'), 'Paid')

    def test_07_finish_page(self):
        with urllib.request.urlopen(self.base + '/payment/finish') as r:
            self.assertIn(b'Pembayaran diproses', r.read())

    def test_08_status_mapping(self):
        m = midtrans_gateway.map_status
        self.assertEqual([m('settlement'), m('capture', 'accept'), m('capture', 'challenge'), m('pending'),
                          m('expire'), m('deny'), m('cancel'), m('refund'), m('xyz')],
                         ['Paid', 'Paid', 'Pending', 'Pending', 'Failed', 'Failed', 'Failed', 'Refunded', None])


if __name__ == '__main__':
    unittest.main()

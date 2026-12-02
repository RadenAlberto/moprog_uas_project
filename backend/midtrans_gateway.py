"""Integrasi Midtrans Snap (Sandbox/Production) untuk backend UNIQLO PLUS.

Hanya memakai library standar Python. Alur:

  1. Flutter membuat pesanan  -> status pembayaran 'Pending'
  2. Flutter memanggil POST /api/orders/{id}/midtrans/token
     -> server membuat transaksi Snap, mengembalikan token + redirect_url
  3. Flutter membuka redirect_url (WebView), pelanggan membayar di halaman Midtrans
  4. Midtrans memanggil POST /api/midtrans/notification (webhook)
     dan/atau Flutter memanggil POST /api/orders/{id}/midtrans/sync
     -> server memperbarui payment_status menjadi 'Paid' / 'Failed' / dst.

SERVER KEY hanya boleh ada di backend (environment variable atau file .env),
tidak boleh dimasukkan ke aplikasi Flutter.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

SNAP_SANDBOX = 'https://app.sandbox.midtrans.com/snap/v1/transactions'
SNAP_PRODUCTION = 'https://app.midtrans.com/snap/v1/transactions'
API_SANDBOX = 'https://api.sandbox.midtrans.com/v2'
API_PRODUCTION = 'https://api.midtrans.com/v2'

SCHEMA = """
CREATE TABLE IF NOT EXISTS midtrans_payments (
  midtrans_order_id TEXT PRIMARY KEY,
  order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  gross_amount INTEGER NOT NULL,
  snap_token TEXT NOT NULL DEFAULT '',
  redirect_url TEXT NOT NULL DEFAULT '',
  transaction_status TEXT NOT NULL DEFAULT '',
  payment_type TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_midtrans_order ON midtrans_payments(order_id);
"""


# -- konfigurasi ---------------------------------------------------------------

def _load_dotenv():
    """Baca backend/.env (KEY=VALUE per baris) tanpa menimpa variabel yang sudah ada."""
    path = HERE / '.env'
    if not path.is_file():
        return
    for line in path.read_text(encoding='utf8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def server_key():
    return os.environ.get('MIDTRANS_SERVER_KEY', '').strip()


def is_production():
    return os.environ.get('MIDTRANS_IS_PRODUCTION', 'false').strip().lower() in ('1', 'true', 'yes')


def enabled():
    """True bila Server Key sudah diisi. Bila False, backend memakai mode simulasi lama."""
    return bool(server_key())


def _snap_url():
    return SNAP_PRODUCTION if is_production() else SNAP_SANDBOX


def _api_url():
    return API_PRODUCTION if is_production() else API_SANDBOX


def _auth_header():
    raw = (server_key() + ':').encode('utf8')
    return 'Basic ' + base64.b64encode(raw).decode('ascii')


def migrate(db):
    db.executescript(SCHEMA)


# -- HTTP ke Midtrans ----------------------------------------------------------

def _request(method, url, payload=None, timeout=20):
    """Mengembalikan (http_status, dict). Dipisah supaya mudah di-mock saat pengujian."""
    data = None if payload is None else json.dumps(payload).encode('utf8')
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header('Accept', 'application/json')
    req.add_header('Content-Type', 'application/json')
    req.add_header('Authorization', _auth_header())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as err:
        try:
            body = json.loads(err.read() or b'{}')
        except ValueError:
            body = {}
        return err.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        return 0, {'error_messages': ['Tidak dapat terhubung ke Midtrans: %s' % err]}


# -- util ----------------------------------------------------------------------

def make_midtrans_order_id(order_id):
    """order_id Midtrans: unik per percobaan, maks 50 karakter, hanya [A-Za-z0-9-_~.]."""
    safe = re.sub(r'[^A-Za-z0-9\-_~.]', '_', str(order_id))[:34]
    return '%s-%d' % (safe, int(time.time()))


def signature_for(order_id, status_code, gross_amount, key=None):
    raw = (str(order_id) + str(status_code) + str(gross_amount) + (key if key is not None else server_key()))
    return hashlib.sha512(raw.encode('utf8')).hexdigest()


def verify_signature(body):
    expected = signature_for(body.get('order_id', ''), body.get('status_code', ''), body.get('gross_amount', ''))
    return hmac.compare_digest(expected, str(body.get('signature_key', '')))


def map_status(transaction_status, fraud_status=''):
    """Terjemahkan status Midtrans ke payment_status backend. None = abaikan."""
    ts = str(transaction_status or '').lower()
    fs = str(fraud_status or '').lower()
    if ts == 'settlement':
        return 'Paid'
    if ts == 'capture':  # kartu kredit
        return 'Paid' if fs in ('', 'accept') else 'Pending'
    if ts in ('pending', 'authorize'):
        return 'Pending'
    if ts in ('deny', 'cancel', 'expire', 'failure'):
        return 'Failed'
    if ts in ('refund', 'partial_refund', 'chargeback', 'partial_chargeback'):
        return 'Refunded'
    return None


# -- buat transaksi Snap -------------------------------------------------------

def create_snap_transaction(db, order, user, finish_url=''):
    """Buat transaksi Snap untuk pesanan. Nominal diambil dari database, bukan dari Flutter.

    Mengembalikan (http_status, payload_untuk_flutter).
    """
    gross = int(round(float(order['total_price'] or 0)))
    if gross < 1:
        return 409, {'error': 'Total pesanan tidak valid untuk pembayaran online.'}
    mid_id = make_midtrans_order_id(order['id'])
    name = str(user['name'] or 'Member').strip() or 'Member'
    body = {
        'transaction_details': {'order_id': mid_id, 'gross_amount': gross},
        'item_details': [{'id': str(order['id'])[:50], 'price': gross, 'quantity': 1,
                          'name': ('Pesanan UNIQLO PLUS %s' % order['id'])[:50]}],
        'customer_details': {
            'first_name': name[:50],
            'email': str(user['email'] or '')[:100],
            'phone': str(user['phone'] or '')[:19],
        },
    }
    if finish_url:
        body['callbacks'] = {'finish': finish_url}
    status, resp = _request('POST', _snap_url(), body)
    if status not in (200, 201) or not resp.get('token'):
        msgs = resp.get('error_messages') or [resp.get('status_message') or 'Midtrans menolak permintaan.']
        return 502, {'error': 'Gagal membuat transaksi Midtrans: ' + '; '.join(map(str, msgs))}
    now = int(time.time())
    db.execute('''INSERT INTO midtrans_payments(midtrans_order_id,order_id,gross_amount,snap_token,redirect_url,created_at,updated_at)
                  VALUES(?,?,?,?,?,?,?)''',
               (mid_id, order['id'], gross, resp['token'], resp.get('redirect_url', ''), now, now))
    db.commit()
    return 200, {'ok': True, 'token': resp['token'], 'redirect_url': resp.get('redirect_url', ''),
                 'midtrans_order_id': mid_id, 'gross_amount': gross, 'sandbox': not is_production()}


# -- terapkan status ke pesanan ------------------------------------------------

def apply_status(db, mid_id, transaction_status, fraud_status='', payment_type='', transaction_id='', gross_amount=None):
    """Perbarui payment_status pesanan. Mengembalikan (order_id, payment_status_baru) atau (None, None)."""
    pay = db.execute('SELECT * FROM midtrans_payments WHERE midtrans_order_id=?', (mid_id,)).fetchone()
    if not pay:
        return None, None
    if gross_amount is not None and int(round(float(gross_amount))) != int(pay['gross_amount']):
        return pay['order_id'], None  # nominal tidak cocok -> abaikan
    order = db.execute('SELECT * FROM orders WHERE id=?', (pay['order_id'],)).fetchone()
    if not order:
        return None, None
    now = int(time.time())
    db.execute('UPDATE midtrans_payments SET transaction_status=?,payment_type=?,updated_at=? WHERE midtrans_order_id=?',
               (str(transaction_status), str(payment_type or ''), now, mid_id))
    new = map_status(transaction_status, fraud_status)
    current = str(order['payment_status'] or '')
    final = current
    cancelled = str(order['order_status'] or '').lower() in ('dibatalkan', 'cancelled', 'canceled')
    snapshot = json.loads(order['order_json'] or '{}')
    if new == 'Paid' and current.lower() not in ('paid', 'dibayar', 'refunded'):
        if cancelled:
            snapshot['midtransPaidAfterCancel'] = True  # uang masuk setelah pesanan dibatalkan: admin perlu refund
        else:
            final = 'Paid'
    elif new == 'Failed' and current.lower() in ('pending', 'menunggu', 'failed'):
        final = 'Failed'
    elif new == 'Refunded' and current.lower() in ('paid', 'dibayar'):
        final = 'Refunded'
    elif new == 'Pending' and current.lower() in ('failed',):
        final = 'Pending'  # pelanggan mencoba metode lain
    snapshot['paymentStatus'] = final
    snapshot['midtrans'] = {'orderId': mid_id, 'transactionId': str(transaction_id or ''),
                            'transactionStatus': str(transaction_status), 'paymentType': str(payment_type or ''),
                            'updatedAt': time.strftime('%Y-%m-%dT%H:%M:%S')}
    if final == 'Paid' and current.lower() not in ('paid', 'dibayar'):
        snapshot['paymentConfirmedAt'] = time.strftime('%Y-%m-%dT%H:%M:%S')
        snapshot['paymentSimulated'] = False
    db.execute('UPDATE orders SET payment_status=?,order_json=? WHERE id=?',
               (final, json.dumps(snapshot, ensure_ascii=False), order['id']))
    db.commit()
    return order['id'], final


def handle_notification(db, body):
    """Webhook Midtrans. Mengembalikan (http_status, payload, order_id, payment_status)."""
    if not enabled():
        return 503, {'error': 'Midtrans belum dikonfigurasi.'}, None, None
    if not verify_signature(body):
        return 403, {'error': 'Signature tidak valid.'}, None, None
    oid, final = apply_status(db, str(body.get('order_id', '')), body.get('transaction_status'),
                              body.get('fraud_status', ''), body.get('payment_type', ''),
                              body.get('transaction_id', ''), body.get('gross_amount'))
    if oid is None:
        # Signature valid tetapi order tidak dikenal (mis. tombol "Test notification" di dashboard).
        return 200, {'ok': True, 'ignored': True}, None, None
    return 200, {'ok': True, 'payment_status': final}, oid, final


def sync_order(db, order):
    """Tanya langsung ke Midtrans (Status API) untuk transaksi terbaru milik pesanan.

    Berguna saat webhook tidak bisa menjangkau server lokal (localhost).
    Mengembalikan (http_status, payload).
    """
    pay = db.execute('SELECT * FROM midtrans_payments WHERE order_id=? ORDER BY created_at DESC LIMIT 1',
                     (order['id'],)).fetchone()
    if not pay:
        return 404, {'error': 'Belum ada transaksi Midtrans untuk pesanan ini.'}
    status, resp = _request('GET', '%s/%s/status' % (_api_url(), pay['midtrans_order_id']))
    if status == 404 or str(resp.get('status_code', '')) == '404':
        return 200, {'ok': True, 'payment_status': order['payment_status'], 'midtrans_status': 'belum_dipilih'}
    if status != 200:
        return 502, {'error': 'Gagal menghubungi Midtrans.'}
    # Status API juga menyertakan signature_key; tolak respons yang tidak cocok.
    if resp.get('signature_key') and not verify_signature(resp):
        return 502, {'error': 'Signature respons Midtrans tidak valid.'}
    oid, final = apply_status(db, pay['midtrans_order_id'], resp.get('transaction_status'),
                              resp.get('fraud_status', ''), resp.get('payment_type', ''),
                              resp.get('transaction_id', ''), resp.get('gross_amount'))
    return 200, {'ok': True, 'payment_status': final or order['payment_status'],
                 'midtrans_status': resp.get('transaction_status', '')}

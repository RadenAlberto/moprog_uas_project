// SUMBER/REFERENSI: JS interop mengacu pada dokumentasi dart:js_interop (https://dart.dev/interop/js-interop) dan Midtrans Snap.js.
import 'dart:js_interop';

// Didefinisikan di web/index.html.
@JS('uqSnapPay')
external JSPromise<JSString> _uqSnapPay(
    JSString src, JSString clientKey, JSString token);

@JS('uqSnapHide')
external void _uqSnapHide();

/// Flutter Web: Snap.js bisa dipakai.
bool get snapPopupSupported => true;

/// Menampilkan jendela pembayaran Midtrans di atas halaman aplikasi.
/// Mengembalikan 'success', 'pending', 'error', atau 'close'.
Future<String> openSnapPopup({
  required String snapJsUrl,
  required String clientKey,
  required String token,
}) async {
  final result =
      await _uqSnapPay(snapJsUrl.toJS, clientKey.toJS, token.toJS).toDart;
  return result.toDart;
}

/// Menutup jendela Snap (dipanggil setelah pembayaran terkonfirmasi).
void hideSnapPopup() {
  try {
    _uqSnapHide();
  } catch (_) {}
}

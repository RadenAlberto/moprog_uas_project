// Membuka Midtrans Snap sebagai jendela di atas aplikasi (khusus Flutter Web).
// Di platform lain, file stub dipakai dan pembayaran memakai WebView.
export 'snap_launcher_stub.dart'
    if (dart.library.js_interop) 'snap_launcher_web.dart';

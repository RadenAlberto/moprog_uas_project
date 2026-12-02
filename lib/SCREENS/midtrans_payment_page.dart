import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../PROVIDERS/auth_provider.dart';
import '../SERVICES/api_service.dart';
import '../UTILS/app_theme.dart';
import '../UTILS/formatters.dart';
import '../UTILS/toast.dart';

/// Halaman pembayaran Midtrans (Snap).
///
/// Alur: server membuat transaksi -> halaman bayar Midtrans dibuka di browser
/// -> halaman ini menanyakan status ke server (otomatis tiap beberapa detik dan
/// saat aplikasi kembali dibuka) sampai pembayaran berstatus Paid.
///
/// Mengembalikan `true` bila pembayaran berhasil, `false`/`null` bila pembeli
/// memilih membayar nanti.
class MidtransPaymentPage extends StatefulWidget {
  const MidtransPaymentPage({super.key, required this.orderId});

  final String orderId;

  @override
  State<MidtransPaymentPage> createState() => _MidtransPaymentPageState();
}

class _MidtransPaymentPageState extends State<MidtransPaymentPage>
    with WidgetsBindingObserver {
  String? _redirectUrl;
  double? _amount;
  String? _error;
  bool _loading = true;
  bool _checking = false;
  bool _failed = false;
  Timer? _poller;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _createPayment();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _poller?.cancel();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Pembeli kembali dari browser/aplikasi bank: cek status segera.
    if (state == AppLifecycleState.resumed && _redirectUrl != null) {
      _check(silent: true);
    }
  }

  Future<void> _createPayment() async {
    setState(() {
      _loading = true;
      _error = null;
      _failed = false;
    });
    final api = context.read<ApiService>();
    final response = await api.createMidtransPayment(widget.orderId);
    if (!mounted) return;

    if (!response.ok) {
      setState(() {
        _loading = false;
        _error = response.error ?? 'Gagal membuat pembayaran.';
      });
      return;
    }
    if (response.body?['already_paid'] == true) {
      await _finish();
      return;
    }
    final url = response.body?['redirect_url']?.toString() ?? '';
    if (url.isEmpty) {
      setState(() {
        _loading = false;
        _error = 'Server tidak mengirim alamat pembayaran.';
      });
      return;
    }
    setState(() {
      _loading = false;
      _redirectUrl = url;
      _amount = (response.body?['gross_amount'] as num?)?.toDouble();
    });
    await _openPaymentPage();
    _poller?.cancel();
    _poller = Timer.periodic(const Duration(seconds: 4), (_) => _check(silent: true));
  }

  Future<void> _openPaymentPage() async {
    final url = _redirectUrl;
    if (url == null) return;
    var opened = false;
    try {
      opened = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
    } catch (_) {}
    if (!opened && mounted) {
      showAppToast(context, 'Tidak bisa membuka browser. Coba tombol "Buka halaman pembayaran".',
          color: Colors.red.shade700, icon: Icons.error_outline);
    }
  }

  Future<void> _check({bool silent = false}) async {
    if (_checking || !mounted) return;
    _checking = true;
    if (!silent) setState(() {});
    final api = context.read<ApiService>();
    final status = (await api.syncMidtransPayment(widget.orderId))?.toLowerCase();
    _checking = false;
    if (!mounted) return;
    if (status == 'paid') {
      await _finish();
    } else if (status == 'failed') {
      _poller?.cancel();
      setState(() => _failed = true);
    } else if (!silent) {
      setState(() {});
      showAppToast(context, 'Pembayaran belum diterima. Selesaikan pembayaran di halaman Midtrans.',
          color: Colors.orange.shade800, icon: Icons.hourglass_bottom);
    }
  }

  Future<void> _finish() async {
    _poller?.cancel();
    final auth = context.read<AuthProvider>();
    await auth.refreshServerData(); // tarik status Paid dari server ke aplikasi
    if (!mounted) return;
    Navigator.of(context).pop(true);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Pembayaran'),
        backgroundColor: Colors.white,
        foregroundColor: Colors.black,
        elevation: 0,
        leading: IconButton(
          icon: const Icon(Icons.close),
          onPressed: () => Navigator.of(context).pop(false),
        ),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _error != null
                  ? _buildError()
                  : _buildWaiting(),
        ),
      ),
    );
  }

  Widget _buildError() {
    return Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        const Icon(Icons.error_outline, size: 48, color: AppColors.red),
        const SizedBox(height: 12),
        Text(_error!, textAlign: TextAlign.center),
        const SizedBox(height: 20),
        ElevatedButton(
          onPressed: _createPayment,
          style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.red, foregroundColor: Colors.white),
          child: const Text('COBA LAGI'),
        ),
        TextButton(
          onPressed: () => Navigator.of(context).pop(false),
          child: const Text('Bayar nanti'),
        ),
      ],
    );
  }

  Widget _buildWaiting() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 12),
        Icon(
          _failed ? Icons.cancel_outlined : Icons.hourglass_bottom,
          size: 56,
          color: _failed ? AppColors.red : Colors.orange,
        ),
        const SizedBox(height: 12),
        Text(
          _failed ? 'Pembayaran gagal atau kedaluwarsa' : 'Menunggu pembayaran',
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 8),
        if (_amount != null)
          Text(
            'Total ${formatRupiah(_amount!)} - pesanan ${widget.orderId}',
            textAlign: TextAlign.center,
            style: const TextStyle(color: AppColors.muted),
          ),
        const SizedBox(height: 16),
        Text(
          _failed
              ? 'Transaksi ini tidak dapat dilanjutkan. Buat pembayaran baru untuk mencoba lagi.'
              : 'Halaman pembayaran Midtrans dibuka di browser. Pilih metode, selesaikan '
                  'pembayaran, lalu kembali ke aplikasi ini. Status diperbarui otomatis.',
          textAlign: TextAlign.center,
        ),
        const SizedBox(height: 8),
        const Text(
          'Mode uji (Sandbox): tidak ada uang sungguhan yang dipindahkan.',
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 12, color: AppColors.muted),
        ),
        const Spacer(),
        if (_failed)
          ElevatedButton.icon(
            onPressed: _createPayment,
            icon: const Icon(Icons.refresh),
            label: const Text('BUAT PEMBAYARAN BARU'),
            style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.red, foregroundColor: Colors.white),
          )
        else ...[
          ElevatedButton.icon(
            onPressed: _openPaymentPage,
            icon: const Icon(Icons.open_in_new),
            label: const Text('BUKA HALAMAN PEMBAYARAN'),
            style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.red, foregroundColor: Colors.white),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: _checking ? null : () => _check(),
            icon: _checking
                ? const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.refresh),
            label: const Text('SAYA SUDAH BAYAR, CEK STATUS'),
          ),
        ],
        TextButton(
          onPressed: () => Navigator.of(context).pop(false),
          child: const Text('Bayar nanti'),
        ),
      ],
    );
  }
}

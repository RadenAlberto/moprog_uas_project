// SUMBER/REFERENSI: Intent tel/mailto/share mengacu pada dokumentasi url_launcher
// (https://pub.dev/packages/url_launcher) dan share_plus (https://pub.dev/packages/share_plus).
import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import '../UTILS/app_theme.dart';
import '../UTILS/external_link.dart';
import '../UTILS/toast.dart';
import 'ui_kit.dart';

/// Kartu "Hubungi kami" yang memakai INTENT sistem Android/iOS:
///  - tel:    membuka aplikasi telepon,
///  - mailto: membuka aplikasi email dengan subjek yang sudah terisi,
///  - share:  membuka lembar bagikan (WhatsApp, Telegram, dll).
/// Materi: Intents (UAS Mobile Programming). Paket: url_launcher, share_plus.
class ContactIntentsCard extends StatelessWidget {
  const ContactIntentsCard({super.key});

  // Ubah sesuai kontak resmi bila diperlukan.
  static const String phone = '+6281234567890';
  static const String email = 'halo@uniqloplus.id';

  Future<void> _call(BuildContext context) async {
    final ok = await _tryLaunch(Uri(scheme: 'tel', path: phone));
    if (!ok && context.mounted) {
      showAppToast(context, 'Perangkat ini tidak bisa melakukan panggilan.',
          icon: Icons.phone_disabled_outlined);
    }
  }

  Future<void> _mail(BuildContext context) async {
    final uri = Uri(
      scheme: 'mailto',
      path: email,
      queryParameters: {'subject': 'Bantuan UNIQLO PLUS'},
    );
    final ok = await _tryLaunch(uri);
    if (!ok && context.mounted) {
      showAppToast(context, 'Tidak ada aplikasi email di perangkat ini.',
          icon: Icons.mail_outline);
    }
  }

  Future<void> _share(BuildContext context) async {
    try {
      await SharePlus.instance.share(
        ShareParams(
          text: 'Belanja LifeWear lebih mudah di aplikasi UNIQLO PLUS!',
          subject: 'UNIQLO PLUS',
        ),
      );
    } catch (_) {
      if (context.mounted) {
        showAppToast(context, 'Fitur bagikan belum tersedia di perangkat ini.');
      }
    }
  }

  Future<bool> _tryLaunch(Uri uri) async {
    try {
      return await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {
      return false;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: cardDecoration(radius: 14, border: true, shadow: false),
      child: Column(
        children: [
          ListTile(
            leading: const Icon(Icons.phone_outlined, color: AppColors.red),
            title: const Text('Telepon layanan pelanggan'),
            subtitle: const Text(phone),
            onTap: () => _call(context),
          ),
          const Divider(height: 1, color: AppColors.line),
          ListTile(
            leading: const Icon(Icons.mail_outline, color: AppColors.red),
            title: const Text('Kirim email'),
            subtitle: const Text(email),
            onTap: () => _mail(context),
          ),
          const Divider(height: 1, color: AppColors.line),
          ListTile(
            leading: const Icon(Icons.share_outlined, color: AppColors.red),
            title: const Text('Bagikan aplikasi'),
            onTap: () => _share(context),
          ),
          const Divider(height: 1, color: AppColors.line),
          ListTile(
            leading: const Icon(Icons.public, color: AppColors.red),
            title: const Text('Buka situs UNIQLO Indonesia'),
            onTap: () => openExternalUrl(context, 'https://www.uniqlo.com/id/'),
          ),
        ],
      ),
    );
  }
}

import '../MODELS/video_model.dart';
import '../SERVICES/api_service.dart';
import 'video_data.dart';

/// Memilih kandidat video yang benar-benar bisa diputar (publik + boleh
/// disematkan) dengan bertanya ke server. Bila server/YouTube tidak terjangkau
/// (status unknown), kandidat pertama dipakai apa adanya.
class VideoCatalog {
  static Future<List<VideoItem>>? _cached;

  static Future<List<VideoItem>> load(ApiService api, {bool force = false}) {
    if (force) _cached = null;
    return _cached ??= _resolve(api);
  }

  static Future<List<VideoItem>> _resolve(ApiService api) async {
    final ids = <String>{for (final v in kVideos) ...v.youtubeIds}.toList();
    final status = await api.checkVideos(ids);
    var anyKnown = false;
    final result = <VideoItem>[];
    for (final video in kVideos) {
      String? pick;
      for (final id in video.youtubeIds) {
        if (status[id] == 'ok') {
          pick = id;
          break;
        }
      }
      if (pick == null) {
        // Tidak ada yang terverifikasi: jika semua kandidat jelas buruk -> kosong.
        final unknown = video.youtubeIds.where((i) => (status[i] ?? 'unknown') == 'unknown');
        pick = unknown.isNotEmpty ? unknown.first : '';
      }
      anyKnown = anyKnown || status.isNotEmpty;
      result.add(video.withResolved(pick));
    }
    if (!anyKnown) _cached = null; // jangan simpan hasil bila server tak terjangkau
    return result;
  }
}

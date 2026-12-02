import 'dart:math' as math;

import '../MODELS/pricing.dart';
import '../MODELS/store_model.dart';

/// Jarak garis lurus (haversine) antara dua koordinat, dalam kilometer.
double distanceKm(double lat1, double lng1, double lat2, double lng2) {
  const earthRadiusKm = 6371.0;
  double rad(double deg) => deg * math.pi / 180;
  final dLat = rad(lat2 - lat1);
  final dLng = rad(lng2 - lng1);
  final a = math.pow(math.sin(dLat / 2), 2) +
      math.cos(rad(lat1)) *
          math.cos(rad(lat2)) *
          math.pow(math.sin(dLng / 2), 2);
  return earthRadiusKm * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a));
}

/// Hasil hitung ongkir: dari toko mana, berapa km, berapa Rupiah.
class ShippingQuote {
  const ShippingQuote({
    required this.store,
    required this.distanceKm,
    required this.billableKm,
    required this.fee,
  });

  /// Toko asal pengiriman (toko terdekat dari rumah pembeli).
  final StoreLocation store;

  /// Jarak asli toko ke rumah.
  final double distanceKm;

  /// Jarak yang ditagih: dibulatkan ke atas, minimal 1 km.
  final int billableKm;

  /// Ongkir = [billableKm] x tarif per km.
  final double fee;

  String get distanceLabel => '${distanceKm.toStringAsFixed(1)} km';
}

class ShippingCalculator {
  ShippingCalculator._();

  /// Ongkir untuk jarak [km]: dibulatkan ke atas ke km penuh (minimal 1 km),
  /// lalu dikali [PricingRules.shippingPerKm].
  static double feeForDistance(double km) => billableKmFor(km) * PricingRules.shippingPerKm;

  static int billableKmFor(double km) => math.max(1, km.ceil());

  /// Mencari toko terdekat dari lokasi rumah ([homeLat], [homeLng]) lalu
  /// menghitung ongkirnya. Toko tanpa koordinat dilewati. Mengembalikan
  /// `null` bila tidak ada toko yang punya koordinat.
  static ShippingQuote? quote({
    required double homeLat,
    required double homeLng,
    required Iterable<StoreLocation> stores,
  }) {
    StoreLocation? nearest;
    var nearestKm = double.infinity;
    for (final store in stores) {
      final lat = store.latitude;
      final lng = store.longitude;
      if (lat == null || lng == null) continue;
      final km = distanceKm(homeLat, homeLng, lat, lng);
      if (km < nearestKm) {
        nearestKm = km;
        nearest = store;
      }
    }
    if (nearest == null) return null;
    return ShippingQuote(
      store: nearest,
      distanceKm: nearestKm,
      billableKm: billableKmFor(nearestKm),
      fee: feeForDistance(nearestKm),
    );
  }
}

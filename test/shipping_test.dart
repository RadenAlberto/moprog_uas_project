import 'package:flutter_test/flutter_test.dart';

import 'package:project_uts/MODELS/pricing.dart';
import 'package:project_uts/MODELS/store_model.dart';
import 'package:project_uts/SERVICES/shipping_calculator.dart';

StoreLocation _store(String id, double? lat, double? lng) => StoreLocation(
      id: id,
      name: 'UNIQLO $id',
      mall: id,
      city: 'Jakarta',
      address: 'Jl. $id',
      latitude: lat,
      longitude: lng,
    );

void main() {
  test('tarif ongkir Rp1.500 per km', () {
    expect(PricingRules.shippingPerKm, 1500);
  });

  test('jarak haversine masuk akal (Monas ke Bundaran HI sekitar 2 km)', () {
    final km = distanceKm(-6.1754, 106.8272, -6.1950, 106.8230);
    expect(km, inInclusiveRange(2.0, 2.4));
    expect(distanceKm(-6.2, 106.8, -6.2, 106.8), 0);
  });

  test('ongkir dibulatkan ke atas ke km penuh, minimal 1 km', () {
    expect(ShippingCalculator.feeForDistance(0), 1500);
    expect(ShippingCalculator.feeForDistance(0.4), 1500);
    expect(ShippingCalculator.feeForDistance(1.0), 1500);
    expect(ShippingCalculator.feeForDistance(1.01), 3000);
    expect(ShippingCalculator.feeForDistance(7.3), 12000);
    expect(ShippingCalculator.feeForDistance(10), 15000);
  });

  test('toko terdekat dipilih dan toko tanpa koordinat dilewati', () {
    final far = _store('far', -6.9, 107.6);
    final near = _store('near', -6.21, 106.85);
    final noCoords = _store('none', null, null);

    final quote = ShippingCalculator.quote(
      homeLat: -6.2,
      homeLng: 106.84,
      stores: [noCoords, far, near],
    );
    expect(quote, isNotNull);
    expect(quote!.store.id, 'near');
    expect(quote.billableKm, quote.distanceKm.ceil());
    expect(quote.fee, quote.billableKm * 1500);
  });

  test('tidak ada toko berkoordinat berarti tidak ada kutipan', () {
    final quote = ShippingCalculator.quote(
      homeLat: -6.2,
      homeLng: 106.84,
      stores: [_store('none', null, null)],
    );
    expect(quote, isNull);
  });

  test('calculatePrice memakai ongkir hasil jarak, tetap bisa digratiskan', () {
    final base = calculatePrice(subtotal: 100000, isMember: false);
    expect(base.shippingFee, PricingRules.baseShipping);

    final byDistance = calculatePrice(
      subtotal: 100000,
      isMember: false,
      shippingFee: 10500,
    );
    expect(byDistance.shippingFee, 10500);
    expect(byDistance.total, 100000 + 10500);

    final empty = calculatePrice(
      subtotal: 0,
      isMember: false,
      shippingFee: 10500,
    );
    expect(empty.shippingFee, 0);
  });
}

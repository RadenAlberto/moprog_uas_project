/// Platform non-web: popup Snap tidak tersedia.
bool get snapPopupSupported => false;

Future<String> openSnapPopup({
  required String snapJsUrl,
  required String clientKey,
  required String token,
}) async {
  throw UnsupportedError('Snap popup hanya tersedia di Flutter Web.');
}

void hideSnapPopup() {}

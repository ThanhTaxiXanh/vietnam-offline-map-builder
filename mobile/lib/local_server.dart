import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart' show rootBundle;

/// Máy chủ nhỏ chạy trong ứng dụng.
///
/// Phục vụ trang bản đồ và các gói `.pmtiles` đã tải về máy, có hỗ trợ Range
/// để PMTiles chỉ đọc phần cần xem. Nhờ vậy bản đồ hiện được ngay trên máy mà
/// không cần Worker phục vụ trang, không cần CORS và không gửi token đi đâu cả.
class LocalServer {
  LocalServer({
    required this.mapsDir,
    required this.labelsFile,
    required this.baseUrl,
    required this.readToken,
  });

  final Future<Directory> Function() mapsDir;
  final Future<File> Function() labelsFile;
  final String Function() baseUrl;
  final Future<String?> Function() readToken;
  HttpServer? _server;

  Future<Uri> start() async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    _server = server;
    server.listen(_handle);
    return Uri(scheme: 'http', host: '127.0.0.1', port: server.port);
  }

  Future<void> stop() async {
    await _server?.close(force: true);
    _server = null;
  }

  Future<void> _handle(HttpRequest request) async {
    try {
      final path = request.uri.path;
      if (path == '/' || path == '/index.html') {
        await _page(request);
        return;
      }
      if (path == '/local.json') {
        await _manifest(request);
        return;
      }
      if (path == '/labels.geojson') {
        await _labels(request);
        return;
      }
      if (path.startsWith('/vendor/')) {
        await _vendor(request, path.substring('/vendor/'.length));
        return;
      }
      if (path.startsWith('/tiles/')) {
        await _tile(request, path.substring('/tiles/'.length));
        return;
      }
      await _close(request, HttpStatus.notFound);
    } catch (error) {
      await _close(request, HttpStatus.internalServerError);
    }
  }

  Future<void> _close(HttpRequest request, int status) async {
    try {
      request.response.statusCode = status;
      await request.response.close();
    } catch (error) {
      // Kết nối đã đóng: không còn gì để làm.
    }
  }

  Future<void> _page(HttpRequest request) async {
    final data = await rootBundle.load('assets/app/index.html');
    final bytes = data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
    final response = request.response
      ..statusCode = HttpStatus.ok
      ..headers.contentType = ContentType.html
      ..headers.set(HttpHeaders.cacheControlHeader, 'no-cache')
      ..headers.set('x-content-type-options', 'nosniff');
    response.add(bytes);
    await response.close();
  }

  Future<void> _manifest(HttpRequest request) async {
    final directory = await mapsDir();
    final packages = <Map<String, Object>>[];
    for (final entity in directory.listSync()) {
      if (entity is! File || !entity.path.endsWith('.pmtiles')) {
        continue;
      }
      final slug = entity.uri.pathSegments.last.replaceAll('.pmtiles', '');
      final size = entity.lengthSync();
      packages.add(<String, Object>{
        'slug': slug,
        'name': slug == 'national' ? 'Toàn quốc' : slug,
        'bytes': size,
        'url': '/tiles/$slug.pmtiles',
      });
    }
    packages.sort((Map<String, Object> a, Map<String, Object> b) =>
        (a['slug'] as String) == 'national' ? -1 : (a['slug'] as String).compareTo(b['slug'] as String));
    final response = request.response
      ..statusCode = HttpStatus.ok
      ..headers.contentType = ContentType.json
      ..headers.set(HttpHeaders.cacheControlHeader, 'no-store');
    response.write(jsonEncode(<String, Object>{'mode': 'local', 'packages': packages}));
    await response.close();
  }

  /// Nhãn tỉnh/thành: lấy một lần từ API rồi giữ trên máy, nên lần sau xem
  /// bản đồ không cần mạng và không cần token.
  Future<void> _labels(HttpRequest request) async {
    final file = await labelsFile();
    if (!file.existsSync() || file.lengthSync() == 0) {
      final token = await readToken();
      final base = baseUrl().trim();
      if (token == null || token.isEmpty || base.isEmpty) {
        await _close(request, HttpStatus.notFound);
        return;
      }
      final uri = Uri.parse(
        '${base.replaceAll(RegExp(r'/+$'), '')}/objects/v1/labels/provinces.geojson',
      );
      final client = HttpClient();
      try {
        final apiRequest = await client.getUrl(uri);
        apiRequest.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
        final apiResponse = await apiRequest.close();
        if (apiResponse.statusCode != HttpStatus.ok) {
          await _close(request, HttpStatus.notFound);
          return;
        }
        final buffer = <int>[];
        await for (final chunk in apiResponse) {
          buffer.addAll(chunk);
        }
        await file.parent.create(recursive: true);
        await file.writeAsBytes(buffer);
      } finally {
        client.close(force: true);
      }
    }
    final bytes = await file.readAsBytes();
    final response = request.response
      ..statusCode = HttpStatus.ok
      ..headers.contentType = ContentType('application', 'geo+json', charset: 'utf-8')
      ..headers.set(HttpHeaders.cacheControlHeader, 'no-cache');
    response.add(bytes);
    await response.close();
  }

  Future<void> _vendor(HttpRequest request, String name) async {
    const allowed = <String>{
      'maplibre-gl.js',
      'maplibre-gl.css',
      'pmtiles.js',
    };
    if (!allowed.contains(name)) {
      await _close(request, HttpStatus.notFound);
      return;
    }
    final data = await rootBundle.load('assets/app/vendor/$name');
    final bytes = data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
    final type = name.endsWith('.css')
        ? ContentType('text', 'css', charset: 'utf-8')
        : ContentType('application', 'javascript', charset: 'utf-8');
    final response = request.response
      ..statusCode = HttpStatus.ok
      ..headers.contentType = type
      ..headers.set(HttpHeaders.cacheControlHeader, 'public, max-age=31536000, immutable')
      ..headers.set(HttpHeaders.contentLengthHeader, '${bytes.length}');
    if (request.method != 'HEAD') {
      response.add(bytes);
    }
    await response.close();
  }

  Future<void> _tile(HttpRequest request, String name) async {    if (name.isEmpty || name.contains('..') || name.contains('/')) {
      await _close(request, HttpStatus.forbidden);
      return;
    }
    final directory = await mapsDir();
    final file = File('${directory.path}/$name');
    if (!await file.exists()) {
      await _close(request, HttpStatus.notFound);
      return;
    }
    final stat = await file.stat();
    final size = stat.size;
    // PMTiles giữ ETag từ lần đọc đầu và gửi lại trong các Range request.
    // Thiếu ETag khiến pmtiles.js báo "non-matching ETag undefined".
    final etag = '"${size}-${stat.modified.microsecondsSinceEpoch}"';
    final range = request.headers.value(HttpHeaders.rangeHeader);
    if (request.method == 'HEAD' || range == null) {
      final response = request.response
        ..statusCode = HttpStatus.ok
        ..headers.contentType = ContentType.binary
        ..headers.set(HttpHeaders.acceptRangesHeader, 'bytes')
        ..headers.set(HttpHeaders.etagHeader, etag)
        ..headers.set(HttpHeaders.lastModifiedHeader, HttpDate.format(stat.modified))
        ..headers.set(HttpHeaders.contentLengthHeader, '$size');
      if (request.method != 'HEAD') {
        await response.addStream(file.openRead());
      }
      await response.close();
      return;
    }

    final match = RegExp(r'^bytes=(\d*)-(\d*)$').firstMatch(range.trim());
    if (match == null) {
      await _rangeNotSatisfiable(request, size);
      return;
    }
    final from = match.group(1) ?? '';
    final to = match.group(2) ?? '';
    if (from.isEmpty && to.isEmpty) {
      await _rangeNotSatisfiable(request, size);
      return;
    }

    var start = from.isEmpty ? size - int.parse(to) : int.parse(from);
    if (start < 0) {
      start = 0;
    }
    var end = to.isEmpty ? size - 1 : int.parse(to);
    if (end > size - 1) {
      end = size - 1;
    }
    if (start >= size || start > end) {
      await _rangeNotSatisfiable(request, size);
      return;
    }

    final length = end - start + 1;
    final response = request.response
      ..statusCode = HttpStatus.partialContent
      ..headers.contentType = ContentType.binary
      ..headers.set(HttpHeaders.acceptRangesHeader, 'bytes')
      ..headers.set(HttpHeaders.etagHeader, etag)
      ..headers.set(HttpHeaders.lastModifiedHeader, HttpDate.format(stat.modified))
      ..headers.set(HttpHeaders.contentRangeHeader, 'bytes $start-$end/$size')
      ..headers.set(HttpHeaders.contentLengthHeader, '$length');
    await response.addStream(file.openRead(start, end + 1));
    await response.close();
  }

  Future<void> _rangeNotSatisfiable(HttpRequest request, int size) async {
    final response = request.response
      ..statusCode = HttpStatus.requestedRangeNotSatisfiable
      ..headers.set(HttpHeaders.contentRangeHeader, 'bytes */$size');
    await response.close();
  }
}

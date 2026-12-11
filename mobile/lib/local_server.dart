import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart' show rootBundle;

/// Máy chủ nhỏ chạy trong ứng dụng.
///
/// Phục vụ trang bản đồ và các gói `.pmtiles` đã tải về máy, có hỗ trợ Range
/// để PMTiles chỉ đọc phần cần xem. Nhờ vậy bản đồ hiện được ngay trên máy mà
/// không cần Worker phục vụ trang, không cần CORS và không gửi token đi đâu cả.
class LocalServer {
  LocalServer({required this.mapsDir});

  final Future<Directory> Function() mapsDir;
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

  Future<void> _tile(HttpRequest request, String name) async {
    if (name.isEmpty || name.contains('..') || name.contains('/')) {
      await _close(request, HttpStatus.forbidden);
      return;
    }
    final directory = await mapsDir();
    final file = File('${directory.path}/$name');
    if (!await file.exists()) {
      await _close(request, HttpStatus.notFound);
      return;
    }
    final size = await file.length();
    final range = request.headers.value(HttpHeaders.rangeHeader);
    if (range == null) {
      final response = request.response
        ..statusCode = HttpStatus.ok
        ..headers.contentType = ContentType.binary
        ..headers.set(HttpHeaders.acceptRangesHeader, 'bytes')
        ..headers.set(HttpHeaders.contentLengthHeader, '$size');
      await response.addStream(file.openRead());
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

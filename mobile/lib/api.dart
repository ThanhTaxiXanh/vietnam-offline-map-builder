import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

class MapPackage {
  MapPackage({required this.slug, required this.name, required this.file, required this.bytes});

  final String slug;
  final String name;
  final String file;
  final int bytes;
}

class MapCatalog {
  MapCatalog({
    required this.bucket,
    required this.national,
    required this.provinces,
    required this.routingBytes,
    required this.verifiedAt,
  });

  final String bucket;
  final MapPackage national;
  final List<MapPackage> provinces;
  final int routingBytes;
  final String? verifiedAt;

  factory MapCatalog.fromJson(Map<String, dynamic> json) {
    final nationalJson = (json['national'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final national = MapPackage(
      slug: 'national',
      name: 'Toàn quốc',
      file: (nationalJson['file'] as String?) ?? 'v1/national/vietnam.pmtiles',
      bytes: (nationalJson['bytes'] as num?)?.toInt() ?? 0,
    );

    final provinces = <MapPackage>[];
    for (final entry in (json['provinces'] as List<dynamic>?) ?? const <dynamic>[]) {
      final item = entry as Map<String, dynamic>;
      final slug = (item['slug'] as String?) ?? '';
      provinces.add(MapPackage(
        slug: slug,
        name: (item['name'] as String?) ?? slug,
        file: (item['file'] as String?) ?? 'v1/provinces/$slug/$slug.pmtiles',
        bytes: (item['bytes'] as num?)?.toInt() ?? 0,
      ));
    }

    final routing = json['routing'] as Map<String, dynamic>?;
    return MapCatalog(
      bucket: (json['bucket'] as String?) ?? '',
      national: national,
      provinces: provinces,
      routingBytes: (routing?['bytes'] as num?)?.toInt() ?? 0,
      verifiedAt: json['verified_at_utc'] as String?,
    );
  }
}

class MapApi {
  MapApi({required this.baseUrl, required this.token});

  final String baseUrl;
  final String token;

  String get root => baseUrl.trim().replaceAll(RegExp(r'/+$'), '');

  Uri _uri(String path) => Uri.parse('$root$path');

  Map<String, String> get _headers => <String, String>{'authorization': 'Bearer $token'};

  Future<Map<String, dynamic>> health() async {
    final response = await http.get(_uri('/health')).timeout(const Duration(seconds: 20));
    return _decode(response);
  }

  Future<MapCatalog> catalog() async {
    if (token.isEmpty) {
      throw const HttpException('chưa nhập token');
    }
    final response =
        await http.get(_uri('/catalog'), headers: _headers).timeout(const Duration(seconds: 30));
    return MapCatalog.fromJson(_decode(response));
  }

  /// Tải trọn một gói bản đồ và ghi ra [target]. Không giữ trong bộ nhớ.
  Future<void> download(
    String key,
    File target, {
    void Function(int received, int total)? onProgress,
  }) async {
    final client = http.Client();
    try {
      final request = http.Request('GET', _uri('/objects/$key'));
      request.headers.addAll(_headers);
      final response = await client.send(request).timeout(const Duration(seconds: 60));
      if (response.statusCode == 401) {
        throw const HttpException('token không đúng (401)');
      }
      if (response.statusCode != 200) {
        throw HttpException('máy chủ trả về ${response.statusCode}');
      }
      final total = response.contentLength ?? 0;
      final sink = target.openWrite();
      var received = 0;
      try {
        await for (final chunk in response.stream) {
          received += chunk.length;
          sink.add(chunk);
          onProgress?.call(received, total);
        }
      } finally {
        await sink.flush();
        await sink.close();
      }
    } finally {
      client.close();
    }
  }

  Map<String, dynamic> _decode(http.Response response) {
    if (response.statusCode == 401) {
      throw const HttpException('token không đúng (401)');
    }
    if (response.statusCode != 200) {
      throw HttpException('máy chủ trả về ${response.statusCode}');
    }
    final decoded = jsonDecode(utf8.decode(response.bodyBytes));
    if (decoded is Map<String, dynamic>) {
      return decoded;
    }
    throw const HttpException('phản hồi không phải JSON object');
  }
}

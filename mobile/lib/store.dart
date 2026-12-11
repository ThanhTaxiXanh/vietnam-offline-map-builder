import 'dart:io';

import 'package:path_provider/path_provider.dart';

/// Giữ token và các gói bản đồ trong thư mục riêng của ứng dụng.
/// Không có token trong mã nguồn; tệp token không rời khỏi thiết bị.
class Store {
  Future<Directory> _dir(String name) async {
    final root = await getApplicationSupportDirectory();
    final directory = Directory('${root.path}/$name');
    if (!directory.existsSync()) {
      await directory.create(recursive: true);
    }
    return directory;
  }

  Future<String?> readToken() async {
    final directory = await _dir('config');
    final file = File('${directory.path}/token.txt');
    if (!file.existsSync()) {
      return null;
    }
    final value = (await file.readAsString()).trim();
    return value.isEmpty ? null : value;
  }

  Future<void> writeToken(String token) async {
    final directory = await _dir('config');
    await File('${directory.path}/token.txt').writeAsString(token.trim());
  }

  Future<Directory> mapsDir() => _dir('maps');

  /// Nhãn tỉnh/thành: sinh một lần từ polygon ADM1, dùng lại khi không có mạng.
  Future<File> labelsFile() async {
    final root = await getApplicationSupportDirectory();
    return File('${root.path}/labels.geojson');
  }

  Future<File> fileFor(String slug) async {
    final directory = await mapsDir();
    return File('${directory.path}/$slug.pmtiles');
  }

  Future<List<File>> downloaded() async {
    final directory = await mapsDir();
    return directory
        .listSync()
        .whereType<File>()
        .where((file) => file.path.endsWith('.pmtiles'))
        .toList();
  }

  Future<int> totalBytes() async {
    var total = 0;
    for (final file in await downloaded()) {
      total += file.lengthSync();
    }
    return total;
  }

  Future<void> delete(String slug) async {
    final file = await fileFor(slug);
    if (file.existsSync()) {
      await file.delete();
    }
  }
}

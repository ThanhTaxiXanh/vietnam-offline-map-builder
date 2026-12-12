import 'package:flutter/material.dart';
import 'package:webview_flutter/webview_flutter.dart';

import 'api.dart';
import 'store.dart';

String humanSize(int bytes) {
  if (bytes <= 0) {
    return '0 B';
  }
  if (bytes < 1024 * 1024) {
    return '${(bytes / 1024).round()} KB';
  }
  return '${(bytes / 1024 / 1024).toStringAsFixed(1)} MB';
}

/// Bản đồ: trang do máy chủ nhỏ trong ứng dụng phục vụ, đọc các gói .pmtiles đã
/// tải về máy. Tách riêng thành WebView để phần quản lý gói và cài đặt là Dart
/// thuần, thay được bằng renderer native sau này mà không đổi phần còn lại.
class MapTab extends StatefulWidget {
  const MapTab({
    super.key,
    required this.localUrl,
    required this.onlineUrl,
    required this.token,
    required this.generation,
  });

  final String? localUrl;
  final String onlineUrl;
  final String token;
  final int generation;

  @override
  State<MapTab> createState() => _MapTabState();
}

class _MapTabState extends State<MapTab> {
  bool _online = false;

  @override
  Widget build(BuildContext context) {
    final local = widget.localUrl;
    final online = widget.onlineUrl.isEmpty
        ? null
        : '${widget.onlineUrl}/#token=${Uri.encodeComponent(widget.token)}';
    final url = _online ? online : local;
    return Column(
      children: <Widget>[
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
          child: SegmentedButton<bool>(
            segments: const <ButtonSegment<bool>>[
              ButtonSegment<bool>(
                value: false,
                icon: Icon(Icons.offline_pin_outlined),
                label: Text('Offline'),
              ),
              ButtonSegment<bool>(
                value: true,
                icon: Icon(Icons.cloud_outlined),
                label: Text('Online'),
              ),
            ],
            selected: <bool>{_online},
            onSelectionChanged: (selection) =>
                setState(() => _online = selection.first),
          ),
        ),
        Expanded(
          child: url == null
              ? const Center(child: CircularProgressIndicator())
              : MapWebView(
                  key: ValueKey('$url|${widget.generation}'),
                  url: url,
                ),
        ),
      ],
    );
  }
}

class MapWebView extends StatefulWidget {
  const MapWebView({super.key, required this.url});

  final String url;

  @override
  State<MapWebView> createState() => _MapWebViewState();
}

class _MapWebViewState extends State<MapWebView> {
  late final WebViewController _controller;

  @override
  void initState() {
    super.initState();
    _controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(const Color(0xFFF7F5F2))
      ..loadRequest(Uri.parse(widget.url));
  }

  @override
  Widget build(BuildContext context) => WebViewWidget(controller: _controller);
}

class PackagesTab extends StatefulWidget {
  const PackagesTab({
    super.key,
    required this.api,
    required this.catalog,
    required this.store,
    required this.onChanged,
  });

  final MapApi api;
  final MapCatalog? catalog;
  final Store store;
  final VoidCallback? onChanged;

  @override
  State<PackagesTab> createState() => _PackagesTabState();
}

class _PackagesTabState extends State<PackagesTab> {
  final Map<String, double> _progress = <String, double>{};
  Set<String> _stored = <String>{};
  int _total = 0;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  @override
  void didUpdateWidget(covariant PackagesTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.catalog != widget.catalog) {
      _refresh();
    }
  }

  Future<void> _refresh() async {
    final files = await widget.store.downloaded();
    final total = await widget.store.totalBytes();
    if (!mounted) {
      return;
    }
    setState(() {
      _stored = files
          .map((file) => file.uri.pathSegments.last.replaceAll('.pmtiles', ''))
          .toSet();
      _total = total;
    });
    widget.onChanged?.call();
  }

  Future<void> _download(MapPackage package) async {
    if (widget.api.token.isEmpty) {
      _snack('Nhập token trong tab Cài đặt trước');
      return;
    }
    final file = await widget.store.fileFor(package.slug);
    setState(() => _progress[package.slug] = 0);
    try {
      await widget.api.download(
        package.file,
        file,
        onProgress: (received, total) {
          if (!mounted) {
            return;
          }
          setState(() {
            _progress[package.slug] = total > 0 ? received / total : 0;
          });
        },
      );
      await _refresh();
      _snack('Đã tải ${package.name} (${humanSize(file.lengthSync())})');
    } catch (error) {
      if (file.existsSync()) {
        await file.delete();
      }
      _snack('Tải thất bại: $error');
    } finally {
      if (mounted) {
        setState(() => _progress.remove(package.slug));
      }
    }
  }

  Future<void> _delete(MapPackage package) async {
    await widget.store.delete(package.slug);
    await _refresh();
    _snack('Đã xóa ${package.name} khỏi máy');
  }

  void _snack(String text) {
    if (!mounted) {
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  @override
  Widget build(BuildContext context) {
    final catalog = widget.catalog;
    if (catalog == null) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Text(
            'Chưa có catalog. Nhập token và bấm "Lưu và kết nối" trong tab Cài đặt.',
            textAlign: TextAlign.center,
          ),
        ),
      );
    }
    final packages = <MapPackage>[catalog.national, ...catalog.provinces];
    return ListView.separated(
      padding: const EdgeInsets.symmetric(vertical: 8),
      itemCount: packages.length + 1,
      separatorBuilder: (BuildContext context, int index) => const Divider(height: 1),
      itemBuilder: (BuildContext context, int index) {
        if (index == 0) {
          return Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
            child: Text(
              'Đã tải ${_stored.length} gói · ${humanSize(_total)} trên máy',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          );
        }
        final package = packages[index - 1];
        final progress = _progress[package.slug];
        final stored = _stored.contains(package.slug);
        return ListTile(
          title: Text(package.name),
          subtitle: Text(
            '${humanSize(package.bytes)}${stored ? ' · đã có trên máy' : ''}',
          ),
          trailing: progress != null
              ? SizedBox(width: 96, child: LinearProgressIndicator(value: progress))
              : Row(
                  mainAxisSize: MainAxisSize.min,
                  children: <Widget>[
                    IconButton(
                      tooltip: 'Tải về máy',
                      icon: const Icon(Icons.download_outlined),
                      onPressed: () => _download(package),
                    ),
                    IconButton(
                      tooltip: 'Xóa khỏi máy',
                      icon: const Icon(Icons.delete_outline),
                      onPressed: stored ? () => _delete(package) : null,
                    ),
                  ],
                ),
        );
      },
    );
  }
}

class SettingsTab extends StatefulWidget {
  const SettingsTab({
    super.key,
    required this.baseUrl,
    required this.token,
    required this.status,
    required this.busy,
    required this.onSave,
    required this.onRefresh,
  });

  final String baseUrl;
  final String token;
  final String status;
  final bool busy;
  final Future<void> Function(String baseUrl, String token) onSave;
  final Future<void> Function() onRefresh;

  @override
  State<SettingsTab> createState() => _SettingsTabState();
}

class _SettingsTabState extends State<SettingsTab> {
  late final TextEditingController _baseUrl =
      TextEditingController(text: widget.baseUrl);
  late final TextEditingController _token = TextEditingController(text: widget.token);

  @override
  void dispose() {
    _baseUrl.dispose();
    _token.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: <Widget>[
        TextField(
          controller: _baseUrl,
          keyboardType: TextInputType.url,
          autocorrect: false,
          decoration: const InputDecoration(
            labelText: 'Địa chỉ API',
            border: OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _token,
          obscureText: true,
          autocorrect: false,
          enableSuggestions: false,
          decoration: const InputDecoration(
            labelText: 'MAP_API_TOKEN',
            border: OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 8),
        Text(
          'Token chỉ lưu trong thư mục riêng của ứng dụng trên máy này. '
          'Không commit, không gửi cho ai.',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: widget.busy
              ? null
              : () => widget.onSave(_baseUrl.text.trim(), _token.text.trim()),
          child: const Text('Lưu và kết nối'),
        ),
        const SizedBox(height: 8),
        OutlinedButton(
          onPressed: widget.busy ? null : () => widget.onRefresh(),
          child: const Text('Kết nối lại'),
        ),
        const SizedBox(height: 16),
        Text(widget.status),
      ],
    );
  }
}

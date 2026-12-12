import 'package:flutter/material.dart';

import 'api.dart';
import 'local_server.dart';
import 'screens.dart';
import 'store.dart';

const String kDefaultBaseUrl =
    'https://vietnam-offline-map-api.thanhtaxibacgiang.workers.dev';

void main() => runApp(const VietnamMapApp());

class VietnamMapApp extends StatelessWidget {
  const VietnamMapApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Bản đồ Việt Nam',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(useMaterial3: true, colorSchemeSeed: const Color(0xFF0B6B4F)),
      home: const HomePage(),
    );
  }
}

class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  final Store _store = Store();
  LocalServer? _server;
  String? _localUrl;
  int _mapGeneration = 0;
  String _baseUrl = kDefaultBaseUrl;
  String _token = '';
  MapCatalog? _catalog;
  String _status = 'Chưa kết nối';
  bool _busy = false;
  int _tab = 0;

  @override
  void initState() {
    super.initState();
    _startServer();
    _loadSettings();
  }

  @override
  void dispose() {
    _server?.stop();
    super.dispose();
  }

  /// Trang bản đồ và các gói đã tải do máy chủ trong ứng dụng phục vụ.
  Future<void> _startServer() async {
    final server = LocalServer(
      mapsDir: _store.mapsDir,
      labelsFile: _store.labelsFile,
      baseUrl: () => _baseUrl,
      readToken: _store.readToken,
    );
    try {
      final uri = await server.start();
      if (!mounted) {
        await server.stop();
        return;
      }
      setState(() {
        _server = server;
        _localUrl = uri.toString();
      });
    } catch (error) {
      if (!mounted) {
        return;
      }
      setState(() => _status = 'Không mở được máy chủ trong ứng dụng: $error');
    }
  }

  Future<void> _loadSettings() async {
    final token = await _store.readToken();
    if (!mounted) {
      return;
    }
    setState(() => _token = token ?? '');
  }

  MapApi get _api => MapApi(baseUrl: _baseUrl, token: _token);

  Future<void> _connect() async {
    setState(() {
      _busy = true;
      _status = 'Đang kết nối…';
    });
    try {
      final catalog = await _api.catalog();
      if (!mounted) {
        return;
      }
      setState(() {
        _catalog = catalog;
        _status = 'Đã kết nối · ${catalog.provinces.length} tỉnh/thành · '
            '${catalog.provinces.length + 1} gói bản đồ';
        _busy = false;
      });
    } catch (error) {
      if (!mounted) {
        return;
      }
      setState(() {
        _status = 'Lỗi: $error';
        _busy = false;
      });
    }
  }

  Future<void> _save(String baseUrl, String token) async {
    setState(() {
      _baseUrl = baseUrl;
      _token = token;
    });
    await _store.writeToken(token);
    await _connect();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Bản đồ Việt Nam'),
        actions: <Widget>[
          if (_busy)
            const Padding(
              padding: EdgeInsets.all(16),
              child: SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            ),
        ],
      ),
      body: IndexedStack(
        index: _tab,
        children: <Widget>[
          MapTab(
            localUrl: _localUrl,
            onlineUrl: _baseUrl.trim().replaceAll(RegExp(r'/+
          PackagesTab(
            api: _api,
            catalog: _catalog,
            store: _store,
            onChanged: () => setState(() => _mapGeneration++),
          ),
          SettingsTab(
            baseUrl: _baseUrl,
            token: _token,
            status: _status,
            busy: _busy,
            onSave: _save,
            onRefresh: _connect,
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (int index) => setState(() => _tab = index),
        destinations: const <NavigationDestination>[
          NavigationDestination(
            icon: Icon(Icons.map_outlined),
            selectedIcon: Icon(Icons.map),
            label: 'Bản đồ',
          ),
          NavigationDestination(
            icon: Icon(Icons.download_outlined),
            selectedIcon: Icon(Icons.download),
            label: 'Gói bản đồ',
          ),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            selectedIcon: Icon(Icons.settings),
            label: 'Cài đặt',
          ),
        ],
      ),
    );
  }
}
), ''),
            token: _token,
            generation: _mapGeneration,
          ),
          PackagesTab(
            api: _api,
            catalog: _catalog,
            store: _store,
            onChanged: () => setState(() => _mapGeneration++),
          ),
          SettingsTab(
            baseUrl: _baseUrl,
            token: _token,
            status: _status,
            busy: _busy,
            onSave: _save,
            onRefresh: _connect,
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (int index) => setState(() => _tab = index),
        destinations: const <NavigationDestination>[
          NavigationDestination(
            icon: Icon(Icons.map_outlined),
            selectedIcon: Icon(Icons.map),
            label: 'Bản đồ',
          ),
          NavigationDestination(
            icon: Icon(Icons.download_outlined),
            selectedIcon: Icon(Icons.download),
            label: 'Gói bản đồ',
          ),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            selectedIcon: Icon(Icons.settings),
            label: 'Cài đặt',
          ),
        ],
      ),
    );
  }
}

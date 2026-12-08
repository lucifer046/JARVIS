/// The phone video's entry point (usertests/videos, D283). Copied into a scratch copy of mobile/ by
/// phone_build.py, never into the app itself: the real screens (HomeScreen and everything under it) with a FakeLink in
/// place of the network. Events and command answers come from the recorder's fake Jarvis, a JSON-lines socket at
/// $JARVIS_SOCKET (the protocol of jarvis/ipc/socket.py). Nothing is sent anywhere.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

import 'home.dart';
import 'pc.dart';
import 'theme.dart';

/// A PcLink that talks to the recorder's socket: `events` from a subscribed connection, `post` over a second one.
class FakeLink extends PcLink {
  FakeLink()
      : super(PcInfo(lan: '192.168.1.7', tailscale: null, port: 8766, fingerprint: 'AA', token: 't', deviceId: 'demo-phone'));

  final _ev = StreamController<Map<String, dynamic>>.broadcast();
  final _au = StreamController<Uint8List>.broadcast();
  Socket? _cmd;
  final _waiting = <String, Completer<dynamic>>{};
  var _next = 1;

  String get _path => Platform.environment['JARVIS_SOCKET'] ?? '';

  @override
  Stream<Map<String, dynamic>> get events => _ev.stream;
  @override
  Stream<Uint8List> get audio => _au.stream;

  /// One JSON-lines connection to the socket; each line read goes to [onLine].
  Future<Socket> _open(void Function(Map<String, dynamic>) onLine) async {
    final s = await Socket.connect(InternetAddress(_path, type: InternetAddressType.unix), 0);
    s.cast<List<int>>().transform(utf8.decoder).transform(const LineSplitter()).listen((line) {
      onLine(jsonDecode(line) as Map<String, dynamic>);
    });
    return s;
  }

  @override
  Future<void> connect() async {
    final events = await _open((m) { if (m['event'] != null) _ev.add(m); });
    events.write('${jsonEncode({'v': 1, 'id': 's', 'origin': 'phone', 'cmd': 'subscribe', 'args': {}})}\n');
    _cmd = await _open((m) => _waiting.remove(m['id'])?.complete(m['ok'] == true ? m['result'] : null));
    state = LinkState.online;
    notifyListeners();
  }

  @override
  Future<dynamic> post(String command, [Map<String, dynamic> args = const {}]) {
    final id = 'p${_next++}';
    final done = Completer<dynamic>();
    _waiting[id] = done;
    _cmd?.write('${jsonEncode({'v': 1, 'id': id, 'origin': 'phone', 'cmd': command, 'args': args})}\n');
    return done.future;
  }

  @override
  Future<dynamic> files(String folder, [String path = '']) => post('files', {'folder': folder, 'path': path});
  @override
  void send(Map<String, dynamic> message) {}
  @override
  void sendBytes(List<int> frame) {}
  @override
  void resumed() {}
  @override
  Future<void> close() async {}
}

/// The app in dark mode, straight on the home screen (no pairing: the fake link is always "online").
void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final link = FakeLink();
  looks.load().then((_) => runApp(ListenableBuilder(
        listenable: looks,
        builder: (context, _) => MaterialApp(
          title: 'Jarvis',
          debugShowCheckedModeBanner: false,
          theme: themeFor(Look.forCharacter(looks.character, false)),
          darkTheme: themeFor(Look.forCharacter(looks.character, true)),
          themeMode: ThemeMode.dark,
          home: HomeScreen(link: link, onForget: ([String? note]) async {}),
        ),
      )));
}

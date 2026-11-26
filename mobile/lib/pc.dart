/// The link to the PC (v1.31, D163): one pinned HTTPS client, the live WebSocket, and the commands.
///
///   final link = PcLink(info);          // info: what pairing saved (addresses, port, fingerprint, token)
///   link.connect();                     // tries the last address that worked, then the other; reconnects by itself
///   link.events.listen(...);            // every event the PC publishes (the web UI's events)
///   await link.post('ask', {'text': 'what time is it'});
///
/// Security: the PC's certificate is self-signed. The app trusts NO certificate authority here; it accepts only
/// the one certificate whose SHA-256 fingerprint came in the pairing QR (pinning), on the LAN and over Tailscale
/// alike. Every request carries the device token. Binary WebSocket frames start with one tag byte:
/// "M" mic audio (phone -> PC), "A" reply audio (PC -> phone), "S" stop playing (PC -> phone).
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';

const _tryTimeout = Duration(milliseconds: 1500); // each address gets 1.5 s before the other is tried
const _fileTimeout = Duration(seconds: 15); // a file transfer's start over mobile data may take a while
const _pingEvery = Duration(seconds: 15);
const _maxBackoff = Duration(seconds: 15);

// ---------- what pairing saved ----------

/// The paired PC: its two addresses, port, certificate fingerprint, and this phone's token and id.
class PcInfo {
  PcInfo({required this.lan, required this.tailscale, required this.port, required this.fingerprint,
      required this.token, required this.deviceId, this.last = ''});

  String? lan; // the PC's Wi-Fi address (it may change; the PC tells us in hello)
  String? tailscale; // the PC's Tailscale address (works at home and on mobile data)
  final int port;
  final String fingerprint; // "AB:CD:…", SHA-256 of the PC's certificate
  final String token; // this phone's login
  final String deviceId;
  String last; // the address that answered last time (tried first)

  /// The addresses in the order to try: the last one that worked, then the others.
  List<String> order() {
    final all = [tailscale, lan].whereType<String>().where((a) => a.isNotEmpty).toList();
    if (all.remove(last)) all.insert(0, last);
    return all;
  }

  Map<String, dynamic> toJson() => {'lan': lan, 'ts': tailscale, 'port': port, 'fp': fingerprint, 'token': token,
        'id': deviceId, 'last': last};

  factory PcInfo.fromJson(Map<String, dynamic> j) => PcInfo(lan: j['lan'] as String?, tailscale: j['ts'] as String?,
      port: j['port'] as int, fingerprint: j['fp'] as String, token: j['token'] as String,
      deviceId: j['id'] as String, last: (j['last'] as String?) ?? '');
}

// ---------- pinning ----------

/// "AB:CD:…" for these bytes (the format the PC shows and puts in the QR).
String fingerprintOf(List<int> der) =>
    sha256.convert(der).bytes.map((b) => b.toRadixString(16).padLeft(2, '0').toUpperCase()).join(':');

/// An HTTPS client that accepts only the pinned certificate. With no trusted roots, every certificate fails the
/// normal check, so the callback below decides for all of them (a "valid" public certificate can't slip past).
HttpClient pinnedClient(String fingerprint) {
  final client = HttpClient(context: SecurityContext(withTrustedRoots: false))..connectionTimeout = _tryTimeout;
  client.badCertificateCallback = (cert, host, port) => fingerprintOf(cert.der) == fingerprint.toUpperCase();
  return client;
}

/// One JSON request with this client. Returns (HTTP status, the decoded body or {}).
Future<(int, Map<String, dynamic>)> request(HttpClient client, String method, Uri url,
    {String? token, Map<String, dynamic>? body, Duration timeout = const Duration(seconds: 10)}) async {
  final req = await client.openUrl(method, url).timeout(timeout);
  if (token != null) req.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
  if (body != null) {
    req.headers.contentType = ContentType.json;
    req.write(jsonEncode(body));
  }
  final res = await req.close().timeout(timeout);
  final text = await res.transform(utf8.decoder).join().timeout(timeout);
  try {
    final decoded = jsonDecode(text);
    return (res.statusCode, decoded is Map<String, dynamic> ? decoded : <String, dynamic>{});
  } on FormatException {
    return (res.statusCode, <String, dynamic>{});
  }
}

// ---------- the live link ----------

enum LinkState { offline, connecting, online, removed }

/// The connection to the PC. Notifies listeners when its state changes; events and audio come as streams.
class PcLink extends ChangeNotifier {
  PcLink(this.info, {this.onInfoChanged}) : _client = pinnedClient(info.fingerprint);

  final PcInfo info;
  final void Function(PcInfo info)? onInfoChanged; // the address that worked, or a new LAN address: save it
  final HttpClient _client;
  final _events = StreamController<Map<String, dynamic>>.broadcast();
  final _audio = StreamController<Uint8List>.broadcast();

  LinkState state = LinkState.offline;
  String? base; // "https://ip:port" that works now
  DateTime? lastSeen; // when the PC last answered (the offline banner shows it)
  List<Map<String, dynamic>> quickButtons = [];
  WebSocket? _ws;
  Timer? _ping;
  Timer? _retry;
  Duration _backoff = const Duration(seconds: 1);
  bool _closed = false;

  /// Every event the PC publishes ({"event": "state" | "caption" | "confirm" …}), plus {"type": …} replies.
  Stream<Map<String, dynamic>> get events => _events.stream;

  /// Reply audio: 24 kHz mono 16-bit PCM; an empty list means "stop playing now".
  Stream<Uint8List> get audio => _audio.stream;

  /// Connect (or reconnect): find an address that answers, say hello, open the WebSocket.
  Future<void> connect() async {
    if (_closed || state == LinkState.connecting || state == LinkState.online) return;
    _retry?.cancel();
    _set(LinkState.connecting);
    for (final ip in info.order()) {
      final url = 'https://$ip:${info.port}';
      try {
        final (status, body) = await request(_client, 'GET', Uri.parse('$url/api/hello'),
            token: info.token, timeout: _tryTimeout);
        if (status == 401) return _set(LinkState.removed); // revoked on the PC: pair again
        if (status != 200) continue;
        _hello(ip, body['result'] as Map<String, dynamic>);
        _ws = await WebSocket.connect('wss://$ip:${info.port}/ws',
            headers: {HttpHeaders.authorizationHeader: 'Bearer ${info.token}'}, customClient: _client);
        base = url;
        _backoff = const Duration(seconds: 1);
        _ws!.listen(_received, onDone: _lost, onError: (_) => _lost(), cancelOnError: true);
        _ping = Timer.periodic(_pingEvery, (_) => send({'type': 'ping'}));
        return _set(LinkState.online);
      } catch (_) {
        continue; // timeout, refused, or the wrong certificate: try the next address
      }
    }
    _lost();
  }

  /// What hello tells us: the quick buttons, and the PC's current addresses (the LAN one may have changed).
  void _hello(String ip, Map<String, dynamic> hello) {
    quickButtons = [for (final b in (hello['quick_buttons'] as List? ?? [])) Map<String, dynamic>.from(b as Map)];
    final lan = hello['lan'] as String?, ts = hello['tailscale'] as String?;
    if (lan != info.lan || ts != info.tailscale || ip != info.last) {
      info
        ..lan = lan ?? info.lan
        ..tailscale = ts ?? info.tailscale
        ..last = ip;
      onInfoChanged?.call(info);
    }
    lastSeen = DateTime.now();
  }

  /// One WebSocket message: JSON text (events) or a binary frame (audio).
  void _received(dynamic message) {
    lastSeen = DateTime.now();
    if (message is String) {
      final decoded = jsonDecode(message);
      if (decoded is Map<String, dynamic>) _events.add(decoded);
    } else if (message is List<int> && message.isNotEmpty) {
      final bytes = Uint8List.fromList(message);
      if (bytes[0] == 0x41) _audio.add(Uint8List.sublistView(bytes, 1)); // "A": reply audio
      if (bytes[0] == 0x53) _audio.add(Uint8List(0)); // "S": stop playing
    }
  }

  /// The connection went away: offline, and try again later (1 s, 2 s, 4 s … at most 15 s apart).
  void _lost() {
    _ping?.cancel();
    _ws = null;
    base = null;
    if (_closed || state == LinkState.removed) return;
    _set(LinkState.offline);
    _retry = Timer(_backoff, connect);
    _backoff = _backoff * 2 > _maxBackoff ? _maxBackoff : _backoff * 2;
  }

  void _set(LinkState next) {
    state = next;
    notifyListeners();
  }

  /// Send one JSON message on the WebSocket (dropped when offline: nothing is queued for later).
  void send(Map<String, dynamic> message) => _ws?.add(jsonEncode(message));

  /// Send one binary frame (the mic's audio).
  void sendBytes(List<int> frame) => _ws?.add(frame);

  /// POST `/api/<command>` with JSON arguments; returns the result or throws with the PC's error text.
  Future<dynamic> post(String command, [Map<String, dynamic> args = const {}]) async {
    final url = base;
    if (url == null) throw StateError('The PC is not reachable right now.');
    final (status, body) = await request(_client, 'POST', Uri.parse('$url/api/$command'), token: info.token,
        body: args);
    if (body['ok'] != true) throw StateError((body['error'] ?? 'HTTP $status').toString());
    return body['result'];
  }

  // ---------- files (v1.32, D179) ----------

  /// The URL of one files route, every part encoded (names may hold spaces, "#", "?" or any letters).
  Uri _filesUrl(List<String> segments, [Map<String, String>? query]) {
    final url = base;
    if (url == null) throw StateError('The PC is not reachable right now.');
    return Uri.parse(url).replace(pathSegments: segments, queryParameters: query);
  }

  /// GET /files/{folder}?path=: the rows of one PC folder ({name, dir, size, modified}); "" folder = the list of
  /// shared folders ({folders: [...]}).
  Future<dynamic> files(String folder, [String path = '']) async {
    final url = folder.isEmpty ? _filesUrl(['files']) : _filesUrl(['files', folder], {'path': path});
    final (status, body) = await request(_client, 'GET', url, token: info.token);
    if (body['ok'] != true) throw StateError((body['error'] ?? 'HTTP $status').toString());
    return body['result'];
  }

  /// Download one PC file into [target], reporting (bytes so far, total). A connection that breaks midway is picked
  /// up where it stopped (an HTTP range), up to 3 tries; the file is complete when this returns.
  Future<void> download(String folder, String path, File target,
      {void Function(int got, int total)? onProgress}) async {
    final url = _filesUrl(['files', folder, 'download'], {'path': path});
    for (var attempt = 0; attempt < 3; attempt++) {
      var have = await target.exists() ? await target.length() : 0;
      final req = await _client.getUrl(url).timeout(_fileTimeout);
      req.headers.set(HttpHeaders.authorizationHeader, 'Bearer ${info.token}');
      if (have > 0) req.headers.set(HttpHeaders.rangeHeader, 'bytes=$have-');
      final res = await req.close().timeout(_fileTimeout);
      if (res.statusCode != 200 && res.statusCode != 206) {
        final text = await res.transform(utf8.decoder).join();
        final error = (text.isNotEmpty ? jsonDecode(text) : {})['error'];
        throw StateError('${error ?? 'The PC refused the download (HTTP ${res.statusCode}).'}');
      }
      if (res.statusCode == 200) have = 0; // the PC sent it all again: start the file over
      final total = res.contentLength < 0 ? -1 : have + res.contentLength;
      final sink = target.openWrite(mode: have > 0 ? FileMode.append : FileMode.write);
      try {
        await for (final chunk in res) {
          sink.add(chunk);
          have += chunk.length;
          onProgress?.call(have, total);
        }
        await sink.close();
        if (total < 0 || have >= total) return;
      } on IOException {
        await sink.close(); // a cut connection (Wi-Fi to mobile data …): keep what came and ask for the rest
      }
    }
    throw StateError('The download kept breaking off. Try again: it continues where it stopped.');
  }

  /// Send one phone file to the PC (POST /files/upload, multipart field "file"), reporting (bytes sent, total).
  /// It lands in ~/Downloads/From phone/ through the PC's gate; returns what the PC said.
  Future<String> upload(File file, String name, {void Function(int sent, int total)? onProgress}) async {
    final url = _filesUrl(['files', 'upload']);
    final boundary = 'jarvis-${DateTime.now().microsecondsSinceEpoch}';
    // the name is percent-encoded inside the quotes: the PC decodes it (phone_files.upload)
    final head = utf8.encode('--$boundary\r\nContent-Disposition: form-data; name="file"; '
        'filename="${Uri.encodeComponent(name).replaceAll('%20', ' ')}"\r\n'
        'Content-Type: application/octet-stream\r\n\r\n');
    final tail = utf8.encode('\r\n--$boundary--\r\n');
    final size = await file.length();
    final req = await _client.postUrl(url).timeout(_fileTimeout);
    req.headers.set(HttpHeaders.authorizationHeader, 'Bearer ${info.token}');
    req.headers.contentType = ContentType('multipart', 'form-data', parameters: {'boundary': boundary});
    req.contentLength = head.length + size + tail.length;
    req.add(head);
    var sent = 0;
    await for (final chunk in file.openRead()) {
      req.add(chunk);
      sent += chunk.length;
      onProgress?.call(sent, size);
    }
    req.add(tail);
    final res = await req.close();
    final text = await res.transform(utf8.decoder).join();
    final body = text.isNotEmpty ? jsonDecode(text) as Map<String, dynamic> : <String, dynamic>{};
    if (body['ok'] != true) throw StateError('${body['error'] ?? body['result'] ?? 'HTTP ${res.statusCode}'}');
    return '${body['result']}';
  }

  /// Close for good (the app forgets this PC, or shuts down).
  Future<void> close() async {
    _closed = true;
    _retry?.cancel();
    _ping?.cancel();
    await _ws?.close();
    _client.close(force: true);
  }

  /// The app went to the background and back: drop a stale socket so the next connect is fresh.
  void resumed() {
    if (state != LinkState.online) connect();
  }
}

/// Tests for the parts of the app that must agree with the PC byte for byte (run: flutter test in mobile/).
///
/// The expected values were computed with the PC's own code (jarvis/ipc/devices.py), so a change on either side
/// that breaks pairing or the fingerprint signature fails here. The fake PC at the end is a real TLS server on
/// 127.0.0.1 with a test certificate, so pinning, hello, live events and reply audio are tested end to end.
library;

import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/state.dart';
import 'package:jarvis_phone/pairing.dart';
import 'package:jarvis_phone/pc.dart';
import 'package:jarvis_phone/signer.dart';

// a throw-away self-signed certificate, only for the fake PC below
const testCert = '''-----BEGIN CERTIFICATE-----
MIIBhDCCASmgAwIBAgIULlhSoknqMLw+3mq91+uOnjnbn5kwCgYIKoZIzj0EAwIw
FjEUMBIGA1UEAwwLamFydmlzLXRlc3QwIBcNMjYxMTI0MDY1MDIyWhgPMjEyNjEw
MzEwNjUwMjJaMBYxFDASBgNVBAMMC2phcnZpcy10ZXN0MFkwEwYHKoZIzj0CAQYI
KoZIzj0DAQcDQgAEQJxXlkRjiWMdtbnj0YnamFabMMkkHRQBGRhI7Ilb4skygXhU
DHglbeLs6PXzrH11rsqn3CjG13kVZ6Gdkg00QKNTMFEwHQYDVR0OBBYEFDoDuJV6
lCgrprn6/f5OwJA/ULF2MB8GA1UdIwQYMBaAFDoDuJV6lCgrprn6/f5OwJA/ULF2
MA8GA1UdEwEB/wQFMAMBAf8wCgYIKoZIzj0EAwIDSQAwRgIhALgSpvmtG5mwwmBt
eXf04NhJRO1lEF0wjgzQTE0/mHKsAiEA449VYOIlTiV/bdiKxeYWn+L0jpq2HxLK
V27j7znD1I4=
-----END CERTIFICATE-----''';
const testKey = '''-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgwK9I7XbRmfMSv/0r
faT70TB0PKcBYX5hQbAqyag5942hRANCAARAnFeWRGOJYx21uePRidqYVpswySQd
FAEZGEjsiVviyTKBeFQMeCVt4uzo9fOsfXWuyqfcKMbXeRVnoZ2SDTRA
-----END PRIVATE KEY-----''';
const testFingerprint = '2C:33:71:3B:44:08:6F:60:B2:52:59:9F:9D:55:B3:8F:09:E1:01:11:AC:5E:EF:87:8D:AA:0E:46:D7:01:47:5A';

void main() {
  test('the assistant\'s own name follows the PC and keeps the app\'s name (v1.42, D274)', () {
    final state = JarvisState();
    state.handle({'event': 'snapshot', 'rev': 1, 'state': 'idle', 'assistant_name': 'Friday'});
    expect(named('Ask Jarvis…'), 'Ask Friday…');
    expect(named('Open the Jarvis app'), 'Open the Jarvis app');  // the phone app keeps its own name
    expect(named('Saved to Pictures/Jarvis'), 'Saved to Pictures/Jarvis');  // a folder too
    state.handle({'event': 'setting', 'key': 'assistant.name', 'value': 'Jarvis'});
    expect(named('Ask Jarvis…'), 'Ask Jarvis…');
  });
  test('the computer is called Mac when Jarvis runs on a Mac, PC otherwise', () {
    final state = JarvisState();
    state.handle({'event': 'snapshot', 'rev': 1, 'state': 'idle', 'system': 'macos'});
    expect(named('The PC is not reachable right now.'), 'The Mac is not reachable right now.');
    expect(named('Your PC'), 'Your Mac');
    expect(named('PCM audio'), 'PCM audio'); // only the whole word
    state.handle({'event': 'snapshot', 'rev': 2, 'state': 'idle', 'system': 'linux'});
    expect(named('Your PC'), 'Your PC');
  });
  test('the check number matches the PC', () {
    expect(checkNumber('Xy7_abc123', 'deadbeef'), '711497');
  });

  test('the approval message and its signature match the PC', () {
    final message = approvalMessage('tok123', 'Shut down?', 'n0nce', 1795500000);
    expect(utf8.decode(message),
        'tok123\n439cf5468eb0c2a020b9f4550010d4a85650a1145c838b23bb45771b1fcbf130\nn0nce\n1795500000');
    final key = List.generate(32, (i) => [0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb,
          0xcc, 0xdd, 0xee, 0xff][i % 16]);
    expect(Hmac(sha256, key).convert(message).toString(),
        '30af3b20b6d196cd9d0e604f65fc872e30b75f4bb0bb0e383fdd673833d9cbd9');
    expect(newNonce(), isNot(newNonce()));
  });

  test('only a Jarvis pairing QR is accepted', () {
    final code = PairCode.parse('{"v":1,"lan":"192.168.1.5","ts":null,"port":8766,"fp":"AB:CD","code":"x1"}');
    expect([code.lan, code.tailscale, code.port, code.fingerprint, code.code], ['192.168.1.5', null, 8766, 'AB:CD', 'x1']);
    expect(() => PairCode.parse('https://example.com'), throwsFormatException);
    expect(() => PairCode.parse('{"v":2,"code":"x"}'), throwsFormatException);
  });

  test('the address that worked last time is tried first', () {
    final info = PcInfo(lan: '192.168.1.5', tailscale: '100.1.2.3', port: 8766, fingerprint: 'AB', token: 't',
        deviceId: 'd');
    expect(info.order(), ['100.1.2.3', '192.168.1.5']);
    info.last = '192.168.1.5';
    expect(info.order(), ['192.168.1.5', '100.1.2.3']);
    expect(PcInfo.fromJson(info.toJson()).order(), info.order());
  });

  test('the screen follows the PC\'s events and ignores old states', () {
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 5, 'state': 'idle', 'questions': [{'token': 'q1', 'question': 'Run?'}]})
      ..handle({'event': 'state', 'rev': 4, 'state': 'speaking'})
      ..handle({'event': 'caption', 'who': 'jarvis', 'text': 'Hello.', 'part': 0})
      ..handle({'event': 'caption', 'who': 'jarvis', 'text': 'Done.', 'part': 1})
      ..handle({'event': 'confirm', 'token': 'q2', 'question': 'Shut down?'})
      ..handle({'event': 'confirm_done', 'token': 'q1'});
    expect(s.state, 'idle');
    expect(s.reply, 'Hello. Done.');
    expect(s.questions.map((q) => q.token), ['q2']);
  });

  group('a fake PC over real TLS', () {
    late HttpServer server;
    final sockets = <WebSocket>[];

    setUp(() async {
      final context = SecurityContext()
        ..useCertificateChainBytes(utf8.encode(testCert))
        ..usePrivateKeyBytes(utf8.encode(testKey));
      server = await HttpServer.bindSecure('127.0.0.1', 0, context);
      server.listen((req) async {
        if (req.headers.value('authorization') != 'Bearer good-token') {
          req.response.statusCode = 401;
          return req.response.close();
        }
        if (req.uri.path == '/api/hello') {
          req.response.write(jsonEncode({'ok': true, 'result': {'lan': '127.0.0.1', 'tailscale': null,
            'quick_buttons': [{'label': 'Mute', 'text': 'mute'}]}}));
          return req.response.close();
        }
        if (req.uri.path == '/ws') {
          final ws = await WebSocketTransformer.upgrade(req);
          sockets.add(ws);
          ws.add(jsonEncode({'event': 'snapshot', 'rev': 1, 'state': 'idle', 'questions': []}));
          ws.add([0x41, 1, 2, 3, 4]); // "A" + reply audio
          ws.listen((m) {
            if (m is String && jsonDecode(m)['type'] == 'ping') ws.add(jsonEncode({'type': 'pong'}));
          });
        }
      });
    });

    tearDown(() async {
      for (final ws in sockets) {
        await ws.close();
      }
      await server.close(force: true);
    });

    PcInfo info({String fingerprint = testFingerprint, String token = 'good-token'}) => PcInfo(
        lan: '127.0.0.1', tailscale: null, port: server.port, fingerprint: fingerprint, token: token, deviceId: 'd');

    test('connects with the pinned certificate, gets events and reply audio', () async {
      final link = PcLink(info());
      final event = link.events.first;
      final audio = link.audio.first;
      await link.connect();
      expect(link.state, LinkState.online);
      expect(link.quickButtons.single['label'], 'Mute');
      expect((await event)['event'], 'snapshot');
      expect(await audio, [1, 2, 3, 4]);
      await link.close();
    });

    test('refuses a PC whose certificate is not the pinned one', () async {
      final link = PcLink(info(fingerprint: 'AA:BB'));
      await link.connect();
      expect(link.state, LinkState.offline);
      await link.close();
    });

    test('a removed phone is told so', () async {
      final link = PcLink(info(token: 'old-token'));
      await link.connect();
      expect(link.state, LinkState.removed);
      await link.close();
    });
  });
}

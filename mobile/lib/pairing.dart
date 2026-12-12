/// Pairing with the PC (v1.31, D163): scan the QR, send its one-time code, compare 6 digits, wait for the PC's yes.
///
/// The QR (Devices page or `python run.py phone pair`) holds JSON: {"v": 1, "lan", "ts", "port", "fp", "code"}.
/// The code works once, for 2 minutes. The PC answers with this phone's token and approval key; the key goes
/// straight into the Keystore (signer.dart), the token into encrypted storage. Both screens show the same check
/// number (HMAC-SHA256 of the code and the device id), so you can see the right phone paired before saying yes.
/// v1.33 (D168): drawn in the web UI's design (the sheet, the reactor, a bracketed viewfinder).
library;

import 'dart:async';
import 'dart:convert';

import 'package:crypto/crypto.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import 'frame.dart';
import 'orb.dart';
import 'pages.dart';
import 'pc.dart';
import 'signer.dart';
import 'theme.dart';
import 'controls.dart';
import 'widgets.dart';
import 'icons.dart';

const _storage = FlutterSecureStorage();
const _key = 'pc';
const _confirmWait = Duration(minutes: 2); // the time you have to confirm on the PC

// ---------- the QR and the check number ----------

/// What the QR says. Throws FormatException for any other QR code.
class PairCode {
  PairCode(this.lan, this.tailscale, this.port, this.fingerprint, this.code);
  final String? lan, tailscale;
  final int port;
  final String fingerprint, code;

  factory PairCode.parse(String text) {
    final Object? j;
    try {
      j = jsonDecode(text);
    } on FormatException {
      throw const FormatException('That is not a Jarvis pairing code.');
    }
    if (j is! Map || j['v'] != 1 || j['code'] is! String || j['fp'] is! String || j['port'] is! int) {
      throw const FormatException('That is not a Jarvis pairing code.');
    }
    return PairCode(j['lan'] as String?, j['ts'] as String?, j['port'] as int, j['fp'] as String,
        j['code'] as String);
  }
}

/// The 6 digits both screens show (must match jarvis/ipc/devices.py check_number).
String checkNumber(String code, String deviceId) {
  final digest = Hmac(sha256, utf8.encode(code)).convert(utf8.encode(deviceId)).toString();
  return (int.parse(digest.substring(0, 8), radix: 16) % 1000000).toString().padLeft(6, '0');
}

// ---------- saving the PC ----------

/// The saved PC, or null before pairing.
Future<PcInfo?> loadPc() async {
  final text = await _storage.read(key: _key);
  return text == null ? null : PcInfo.fromJson(jsonDecode(text) as Map<String, dynamic>);
}

Future<void> savePc(PcInfo info) => _storage.write(key: _key, value: jsonEncode(info.toJson()));

/// "Forget this PC": the token and the approval key are gone; pairing starts again.
Future<void> forgetPc() async {
  await _storage.delete(key: _key);
  await Signer.deleteKey();
}

// ---------- the pairing itself ----------

/// Send the code (Tailscale address first, then the LAN one). Returns the PC's answer and the address that worked.
Future<(Map<String, dynamic>, String)> sendCode(PairCode qr, String name) async {
  final client = pinnedClient(qr.fingerprint);
  try {
    Object? lastError;
    for (final ip in [qr.tailscale, qr.lan].whereType<String>()) {
      try {
        final (status, body) = await request(client, 'POST', Uri.parse('https://$ip:${qr.port}/api/pair'),
            body: {'code': qr.code, 'name': name, 'model': name}, timeout: const Duration(seconds: 4));
        if (status == 403) throw StateError('The code was used or has expired. Press "Pair a phone" again.');
        if (body['ok'] == true) return (Map<String, dynamic>.from(body['result'] as Map), ip);
      } on StateError {
        rethrow;
      } catch (error) {
        lastError = error; // this address didn't answer: try the other one
      }
    }
    throw StateError('Couldn\'t reach the computer ($lastError). Is phone access on, and is this phone on the same '
        'Wi-Fi or on Tailscale?');
  } finally {
    client.close(force: true);
  }
}

/// Poll hello until the PC confirmed this phone (200) or the time ran out.
Future<bool> waitForConfirm(PcInfo info) async {
  final client = pinnedClient(info.fingerprint);
  final end = DateTime.now().add(_confirmWait);
  try {
    while (DateTime.now().isBefore(end)) {
      try {
        final (status, _) = await request(client, 'GET',
            Uri.parse('https://${info.last}:${info.port}/api/hello'), token: info.token);
        if (status == 200) return true;
      } on Exception {
        // not reachable for a moment: keep asking
      }
      await Future<void>.delayed(const Duration(seconds: 1));
    }
    return false;
  } finally {
    client.close(force: true);
  }
}

// ---------- the screen ----------

/// Scan the QR, show the check number, wait for the PC. Calls onPaired with the saved PC when done.
class PairScreen extends StatefulWidget {
  const PairScreen({super.key, required this.onPaired, this.note});
  final void Function(PcInfo info) onPaired;
  final String? note; // why pairing is shown again ("this phone was removed on the PC")

  @override
  State<PairScreen> createState() => _PairScreenState();
}

class _PairScreenState extends State<PairScreen> {
  final _scanner = MobileScannerController(formats: [BarcodeFormat.qrCode]);
  String _step = 'scan'; // scan | sending | check | failed
  String _message = '';
  String _check = '';

  @override
  void dispose() {
    _scanner.dispose();
    super.dispose();
  }

  /// A QR was seen: pair with it (once; the scanner stops meanwhile).
  Future<void> _found(BarcodeCapture capture) async {
    final text = capture.barcodes.firstOrNull?.rawValue;
    if (_step != 'scan' || text == null) return;
    final PairCode qr;
    try {
      qr = PairCode.parse(text);
    } on FormatException catch (error) {
      setState(() => _message = error.message);
      return;
    }
    setState(() => _step = 'sending');
    await _scanner.stop();
    try {
      // 1. the code goes to the PC; this phone gets its token and approval key
      final name = await Signer.model();
      final (got, ip) = await sendCode(qr, name);
      // 2. the approval key goes into the Keystore at once (fingerprint-locked); only the token is saved
      await Signer.importKey(got['approval_key'] as String);
      final info = PcInfo(lan: qr.lan, tailscale: qr.tailscale, port: qr.port, fingerprint: qr.fingerprint,
          token: got['token'] as String, deviceId: got['device_id'] as String, last: ip);
      final check = checkNumber(qr.code, info.deviceId);
      if (check != got['check']) throw StateError('The check numbers differ: pair again.');
      setState(() {
        _step = 'check';
        _check = check;
      });
      // 3. you compare the digits and confirm on the PC
      if (!await waitForConfirm(info)) throw StateError('Not confirmed on the computer in time. Pair again.');
      await savePc(info);
      widget.onPaired(info);
    } catch (error) {
      setState(() {
        _step = 'failed';
        _message = error is StateError ? error.message : error.toString();
      });
    }
  }

  Future<void> _again() async {
    setState(() {
      _step = 'scan';
      _message = '';
    });
    await _scanner.start();
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final text = TextStyle(fontSize: 14, height: 1.45, color: look.ink2);
    return Scaffold(
      backgroundColor: look.pageB,
      body: PageBackground(child: SafeArea(child: Padding(
        padding: const EdgeInsets.fromLTRB(10, 6, 10, 10),
        child: Column(children: [
          // the top bar: the reactor and what this screen is for
          Surface(kind: Kind.choc, height: 58, padding: const EdgeInsets.symmetric(horizontal: 12), child: Row(children: [
            Orb(state: _step == 'failed' ? 'error' : _step == 'scan' ? 'idle' : 'thinking', size: 30),
            const SizedBox(width: 12),
            Text('Pair with your computer', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: look.onChoc)),
          ])),
          const SizedBox(height: 8),
          Expanded(child: Surface(kind: Kind.sheet, dots: true, child: ListView(
            padding: const EdgeInsets.fromLTRB(18, 20, 18, 20),
            children: [
              if (widget.note != null) ...[Note(widget.note!, error: true), const SizedBox(height: 14)],
              Text('On the computer: the web UI\'s Phone page → "Pair a phone" (or jarvis phone pair). Then point the camera '
                  'at the QR code.', style: text),
              const SizedBox(height: 16),
              if (_step == 'scan' || _step == 'sending')
                AspectRatio(
                  aspectRatio: 1,
                  child: Stack(fit: StackFit.expand, children: [
                    ClipRRect(
                      borderRadius: BorderRadius.circular(rCard),
                      child: _step == 'scan'
                          ? MobileScanner(controller: _scanner, onDetect: _found)
                          : Container(color: look.wellDark, child: const Center(child: Orb(state: 'thinking', size: 90))),
                    ),
                    // the viewfinder's corner brackets, in the reactor's light
                    IgnorePointer(child: CustomPaint(painter: _Viewfinder(look.reactor))),
                  ]),
                ),
              if (_step == 'check') ...[
                const SizedBox(height: 8),
                Text('Does the computer show the same number?', textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600, color: look.ink)),
                const SizedBox(height: 14),
                Brackets(child: Surface(kind: Kind.well, padding: const EdgeInsets.symmetric(vertical: 18),
                    child: Text(_check, textAlign: TextAlign.center, style: TextStyle(fontFamily: mono, fontSize: 40,
                        letterSpacing: 8, fontWeight: FontWeight.w600, color: look.ink,
                        fontFeatures: const [FontFeature.tabularFigures()])))),
                const SizedBox(height: 14),
                Text('If it does, confirm on the computer. If not, refuse it there.', textAlign: TextAlign.center, style: text),
                const SizedBox(height: 18),
                const Center(child: Orb(state: 'thinking', size: 56)),
              ],
              if (_message.isNotEmpty) ...[const SizedBox(height: 16), Note(_message, error: true)],
              if (_step == 'failed') ...[
                const SizedBox(height: 16),
                PressButton(label: 'Scan again', icon: AppIcons.qr, strong: true, onTap: _again),
              ],
              const SizedBox(height: 20),
              Text('On the same Wi-Fi nothing more is needed. Tailscale is optional: on this phone and the computer, it adds mobile data.',
                  style: TextStyle(fontSize: 12, color: look.ink3)),
            ],
          ))),
        ]),
      ))),
    );
  }
}

/// The camera view's four corner brackets (the web's framed-display look, bigger, in the reactor colour).
class _Viewfinder extends CustomPainter {
  _Viewfinder(this.colour);
  final Color colour;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = colour
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3
      ..strokeCap = StrokeCap.round;
    const inset = 18.0, arm = 30.0;
    final w = size.width, h = size.height;
    // each corner: one path from the end of one arm round the bend to the end of the other
    for (final (x, y, dx, dy) in [(inset, inset, 1.0, 1.0), (w - inset, inset, -1.0, 1.0),
                                  (inset, h - inset, 1.0, -1.0), (w - inset, h - inset, -1.0, -1.0)]) {
      canvas.drawPath(Path()..moveTo(x, y + dy * arm)..lineTo(x, y + dy * 8)
          ..quadraticBezierTo(x, y, x + dx * 8, y)..lineTo(x + dx * arm, y), paint);
    }
  }

  @override
  bool shouldRepaint(_Viewfinder old) => old.colour != colour;
}

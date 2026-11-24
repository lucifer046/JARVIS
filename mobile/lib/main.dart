/// Jarvis for Android (v1.31, D163; redesigned in v1.33, D168): control the Jarvis on your PC from your phone.
///
/// Start: `flutter run` in mobile/ (or install the APK). Before pairing it shows the QR scanner (pairing.dart);
/// after, the main screen (home.dart) connected to the PC (pc.dart). The app holds no logic of its own: the PC
/// decides, acts through its safety gate and speaks; the phone shows, listens and plays. It looks like the web UI:
/// the PC's desktop character's colours, light or dark as the phone is (theme.dart).
library;

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'frame.dart';
import 'home.dart';
import 'orb.dart';
import 'pairing.dart';
import 'pc.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  // draw behind the status and navigation bars (Android 15 does it anyway); SafeArea keeps content clear of them
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  runApp(const JarvisApp());
}

class JarvisApp extends StatefulWidget {
  const JarvisApp({super.key});

  @override
  State<JarvisApp> createState() => _JarvisAppState();
}

class _JarvisAppState extends State<JarvisApp> {
  PcLink? _link;
  bool _loading = true;
  String? _note; // shown on the pairing screen (why pairing is needed again)

  @override
  void initState() {
    super.initState();
    // the saved look first, so the first frame already has the right colours; then the saved PC
    looks.load().then((_) => loadPc()).then((info) => setState(() {
          if (info != null) _use(info);
          _loading = false;
        }));
  }

  /// Connect to this PC (after loading or pairing). A removed phone goes back to pairing.
  void _use(PcInfo info) {
    _link = PcLink(info, onInfoChanged: savePc);
    _link!.addListener(() {
      if (_link?.state == LinkState.removed) _forget('This phone was removed on the PC. Pair again.');
    });
  }

  Future<void> _forget([String? note]) async {
    final old = _link;
    setState(() {
      _link = null;
      _note = note;
    });
    await old?.close();
    await forgetPc();
  }

  @override
  Widget build(BuildContext context) {
    final link = _link;
    // the theme follows the menu's light/dark pin and the PC's character; a change crossfades every colour
    return ListenableBuilder(
      listenable: looks,
      builder: (context, _) => MaterialApp(
        title: 'Jarvis',
        theme: themeFor(Look.forCharacter(looks.character, false)),
        darkTheme: themeFor(Look.forCharacter(looks.character, true)),
        themeMode: looks.mode,
        themeAnimationDuration: slow,
        themeAnimationCurve: ease,
        home: _loading
            ? const _Starting()
            : link == null
                ? PairScreen(note: _note, onPaired: (info) => setState(() => _use(info)))
                : HomeScreen(key: ValueKey(link), link: link, onForget: _forget),
      ),
    );
  }
}

/// While the saved PC is read: the reactor alone on the page.
class _Starting extends StatelessWidget {
  const _Starting();

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Look.of(context).pageB,
        body: const PageBackground(child: Center(child: Orb(state: 'idle', size: 120))),
      );
}

/// The main screen (v1.31, redesigned in v1.33, D168): the web UI's frame laid out for a phone, and what it does.
///
/// Top bar, the sheet with the open page (Home or Chat, pages.dart), the readout line, the dock (the "Ask Jarvis
/// anything…" pill and the talk knob, at the bottom where the thumb is) and the tab bar; the parts are in
/// frame.dart, the state they show in state.dart. This file does the work: talking, typing, stopping, answering.
/// Push-to-talk: hold the knob (or tap to start, tap again to send). The mic is open only while the knob is down
/// or lit, and closes at once when the app goes to the background.
///
/// F152: nothing here rebuilds the whole screen while something moves. The open page, where the reply plays,
/// talking and the last error are small notifiers; only the widgets that show one listen to it. This screen's own
/// build runs only when the link to the PC changes.
library;

import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'frame.dart';
import 'pages.dart';
import 'pc.dart';
import 'settings.dart';
import 'signer.dart';
import 'state.dart';
import 'theme.dart';
import 'voice.dart';
import 'widgets.dart';

// ---------- the screen ----------

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.link, required this.onForget});
  final PcLink link;
  final Future<void> Function() onForget; // "forget this PC"

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with WidgetsBindingObserver {
  static const _pageNames = ['home', 'chat'];
  final jarvis = JarvisState();
  late final settings = SettingsData(link.post); // v1.32 (D175): the Settings screens' data, kept while the app runs
  final mic = Mic();
  final player = Player();
  final micLevel = ValueNotifier<double>(0); // your loudness while the knob is down
  final _text = TextEditingController();
  final _pages = PageController();
  final _pagePos = ValueNotifier<double>(0); // the pages' scroll position: the tab knob follows a swipe
  final _page = ValueNotifier<String>('home'); // the open page: home | chat
  final _sayOn = ValueNotifier<String>('phone'); // where the reply plays: phone | pc | both
  final _talking = ValueNotifier<bool>(false); // the mic is open
  final _error = ValueNotifier<String>(''); // the last thing that went wrong, shown on Home
  final List<StreamSubscription> _subs = [];
  bool _asked = false; // this phone started the turn now running: its outcome gets a buzz
  DateTime? _pressedAt; // when the talk knob went down
  bool _pressStarted = false; // this press opened the mic (else it is the press that ends a tapped turn)

  PcLink get link => widget.link;
  bool get talking => _talking.value;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _subs.add(link.events.listen(jarvis.handle));
    _subs.add(link.events.listen(_buzz));
    _subs.add(link.events.listen(_fingerprintAsk));
    _subs.add(link.events.listen(settings.onEvent)); // a setting changed on the PC shows on an open Settings screen
    _subs.add(link.audio.listen((pcm) => pcm.isEmpty ? player.stop() : player.play(pcm)));
    link.addListener(_linkChanged);
    jarvis.addListener(() => looks.setCharacter(jarvis.character)); // the colours follow the PC's character
    _pages.addListener(() => _pagePos.value = _pages.page ?? 0);
    player.start();
    link.connect();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    link.removeListener(_linkChanged);
    for (final sub in _subs) {
      sub.cancel();
    }
    mic.stop();
    player.close();
    _pages.dispose();
    super.dispose();
  }

  /// Connected again: tell the PC where this phone wants the reply (kept per connection) and fetch the chat.
  void _linkChanged() {
    if (link.state == LinkState.online) {
      link.send({'type': 'say_on', 'where': _sayOn.value});
      _loadHistory();
    }
    if (talking && link.state != LinkState.online) _cancelTalk();
    setState(() {}); // the link's state is the one thing this whole screen shows
  }

  /// The PC's last 60 turns for the Chat page and Home's last turn (on connect, and when you pull Chat down).
  Future<void> _loadHistory() async {
    try {
      jarvis.setTurns(await link.post('history', {'count': 60}) as List);
    } catch (_) {
      // offline or refused: the chat keeps what it had
    }
  }

  /// A short buzz when something this phone asked for is done, a stronger one when it failed.
  /// ("Okay, I won't." is a failed outcome too, but your own choice, so no error buzz for it.)
  void _buzz(Map<String, dynamic> e) {
    if (e['event'] == 'turn_done') _asked = false;
    if (e['event'] != 'action' || !_asked) return;
    final status = e['status'];
    if (status == 'done' || status == 'undone') HapticFeedback.lightImpact();
    if (status == 'failed' && e['message'] != "Okay, I won't.") HapticFeedback.heavyImpact();
  }

  /// To the background: the mic closes at once and the half-said command is dropped (never run).
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.inactive) {
      if (talking) _cancelTalk();
    } else if (state == AppLifecycleState.resumed) {
      link.resumed();
    }
  }

  // ----- pages -----

  /// Go to a page: a tap on a tab slides there (the swipe itself is the PageView's own).
  void _go(String name) {
    final i = _pageNames.indexOf(name);
    if (MediaQuery.disableAnimationsOf(context)) {
      _pages.jumpToPage(i);
    } else {
      _pages.animateToPage(i, duration: mid, curve: slide);
    }
  }

  // ----- talking -----

  Future<void> _startTalk() async {
    if (talking || link.state != LinkState.online) return;
    if (!await mic.allowed()) {
      _error.value = 'Allow the microphone for Jarvis in Android settings.';
      return;
    }
    HapticFeedback.mediumImpact();
    player.stop(); // barge-in: Jarvis stops talking when you start
    link.send({'type': 'audio_start', 'rate': 16000});
    _talking.value = true;
    _error.value = '';
    await mic.start((pcm) {
      micLevel.value = loudness(pcm);
      // "M" + 16 kHz PCM, as one byte array (no list of boxed numbers 20 times a second)
      link.sendBytes(Uint8List(pcm.length + 1)
        ..[0] = 0x4d
        ..setRange(1, pcm.length + 1, pcm));
    });
  }

  /// The talk knob went down: the mic opens at once (a long-press would wait ~0.5 s and clip the first word).
  void _pressDown() {
    if (talking) {
      _pressStarted = false; // the tap that ends a tap-to-talk turn
      return;
    }
    _pressedAt = DateTime.now();
    _pressStarted = true;
    _startTalk();
  }

  /// The talk knob came up: after a hold, send; after a short tap, keep listening until the next tap.
  void _pressUp() {
    final held = DateTime.now().difference(_pressedAt ?? DateTime.now());
    if (!_pressStarted || held > const Duration(milliseconds: 400)) _endTalk();
    _pressStarted = false;
  }

  Future<void> _endTalk() async {
    if (!talking) return;
    await mic.stop();
    link.send({'type': 'audio_end'});
    HapticFeedback.lightImpact();
    micLevel.value = 0;
    _asked = true;
    _talking.value = false;
  }

  void _cancelTalk() {
    mic.stop();
    link.send({'type': 'audio_cancel'});
    micLevel.value = 0;
    _talking.value = false;
  }

  // ----- typing, stopping, answering -----

  Future<void> _send() async {
    final text = _text.text.trim();
    if (text.isEmpty) return;
    HapticFeedback.selectionClick();
    _text.clear();
    jarvis.typed(text); // shown at once, on Home and in Chat
    _asked = true;
    await _try(() => link.post('ask', {'text': text}));
  }

  Future<void> _stop() async {
    player.stop();
    link.send({'type': 'stop_speaking'});
    await _try(() => link.post('cancel'));
  }

  /// v1.32 (D175): open Settings over the app (back returns here).
  void _openSettings() => Navigator.of(context).push(MaterialPageRoute<void>(
      builder: (_) => SettingsPage(data: settings, link: link, onForget: widget.onForget)));

  /// D174: at the "free" safety level the PC asks no question of this phone; it sends a "confirm" marked
  /// fingerprint, and the fingerprint prompt opens at once (it names the action). A touch signs the yes; closing
  /// the prompt leaves the question on Home, where Yes or No still answer it.
  void _fingerprintAsk(Map<String, dynamic> e) {
    if (e['event'] != 'confirm' || e['fingerprint'] != true) return;
    if (e['origin'] != 'remote:${link.info.deviceId}') return; // only for what this phone asked
    _answer(Question(e['token'] as String, e['question'] as String), true);
  }

  /// Yes needs the fingerprint: the Keystore key signs exactly this question. No needs nothing.
  Future<void> _answer(Question q, bool yes) async {
    await _try(() async {
      final args = <String, dynamic>{'token': q.token, 'yes': yes};
      if (yes) {
        final nonce = newNonce(), at = nowSeconds();
        args.addAll({'nonce': nonce, 'at': at,
          'signature': await Signer.sign(approvalMessage(q.token, q.question, nonce, at), q.question)});
      }
      final result = await link.post('answer', args) as Map<String, dynamic>;
      if (yes && result['signed'] != true) throw StateError('The PC did not accept the fingerprint. Pair again?');
    });
  }

  /// Phone / PC / Both: only the switch itself redraws (it slides on its own).
  void _setSayOn(String where) {
    _sayOn.value = where;
    link.send({'type': 'say_on', 'where': where});
  }

  Future<void> _try(Future<void> Function() work) async {
    try {
      await work();
      _error.value = '';
    } catch (e) {
      _error.value = e is StateError ? e.message : e.toString();
    }
  }

  /// "Wi-Fi" or "Tailscale": which of the PC's addresses this connection uses.
  String get _via => link.base != null && link.info.tailscale != null && link.base!.contains(link.info.tailscale!)
      ? 'Tailscale' : 'Wi-Fi';

  // ----- drawing -----

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final online = link.state == LinkState.online;
    final via = online ? _via : 'offline';
    // the system bars: see-through, their icons dark on a light page and light on a dark one
    final bars = (look.dark ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark).copyWith(
        statusBarColor: Colors.transparent, systemNavigationBarColor: Colors.transparent);
    final screen = AnnotatedRegion<SystemUiOverlayStyle>(
      value: bars,
      child: Scaffold(
        backgroundColor: look.pageB,
        body: PageBackground(
          child: SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(10, 6, 10, 8),
              child: Column(children: [
                Rise(child: RepaintBoundary(child: ListenableBuilder(
                  listenable: jarvis,
                  builder: (context, _) => TopBar(
                    state: online ? jarvis.state : 'off', initial: jarvis.userName, via: via,
                    waiting: jarvis.questions.isNotEmpty,
                    onMenu: () => showMenuSheet(context, link, widget.onForget, onSettings: _openSettings),
                    onSettings: _openSettings, onBell: () => _go('home')),
                ))),
                const SizedBox(height: 8),
                Expanded(child: Rise(index: 1, child: RepaintBoundary(child: Surface(kind: Kind.sheet, dots: true,
                  // a plain rectangular clip: a rounded one costs this GPU a whole extra pass every frame (F152), and
                  // the pages' content keeps 16 px clear of the sheet's edges, so nothing shows past the round corners
                  child: ClipRect(
                    // swipe between the pages; both stay built, so a swipe back is instant
                    child: PageView(
                      controller: _pages,
                      allowImplicitScrolling: true,
                      onPageChanged: (i) => _page.value = _pageNames[i], // no rebuild here: mid-slide (F152)
                      children: [
                        _Shown(page: _page, name: 'home', child: HomePage(jarvis: jarvis, link: link,
                            online: online, error: _error, sayOn: _sayOn, onSayOn: _setSayOn, onAnswer: _answer,
                            talking: _talking, micLevel: micLevel)),
                        _Shown(page: _page, name: 'chat', child: ChatPage(jarvis: jarvis, onReload: _loadHistory)),
                      ],
                    ),
                  ),
                )))),
                const SizedBox(height: 6),
                ListenableBuilder(listenable: jarvis,
                    builder: (context, _) => Readout(link: link, jarvis: jarvis)),
                const SizedBox(height: 6),
                Rise(index: 2, child: RepaintBoundary(child: Dock(
                  page: _page, status: jarvis.status, online: online, talking: _talking, text: _text, micLevel: micLevel,
                  onSend: _send, onStop: _stop, onTalkDown: _pressDown, onTalkUp: _pressUp,
                ))),
                Rise(index: 3, child: _TabsArea(page: _page, position: _pagePos, onGo: _go)),
              ]),
            ),
          ),
        ),
      ),
    );
    // Back on Chat goes to Home; on Home it leaves the app as usual. Only this listens to the page (the screen is
    // passed in already built, so a page change rebuilds nothing else).
    return ValueListenableBuilder<String>(
      valueListenable: _page,
      child: screen,
      builder: (context, page, child) => PopScope(
        canPop: page == 'home',
        onPopInvokedWithResult: (didPop, _) {
          if (!didPop) _go('home');
        },
        child: child!,
      ),
    );
  }
}

/// The tab bar, which slides away while the keyboard is up (so the page keeps its room) and back after. It alone
/// watches the keyboard, so the keyboard's slide does not rebuild the rest of the screen (F152).
class _TabsArea extends StatelessWidget {
  const _TabsArea({required this.page, required this.position, required this.onGo});
  final ValueListenable<String> page;
  final ValueListenable<double> position;
  final void Function(String) onGo;

  @override
  Widget build(BuildContext context) {
    final typing = MediaQuery.viewInsetsOf(context).bottom > 0;
    return AnimatedSize(
      duration: motion(context, mid),
      curve: slide,
      alignment: Alignment.topCenter,
      child: typing
          ? const SizedBox(width: double.infinity)
          : Padding(
              padding: const EdgeInsets.only(top: 8),
              child: RepaintBoundary(child: ValueListenableBuilder<String>(
                valueListenable: page,
                builder: (context, value, _) => Tabs<String>(
                  choices: const [
                    Choice('home', 'Home', Icons.home_outlined),
                    Choice('chat', 'Chat', Icons.chat_bubble_outline_rounded),
                  ],
                  value: value,
                  position: position,
                  onChanged: onGo,
                ),
              )),
            ),
    );
  }
}

/// One page of the PageView: its own layer, and its animations (the reactor, a blinking light) paused while
/// another page is shown (F152: a page off screen still kept asking for frames).
class _Shown extends StatelessWidget {
  const _Shown({required this.page, required this.name, required this.child});
  final ValueListenable<String> page;
  final String name;
  final Widget child;

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<String>(
        valueListenable: page,
        child: RepaintBoundary(child: child),
        builder: (context, open, child) => TickerMode(enabled: open == name, child: child!),
      );
}

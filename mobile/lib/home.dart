/// The main screen (v1.31, redesigned in v1.33, D168; four tabs since D185): the web UI's frame laid out for a
/// phone, and what it does.
///
/// Top bar, the sheet with the open tab, the dock (where the reply plays, the "Ask Jarvis anything…" pill and the
/// talk knob, the same on every tab, at the bottom where the thumb is) and the tab bar. The four tabs each have one
/// job: Home (talk and answer, pages.dart), Chat (the conversation, pages.dart), PC (its status, today, agents,
/// screenshot and clipboard, pc_page.dart) and Files (the PC's folders, files.dart). The frame's parts are in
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
import 'android.dart';
import 'files.dart';
import 'frame.dart';
import 'home_cards.dart';
import 'inbox.dart';
import 'pages.dart';
import 'pc_page.dart';
import 'pc.dart';
import 'picture.dart';
import 'settings.dart';
import 'share.dart';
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
  static const _pageNames = ['home', 'chat', 'pc', 'files'];
  final jarvis = JarvisState();
  late final settings = SettingsData(link.post); // v1.32 (D175): the Settings screens' data, kept while the app runs
  final mic = Mic();
  final player = Player();
  final micLevel = ValueNotifier<double>(0); // your loudness while the knob is down
  final _text = TextEditingController();
  final _pages = PageController();
  final _pagePos = ValueNotifier<double>(0); // the pages' scroll position: the tab knob follows a swipe
  final _page = ValueNotifier<String>('home'); // the open tab: home | chat | pc | files
  final _filesBack = ValueNotifier<VoidCallback?>(null); // Files inside a folder: Back goes up first
  final _sayOn = ValueNotifier<String>('phone'); // where the reply plays: phone | pc | both
  final _talking = ValueNotifier<bool>(false); // the mic is open
  final List<StreamSubscription> _subs = [];
  final _shares = SharesSeen(); // a share is shown once (D179)
  // D179: what happened while the app was closed, under the bell (all 50: the sheet lists the recent ones)
  late final _inbox = Inbox(fetch: () => link.post('inbox', {'after': 0}));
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
    jarvis.notice.addListener(_showNotice);
    jarvis.clipboardIn.addListener(_takeClipboard);
    jarvis.inboxIn.addListener(_inboxArrived);
    WidgetsBinding.instance.addPostFrameCallback((_) => _checkLaunch()); // opened by a share, the widget or tile
    // D180: keep the clipboard service's copy of the PC's addresses current (the Wi-Fi address may have changed)
    clipboardSyncOn().then((on) {
      if (on) clipboardSyncStart(syncDetails(link.info)).ignore();
    });
    _subs.add(link.events.listen(_fingerprintAsk));
    _subs.add(link.events.listen(_showPicture)); // after jarvis.handle, which has kept the picture for the Chat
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
    jarvis.notice.removeListener(_showNotice);
    jarvis.clipboardIn.removeListener(_takeClipboard);
    jarvis.inboxIn.removeListener(_inboxArrived);
    _inbox.dispose();
    hideBubble();
    for (final sub in _subs) {
      sub.cancel();
    }
    mic.stop();
    player.close();
    _pages.dispose();
    _filesBack.dispose();
    super.dispose();
  }

  /// Connected again: tell the PC where this phone wants the reply (kept per connection) and fetch the chat.
  void _linkChanged() {
    if (link.state == LinkState.online) {
      link.send({'type': 'say_on', 'where': _sayOn.value});
      _loadHistory();
      _inbox.load();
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
      _checkLaunch(); // a share, the widget or the tile while the app was open in the background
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
      _oops('Allow the microphone for Jarvis in Android settings.');
      return;
    }
    HapticFeedback.mediumImpact();
    player.stop(); // barge-in: Jarvis stops talking when you start
    link.send({'type': 'audio_start', 'rate': 16000});
    _talking.value = true;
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
    await _ask(text);
  }

  /// Ask the PC [text] as if typed (the text bar, and the quick buttons, D179).
  Future<void> _ask(String text) async {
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

  /// D177: a screenshot you asked for opens full screen at once (Save and Share are there); it stays in the Chat.
  void _showPicture(Map<String, dynamic> e) {
    if (e['event'] != 'picture' || jarvis.pictures.isEmpty || !mounted) return;
    HapticFeedback.lightImpact();
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => PictureViewer(jarvis.pictures.last)));
  }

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

  /// Phone / PC / Both, from the dock's first button: only that button redraws.
  void _setSayOn(String where) {
    _sayOn.value = where;
    link.send({'type': 'say_on', 'where': where});
  }

  Future<void> _try(Future<void> Function() work) async {
    try {
      await work();
    } catch (e) {
      // your own back press at the fingerprint is not a fault: the same bubble, without the red light (F173)
      _oops(e is StateError ? e.message : e.toString(), tone: e is SignerError && e.cancelled ? Tone.plain : Tone.failed);
    }
  }

  /// Something went wrong on this phone: say so in a red-lit note bubble that hides by itself (F172).
  void _oops(String words, {Tone tone = Tone.failed}) {
    if (mounted) showBubble(context, words, tone: tone);
  }

  /// How the app was opened (D179): from the widget or the tile, start listening once the PC answers (tap mode:
  /// tap the talk bar to send); from a share, the sheet.
  Future<void> _checkLaunch() async {
    if (await takeTalk() && mounted) await listenWhenOnline(link, _startTalk);
    await _checkShare();
  }

  /// What another app shared with Jarvis (D179): the sheet, once the link has settled (a share often starts the app,
  /// and "connecting" must not be shown as "unreachable"). Nothing is kept if the PC can't be reached.
  Future<void> _checkShare() async {
    final shared = await takeShared().catchError((Object e) {
      _oops(e is StateError ? e.message : '$e');
      return null;
    });
    if (shared == null || !_shares.isNew(shared)) return;
    for (var i = 0; i < 50 && link.state == LinkState.connecting; i++) {
      await Future<void>.delayed(const Duration(milliseconds: 100)); // at most 5 s for the first connect
    }
    if (!mounted) return;
    await showSharedSheet(context, shared, online: link.state == LinkState.online, ask: _ask, upload: link.upload);
  }

  /// An inbox item arrived live (D179): in front, a note bubble shows it and it counts as seen (a question has its
  /// card already); in the background, the bell counts it.
  void _inboxArrived() {
    final item = jarvis.inboxIn.value;
    if (item == null || !mounted) return;
    final front = WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed;
    _inbox.arrived(item, seen: front);
    if (front && item['kind'] != 'confirm') showBubble(context, '${item['title']}');
  }

  /// The PC's clipboard arrived (you asked for it, D179): onto the phone's clipboard.
  void _takeClipboard() {
    final text = jarvis.clipboardIn.value;
    if (text != null && text.isNotEmpty && mounted) takeClipboard(context, text);
  }

  /// What an action did (from the PC): the note bubble, green when done, red when it failed (F172).
  void _showNotice() {
    final n = jarvis.notice.value;
    if (n == null || !mounted) return;
    showBubble(context, n.text, tone: n.plain ? Tone.plain : n.failed ? Tone.failed : Tone.done);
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
                  listenable: Listenable.merge([jarvis, _inbox]),
                  builder: (context, _) => TopBar(
                    state: online ? jarvis.state : 'off', via: via,
                    waiting: jarvis.questions.isNotEmpty, unseen: _inbox.unseen,
                    onSettings: _openSettings, onBell: () => showInboxSheet(context, _inbox, jarvis, _answer)),
                ))),
                OfflineBanner(link: link), // D179: on every page, under the top bar
                const SizedBox(height: 8),
                Expanded(child: Rise(index: 1, child: RepaintBoundary(child: Surface(kind: Kind.sheet, dots: true,
                  // F175: while the pages slide, they are cut to the sheet's rounded shape, so the content changes
                  // inside the card and never pokes past its corners. At rest the PageView's own plain rectangular
                  // clip is enough (the content keeps 16 px clear of the edges), and the rounded clip, 1.2 ms a frame
                  // on this GPU (F152), is off.
                  child: SlideClip(
                    position: _pagePos,
                    // swipe between the tabs; the one beside the open one is kept built, so a swipe is instant
                    child: PageView(
                      controller: _pages,
                      allowImplicitScrolling: true,
                      onPageChanged: (i) => _page.value = _pageNames[i], // no rebuild here: mid-slide (F152)
                      children: [
                        _Shown(page: _page, name: 'home', child: HomePage(jarvis: jarvis, link: link, onAsk: _ask,
                            online: online, onAnswer: _answer, talking: _talking, micLevel: micLevel)),
                        _Shown(page: _page, name: 'chat', child: ChatPage(jarvis: jarvis, onReload: _loadHistory)),
                        _Shown(page: _page, name: 'pc', child: PcPage(link: link, online: online, onAsk: _ask)),
                        _Shown(page: _page, name: 'files', child: FilesPage(link: link, jarvis: jarvis,
                            onAnswer: _answer, page: _page, back: _filesBack)),
                      ],
                    ),
                  ),
                )))),
                const SizedBox(height: 8),
                Rise(index: 2, child: RepaintBoundary(child: Dock(
                  status: jarvis.status, online: online, talking: _talking, text: _text, micLevel: micLevel,
                  sayOn: _sayOn, onSayOn: _setSayOn,
                  onSend: _send, onStop: _stop, onTalkDown: _pressDown, onTalkUp: _pressUp,
                ))),
                Rise(index: 3, child: _TabsArea(page: _page, position: _pagePos, onGo: _go)),
              ]),
            ),
          ),
        ),
      ),
    );
    // Back on another tab goes to Home (inside a Files folder: up one folder first); on Home it leaves the app as
    // usual. Only this listens to the tab (the screen is passed in already built, so a change rebuilds nothing else).
    return ValueListenableBuilder<String>(
      valueListenable: _page,
      child: screen,
      builder: (context, page, child) => PopScope(
        canPop: page == 'home',
        onPopInvokedWithResult: (didPop, _) {
          if (didPop) return;
          final up = _filesBack.value;
          if (_page.value == 'files' && up != null) {
            up();
          } else {
            _go('home');
          }
        },
        child: child!,
      ),
    );
  }
}

/// Cuts the pages to the sheet's rounded corners while they slide (F175); no clip at rest. Only the clip itself
/// rebuilds as [position] changes: the pages are passed in already built.
class SlideClip extends StatelessWidget {
  const SlideClip({super.key, required this.position, required this.child});
  final ValueListenable<double> position;
  final Widget child;

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<double>(
        valueListenable: position,
        child: child,
        builder: (context, at, child) => ClipRRect(
          borderRadius: BorderRadius.circular(rSheet),
          // the same widget at rest and in motion (only its clip changes), so the pages are never rebuilt
          clipBehavior: (at - at.roundToDouble()).abs() > 0.001 ? Clip.antiAlias : Clip.none,
          child: child,
        ),
      );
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
                    Choice('pc', 'PC', Icons.computer_rounded),
                    Choice('files', 'Files', Icons.folder_open_rounded),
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

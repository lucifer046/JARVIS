/// Tests for the v1.33 redesign (D168): the looks copied from the web, the state the pages show, and the screens'
/// controls (run: flutter test in mobile/).
///
/// The screens are pumped in a plain MaterialApp with one of the app's looks; nothing here talks to a PC (the
/// PcLink is made but never connected). Timers of the rise-in motion are run out with pump() before each test ends.
library;

import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/state.dart';
import 'package:jarvis_phone/orb.dart';
import 'package:jarvis_phone/android.dart';
import 'package:jarvis_phone/home.dart';
import 'package:jarvis_phone/pages.dart';
import 'package:jarvis_phone/pc.dart';
import 'package:jarvis_phone/theme.dart';
import 'package:jarvis_phone/controls.dart';
import 'package:jarvis_phone/frame.dart';
import 'package:jarvis_phone/widgets.dart';
import 'package:jarvis_phone/voice.dart';
import 'package:material_ui/material_ui.dart';
import 'package:jarvis_phone/icons.dart';

/// [child] on a page in the Jarvis dark look (or [character] / light).
Widget inApp(Widget child, {String character = 'jarvis', bool dark = true, bool still = false}) => MaterialApp(
      theme: themeFor(Look.forCharacter(character, dark)),
      home: MediaQuery(
        data: MediaQueryData(size: const Size(390, 844), disableAnimations: still),
        child: Scaffold(body: child),
      ),
    );

PcLink fakeLink() => PcLink(PcInfo(lan: '192.168.1.5', tailscale: '100.1.2.3', port: 8766, fingerprint: 'AB:CD',
    token: 't', deviceId: 'd'));

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('dark surfaces are grey-black, never bluish (D278: the owner, 12-08)', () {
    for (final ch in characters) {
      final look = Look.forCharacter(ch, true);
      for (final key in ['page-a', 'page-b', 'sheet-a', 'sheet-b', 'card-a', 'card-b', 'btn-a', 'btn-b', 'well']) {
        final c = look.c[key]!;
        // blue may not stand above red: neutral (equal) or warm (Owl's brown) only
        expect((c.b * 255).round() - (c.r * 255).round(), lessThanOrEqualTo(2), reason: '$ch $key');
      }
    }
  });

  test('the looks are the web\'s colours, an unknown character shows Jarvis', () {
    // values straight from ui/web/src/theme.css and skins.css
    expect(Look.forCharacter('jarvis', true).reactor, const Color(0xFF7FE3FF)); // base dark keeps the base reactor
    expect(Look.forCharacter('jarvis', true).pageA, const Color(0xFF0B0B0B)); // Graphite Reactor, neutral (D278)
    expect(Look.forCharacter('jarvis', false).reactor, const Color(0xFF4FD8FF)); // Lab White
    expect(Look.forCharacter('owl', true).reactor, const Color(0xFFB79CFF));
    expect(Look.forCharacter('penguin', true).red, const Color(0xFFE0483E)); // its scarf
    expect(Look.forCharacter('auren', false).c, Look.forCharacter('jarvis', false).c);
    // every look has every token, so no screen can meet a missing colour
    final keys = Look.forCharacter('jarvis', false).c.keys.toSet();
    for (final ch in characters) {
      for (final dark in [false, true]) {
        expect(Look.forCharacter(ch, dark).c.keys.toSet(), keys, reason: '$ch dark=$dark');
      }
    }
    // a theme change crossfades: halfway is between the two
    final mid = Look.forCharacter('jarvis', false).lerp(Look.forCharacter('jarvis', true), 0.5);
    expect(mid.pageA, isNot(Look.forCharacter('jarvis', false).pageA));
  });

  test('the character follows the PC, unknown ones fall back to Jarvis', () {
    final choice = LookChoice()..setCharacter('panda');
    expect(choice.character, 'panda');
    choice.setCharacter('veyra');
    expect(choice.character, 'jarvis');
    choice.setPin('dark');
    expect(choice.mode, ThemeMode.dark);
  });

  test('the state keeps the No-lock end time from the snapshot and the setting event (D188)', () {
    final s = JarvisState()..handle({'event': 'snapshot', 'rev': 1, 'state': 'idle', 'no_lock': 1795500000});
    expect(s.noLockUntil, 1795500000);
    s.handle({'event': 'setting', 'key': 'no_lock', 'value': 0});
    expect(s.noLockUntil, 0);
    s.handle({'event': 'setting', 'key': 'no_lock', 'value': 1795510000.0});
    expect(s.noLockUntil, 1795510000);
  });

  test('the state keeps name, level, character, spoken or typed, and the turns', () {
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 1, 'state': 'idle', 'user_name': 'Alex', 'safety_level': 'task',
        'companion': {'character': 'owl'}})
      ..handle({'event': 'setting', 'key': 'companion.character', 'value': 'penguin'})
      ..handle({'event': 'heard', 'text': 'open whatsapp'})
      ..handle({'event': 'turn', 'origin': 'remote:x', 'text': 'open whatsapp'});
    expect([s.userName, s.safety, s.character, s.heard, s.spoken], ['Alex', 'task', 'penguin', 'open whatsapp', true]);
    s.handle({'event': 'turn', 'origin': 'remote:x', 'text': 'close chrome'}); // typed: no heard before it
    expect(s.spoken, isFalse);
    s.setTurns([{'text': 'hi', 'reply': 'Hello.', 'kind': 'text', 'at': 1795500000}]);
    s.handle({'event': 'turn_done', 'text': 'time?', 'reply': 'Nine.', 'kind': 'voice', 'engine': 'groq', 'tier': 'claude',
      'ms': {'first_words': 640.4}});
    expect(s.turns.map((t) => t['text']), ['hi', 'time?']);
    expect([s.brain, s.firstWordsMs], ['Claude', 640.4]); // the brain from the tier, not the speech engine
  });

  // ---------- the top bar and the light/dark switch (D207) ----------

  Widget topBar({bool dark = false, int unseen = 0, VoidCallback? onTheme, VoidCallback? onThemeHold}) => inApp(
      dark: dark,
      Align(alignment: Alignment.topCenter, child: SizedBox(width: 390, child: TopBar(state: 'idle', waiting: false,
          unseen: unseen, onBell: () {}, onSettings: () {}, dark: dark, onTheme: onTheme ?? () {},
          onThemeHold: onThemeHold ?? () {}))));

  testWidgets('the theme switch: a moon in light, a sun in dark; a tap flips, a hold follows the phone',
      (tester) async {
    var taps = 0, holds = 0;
    await tester.pumpWidget(topBar(onTheme: () => taps++, onThemeHold: () => holds++));
    expect(find.byIcon(AppIcons.moon), findsOneWidget);
    expect(find.byIcon(AppIcons.sun), findsNothing);
    await tester.tap(find.bySemanticsLabel('Switch to dark'));
    await tester.longPress(find.bySemanticsLabel('Switch to dark'));
    expect([taps, holds], [1, 1]);
    await tester.pumpWidget(topBar(dark: true));
    expect(find.byIcon(AppIcons.sun), findsOneWidget);
    expect(find.bySemanticsLabel('Switch to light'), findsOneWidget);
    await tester.pump(const Duration(seconds: 8)); // a note bubble hides by itself
  });

  test('LookChoice: flip turns light into dark and back; followPhone goes back to the phone', () {
    final choice = LookChoice()..flip(false);
    expect(choice.pin, 'dark');
    choice.flip(true);
    expect(choice.pin, 'light');
    choice.followPhone();
    expect(choice.pin, 'system');
  });

  testWidgets('the top bar says no connection words', (tester) async {
    await tester.pumpWidget(topBar());
    expect(find.text('Tailscale'), findsNothing);
    expect(find.text('Wi-Fi'), findsNothing);
    expect(find.text('Ready'), findsOneWidget);
  });

  testWidgets('the knobs sit at the bar\'s right end, on a wide screen too (live 11-30: a gap after the bell)',
      (tester) async {
    await tester.pumpWidget(inApp(MediaQuery(data: const MediaQueryData(size: Size(800, 400)),
        child: Align(alignment: Alignment.topCenter, child: SizedBox(width: 780, child: TopBar(state: 'idle',
            waiting: false, onBell: () {}, onSettings: () {}, dark: false, onTheme: () {}, onThemeHold: () {}))))));
    final bar = tester.getRect(find.byType(TopBar));
    final bell = tester.getRect(find.bySemanticsLabel('Inbox'));
    expect(bar.right - bell.right, lessThan(12));
  });

  testWidgets('the bell shows 9+ above nine new', (tester) async {
    await tester.pumpWidget(topBar(unseen: 12));
    expect(find.text('9+'), findsOneWidget);
  });

  testWidgets('a button says its label once to TalkBack (live test 11-25: "Volume up, Volume up")', (tester) async {
    final semantics = tester.ensureSemantics();
    await tester.pumpWidget(inApp(Center(child: PressButton(label: 'Volume up', icon: AppIcons.volume, onTap: () {}))));
    expect(tester.getSemantics(find.byType(PressButton)).label, 'Volume up');
    semantics.dispose();
  });

  testWidgets('the segmented control picks a new value, and not the one already chosen', (tester) async {
    final picked = <String>[];
    await tester.pumpWidget(inApp(Center(child: SizedBox(width: 300, child: Seg<String>(
      choices: const [Choice('phone', 'Phone', AppIcons.phone), Choice('pc', 'PC', AppIcons.pc)],
      value: 'phone',
      onChanged: picked.add,
    )))));
    await tester.tap(find.text('PC'));
    await tester.tap(find.text('Phone'));
    await tester.pump(const Duration(seconds: 1));
    expect(picked, ['pc']);
  });

  testWidgets('the pill slides straight to the chosen button and never past it (F150)', (tester) async {
    var value = 'phone';
    await tester.pumpWidget(inApp(Center(child: SizedBox(width: 300, child: StatefulBuilder(
      builder: (context, set) => Seg<String>(
        choices: const [Choice('phone', 'Phone', AppIcons.phone), Choice('pc', 'PC', AppIcons.pc),
          Choice('both', 'Both', AppIcons.devices)],
        value: value,
        onChanged: (v) => set(() => value = v),
      ),
    )))));
    final thumb = find.byWidgetPredicate((w) => w is Surface && w.kind == Kind.btn); // D207: a light key
    final start = tester.getTopLeft(thumb).dx;
    await tester.tap(find.text('Both'));
    await tester.pump(); // the slide starts
    final xs = <double>[];
    for (var i = 0; i < 20; i++) {
      await tester.pump(const Duration(milliseconds: 16));
      xs.add(tester.getTopLeft(thumb).dx);
    }
    final end = xs.last;
    expect(end, greaterThan(start));
    for (var i = 1; i < xs.length; i++) {
      expect(xs[i], greaterThanOrEqualTo(xs[i - 1])); // only forward
      expect(xs[i], lessThanOrEqualTo(end + 0.01)); // never beyond the target
    }
  });

  // ---------- Dock A (D207): four tabs around the talk knob ----------

  Widget dock({bool online = true, ValueNotifier<double>? position, void Function(String)? onGo,
      VoidCallback? onTalkDown, double width = 390, double scale = 1}) => inApp(MediaQuery(
        data: MediaQueryData(size: Size(width, 780), textScaler: TextScaler.linear(scale)),
        child: Align(alignment: Alignment.bottomCenter, child: SizedBox(width: width, child: Dock(
          page: ValueNotifier('home'), position: position ?? ValueNotifier(0), onGo: onGo ?? (_) {},
          status: ValueNotifier('idle'), online: online, talking: ValueNotifier(false), micLevel: ValueNotifier(0),
          onTalkDown: onTalkDown ?? () {}, onTalkUp: () {},
        )))));

  testWidgets('one dock: four tabs around the talk knob, no text box', (tester) async {
    final went = <String>[];
    var downs = 0;
    await tester.pumpWidget(dock(onGo: went.add, onTalkDown: () => downs++));
    for (final name in ['Home', 'Chat', 'PC', 'Files']) {
      expect(find.text(name), findsOneWidget);
    }
    expect(find.byType(TextField), findsNothing); // typing lives on the Chat page now
    await tester.tap(find.text('PC'));
    await tester.tap(find.text('Home')); // the open tab again: still told (Chat uses it to open the keyboard)
    expect(went, ['pc', 'home']);
    await tester.tap(find.bySemanticsLabel('Hold to talk'));
    expect(downs, 1);
    // the knob sits between Chat and PC
    final knob = tester.getCenter(find.bySemanticsLabel('Hold to talk')).dx;
    expect(knob, greaterThan(tester.getCenter(find.text('Chat')).dx));
    expect(knob, lessThan(tester.getCenter(find.text('PC')).dx));
  });

  testWidgets('the open tab\'s light follows a swipe', (tester) async {
    final position = ValueNotifier<double>(0);
    await tester.pumpWidget(dock(position: position));
    final light = find.byKey(const ValueKey('tab-light'));
    final atHome = tester.getCenter(light).dx;
    position.value = 1;
    await tester.pump();
    expect(tester.getCenter(light).dx, closeTo(tester.getCenter(find.text('Chat')).dx, 1));
    expect(tester.getCenter(light).dx, greaterThan(atHome));
  });

  test('tapping Chat while on Chat opens the keyboard, nothing else does', () {
    expect(focusComposer('chat', 'chat'), isTrue);
    expect(focusComposer('home', 'chat'), isFalse);
    expect(focusComposer('chat', 'pc'), isFalse);
  });

  testWidgets('offline: the talk knob does nothing', (tester) async {
    var downs = 0;
    await tester.pumpWidget(dock(online: false, onTalkDown: () => downs++));
    await tester.tap(find.bySemanticsLabel('Hold to talk'));
    expect(downs, 0);
  });

  testWidgets('the dock fits a 360 px phone with large text', (tester) async {
    await tester.pumpWidget(dock(width: 360, scale: 1.3));
    expect(tester.takeException(), isNull);
  });

  testWidgets('the pages are always cut to the sheet\'s rounded shape, at rest too (F175, F200)', (tester) async {
    await tester.pumpWidget(inApp(SizedBox(height: 400, child: SheetClip(
        child: ListView(children: [for (var i = 0; i < 40; i++) Text('line $i')])))));
    final clip = tester.widget<ClipRRect>(find.descendant(of: find.byType(SheetClip), matching: find.byType(ClipRRect)));
    expect(clip.clipBehavior, Clip.antiAlias);
    expect(clip.borderRadius, BorderRadius.circular(rSheet));
    // the list fills the card to its very edge: content hides at the border, not short of it
    expect(tester.getRect(find.byType(ListView)), tester.getRect(find.byType(SheetClip)));
  });

  test('loudness reaches only the reactor; typed words show at once', () {
    final s = JarvisState();
    var notified = 0;
    s.addListener(() => notified++);
    s.handle({'event': 'level', 'value': 0.7});
    expect([s.level.value, notified], [0.7, 0]); // the page did not redraw for it
    s.handle({'event': 'state', 'rev': 1, 'state': 'thinking'});
    expect(s.status.value, 'thinking');
    s.typed('close chrome');
    expect([s.heard, s.spoken, notified], ['close chrome', false, 2]);
  });

  testWidgets('a call holding the mic is asked of Android (F220)', (tester) async {
    // 1. the busy check: Android's answer, and "not busy" when Android can't say (talking must never be blocked)
    const channel = MethodChannel('jarvis/audio');
    final messenger = tester.binding.defaultBinaryMessenger;
    var busy = true;
    messenger.setMockMethodCallHandler(channel, (call) async => call.method == 'micBusy' ? busy : null);
    expect(await micBusy(), true);
    busy = false;
    expect(await micBusy(), false);
    messenger.setMockMethodCallHandler(channel, (call) async => throw PlatformException(code: 'failed'));
    expect(await micBusy(), false);
    messenger.setMockMethodCallHandler(channel, null);
    expect(micBusyWords, contains('Type here instead'));
  });

  testWidgets('a reactor whose page is not shown stops asking for frames (F152)', (tester) async {
    await tester.pumpWidget(inApp(const TickerMode(enabled: false, child: Center(child: Orb(state: 'idle')))));
    await tester.pump(const Duration(milliseconds: 200));
    expect(tester.binding.hasScheduledFrame, isFalse);
  });

  testWidgets('Home shows the newest turn from the history after a restart (F153)', (tester) async {
    final link = fakeLink();
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 1, 'state': 'idle'})
      ..setTurns([{'text': 'open whatsapp', 'reply': 'WhatsApp is open.', 'kind': 'voice', 'at': 1795500000,
        'tier': 'rule'}]);
    await tester.pumpWidget(inApp(HomePage(jarvis: s, link: link, online: true,
        onAnswer: (q, yes) async {}, talking: ValueNotifier(false), micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('WhatsApp is open.'), findsOneWidget);
    // D207: no labels from the inside (who answered, spoken or typed): your words and the time, small
    expect(find.text('YOU · SPOKEN'), findsNothing);
    expect(find.text('JARVIS · FAST RULE'), findsNothing);
    expect(find.textContaining('You · '), findsOneWidget);
    await link.close();
  });

  testWidgets("a card's shadow is drawn by the edge-only painter, not a BoxShadow over its whole area (F252)",
      (tester) async {
    await tester.pumpWidget(inApp(const Center(child: Surface(kind: Kind.card, width: 200, height: 80))));
    final box = tester.widget<Container>(find.descendant(of: find.byType(Surface), matching: find.byType(Container)));
    expect((box.decoration as BoxDecoration).boxShadow, isNull);
    final painters = tester.widgetList<CustomPaint>(find.descendant(of: find.byType(Surface),
        matching: find.byType(CustomPaint))).map((p) => p.painter.runtimeType.toString());
    expect(painters, contains('_ShadowPainter'));
    // a well has no shadow at all
    await tester.pumpWidget(inApp(const Center(child: Surface(kind: Kind.well, width: 200, height: 80))));
    expect(tester.widgetList<CustomPaint>(find.descendant(of: find.byType(Surface), matching: find.byType(CustomPaint)))
        .map((p) => p.painter.runtimeType.toString()), isNot(contains('_ShadowPainter')));
  });

  testWidgets('the remote sits at the bottom of the card under a short reply, and scrolls under a long one (F249)',
      (tester) async {
    final link = fakeLink();
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 1, 'state': 'idle'})
      ..setTurns([{'text': 'hi', 'reply': 'Hello, sir.', 'kind': 'voice', 'at': 1795500000}]);
    await tester.pumpWidget(inApp(HomePage(jarvis: s, link: link, online: true, onAnswer: (q, yes) async {},
        onAsk: (text) async {}, talking: ValueNotifier(false), micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    // the keys' names end just above the page's bottom (its 18 px margin), not right under the reply
    final page = tester.getRect(find.byType(CustomScrollView));
    expect(page.bottom - tester.getBottomLeft(find.text('Mute mic')).dy, lessThan(20));
    expect(tester.getTopLeft(find.text('Mute mic')).dy - tester.getBottomLeft(find.text('Hello, sir.')).dy,
        greaterThan(200));
    // a reply taller than the page: the remote follows it, reached by scrolling
    s.setTurns([{'text': 'hi', 'reply': List.filled(60, 'A long answer line.').join(' '), 'kind': 'voice',
      'at': 1795500000}]);
    await tester.pump(const Duration(seconds: 1));
    expect(tester.takeException(), isNull);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -2000));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Mute mic'), findsOneWidget);
    await link.close();
  });

  testWidgets('Home holds only talking and answering: a question comes before the last turn (D185)', (tester) async {
    final link = fakeLink();
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 1, 'state': 'idle'})
      ..setTurns([{'text': 'open whatsapp', 'reply': 'WhatsApp is open.', 'kind': 'voice', 'at': 1795500000}])
      ..handle({'event': 'confirm', 'token': 't1', 'question': 'Close 3 windows?'});
    await tester.pumpWidget(inApp(HomePage(jarvis: s, link: link, online: true, onAnswer: (q, yes) async {},
        talking: ValueNotifier(false), micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    expect(tester.getTopLeft(find.text('Close 3 windows?')).dy,
        lessThan(tester.getTopLeft(find.text('WhatsApp is open.')).dy));
    // the PC's cards and the reply switch live elsewhere now
    expect(find.text('Both'), findsNothing);
    expect(find.text('YOUR PC NOW'), findsNothing);
    await link.close();
  });

  testWidgets('the offline banner says since when, and Try again reconnects (D179)', (tester) async {
    final link = fakeLink()..lastSeen = DateTime(2026, 11, 25, 17, 45);
    await tester.pumpWidget(inApp(Column(children: [OfflineBanner(link: link)])));
    await tester.pump(const Duration(seconds: 1));
    expect(find.textContaining('PC unreachable'), findsOneWidget);
    expect(find.textContaining('5:45'), findsOneWidget);
    expect(find.textContaining('Tailscale'), findsOneWidget); // the PC has a Tailscale address: the hint shows
    await tester.tap(find.text('Try again'));
    expect(link.state, LinkState.connecting);
    await link.close();
  });

  testWidgets('the offline banner takes no room while the PC answers (D179)', (tester) async {
    final link = fakeLink()..state = LinkState.online;
    await tester.pumpWidget(inApp(Column(children: [OfflineBanner(link: link)])));
    await tester.pump(const Duration(seconds: 1));
    expect(find.textContaining('PC unreachable'), findsNothing);
    expect(tester.getSize(find.byType(OfflineBanner)).height, 0);
    await link.close();
  });

  testWidgets('a talk launch starts listening once online (D179)', (tester) async {
    final link = fakeLink()..state = LinkState.connecting;
    var started = 0;
    final done = listenWhenOnline(link, () => started++);
    await tester.pump(const Duration(seconds: 1));
    expect(started, 0); // still connecting
    link.state = LinkState.online;
    await tester.pump(const Duration(milliseconds: 200));
    expect(await done, isTrue);
    expect(started, 1);
    await link.close();
  });

  testWidgets('a talk launch while offline never opens the mic later (D179)', (tester) async {
    final link = fakeLink(); // offline
    var started = 0;
    final done = listenWhenOnline(link, () => started++);
    await tester.pump(const Duration(seconds: 6));
    expect(await done, isFalse);
    link.state = LinkState.online; // the PC comes back much later
    await tester.pump(const Duration(seconds: 6));
    expect(started, 0);
    await link.close();
  });

  test('brains are named in words; a non-brain tier shows nothing', () {
    expect([brainName('claude'), brainName('rule'), brainName('classifier'), brainName('echo'), brainName(null)],
        ['Claude', 'Fast rule', 'Local model', null, null]);
  });

  test('what is running, under the greeting', () {
    final now = DateTime(2026, 11, 30, 0, 10);
    final at = DateTime(2026, 11, 30, 1, 51).millisecondsSinceEpoch / 1000;
    expect(runningLine({'study_until': at, 'focus_until': 0}, now), 'Study mode until 01:51');
    expect(runningLine({'study_until': 0, 'focus_until': at}, now), 'Focus until 01:51');
    expect(runningLine({'study_until': 0, 'focus_until': 0}, now), '');
    final past = DateTime(2026, 11, 29, 23).millisecondsSinceEpoch / 1000;
    expect(runningLine({'study_until': past, 'focus_until': 0}, now), ''); // over already
  });

  testWidgets('a long question wraps on a narrow phone', (tester) async {
    final q = Question('t', 'Close all 14 windows on workspace 2 except Chrome, the terminal and the music player, '
        'then lock the screen?');
    await tester.pumpWidget(inApp(MediaQuery(data: const MediaQueryData(size: Size(360, 780)),
        child: ListView(children: [ApprovalSlip(q, onAnswer: (q, yes) async {})]))));
    expect(tester.takeException(), isNull);
    expect(find.text('Jarvis needs your yes'), findsOneWidget);
  });

  testWidgets('the approval slip answers No and Yes', (tester) async {
    final answers = <bool>[];
    final q = Question('t1', 'Close Chrome?');
    await tester.pumpWidget(inApp(Padding(padding: const EdgeInsets.all(16),
        child: ApprovalSlip(q, onAnswer: (q, yes) async => answers.add(yes)))));
    expect(find.text('Close Chrome?'), findsOneWidget);
    await tester.tap(find.text('No'));
    await tester.tap(find.text('Yes'));
    await tester.pump(const Duration(seconds: 2)); // the blinking light keeps going; just let the taps land
    expect(answers, [false, true]);
  });

  testWidgets('the reactor holds still when the phone says "Remove animations"', (tester) async {
    await tester.pumpWidget(inApp(const Center(child: Orb(state: 'thinking')), still: true));
    await tester.pump();
    expect(tester.binding.hasScheduledFrame, isFalse);
    await tester.pumpWidget(inApp(const Center(child: Orb(state: 'thinking'))));
    await tester.pump();
    expect(tester.binding.hasScheduledFrame, isTrue); // it moves when allowed
  });

  testWidgets('Home greets you and shows the last turn (the state is in the top bar, D185)', (tester) async {
    final link = fakeLink();
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 1, 'state': 'speaking', 'user_name': 'Alex', 'safety_level': 'task'})
      ..handle({'event': 'heard', 'text': 'open whatsapp'})
      ..handle({'event': 'caption', 'who': 'jarvis', 'text': 'WhatsApp is open.', 'part': 0});
    await tester.pumpWidget(inApp(HomePage(jarvis: s, link: link, online: true,
        onAnswer: (q, yes) async {}, talking: ValueNotifier(false), micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    expect(find.textContaining(', Alex'), findsOneWidget);
    // D207: the date in words ("Monday 30 November"), never the old readout ("MON 30 NOV")
    expect(find.textContaining(RegExp(r'^(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day \d+ [A-Z][a-z]+')), findsOneWidget);
    expect(find.textContaining(RegExp(r'^[A-Z]{3} \d+ [A-Z]{3}$')), findsNothing);
    expect(find.text('Speaking'), findsNothing); // said once, in the top bar
    expect(find.textContaining('You · '), findsOneWidget);
    expect(find.text('WhatsApp is open.'), findsOneWidget);
    await link.close();
  });

  testWidgets('Home offline: the reactor is off (the banner above the sheet says what to do, D179)', (tester) async {
    final link = fakeLink();
    await tester.pumpWidget(inApp(HomePage(jarvis: JarvisState(), link: link, online: false,
        onAnswer: (q, yes) async {}, talking: ValueNotifier(false), micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    expect(tester.widget<Orb>(find.byType(Orb)).state, 'off');
    expect(find.text('Try again'), findsNothing); // not inside the page any more: OfflineBanner, on every page
    await link.close();
  });
}

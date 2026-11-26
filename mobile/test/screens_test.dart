/// Tests for the v1.33 redesign (D168): the looks copied from the web, the state the pages show, and the screens'
/// controls (run: flutter test in mobile/).
///
/// The screens are pumped in a plain MaterialApp with one of the app's looks; nothing here talks to a PC (the
/// PcLink is made but never connected). Timers of the rise-in motion are run out with pump() before each test ends.
library;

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
import 'package:material_ui/material_ui.dart';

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

  test('the looks are the web\'s colours, an unknown character shows Jarvis', () {
    // values straight from ui/web/src/theme.css and skins.css
    expect(Look.forCharacter('jarvis', true).reactor, const Color(0xFF7FE3FF)); // base dark keeps the base reactor
    expect(Look.forCharacter('jarvis', true).pageA, const Color(0xFF0A0B0C)); // Graphite Reactor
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

  testWidgets('a button says its label once to TalkBack (live test 11-25: "Volume up, Volume up")', (tester) async {
    final semantics = tester.ensureSemantics();
    await tester.pumpWidget(inApp(Center(child: PressButton(label: 'Volume up', icon: Icons.volume_up, onTap: () {}))));
    expect(tester.getSemantics(find.byType(PressButton)).label, 'Volume up');
    semantics.dispose();
  });

  testWidgets('the segmented control picks a new value, and not the one already chosen', (tester) async {
    final picked = <String>[];
    await tester.pumpWidget(inApp(Center(child: SizedBox(width: 300, child: Seg<String>(
      choices: const [Choice('phone', 'Phone', Icons.smartphone), Choice('pc', 'PC', Icons.computer)],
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
        choices: const [Choice('phone', 'Phone', Icons.smartphone), Choice('pc', 'PC', Icons.computer),
          Choice('both', 'Both', Icons.devices)],
        value: value,
        onChanged: (v) => set(() => value = v),
      ),
    )))));
    final thumb = find.byWidgetPredicate((w) => w is Surface && w.kind == Kind.strong);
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

  testWidgets('the tab knob follows a swipe exactly', (tester) async {
    final position = ValueNotifier<double>(0);
    await tester.pumpWidget(inApp(Center(child: SizedBox(width: 312, child: Tabs<String>(
      choices: const [Choice('home', 'Home', Icons.home), Choice('chat', 'Chat', Icons.chat)],
      value: 'home', position: position, onChanged: (_) {},
    )))));
    final knob = find.byWidgetPredicate((w) => w is Surface && w.kind == Kind.knob);
    final at0 = tester.getTopLeft(knob).dx;
    position.value = 0.5;
    await tester.pump();
    expect(tester.getTopLeft(knob).dx - at0, closeTo(75, 0.5)); // half of one 150 px slot (312 - 2 x 6 padding)
  });

  testWidgets('mid-swipe the pages are cut to the sheet\'s rounded corners; at rest, no clip (F175)', (tester) async {
    final position = ValueNotifier<double>(0);
    final field = TextEditingController(text: 'kept');
    await tester.pumpWidget(inApp(SlideClip(position: position, child: TextField(controller: field))));
    final state = tester.state(find.byType(TextField));
    ClipRRect clip() => tester.widget<ClipRRect>(find.byType(ClipRRect).first);
    expect(clip().clipBehavior, Clip.none);
    position.value = 0.4;
    await tester.pump();
    expect(clip().clipBehavior, Clip.antiAlias);
    expect(clip().borderRadius, BorderRadius.circular(rSheet));
    position.value = 1;
    await tester.pump();
    expect(clip().clipBehavior, Clip.none);
    expect(tester.state(find.byType(TextField)), same(state)); // the pages were never rebuilt from scratch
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

  testWidgets('the arrow sits inside the ask pill with room all round (F153)', (tester) async {
    await tester.pumpWidget(inApp(Align(alignment: Alignment.bottomCenter, child: Dock(
      page: ValueNotifier('chat'), status: ValueNotifier('idle'), online: true, talking: ValueNotifier(false), text: TextEditingController(),
      micLevel: ValueNotifier(0), onSend: () {}, onStop: () {}, onTalkDown: () {}, onTalkUp: () {},
    ))));
    final pill = tester.getRect(find.byWidgetPredicate((w) => w is Surface && w.kind == Kind.well && w.height == 52));
    final circle = tester.getRect(find.ancestor(of: find.byIcon(Icons.arrow_forward_rounded),
        matching: find.byType(Container)).first);
    expect(pill.height, 52);
    expect(circle.top - pill.top, closeTo(6, 0.5));
    expect(pill.bottom - circle.bottom, closeTo(6, 0.5));
    expect(pill.right - circle.right, closeTo(6, 0.5));
  });

  testWidgets('Home\'s dock is one wide talk bar; Chat\'s has the text bar and the knob; Stop while busy', (tester) async {
    final page = ValueNotifier('home'), status = ValueNotifier('idle');
    var downs = 0;
    await tester.pumpWidget(inApp(Align(alignment: Alignment.bottomCenter, child: SizedBox(width: 390, child: Dock(
      page: page, status: status, online: true, talking: ValueNotifier(false), text: TextEditingController(),
      micLevel: ValueNotifier(0), onSend: () {}, onStop: () {}, onTalkDown: () => downs++, onTalkUp: () {},
    )))));
    expect(find.byType(TextField), findsNothing);
    expect(find.text('Hold or tap to talk'), findsOneWidget);
    // the bar is nearly the dock's whole width, and a press anywhere on it opens the mic
    expect(tester.getSize(find.text('Hold or tap to talk')).width, lessThan(tester.getSize(find.byType(Dock)).width));
    await tester.tapAt(tester.getTopLeft(find.byType(Dock)) + const Offset(40, 33));
    expect(downs, 1);
    expect(find.byIcon(Icons.stop_rounded), findsNothing);
    status.value = 'speaking';
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.byIcon(Icons.stop_rounded), findsOneWidget); // Stop slides in while Jarvis is busy
    page.value = 'chat';
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.byType(TextField), findsOneWidget);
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
        sayOn: ValueNotifier('phone'), onSayOn: (_) {}, onAnswer: (q, yes) async {}, talking: ValueNotifier(false),
        micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('WhatsApp is open.'), findsOneWidget);
    expect(find.text('YOU · SPOKEN'), findsOneWidget);
    expect(find.text('Fast rule'), findsOneWidget); // the brain chip, in words
    await link.close();
  });

  testWidgets('Home: a long reply scrolls above the Phone / PC / Both switch, which stays put (F174)', (tester) async {
    final link = fakeLink();
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 1, 'state': 'idle'})
      ..setTurns([{'text': 'tell me a long story', 'reply': List.filled(60, 'and then it went on').join(' '),
        'kind': 'voice', 'at': 1795500000, 'tier': 'claude'}]);
    // the size of Home's sheet on the owner's phone (about 340 x 520 logical px)
    await tester.pumpWidget(inApp(Center(child: SizedBox(width: 340, height: 520, child: HomePage(jarvis: s,
        link: link, online: true, sayOn: ValueNotifier('phone'), onSayOn: (_) {}, onAnswer: (q, yes) async {},
        talking: ValueNotifier(false), micLevel: ValueNotifier(0))))));
    await tester.pump(const Duration(seconds: 1));
    final sheet = tester.getRect(find.byType(HomePage));
    final before = tester.getRect(find.text('Both'));
    // the switch is fully on the sheet, 16 px clear of its bottom edge, where the rounded corners are
    expect(before.bottom, lessThanOrEqualTo(sheet.bottom - 16));
    await tester.drag(find.byType(ListView), const Offset(0, -600));
    await tester.pump(const Duration(seconds: 1));
    expect(tester.getRect(find.text('Both')), before); // the list scrolled; the switch did not move
    // ... and the list really moved
    expect(tester.state<ScrollableState>(find.byType(Scrollable).first).position.pixels, greaterThan(100));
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

  testWidgets('a question card answers No and Yes', (tester) async {
    final answers = <bool>[];
    final q = Question('t1', 'Close Chrome?');
    await tester.pumpWidget(inApp(Padding(padding: const EdgeInsets.all(16),
        child: QuestionCard(q, onAnswer: (q, yes) async => answers.add(yes)))));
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

  testWidgets('Home greets you, shows the state, the last turn and where the reply plays', (tester) async {
    final link = fakeLink();
    final s = JarvisState()
      ..handle({'event': 'snapshot', 'rev': 1, 'state': 'speaking', 'user_name': 'Alex', 'safety_level': 'task'})
      ..handle({'event': 'heard', 'text': 'open whatsapp'})
      ..handle({'event': 'caption', 'who': 'jarvis', 'text': 'WhatsApp is open.', 'part': 0});
    await tester.pumpWidget(inApp(HomePage(jarvis: s, link: link, online: true,
        sayOn: ValueNotifier('phone'), onSayOn: (_) {}, onAnswer: (q, yes) async {}, talking: ValueNotifier(false),
        micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    expect(find.textContaining(', Alex'), findsOneWidget);
    expect(find.text('Speaking'), findsOneWidget);
    expect(find.text('YOU · SPOKEN'), findsOneWidget);
    expect(find.text('WhatsApp is open.'), findsOneWidget);
    expect(find.text('Both'), findsOneWidget);
    await link.close();
  });

  testWidgets('Home offline: the reactor is off (the banner above the sheet says what to do, D179)', (tester) async {
    final link = fakeLink();
    await tester.pumpWidget(inApp(HomePage(jarvis: JarvisState(), link: link, online: false,
        sayOn: ValueNotifier('phone'), onSayOn: (_) {}, onAnswer: (q, yes) async {},
        talking: ValueNotifier(false), micLevel: ValueNotifier(0))));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Not connected'), findsOneWidget);
    expect(find.text('Try again'), findsNothing); // not inside the page any more: OfflineBanner, on every page
    await link.close();
  });

  testWidgets('Chat shows the turns, spoken and typed', (tester) async {
    final s = JarvisState()..setTurns([
      {'text': 'open whatsapp', 'reply': 'Opened WhatsApp.', 'kind': 'voice', 'at': 1795500000},
      {'text': 'what time is it', 'reply': 'Nine.', 'kind': 'text', 'at': 1795500060},
    ]);
    await tester.pumpWidget(inApp(ChatPage(jarvis: s, onReload: () async {}), character: 'panda', dark: false));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Opened WhatsApp.'), findsOneWidget);
    expect(find.textContaining('spoken · '), findsOneWidget);
    expect(find.textContaining('typed · '), findsOneWidget);
  });
}

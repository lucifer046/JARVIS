/// Tests for Home's cards (v1.32, D179): the quick buttons send their words; the PC status card shows the PC's
/// numbers, hides what the PC doesn't have, and asks again every 30 s only while Home is the page shown.
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/services.dart';
import 'package:jarvis_phone/controls.dart';
import 'package:jarvis_phone/home_cards.dart';
import 'package:jarvis_phone/state.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show inApp;

const _status = {'battery': null, 'charging': null, 'cpu': 23, 'memory': 61, 'playing': '', 'tasks': 0,
  'level': 'task'};

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  testWidgets('quick buttons send their words', (tester) async {
    final asked = <String>[];
    await tester.pumpWidget(inApp(QuickButtons(
      buttons: const [{'label': 'Volume up', 'text': 'volume up'}, {'label': 'Lock the PC', 'text': 'lock the screen'}],
      onAsk: (text) async => asked.add(text),
    )));
    await tester.tap(find.text('Volume up'));
    await tester.tap(find.text('Lock the PC'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(asked, ['volume up', 'lock the screen']);
  });

  testWidgets('the buttons\' shadows have room inside their scroller, and the buttons line up with the cards',
      (tester) async {
    // live test 11-25: the sideways scroller cut the shadows off in a hard rectangle (a pale band on the sheet)
    await tester.pumpWidget(inApp(ListView(padding: const EdgeInsets.all(16), children: [
      QuickButtons(buttons: const [{'label': 'Mute', 'text': 'mute'}, {'label': 'Pause', 'text': 'pause'}],
          onAsk: (t) async {}),
    ])));
    final scroller = tester.getRect(find.byType(SingleChildScrollView));
    final button = tester.getRect(find.byType(PressButton).first);
    expect(button.left, 16); // where the cards start
    expect(scroller.left, lessThanOrEqualTo(button.left - 8)); // the shadow's sides (7 px)
    expect(scroller.bottom - tester.getRect(find.byType(PressButton).last).bottom, greaterThanOrEqualTo(12));
  });

  testWidgets('quick buttons end with the extras the app adds', (tester) async {
    var tapped = 0;
    await tester.pumpWidget(inApp(QuickButtons(
      buttons: const [{'label': 'Mute', 'text': 'mute'}],
      onAsk: (text) async {},
      extras: [QuickExtra('Send clipboard to PC', Icons.content_paste_go_rounded, () async => tapped++)],
    )));
    await tester.tap(find.text('Send clipboard to PC'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(tapped, 1);
  });

  testWidgets('the status card shows numbers and hides what the PC lacks', (tester) async {
    await tester.pumpWidget(inApp(StatusCard(fetch: () async => _status)));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('23%'), findsOneWidget); // CPU
    expect(find.text('61%'), findsOneWidget); // memory
    expect(find.text('Battery'), findsNothing); // no battery on this PC
    expect(find.byIcon(Icons.music_note_rounded), findsNothing); // nothing playing
  });

  testWidgets('the status card shows the battery, charging, and what plays', (tester) async {
    await tester.pumpWidget(inApp(StatusCard(fetch: () async =>
        {..._status, 'battery': 80, 'charging': true, 'playing': 'Song by Artist', 'tasks': 2})));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('80%'), findsOneWidget);
    expect(find.byIcon(Icons.bolt_rounded), findsOneWidget);
    expect(find.text('Song by Artist'), findsOneWidget);
    expect(find.text('2'), findsOneWidget); // running tasks
  });

  testWidgets('the status card asks every 30 s only while Home is shown', (tester) async {
    var calls = 0;
    final shown = ValueNotifier<bool>(true);
    await tester.pumpWidget(inApp(ValueListenableBuilder<bool>(
      valueListenable: shown,
      builder: (context, on, _) => TickerMode(enabled: on, child: StatusCard(fetch: () async {
        calls++;
        return _status;
      })),
    )));
    await tester.pump(const Duration(seconds: 31));
    expect(calls, 2); // at once, then after 30 s
    shown.value = false; // Chat is the page now
    await tester.pump(); // drawn first (pump(d) moves the clock before it draws)
    await tester.pump(const Duration(seconds: 61));
    expect(calls, 2);
    shown.value = true; // back on Home: fresh numbers at once
    await tester.pump(const Duration(seconds: 1));
    expect(calls, 3);
    await tester.pumpWidget(const SizedBox()); // the timer stops with the card
  });

  testWidgets('a PC that does not answer leaves the card empty, no error', (tester) async {
    await tester.pumpWidget(inApp(StatusCard(fetch: () async => throw StateError('offline'))));
    await tester.pump(const Duration(seconds: 1));
    expect(tester.takeException(), isNull);
    expect(find.text('Your PC'), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });

  clipboardTests();
}

// ---------- the clipboard (part C, D179) ----------

/// The phone's clipboard, faked on Flutter's platform channel.
Map<String, String?> fakeClipboard(WidgetTester tester, [String? text]) {
  final clip = <String, String?>{'text': text};
  tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
    if (call.method == 'Clipboard.getData') return clip['text'] == null ? null : {'text': clip['text']};
    if (call.method == 'Clipboard.setData') clip['text'] = (call.arguments as Map)['text'] as String?;
    return null;
  });
  return clip;
}

/// A page with the two clipboard buttons on a fake PC; returns the PC's calls.
Future<List<(String, Map<String, dynamic>)>> clipboardPage(WidgetTester tester) async {
  final calls = <(String, Map<String, dynamic>)>[];
  await tester.pumpWidget(inApp(Builder(builder: (context) => QuickButtons(buttons: const [], onAsk: (t) async {},
      extras: clipboardExtras(context, deviceId: 'dev1', post: (command, args) async {
        calls.add((command, args));
        return {'status': 'done', 'message': 'ok'};
      })))));
  return calls;
}

void clipboardTests() {
  testWidgets('a clipboard event lands on the phone\'s clipboard with a note', (tester) async {
    final clip = fakeClipboard(tester);
    final s = JarvisState()..handle({'event': 'clipboard', 'text': 'from the PC'});
    expect(s.clipboardIn.value, 'from the PC');
    var heard = 0;
    s.clipboardIn.addListener(() => heard += s.clipboardIn.value == null ? 0 : 1);
    s.handle({'event': 'clipboard', 'text': 'from the PC'}); // the same text again still arrives
    expect(heard, 1);
    await tester.pumpWidget(inApp(Builder(builder: (context) => TextButton(
        onPressed: () => takeClipboard(context, s.clipboardIn.value!), child: const Text('go')))));
    await tester.tap(find.text('go'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(clip['text'], 'from the PC');
    expect(find.text('Copied from your PC'), findsOneWidget);
    await tester.pump(const Duration(seconds: 8));
  });

  testWidgets('Send clipboard to PC posts clipboard.copy with the text', (tester) async {
    fakeClipboard(tester, 'phone words');
    final calls = await clipboardPage(tester);
    await tester.tap(find.text('Send clipboard to PC'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(calls.single.$1, 'do');
    expect(calls.single.$2, {'kind': 'clipboard.copy', 'args': {'text': 'phone words'}});
    expect(find.text('Copied to your PC (11 characters)'), findsOneWidget);
    await tester.pump(const Duration(seconds: 8));
  });

  testWidgets('an empty phone clipboard says so and sends nothing', (tester) async {
    fakeClipboard(tester);
    final calls = await clipboardPage(tester);
    await tester.tap(find.text('Send clipboard to PC'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(calls, isEmpty);
    expect(find.text("Your phone's clipboard is empty"), findsOneWidget);
    await tester.pump(const Duration(seconds: 8));
  });

  testWidgets('Get PC clipboard asks for it for this phone', (tester) async {
    fakeClipboard(tester);
    final calls = await clipboardPage(tester);
    await tester.tap(find.text('Get PC clipboard'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(calls.single.$1, 'do');
    expect(calls.single.$2, {'kind': 'clipboard.to_phone', 'args': {'device': 'dev1'}});
  });
}

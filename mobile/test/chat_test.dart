/// Tests for the Chat page (D207): your words on dark bubbles, Jarvis's on cards with the small reactor, a divider
/// per day instead of a time on every bubble, a button press as one line (never its raw action name), a failed
/// reply with Try again, and the composer at the bottom (Send, or Stop while Jarvis is busy).
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/chat.dart';
import 'package:jarvis_phone/icons.dart';
import 'package:jarvis_phone/state.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show inApp;

// Monday 30 November 2026, 10:00 (the tests' "now")
final _now = DateTime(2026, 11, 30, 10);
double _at(DateTime t) => t.millisecondsSinceEpoch / 1000;

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('day dividers: Today, Yesterday, a weekday this week, then the date', () {
    expect(chatDay(DateTime(2026, 11, 30, 8), _now), 'Today');
    expect(chatDay(DateTime(2026, 11, 29, 23), _now), 'Yesterday');
    expect(chatDay(DateTime(2026, 11, 26, 9), _now), 'Thursday');
    expect(chatDay(DateTime(2026, 11, 10, 9), _now), '10 Nov');
    expect(chatDay(DateTime(2025, 11, 10, 9), _now), '10 Nov 2025');
  });

  test('a button press is an action line in plain words, never its action name', () {
    expect(actionLine({'text': 'media.control'}), 'Music control');
    expect(actionLine({'text': 'volume.mute'}), 'Sound muted');
    expect(actionLine({'text': 'files.trash', 'title': 'Moved to Trash'}), 'Moved to Trash');
    expect(actionLine({'text': 'some.thing'}), 'Done');
    expect(actionLine({'text': 'open whatsapp'}), isNull);
    expect(actionLine({'text': 'is it 4.30 now'}), isNull); // a dot in your words is not an action
  });

  Widget chat({List<Map<String, dynamic>> turns = const [], String status = 'idle', bool online = true,
      TextEditingController? text, FocusNode? focus, VoidCallback? onSend, VoidCallback? onStop,
      Future<void> Function(String)? onRetry}) {
    final s = JarvisState()..setTurns(turns);
    return inApp(ChatPage(jarvis: s, onReload: () async {}, text: text ?? TextEditingController(),
        focus: focus ?? FocusNode(), status: ValueNotifier(status), online: online, talking: ValueNotifier(false),
        onSend: onSend ?? () {}, onStop: onStop ?? () {}, onRetry: onRetry ?? (_) async {}, now: () => _now));
  }

  testWidgets('your words, an action as one line, a failed reply that offers Try again', (tester) async {
    final retried = <String>[];
    await tester.pumpWidget(chat(onRetry: (w) async => retried.add(w), turns: [
      {'text': 'open whatsapp', 'reply': 'Opened WhatsApp.', 'kind': 'voice', 'at': _at(DateTime(2026, 11, 30, 9))},
      {'text': 'media.control', 'reply': 'Playing.', 'kind': 'text', 'at': _at(DateTime(2026, 11, 30, 9, 1))},
      {'text': 'what time', 'reply': "Sorry, I didn't catch that.", 'status': 'failed',
        'at': _at(DateTime(2026, 11, 30, 9, 2))},
    ]));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('open whatsapp'), findsOneWidget);
    expect(find.text('Opened WhatsApp.'), findsOneWidget);
    expect(find.text('media.control'), findsNothing);
    expect(find.textContaining('Music control'), findsOneWidget);
    expect(find.text('Try again'), findsOneWidget);
    await tester.tap(find.text('Try again'));
    expect(retried, ['what time']);
  });

  testWidgets('one divider per day, not a time label in words on every bubble', (tester) async {
    await tester.pumpWidget(chat(turns: [
      {'text': 'hi', 'reply': 'Hello.', 'kind': 'text', 'at': _at(DateTime(2026, 11, 29, 21))},
      {'text': 'again', 'reply': 'Yes?', 'kind': 'text', 'at': _at(DateTime(2026, 11, 29, 21, 5))},
      {'text': 'morning', 'reply': 'Morning.', 'kind': 'voice', 'at': _at(DateTime(2026, 11, 30, 8))},
    ]));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Yesterday'), findsOneWidget);
    expect(find.text('Today'), findsOneWidget);
    expect(find.textContaining('spoken · '), findsNothing); // the old labels are gone
    expect(find.textContaining('typed · '), findsNothing);
    expect(find.byIcon(AppIcons.mic), findsOneWidget); // a spoken turn shows a small mic
  });

  testWidgets('the composer: Send, or Stop while Jarvis is busy and the box is empty', (tester) async {
    var sent = 0, stopped = 0;
    final text = TextEditingController();
    await tester.pumpWidget(chat(status: 'speaking', text: text, onSend: () => sent++, onStop: () => stopped++));
    expect(find.byIcon(AppIcons.stop), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Stop'));
    await tester.enterText(find.byType(TextField), 'hi');
    await tester.pump();
    expect(find.byIcon(AppIcons.send), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Send'));
    expect([sent, stopped], [1, 1]);
  });

  testWidgets('the composer takes the cursor Home gives it (F220: a call holds the mic)', (tester) async {
    final focus = FocusNode();
    await tester.pumpWidget(chat(focus: focus));
    focus.requestFocus();
    await tester.pump();
    expect(focus.hasFocus, isTrue);
    focus.dispose();
  });

  testWidgets('offline: the composer is off', (tester) async {
    await tester.pumpWidget(chat(online: false));
    expect(tester.widget<TextField>(find.byType(TextField)).enabled, isFalse);
  });

  testWidgets('an empty chat says so in one plain line', (tester) async {
    await tester.pumpWidget(chat());
    await tester.pump(const Duration(seconds: 1));
    expect(find.textContaining('Nothing said yet'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}

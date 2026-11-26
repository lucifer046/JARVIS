/// Tests for the note bubble (F172) and the mic's Bluetooth setting (F171): what an action did shows in a bubble
/// above the dock that hides by itself, with a light for how it went; the mic never switches a headset to call mode.
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/settings.dart';
import 'package:jarvis_phone/state.dart';
import 'package:jarvis_phone/voice.dart';
import 'package:jarvis_phone/widgets.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show inApp;
import 'settings_test.dart' show FakePc, fakeSign, loaded;

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('an action event becomes a notice: done, failed, or plain for your own no; a question gets none', () {
    final s = JarvisState();
    s.handle({'event': 'action', 'status': 'done', 'message': 'Opened Chrome.'});
    expect((s.notice.value!.text, s.notice.value!.failed, s.notice.value!.plain), ('Opened Chrome.', false, false));
    s.handle({'event': 'action', 'status': 'failed', 'message': 'Chrome is not installed.'});
    expect(s.notice.value!.failed, isTrue);
    s.handle({'event': 'action', 'status': 'failed', 'message': "Okay, I won't."});
    expect((s.notice.value!.failed, s.notice.value!.plain), (false, true));
    final before = s.notice.value;
    s.handle({'event': 'action', 'status': 'asked', 'message': 'May I close Chrome?'});
    expect(s.notice.value, same(before));
  });

  testWidgets('the bubble shows, a newer one replaces it, and it hides by itself', (tester) async {
    late BuildContext page;
    await tester.pumpWidget(inApp(Builder(builder: (context) {
      page = context;
      return const SizedBox();
    })));
    showBubble(page, 'Opened Chrome.', tone: Tone.done);
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Opened Chrome.'), findsOneWidget);
    showBubble(page, 'Chrome is not installed.', tone: Tone.failed);
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Opened Chrome.'), findsNothing);
    expect(find.text('Chrome is not installed.'), findsOneWidget);
    await tester.pump(const Duration(seconds: 7));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Chrome is not installed.'), findsNothing);
  });

  testWidgets('two notes in the same frame: only the newer shows (live test 11-25)', (tester) async {
    late BuildContext page;
    await tester.pumpWidget(inApp(Builder(builder: (context) {
      page = context;
      return const SizedBox();
    })));
    showBubble(page, 'Sent your clipboard to your phone');
    showBubble(page, 'Copied from your PC'); // before the first was ever drawn
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Sent your clipboard to your phone'), findsNothing);
    expect(find.text('Copied from your PC'), findsOneWidget);
    hideBubble();
    await tester.pump();
  });

  testWidgets('the bubble uses the app\'s font, not the phone\'s (live test 11-25)', (tester) async {
    late BuildContext page;
    await tester.pumpWidget(inApp(Builder(builder: (context) {
      page = context;
      return const SizedBox();
    })));
    showBubble(page, 'Reminder');
    await tester.pump(const Duration(milliseconds: 300));
    final style = tester.widget<RichText>(find.descendant(of: find.byType(Overlay), matching: find.byWidgetPredicate(
        (w) => w is RichText && w.text.toPlainText() == 'Reminder'))).text.style!;
    expect(style.fontFamily, Theme.of(page).textTheme.bodyMedium!.fontFamily);
    hideBubble();
  });

  testWidgets('the bubble draws in every character, light and dark, with each lamp', (tester) async {
    for (final character in ['jarvis', 'owl', 'panda']) {
      for (final dark in [false, true]) {
        late BuildContext page;
        await tester.pumpWidget(inApp(character: character, dark: dark, Builder(builder: (context) {
          page = context;
          return const SizedBox();
        })));
        for (final tone in Tone.values) {
          showBubble(page, 'Note for $character', tone: tone);
          await tester.pump(const Duration(milliseconds: 300));
          expect(find.text('Note for $character'), findsOneWidget);
          expect(tester.takeException(), isNull);
        }
        hideBubble();
        await tester.pump(const Duration(seconds: 7));
      }
    }
  });

  testWidgets('Settings: a cancelled fingerprint is a bubble that hides itself, not text at the bottom (F173)',
      (tester) async {
    final d = await loaded(FakePc(), sign: fakeSign(cancel: true));
    await tester.pumpWidget(inApp(SettingsScreen(title: 'Safety', data: d, child: const SizedBox())));
    await tester.runAsync(() => d.signed('level', {'level': 'free'}, 'Set the safety level to Free'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Fingerprint cancelled: nothing was approved.'), findsOneWidget);
    await tester.pump(const Duration(seconds: 7));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Fingerprint cancelled: nothing was approved.'), findsNothing);
  });

  test('the mic never takes over a Bluetooth headset (its reply would go silent)', () {
    expect(micConfig.androidConfig.manageBluetooth, isFalse);
    expect(micConfig.sampleRate, micRate);
  });
}

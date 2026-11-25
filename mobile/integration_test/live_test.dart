/// The live test on the real phone (v1.32, D179): the app, paired with your PC, tapped from inside itself.
///
///   cd mobile && flutter test integration_test/live_test.dart --no-uninstall -d `adb device id`
///
/// ALWAYS --no-uninstall: without it Flutter uninstalls the app when the run ends, which deletes the pairing and
/// the fingerprint approval key (Android wipes them with the app); the phone must then be paired again (2026-11-25).
///
/// Needs: Jarvis running on the PC, this phone paired, and ~/Documents/jarvis-live-test.txt on the PC. It changes
/// nothing for good: the test file is downloaded into Download/Jarvis (delete it there), the trash question and the
/// "Get PC clipboard" question are answered No, the phone's clipboard gets a test line that goes to the PC's
/// clipboard, and a shared Wikipedia link is summarised. It installs a test build over the app (same signing key, so
/// the pairing stays, as long as --no-uninstall is given): reinstall the normal app afterwards (python usertests/phone_app.py --install). Taps through
/// USB are not needed (some phones refuse them), because the test runs inside the app.
library;

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:jarvis_phone/main.dart' as app;
import 'package:jarvis_phone/pages.dart';
import 'package:jarvis_phone/share.dart';
import 'package:material_ui/material_ui.dart';

/// Wait (in real time) until [finder] finds something, drawing as it goes.
Future<void> waitFor(WidgetTester tester, Finder finder, {int seconds = 20}) async {
  for (var i = 0; i < seconds * 5; i++) {
    await Future<void>.delayed(const Duration(milliseconds: 200));
    await tester.pump();
    if (finder.evaluate().isNotEmpty) return;
  }
  fail('did not appear within $seconds s: $finder');
}

/// Wait (in real time) until [finder] finds nothing any more.
Future<void> waitGone(WidgetTester tester, Finder finder, {int seconds = 20}) async {
  for (var i = 0; i < seconds * 5; i++) {
    await Future<void>.delayed(const Duration(milliseconds: 200));
    await tester.pump();
    if (finder.evaluate().isEmpty) return;
  }
  fail('still there after $seconds s: $finder');
}

/// A moment to look (the PC side takes screenshots meanwhile).
Future<void> pause(WidgetTester tester, [int ms = 1500]) async {
  await Future<void>.delayed(Duration(milliseconds: ms));
  await tester.pump();
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('live: Files, the clipboard both ways and Share to Jarvis', (tester) async {
    app.main();
    await waitFor(tester, find.text('link ok'), seconds: 30);
    debugPrint('LIVE: connected');

    // 1. Files: open, find the test file in Documents, download it
    await tester.tap(find.text('L').first); // the menu knob shows your initial
    await waitFor(tester, find.text('Files on your PC'));
    await tester.tap(find.text('Files on your PC'));
    await waitFor(tester, find.text('Send to PC'));
    await waitFor(tester, find.text('Documents').first);
    await pause(tester);
    final file = find.text('jarvis-live-test.txt');
    await tester.scrollUntilVisible(file, 400, scrollable: find.byType(Scrollable).last);
    await tester.tap(file);
    await waitFor(tester, find.textContaining('is in Download/Jarvis'), seconds: 30);
    debugPrint('LIVE: downloaded into Download/Jarvis');
    await pause(tester);

    // 2. trash: the PC asks first; answered No (nothing is deleted)
    await tester.longPress(file);
    await waitFor(tester, find.text('Move to trash'));
    await pause(tester, 800);
    await tester.tap(find.text('Move to trash'));
    await waitFor(tester, find.text('No'));
    await pause(tester);
    await tester.tap(find.text('No'));
    await pause(tester);
    debugPrint('LIVE: the trash asked first; answered No');
    await tester.tap(find.byTooltip('Back'));
    await waitFor(tester, find.text('link ok'));

    // 3. the clipboard, phone -> PC
    await Clipboard.setData(const ClipboardData(text: 'Jarvis live test: phone to PC'));
    final send = find.text('Send clipboard to PC');
    await tester.ensureVisible(send);
    await pause(tester, 600);
    await tester.tap(send);
    await waitFor(tester, find.text('Copied to your PC (29 characters)'));
    debugPrint('LIVE: the phone clipboard went to the PC');
    await pause(tester);

    // 4. the clipboard, PC -> phone: the PC asks first; answered No
    final get = find.text('Get PC clipboard');
    await tester.ensureVisible(get);
    await tester.tap(get);
    await waitFor(tester, find.text('No'));
    await tester.ensureVisible(find.text('No'));
    await pause(tester);
    await tester.tap(find.text('No'));
    await pause(tester);
    debugPrint('LIVE: Get PC clipboard asked first; answered No');

    // 5. Share to Jarvis: the sheet for a link, then Summarise (as a share from Chrome opens it)
    final home = tester.widget<HomePage>(find.byType(HomePage));
    final context = tester.element(find.byType(HomePage));
    showSharedSheet(context, Shared(id: 'live-1', text: 'https://en.wikipedia.org/wiki/Arc_reactor'), online: true,
        ask: home.onAsk!, upload: home.link.upload);
    await waitFor(tester, find.text('Summarise'));
    await pause(tester);
    await tester.tap(find.text('Summarise'));
    await waitGone(tester, find.text('Shared with Jarvis'));
    await pause(tester, 4000);
    debugPrint('LIVE: shared link sent to Jarvis to summarise');
  });
}

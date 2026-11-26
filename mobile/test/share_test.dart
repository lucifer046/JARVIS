/// Tests for Share to Jarvis (v1.32, D179): what is asked for a shared link, text or photo; the sheet's choices; a
/// share while the PC can't be reached is said and never kept; the same share is never shown twice.
library;

import 'dart:io';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/android.dart';
import 'package:jarvis_phone/share.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show inApp;

const link = 'https://example.com/article';

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('askFor builds the request for a link, text and a sent photo', () {
    final shared = Shared(id: 's1', text: link);
    expect(askFor(shared, 'summarise'), 'summarise this: $link');
    expect(askFor(shared, 'open'), 'open this on my PC: $link');
    expect(askFor(shared, 'note'), 'save this as a note: $link');
    expect(askFor(shared, 'translate it to Hindi'), 'translate it to Hindi: $link');
    final photo = Shared(id: 's2', files: [PickedFile('/cache/IMG_2041.jpg', 'IMG_2041.jpg', 10)]);
    expect(askFor(photo, "what's in this photo"),
        "what's in this photo, the file I just sent: Downloads/From phone/IMG_2041.jpg");
  });

  /// The sheet with fakes for asking and uploading; returns what was asked and uploaded.
  Future<({List<String> asked, List<String> sent})> sheet(WidgetTester tester, Shared shared,
      {bool online = true}) async {
    final asked = <String>[], sent = <String>[];
    await tester.pumpWidget(inApp(SharedSheet(
      shared: shared,
      online: online,
      ask: (text) async => asked.add(text),
      upload: (file, name, {onProgress}) async {
        sent.add(name);
        return 'Saved $name in Downloads/From phone.';
      },
    )));
    await tester.pump(const Duration(milliseconds: 300));
    return (asked: asked, sent: sent);
  }

  testWidgets('a link gets Summarise, Open on PC and Save note in one row', (tester) async {
    final got = await sheet(tester, Shared(id: 's1', text: link));
    expect(find.text(link), findsOneWidget);
    expect(find.text('Open on PC'), findsOneWidget);
    expect(find.text('Save note'), findsOneWidget);
    expect(tester.getTopLeft(find.text('Save note')).dy, tester.getTopLeft(find.text('Summarise')).dy); // one row
    await tester.tap(find.text('Summarise'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(got.asked, ['summarise this: $link']);
  });

  testWidgets('your own words go with the link', (tester) async {
    final got = await sheet(tester, Shared(id: 's1', text: link));
    await tester.enterText(find.byType(TextField), 'read it out to me');
    await tester.tap(find.byTooltip('Send to Jarvis'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(got.asked, ['read it out to me: $link']);
  });

  testWidgets('a photo is sent to the PC, then your words name it', (tester) async {
    final file = File('${Directory.systemTemp.path}/IMG_2041.jpg')..writeAsBytesSync([1, 2, 3]);
    final got = await sheet(tester, Shared(id: 's2', files: [PickedFile(file.path, 'IMG_2041.jpg', 3)]));
    expect(find.text('IMG_2041.jpg'), findsOneWidget);
    await tester.enterText(find.byType(TextField), "what's in this photo");
    await tester.tap(find.text('Send to PC'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(got.sent, ['IMG_2041.jpg']);
    expect(got.asked, ["what's in this photo, the file I just sent: Downloads/From phone/IMG_2041.jpg"]);
  });

  testWidgets('offline: the sheet says so, and nothing is sent or kept', (tester) async {
    final got = await sheet(tester, Shared(id: 's1', text: link), online: false);
    expect(find.textContaining('PC is not reachable'), findsOneWidget);
    expect(find.text('Summarise'), findsNothing);
    expect(got.asked, isEmpty);
  });

  test('the same share is shown once, even if Android hands it over again', () async {
    final seen = SharesSeen();
    expect(seen.isNew(Shared(id: 'a', text: 'x')), isTrue);
    expect(seen.isNew(Shared(id: 'a', text: 'x')), isFalse);
    expect(seen.isNew(Shared(id: 'b', text: 'y')), isTrue);
  });
}

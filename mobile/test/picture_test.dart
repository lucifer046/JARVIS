/// Tests for screenshots sent to the phone (v1.32, D177): the "picture" event is kept, shows in the Chat among the
/// turns, opens full screen, and Save / Share call their plugins (faked here: no gallery or share sheet).
library;

import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/chat.dart';
import 'package:jarvis_phone/picture.dart';
import 'package:jarvis_phone/state.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show inApp;

// a real 1x1 PNG, so Image.memory can decode it in the test
const _png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';

Map<String, dynamic> picture(String caption, double at) =>
    {'event': 'picture', 'caption': caption, 'at': at, 'jpeg': _png};

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('a picture event is kept, and only the last 10', () {
    final s = JarvisState();
    for (var i = 0; i < 12; i++) {
      s.handle(picture('Workspace $i', 1795500000.0 + i));
    }
    expect(s.pictures.length, 10);
    expect(s.pictures.first.caption, 'Workspace 2');
    expect(s.pictures.last.jpeg, base64Decode(_png));
  });

  testWidgets('the Chat shows the picture after the turn that asked for it, and a tap opens it', (tester) async {
    final s = JarvisState()
      ..setTurns([
        {'text': 'send me a screenshot of workspace 2', 'reply': "Here's workspace 2.", 'kind': 'voice',
          'at': 1795500000},
      ])
      ..handle(picture('Workspace 2', 1795500002));
    await tester.pumpWidget(inApp(ChatPage(jarvis: s, onReload: () async {}, text: TextEditingController(),
        focus: FocusNode(), status: ValueNotifier('idle'), online: true, talking: ValueNotifier(false), onSend: () {},
        onStop: () {}, onRetry: (_) async {})));
    await tester.pump(const Duration(seconds: 1));
    expect(find.byType(PictureBubble), findsOneWidget);
    // newest at the bottom: the picture is below the reply (a larger y)
    expect(tester.getTopLeft(find.byType(PictureBubble)).dy,
        greaterThan(tester.getTopLeft(find.text("Here's workspace 2.")).dy));
    await tester.tap(find.text('Workspace 2')); // on the bubble itself (the Align around it fills the row)
    await tester.pumpAndSettle();
    expect(find.byType(PictureViewer), findsOneWidget);
    expect(find.text('Save'), findsOneWidget);
    expect(find.text('Share'), findsOneWidget);
  });

  testWidgets('Save and Share hand the picture to their plugins', (tester) async {
    final calls = <String>[];
    saveToGallery = (bytes, name) async => calls.add('save $name ${bytes.length}');
    shareImage = (bytes, name) async => calls.add('share $name');
    final p = Picture(base64Decode(_png), 'Workspace 2', 1795500002);
    await tester.pumpWidget(inApp(PictureViewer(p)));
    await tester.tap(find.text('Save'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Saved to Pictures/Jarvis'), findsOneWidget);
    await tester.tap(find.text('Share'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(calls.length, 2);
    expect(calls.first, startsWith('save jarvis-workspace-2-'));
    expect(calls.last, startsWith('share jarvis-workspace-2-'));
    await tester.pump(const Duration(seconds: 7)); // the note bubble hides by itself
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Saved to Pictures/Jarvis'), findsNothing);
  });
}

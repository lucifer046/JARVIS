/// Tests for the inbox under the bell (v1.32, D179): what happened while the app was closed, counted on the bell,
/// listed in a sheet (questions first), and marked seen when the sheet opens; kept seen across app restarts.
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/frame.dart';
import 'package:jarvis_phone/inbox.dart';
import 'package:jarvis_phone/state.dart';

import 'screens_test.dart' show inApp;

List<Map<String, dynamic>> items(List<int> ids) => [
      for (final id in ids) {'id': id, 'at': 1795500000 + id * 60, 'kind': 'timer', 'title': 'Reminder $id'},
    ];

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({'inbox_seen': '2'}));

  test('unseen counts only items after the last one seen', () async {
    final inbox = Inbox(fetch: () async => items([1, 2, 3, 4]));
    await inbox.load();
    expect(inbox.unseen, 2);
    expect(inbox.items.first['id'], 4); // newest first
  });

  test('opening the inbox marks everything seen, and it stays seen after a restart', () async {
    final inbox = Inbox(fetch: () async => items([1, 2, 3, 4]));
    await inbox.load();
    await inbox.markSeen();
    expect(inbox.unseen, 0);
    final again = Inbox(fetch: () async => items([1, 2, 3, 4, 5]));
    await again.load();
    expect(again.unseen, 1);
  });

  test('the very first time, what is already there counts as seen', () async {
    FlutterSecureStorage.setMockInitialValues({});
    final inbox = Inbox(fetch: () async => items([1, 2, 3]));
    await inbox.load();
    expect(inbox.unseen, 0);
    expect(inbox.items.length, 3);
  });

  test('an item that arrives while the app is in front counts as seen; in the background, as new', () async {
    final inbox = Inbox(fetch: () async => items([1, 2]));
    await inbox.load();
    inbox.arrived(items([3]).single, seen: true);
    expect((inbox.unseen, inbox.items.first['id']), (0, 3));
    inbox.arrived(items([4]).single, seen: false);
    expect(inbox.unseen, 1);
    inbox.arrived(items([4]).single, seen: false); // the same one twice (a reconnect) is kept once
    expect(inbox.items.where((i) => i['id'] == 4).length, 1);
  });

  test('an inbox event from the PC reaches the state', () {
    final s = JarvisState()..handle({'event': 'inbox', 'item': items([7]).single});
    expect(s.inboxIn.value!['title'], 'Reminder 7');
  });

  testWidgets('the bell shows the unseen count', (tester) async {
    await tester.pumpWidget(inApp(TopBar(state: 'idle', initial: 'L', via: 'Wi-Fi', waiting: false, unseen: 3,
        onMenu: () {}, onBell: () {})));
    expect(find.text('3'), findsOneWidget);
    await tester.pumpWidget(inApp(TopBar(state: 'idle', initial: 'L', via: 'Wi-Fi', waiting: false, unseen: 0,
        onMenu: () {}, onBell: () {})));
    expect(find.text('0'), findsNothing);
  });

  testWidgets('the sheet lists questions first, then items newest first with their times', (tester) async {
    final inbox = Inbox(fetch: () async => items([3, 4]));
    await tester.runAsync(inbox.load);
    final jarvis = JarvisState()..questions.add(Question('t1', 'Close Chrome?'));
    await tester.pumpWidget(inApp(InboxSheet(inbox: inbox, jarvis: jarvis, onAnswer: (q, yes) async {})));
    await tester.pump();
    final question = tester.getTopLeft(find.text('Close Chrome?')).dy;
    final newest = tester.getTopLeft(find.text('Reminder 4')).dy;
    final older = tester.getTopLeft(find.text('Reminder 3')).dy;
    expect(question < newest && newest < older, isTrue);
  });

  testWidgets('an empty inbox says so', (tester) async {
    final inbox = Inbox(fetch: () async => []);
    await tester.runAsync(inbox.load);
    await tester.pumpWidget(inApp(InboxSheet(inbox: inbox, jarvis: JarvisState(), onAnswer: (q, yes) async {})));
    expect(find.textContaining('Nothing new'), findsOneWidget);
  });
}

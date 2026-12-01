/// Tests for the inbox under the bell (v1.32, D179): what happened while the app was closed, counted on the bell,
/// listed in a sheet (questions first), and marked seen when the sheet opens; kept seen across app restarts.
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/frame.dart';
import 'package:jarvis_phone/inbox.dart';
import 'package:jarvis_phone/pages.dart';
import 'package:jarvis_phone/icons.dart';
import 'package:jarvis_phone/state.dart';
import 'package:jarvis_phone/widgets.dart';
import 'package:material_ui/material_ui.dart';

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
    await tester.pumpWidget(inApp(TopBar(state: 'idle', waiting: false, unseen: 3, dark: false, onTheme: () {}, onThemeHold: () {},
        onBell: () {})));
    expect(find.text('3'), findsOneWidget);
    await tester.pumpWidget(inApp(TopBar(state: 'idle', waiting: false, unseen: 0, dark: false, onTheme: () {}, onThemeHold: () {},
        onBell: () {})));
    expect(find.text('0'), findsNothing);
  });

  // ---------- the sheet (D207): a waiting slip, days, folded repeats, tints, the question's words ----------

  final now = DateTime(2026, 11, 30, 10);
  double at(DateTime t) => t.millisecondsSinceEpoch / 1000;
  Map<String, dynamic> question(int id, DateTime t, String words) =>
      {'id': id, 'at': at(t), 'kind': 'confirm', 'title': 'Jarvis needs your yes', 'detail': words};
  Map<String, dynamic> reminder(int id, DateTime t) => {'id': id, 'at': at(t), 'kind': 'timer', 'title': 'Reminder'};
  final yesterday = [
    question(1, DateTime(2026, 11, 29, 13, 0), 'Close 3 windows on workspace 2?'),
    question(2, DateTime(2026, 11, 29, 14, 30), 'Shut down the PC?'),
    question(3, DateTime(2026, 11, 29, 16, 31), 'Delete the old backup?'),
    question(4, DateTime(2026, 11, 29, 17, 45), 'Send the message to the group?'),
  ];
  final today = [reminder(5, DateTime(2026, 11, 30, 0, 30)), reminder(6, DateTime(2026, 11, 30, 3, 0))];

  test('items are grouped by day, newest day first, and the same kind folds into one row', () {
    final days = inboxDays([...yesterday, ...today].reversed.toList(), now); // newest first, as the inbox keeps them
    expect([for (final (day, _) in days) day], ['Today', 'Yesterday']);
    expect([for (final r in days[0].$2) (r.kind, r.items.length)], [('timer', 2)]);
    expect([for (final r in days[1].$2) (r.kind, r.items.length)], [('confirm', 4)]);
  });

  Widget sheet(List<Map<String, dynamic>> list, {JarvisState? jarvis, int? fresh}) {
    final inbox = Inbox(fetch: () async => list)..items = list.reversed.toList();
    return inApp(InboxSheet(inbox: inbox, jarvis: jarvis ?? JarvisState(), onAnswer: (q, yes) async {}, fresh: fresh,
        now: () => now));
  }

  testWidgets('a folded row shows the count and the time span, and opens to each question', (tester) async {
    await tester.pumpWidget(sheet(yesterday));
    await tester.pump();
    expect(find.text('4×'), findsOneWidget);
    expect(find.textContaining('13:00 – 17:45'), findsOneWidget);
    expect(find.text('Shut down the PC?'), findsNothing); // folded
    await tester.tap(find.text('4×'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Close 3 windows on workspace 2?'), findsOneWidget);
    expect(find.text('Shut down the PC?'), findsOneWidget);
  });

  testWidgets('a single question shows what was asked', (tester) async {
    await tester.pumpWidget(sheet([question(9, DateTime(2026, 11, 30, 9), 'Close 3 windows on workspace 2?')]));
    await tester.pump();
    expect(find.text('Close 3 windows on workspace 2?'), findsOneWidget);
    expect(find.byIcon(AppIcons.question), findsOneWidget);
  });

  testWidgets('a question still waiting sits on top as a slip, above the first day', (tester) async {
    final jarvis = JarvisState()..questions.add(Question('t1', 'Close Chrome?'));
    await tester.pumpWidget(sheet(today, jarvis: jarvis));
    await tester.pump();
    expect(find.byType(ApprovalSlip), findsOneWidget);
    expect(tester.getTopLeft(find.text('Close Chrome?')).dy, lessThan(tester.getTopLeft(find.text('Today')).dy));
  });

  testWidgets('the header says how many are new', (tester) async {
    await tester.pumpWidget(sheet(today, fresh: 3));
    expect(find.text('3 new'), findsOneWidget);
    await tester.pumpWidget(sheet(today, fresh: 0));
    expect(find.textContaining(' new'), findsNothing);
  });

  testWidgets('fifty items draw; a long question wraps', (tester) async {
    final many = [for (var i = 1; i <= 50; i++) question(i, DateTime(2026, 11, 30 - i % 9, 9 + i % 12),
        'Close all 14 windows on workspace 2 except Chrome, the terminal and the music player, then lock the screen?')];
    await tester.pumpWidget(inApp(MediaQuery(data: const MediaQueryData(size: Size(360, 780)), child: sheet(many))));
    await tester.pump();
    expect(tester.takeException(), isNull);
  });

  testWidgets("the list reaches the sheet's sides, so the cards' shadows are not cut off (F250)", (tester) async {
    await tester.pumpWidget(sheet(yesterday));
    await tester.pump();
    final list = tester.getRect(find.byType(ListView));
    final card = tester.getRect(find.ancestor(of: find.text('4×'), matching: find.byType(Surface)).first);
    expect(card.left - list.left, 16); // the margin is inside the scrolling list, where shadows can show
    expect(list.right - card.right, 16);
  });

  testWidgets('the inbox sheet has no shadow and no rounded clip: both cost the phone most of its frames (F252)',
      (tester) async {
    await tester.pumpWidget(sheet(yesterday));
    await tester.pump();
    expect(find.descendant(of: find.byType(InboxSheet), matching: find.byType(ClipRRect)), findsNothing);
    final popup = tester.widget<Surface>(find.descendant(of: find.byType(InboxSheet), matching: find.byType(Surface))
        .first);
    expect(popup.kind, Kind.popup);
    final box = tester.widget<Container>(find.descendant(of: find.byWidget(popup), matching: find.byType(Container))
        .first);
    expect((box.decoration as BoxDecoration).boxShadow ?? [], isEmpty);
  });

  testWidgets('an empty inbox says so', (tester) async {
    final inbox = Inbox(fetch: () async => []);
    await tester.runAsync(inbox.load);
    await tester.pumpWidget(inApp(InboxSheet(inbox: inbox, jarvis: JarvisState(), onAnswer: (q, yes) async {})));
    expect(find.textContaining('Nothing new'), findsOneWidget);
  });
}

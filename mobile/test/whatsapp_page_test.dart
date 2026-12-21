/// Tests for the phone's WhatsApp page (v1.46 part 13, D314; D339's sections): Waiting and Later, signed Send /
/// Skip / Cancel, one tap from Settings and the PC tab (D342), one section at a time, groups with how much Jarvis
/// takes part, limits, people.
/// A fake PC and a fake fingerprint (the helpers of settings_test.dart); nothing talks to a real PC.
library;

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/settings.dart' show SettingsPage, SwitchRow;
import 'package:jarvis_phone/whatsapp_page.dart';
import 'package:material_ui/material_ui.dart';

import 'settings_test.dart' show FakePc, inApp, loaded;

/// A fake PC that also has a reply waiting and a send scheduled.
FakePc withLists() => FakePc()
  ..replies['whatsapp_waiting'] = [
    {'index': 0, 'message_id': 'm1', 'group': 'Core Team', 'sender': 'Asha', 'question': 'When do we start?', 'reply': 'At 5.'},
    {'index': 1, 'message_id': 'm2', 'group': 'Creative Core Team', 'sender': 'Ravi', 'question': 'Is the poster done?', 'reply': 'Tonight.'},
  ]
  ..replies['whatsapp_later'] = [
    {'id': 'ab12cd', 'group': 'Core Team', 'text': 'We start at 6', 'due': 4000000000.0, 'when': '9:00 tomorrow', 'state': 'pending'},
  ];

void main() {
  testWidgets('Waiting shows each reply with who asked, and Later shows the scheduled sends', (tester) async {
    final pc = withLists();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WaitingAndLater(d)]))));
    await tester.pumpAndSettle();
    expect(find.text('Asha asked: When do we start?'), findsOneWidget);
    expect(find.text('At 5.'), findsOneWidget);
    expect(find.text('Tonight.'), findsOneWidget);
    expect(find.text('Send'), findsNWidgets(2));
    expect(find.text('9:00 tomorrow'), findsOneWidget);
    expect(find.text('We start at 6'), findsOneWidget);
    expect(pc.calls.where((c) => c.$1 == 'whatsapp_waiting' || c.$1 == 'whatsapp_later').length, 3); // plain reads (one more by Settings' load: the count, D342)
  });

  testWidgets('Send and Skip are signed with the place and the words of the reply, never sent plainly', (tester) async {
    final pc = withLists();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WaitingAndLater(d)]))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Send').last);
    await tester.pumpAndSettle();
    var sent = pc.calls.firstWhere((c) => c.$1 == 'signed');
    expect(jsonDecode(sent.$2['payload'] as String), {
      'command': 'whatsapp_send_draft',
      'args': {'index': 1, 'message_id': 'm2', 'group': 'Creative Core Team', 'reply': 'Tonight.'},
    });
    await tester.tap(find.text('Skip').first);
    await tester.pumpAndSettle();
    sent = pc.calls.where((c) => c.$1 == 'signed').last;
    expect(jsonDecode(sent.$2['payload'] as String), {
      'command': 'whatsapp_skip_draft',
      'args': {'index': 0, 'message_id': 'm1', 'group': 'Core Team', 'reply': 'At 5.'},
    });
    expect(pc.calls.where((c) => c.$1 == 'whatsapp_send_draft' || c.$1 == 'whatsapp_skip_draft'), isEmpty);
    expect(pc.calls.where((c) => c.$1 == 'whatsapp_waiting').length, 4); // read on load (the count), then again after each change
    await tester.pump(const Duration(seconds: 7)); // the note's timer runs out
  });

  testWidgets('Cancel is signed with the id of the scheduled send', (tester) async {
    final pc = withLists();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WaitingAndLater(d)]))));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Cancel'));
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    final sent = pc.calls.firstWhere((c) => c.$1 == 'signed');
    expect(jsonDecode(sent.$2['payload'] as String), {'command': 'whatsapp_cancel_later', 'args': {'id': 'ab12cd'}});
    expect(pc.calls.where((c) => c.$1 == 'whatsapp_cancel_later'), isEmpty);
    await tester.pump(const Duration(seconds: 7));
  });

  testWidgets('empty lists say so', (tester) async {
    final pc = FakePc()..replies['whatsapp_waiting'] = [] ..replies['whatsapp_later'] = [];
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WaitingAndLater(d)]))));
    await tester.pumpAndSettle();
    expect(find.text('No replies waiting.'), findsOneWidget);
    expect(find.text('Nothing scheduled.'), findsOneWidget);
  });

  testWidgets("Settings' WhatsApp tile opens the whole page in one tap, and says how many wait", (tester) async {
    final d = await loaded(withLists());
    await tester.pumpWidget(inApp(SettingsPage(data: d)));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('WhatsApp'));
    await tester.pumpAndSettle();
    expect(find.textContaining('2 waiting'), findsOneWidget); // D342: the tile counts the replies ready
    await tester.tap(find.text('WhatsApp'));
    await tester.pumpAndSettle();
    expect(find.text('Asha asked: When do we start?'), findsOneWidget); // straight to Waiting: no second step
    expect(find.text('Rules'), findsOneWidget); // the switch to the other sections is at the top
  });

  testWidgets("the PC tab's WhatsApp card is the same row and opens the page in one tap", (tester) async {
    final d = await loaded(withLists());
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppCard(d)]))));
    await tester.pumpAndSettle();
    expect(find.textContaining('2 waiting'), findsOneWidget);
    await tester.tap(find.text('WhatsApp'));
    await tester.pumpAndSettle();
    expect(find.text('Tonight.'), findsOneWidget);
  });

  testWidgets('the page shows one section at a time, switched at the top', (tester) async {
    final d = await loaded(withLists());
    await tester.pumpWidget(inApp(WhatsAppPage(data: d)));
    await tester.pumpAndSettle();
    expect(find.text('Asha asked: When do we start?'), findsOneWidget); // Waiting first
    expect(find.text('Watch my groups'), findsNothing);
    await tester.tap(find.text('Rules'));
    await tester.pumpAndSettle();
    expect(find.text('Limits for replies sent by themselves'), findsOneWidget);
    expect(find.text('Asha asked: When do we start?'), findsNothing);
    await tester.tap(find.text('Sent'));
    await tester.pumpAndSettle();
    expect(find.text('Sent today'), findsOneWidget);
  });

  testWidgets('how much Jarvis takes part shows for a group it may reply in, and is signed', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppGroups(d)]))));
    expect(find.text('Takes part'), findsOneWidget); // Creative Core Team (Drafts); not Core Team (Read only)
    await tester.ensureVisible(find.text('Active'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Active'));
    await tester.pump();
    final (command, args) = pc.calls.last;
    expect(command, 'signed');
    expect(jsonDecode(args['payload'] as String),
        {'command': 'whatsapp_involve', 'args': {'group': 'Creative Core Team', 'level': 'active'}});
    await tester.pump(const Duration(seconds: 7)); // the "Saved" note's timer runs out
  });

  testWidgets('WhatsApp groups sit under a heading per community, then Other groups', (tester) async {
    final d = await loaded(FakePc());
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppGroups(d)]))));
    expect(find.text('Demo Council'), findsOneWidget);
    expect(find.text('Other groups'), findsOneWidget);
    final council = tester.getTopLeft(find.text('Demo Council')).dy;
    final other = tester.getTopLeft(find.text('Other groups')).dy;
    expect(tester.getTopLeft(find.text('Core Team')).dy, inInclusiveRange(council, other));
    expect(tester.getTopLeft(find.text('Creative Core Team')).dy, greaterThan(other));
  });

  testWidgets('a WhatsApp group mode is signed, never sent plainly', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppGroups(d)]))));
    await tester.tap(find.text('Auto').first);
    await tester.pump();
    final (command, args) = pc.calls.last;
    expect(command, 'signed');
    expect(jsonDecode(args['payload'] as String),
        {'command': 'whatsapp_mode', 'args': {'group': 'Core Team', 'mode': 'auto'}});
    expect(pc.calls.where((c) => c.$1 == 'whatsapp_mode'), isEmpty);
    await tester.pump(const Duration(seconds: 7)); // the "Saved" note's timer runs out
  });

  testWidgets('reading voice notes and pictures is a signed switch, off until you turn it on', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppRules(d)]))));
    final row = find.ancestor(of: find.text('Read voice notes and pictures'), matching: find.byType(SwitchRow));
    await tester.ensureVisible(row);
    await tester.pumpAndSettle();
    expect(tester.widget<Switch>(find.descendant(of: row, matching: find.byType(Switch))).value, isFalse);
    await tester.tap(find.descendant(of: row, matching: find.byType(Switch)));
    await tester.pump();
    final (command, args) = pc.calls.last;
    expect(command, 'signed');
    final sent = jsonDecode(args['payload'] as String) as Map<String, dynamic>;
    expect(sent['command'], 'whatsapp_limits');
    expect((sent['args'] as Map)['limits']['read_media'], true);
    expect(pc.calls.where((c) => c.$1 == 'whatsapp_limits'), isEmpty); // never sent plainly
    await tester.pump(const Duration(seconds: 7)); // the "Saved" note's timer runs out
  });

  testWidgets('a rule for a person is signed, and the list goes whole', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppRules(d)]))));
    await tester.ensureVisible(find.byTooltip('Save Add a person')); // far down the list
    await tester.enterText(find.byType(TextField).last, 'Rahul');
    await tester.tap(find.byTooltip('Save Add a person'));
    await tester.pump();
    final (command, args) = pc.calls.last;
    expect(command, 'signed');
    expect(jsonDecode(args['payload'] as String), {'command': 'whatsapp_people', 'args': {'people': [
      {'name': 'Asha Rao', 'rule': 'ask'}, {'name': 'Rahul', 'rule': 'ask'}]}});
    expect(pc.calls.where((c) => c.$1 == 'whatsapp_people'), isEmpty); // never sent plainly
    await tester.pump(const Duration(seconds: 7)); // the "Saved" note's timer runs out
  });
}

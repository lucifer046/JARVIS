/// Tests for the phone's Settings (v1.32 part 1, D175): the data and the screens against a fake PC and a fake
/// fingerprint. Nothing here talks to a real PC or the Android Keystore.
library;

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/icons.dart';
import 'package:jarvis_phone/controls.dart';
import 'package:jarvis_phone/settings.dart';
import 'package:jarvis_phone/settings_day.dart';
import 'package:jarvis_phone/settings_more.dart';
import 'package:jarvis_phone/settings_pages.dart';
import 'package:jarvis_phone/signer.dart';
import 'package:jarvis_phone/theme.dart';
import 'package:material_ui/material_ui.dart';


/// A fake PC: answers each command from [replies] and remembers every call; [fail] makes a command throw.
class FakePc {
  final calls = <(String, Map<String, dynamic>)>[];
  final Set<String> fail = {};
  final replies = <String, dynamic>{
    'settings': {
      'settings': {
        'voice': {'name': 'M1', 'speed': 1.0, 'enabled': true},
        'safety': {'level': 'task'},
        'stt': {'engine': 'auto', 'primary': 'groq'},
        'brain': {'enabled': true, 'model': 'haiku'},
        'worktime': {'enabled': true, 'limit_minutes': 180, 'profiles': ['Work'], 'study_words': ['lecture']},
        'routines': {'proactive': true},
        'proactive': {'kinds': ['greeting', 'break'], 'break_minutes': 90},
        'gesture': {'enabled': false, 'camera_index': 0},
        'companion': {'character': 'jarvis', 'size': 'medium'},
        'phone': {'enabled': true},
      },
      'voices': ['F1', 'F2', 'F3', 'F4', 'F5', 'M1', 'M2', 'M3', 'M4', 'M5'],
      'secrets': {'GROQ_API_KEY': true},
    },
    'settings_schema': [
      {'key': 'voice.speed', 'section': 'voice', 'kind': 'float', 'default': 1.0, 'min': 0.8, 'max': 1.4, 'help': 'speed'},
      {'key': 'brain.idle_minutes', 'section': 'brain', 'kind': 'int', 'default': 10, 'min': 1, 'max': 240, 'help': ''},
      {'key': 'phone.enabled', 'section': 'phone', 'kind': 'bool', 'default': false, 'protected': true, 'help': ''},
    ],
    'brains': [{'label': 'Claude', 'ok': true, 'why': ''}],
    'vocab': ['Vikram'],
    'handsfree': 'off',
    'whatsapp': {
      'communities': ['Demo Council'],
      'groups': [{'name': 'Core Team', 'mode': 'read', 'announcements': false, 'community': 'Demo Council'},
        {'name': 'Announcements', 'mode': 'off', 'announcements': true, 'community': 'Demo Council'},
        {'name': 'Creative Core Team', 'mode': 'draft', 'announcements': false, 'community': ''}],
      'periodic': {'enabled': false, 'minutes': 5},
      'limits': {'max_chars': 300, 'always_ask_topics': <String>[]},
      'people': [{'name': 'Asha Rao', 'rule': 'ask'}],
    },
    'whatsapp_sent': <Map<String, dynamic>>[],
  };

  Future<dynamic> post(String command, [Map<String, dynamic> args = const {}]) async {
    calls.add((command, args));
    if (fail.contains(command)) throw StateError('The PC is not reachable right now.');
    if (command == 'set') return {args['key']: args['value']};
    if (command == 'vocab' && args.containsKey('names')) return args['names'];
    return replies[command] ?? 'ok';
  }
}

/// A fingerprint that always signs (or, with [cancel], is closed by the owner).
SignFn fakeSign({bool cancel = false}) => (message, title) async {
      if (cancel) throw SignerError('Fingerprint cancelled: nothing was approved.', cancelled: true);
      return 'sig';
    };

/// [child] in the Jarvis dark look, on a phone-sized screen.
Widget inApp(Widget child) => MaterialApp(
      theme: themeFor(Look.forCharacter('jarvis', true)),
      home: MediaQuery(data: const MediaQueryData(size: Size(390, 844)), child: child),
    );

Future<SettingsData> loaded(FakePc pc, {SignFn? sign}) async {
  final d = SettingsData(pc.post, sign: sign ?? fakeSign());
  await d.load();
  return d;
}

void main() {
  test('settings load flattened, and a PC event changes a value', () async {
    final d = await loaded(FakePc());
    expect(d['voice.name'], 'M1');
    expect(d.vocab, ['Vikram']);
    d.onEvent({'event': 'setting', 'key': 'voice.name', 'value': 'F1'});
    expect(d['voice.name'], 'F1');
  });

  test('a failed set keeps the old value and says why', () async {
    final pc = FakePc()..fail.add('set');
    final d = await loaded(pc);
    await d.set('voice.name', 'M2');
    expect(d['voice.name'], 'M1');
    expect(d.notice.value!.failed, isTrue);
    expect(d.notice.value!.text, contains('not reachable'));
  });

  test('the safety level is signed for exactly that change; a cancelled fingerprint changes nothing', () async {
    final pc = FakePc();
    final d = await loaded(pc);
    await d.signed('level', {'level': 'free'}, 'Set the safety level to Free');
    final (command, args) = pc.calls.last;
    expect(command, 'signed');
    expect(jsonDecode(args['payload'] as String), {'command': 'level', 'args': {'level': 'free'}});
    expect(args['signature'], 'sig');
    expect(d['safety.level'], 'free');

    final pc2 = FakePc();
    final d2 = await loaded(pc2, sign: fakeSign(cancel: true));
    await d2.signed('level', {'level': 'free'}, 'Set the safety level to Free');
    expect(pc2.calls.where((c) => c.$1 == 'signed'), isEmpty);
    expect(d2['safety.level'], 'task');
    expect(d2.notice.value!.text, contains('cancelled'));
    expect((d2.notice.value!.failed, d2.notice.value!.plain), (false, true)); // your own choice: no red light
  });

  test('a work-limit change refused for the fingerprint goes again, signed (v1.35, D183)', () async {
    final pc = FakePc();
    final d = await loaded(pc);
    await d.setWork('worktime.repeat_minutes', 5); // tightening: a plain set
    expect(pc.calls.last.$1, 'set');
    expect(d['worktime.repeat_minutes'], 5);
    final refusing = FakePc()..fail.add('set');
    final stub = SettingsData((command, [args = const {}]) async {
      if (command == 'set') throw StateError('your work time is used up today: loosening the limit needs your fingerprint');
      return refusing.post(command, args);
    }, sign: fakeSign());
    await stub.load();
    await stub.setWork('worktime.enabled', false);
    final (command, args) = refusing.calls.last;
    expect(command, 'signed');
    expect(jsonDecode(args['payload'] as String), {'command': 'worklimit', 'args': {'key': 'worktime.enabled', 'value': false}});
    expect(stub['worktime.enabled'], false);
  });

  testWidgets('the list shows the sections under their five headings with what is set now (D184, D277)', (tester) async {
    final d = await loaded(FakePc());
    await tester.pumpWidget(inApp(SettingsPage(data: d)));
    await tester.pumpAndSettle();
    for (final heading in ['YOU', 'TALKING', 'YOUR DAY', 'CONNECTED', 'SAFETY', 'APP']) {
      await tester.scrollUntilVisible(find.text(heading), 200);
      expect(find.text(heading), findsOneWidget, reason: heading);
    }
    await tester.scrollUntilVisible(find.text('Profile'), -400);
    for (final title in ['Profile', 'Look', 'Voice', 'Listening', 'Brain', 'Work limit', 'Study', 'Briefing and calendar',
        'Speaking up', 'WhatsApp', 'Hand gestures', 'PC and phone', 'Safety and privacy', 'Updates', 'Advanced']) {
      await tester.scrollUntilVisible(find.text(title), 200);
      expect(find.text(title), findsOneWidget, reason: title);
    }
    await tester.scrollUntilVisible(find.text('Male 1 · 1.00×'), -200);
    expect(find.text('Male 1 · 1.00×'), findsOneWidget);
    expect(find.text('3 h of work a day'), findsOneWidget);
    expect(find.text('2 of 22 kinds on'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Every setting · 3'), 200);
    expect(find.text('Task · screen pictures: ask'), findsOneWidget);
  });

  testWidgets('each setting is in the section it belongs to: gestures alone, study out of Work limit (D184, D277)',
      (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [HandGesturesSection(d)]))));
    expect(find.text('Hands-free'), findsNothing); // listening is in Listening
    expect(find.text('Hand gestures'), findsWidgets);
    await tester.tap(find.byType(Switch).last);
    await tester.pump();
    expect(pc.calls.last.$1, 'set');
    expect(pc.calls.last.$2, {'key': 'gesture.enabled', 'value': true});

    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WorkSection(d)]))));
    for (final group in ['Work limit', 'Once the time is up', 'What counts as work']) {
      expect(find.text(group), findsOneWidget, reason: group);
    }
    expect(find.text('What counts as study'), findsNothing);
    expect(find.text('Hand gestures'), findsNothing);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [StudySection(d)]))));
    for (final group in ['Study goal', 'What counts as study', 'Study deadlines']) {
      expect(find.text(group), findsOneWidget, reason: group);
    }
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [BriefingSection(d)]))));
    expect(find.text('Study deadlines'), findsNothing);
    expect(find.text('Hand gestures'), findsNothing);
    expect(find.text('Daily work limit'), findsNothing);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [LookSection(d)]))));
    expect(find.text('Light or dark'), findsOneWidget);
    expect(find.text('Desktop character'), findsOneWidget);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [BrainSection(d)]))));
    expect(find.text('Pictures of your screen'), findsNothing); // moved to Safety and privacy
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [SafetySection(d)]))));
    expect(find.text('Pictures of your screen'), findsOneWidget);
  });

  testWidgets('the model and the effort for questions are set (D226)', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [BrainSection(d)]))));
    final questions = find.ancestor(of: find.text('Questions'), matching: find.byType(Group));
    await tester.tap(find.descendant(of: questions, matching: find.text('Haiku')));
    await tester.pump();
    expect(pc.calls.last.$2, {'key': 'brain.question_model', 'value': 'haiku'});
    final high = find.descendant(of: questions, matching: find.text('High'));
    await tester.ensureVisible(high); // below the test screen's 600 points
    await tester.pump();
    await tester.tap(high);
    await tester.pump();
    expect(pc.calls.last.$2, {'key': 'brain.question_effort', 'value': 'high'});
    await tester.pump(const Duration(seconds: 7)); // the "Saved" note's timer runs out
  });

  test('the work limit in the list reads as hours and minutes', () {
    expect((hoursAndMinutes(180), hoursAndMinutes(150), hoursAndMinutes(45)), ('3 h', '2 h 30 min', '45 min'));
  });

  testWidgets('your name, gender (a dropdown) and its name are set; the calendars are shown (v1.39, v1.41, v1.42)', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [VoiceSection(d)]))));
    expect(find.text('Names'), findsNothing); // D277: they are in Profile, not Voice
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [ProfileSection(d)]))));
    expect(find.text('Names'), findsOneWidget);
    expect(find.text('Your name'), findsOneWidget);
    expect(find.text('Its name'), findsOneWidget);
    expect(find.text("Female (ma'am)"), findsNothing); // a dropdown: the options show only once it is open
    await tester.tap(find.bySemanticsLabel(RegExp(r'^Gender: ')));
    await tester.pumpAndSettle();
    await tester.tap(find.text("Female (ma'am)").last);
    await tester.pumpAndSettle();
    expect(pc.calls.last.$2, {'key': 'user.gender', 'value': 'female'});
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [BriefingSection(d)]))));
    expect(find.text('Calendar reminders'), findsOneWidget);
    expect(find.text('Calendar profiles'), findsOneWidget);
  });

  testWidgets('a voice tile sets the voice; a name is added to the whole list', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [VoiceSection(d), ListeningSection(d)]))));
    expect(find.text('Male 3'), findsOneWidget);
    await tester.tap(find.text('Male 2'));
    await tester.pump();
    expect(pc.calls.last.$1, 'set');
    expect(pc.calls.last.$2, {'key': 'voice.name', 'value': 'M2'});
    final balanced = find.text('Balanced'); // D227: the quality is back
    await tester.ensureVisible(balanced);
    await tester.pump();
    await tester.tap(balanced);
    await tester.pump();
    expect(pc.calls.last.$2, {'key': 'voice.steps', 'value': 4});
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [ListeningSection(d)])))); // the names on screen
    await tester.enterText(find.byType(TextField).last, 'Dhairy');
    await tester.tap(find.byTooltip('Add to Names'));
    await tester.pump();
    expect(pc.calls.last.$1, 'vocab');
    expect(pc.calls.last.$2, {'names': ['Vikram', 'Dhairy']});
    await tester.pump(const Duration(seconds: 7)); // the "Saved" note's timer runs out
  });

  testWidgets('WhatsApp groups sit under a heading per community, then Other groups', (tester) async {
    final d = await loaded(FakePc());
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppSection(d)]))));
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
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppSection(d)]))));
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
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppSection(d)]))));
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
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WhatsAppSection(d)]))));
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

  testWidgets('Advanced: grouped rows, protected ones read-only, a wrong number refused', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [AdvancedSection(d)]))));
    expect(find.text('Voice'), findsOneWidget);
    expect(find.text('Phone'), findsOneWidget);
    expect(find.text('Change it at the PC'), findsOneWidget);
    expect(find.byType(Switch), findsNothing); // phone.enabled is shown, not switchable
    await tester.enterText(find.byType(TextField).first, '9');
    await tester.tap(find.byTooltip('Save Speed'));
    await tester.pump();
    expect(find.text('From 0.8 to 1.4'), findsOneWidget);
    expect(pc.calls.where((c) => c.$1 == 'set'), isEmpty);
  });

  test('time and number checks', () {
    expect(checkTime('08:00'), isNull);
    expect(checkTime(''), isNull);
    expect(checkTime('8am'), isNotNull);
    expect(checkNumber({'kind': 'int', 'min': 1, 'max': 5}, '3'), isNull);
    expect(checkNumber({'kind': 'int', 'min': 1, 'max': 5}, '3.5'), 'A whole number');
  });

  testWidgets('Voice: where replies play (D207: moved from the dock; D277: from This phone to Voice)', (tester) async {
    final sayOn = ValueNotifier('phone');
    final picked = <String>[];
    final d = await loaded(FakePc());
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [
      VoiceSection(d, sayOn: sayOn, onSayOn: picked.add),
    ]))));
    await tester.scrollUntilVisible(find.text('Both'), 200); // the Replies group is the last of Voice
    expect(find.text('Where replies play'), findsOneWidget);
    await tester.ensureVisible(find.text('PC'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('PC'));
    await tester.pump();
    expect(picked, ['pc']);
  });

  testWidgets('Forget this PC asks first; Keep forgets nothing (D185: the menu that also had it is gone)',
      (tester) async {
    var forgot = 0;
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [
      PhoneSection(onForget: () async => forgot++),
    ]))));
    await tester.tap(find.text('Forget this PC'));
    await tester.pumpAndSettle();
    expect(find.text('Forget this PC?'), findsOneWidget);
    await tester.tap(find.text('Keep'));
    await tester.pumpAndSettle();
    expect(forgot, 0);
    await tester.tap(find.text('Forget this PC'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Forget'));
    await tester.pumpAndSettle();
    expect(forgot, 1);
  });

  test('columns fit the longest word and keep the rows even (D189)', () {
    expect(fitColumns(['Jarvis', 'Owl', 'Panda', 'Penguin'], 300), 4); // short words: one row of four
    expect(fitColumns(['Documents', 'Downloads', 'Pictures', 'Desktop'], 300), 2); // longer: two rows of two
    expect(fitColumns(['a', 'b', 'c', 'd', 'e'], 300), 3); // five: rows of 3 and 2, never 4 and 1
    expect(fitColumns(['A very long choice of words', 'Another long one'], 300), 1);
    expect(fitColumns([], 300), 1);
  });

  testWidgets('the character choices are pills of one size in one row (D189)', (tester) async {
    String picked = 'jarvis';
    await tester.pumpWidget(inApp(ChoiceRow<String>(label: 'Character', choices: const [
      Choice('jarvis', 'Jarvis', AppIcons.face), Choice('owl', 'Owl', AppIcons.face),
      Choice('panda', 'Panda', AppIcons.face), Choice('penguin', 'Penguin', AppIcons.face)],
      value: picked, onChanged: (v) => picked = v)));
    final boxes = [for (final w in ['Jarvis', 'Owl', 'Panda', 'Penguin'])
      tester.getRect(find.ancestor(of: find.text(w), matching: find.byType(ChoicePill)))];
    expect(boxes.map((r) => r.width.round()).toSet().length, 1); // "Owl" as wide as "Penguin"
    expect(boxes.map((r) => r.height.round()).toSet(), {ChoicePill.height.round()});
    expect(boxes.map((r) => r.top).toSet().length, 1); // all in one row
    await tester.tap(find.text('Owl'));
    expect(picked, 'owl');
  });
}

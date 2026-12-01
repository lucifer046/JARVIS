/// Tests for the phone's Settings (v1.32 part 1, D175): the data and the screens against a fake PC and a fake
/// fingerprint. Nothing here talks to a real PC or the Android Keystore.
library;

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/android.dart';
import 'package:jarvis_phone/pc.dart';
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
      'voice_names': {'M1': 'Edwin', 'M2': 'Toby'},
      'secrets': {'GROQ_API_KEY': true},
    },
    'settings_schema': [
      {'key': 'voice.speed', 'section': 'voice', 'kind': 'float', 'default': 1.0, 'min': 0.8, 'max': 1.25, 'help': 'speed'},
      {'key': 'brain.idle_minutes', 'section': 'brain', 'kind': 'int', 'default': 10, 'min': 1, 'max': 240, 'help': ''},
      {'key': 'phone.enabled', 'section': 'phone', 'kind': 'bool', 'default': false, 'protected': true, 'help': ''},
    ],
    'brains': [{'label': 'Claude', 'ok': true, 'why': ''}],
    'vocab': ['Vikram'],
    'handsfree': 'off',
    'whatsapp': {
      'groups': [{'name': 'Core Team', 'mode': 'read', 'announcements': false},
        {'name': 'Announcements', 'mode': 'off', 'announcements': true},
        {'name': 'Creative Core Team', 'mode': 'draft', 'announcements': false}],
      'periodic': {'enabled': false, 'minutes': 5},
      'limits': {'max_chars': 300, 'always_ask_topics': <String>[]},
      'always_ask_people': <String>[],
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

  testWidgets('the list shows the sections under their four headings with what is set now (D184)', (tester) async {
    final d = await loaded(FakePc());
    await tester.pumpWidget(inApp(SettingsPage(data: d)));
    await tester.pumpAndSettle();
    for (final heading in ['JARVIS', 'YOUR DAY', 'YOUR PC', 'THIS PHONE']) {
      expect(find.text(heading), findsOneWidget, reason: heading);
    }
    for (final title in ['Voice', 'Hearing', 'Hands-free', 'Brain', 'Work and study', 'Speaking up', 'Routines',
        'WhatsApp', 'Safety and privacy', 'Desktop character', 'This phone', 'Advanced']) {
      await tester.scrollUntilVisible(find.text(title), 200);
      expect(find.text(title), findsOneWidget, reason: title);
    }
    await tester.scrollUntilVisible(find.text('Edwin · 1.00×'), -200);
    expect(find.text('Edwin · 1.00×'), findsOneWidget); // the Phonon voice's own name
    expect(find.text('3 h of work a day'), findsOneWidget);
    expect(find.text('2 of 7 kinds on'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Every setting · 3'), 200);
    expect(find.text('Task · screen pictures: ask'), findsOneWidget);
  });

  testWidgets('each setting is in the section it belongs to: gestures in Hands-free, work in Work and study (D184)',
      (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [HandsFreeSection(d)]))));
    expect(find.text('Hand gestures'), findsWidgets);
    await tester.tap(find.byType(Switch).last);
    await tester.pump();
    expect(pc.calls.last.$1, 'set');
    expect(pc.calls.last.$2, {'key': 'gesture.enabled', 'value': true});

    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [WorkSection(d)]))));
    for (final group in ['Work limit', 'Once the time is up', 'What counts as work', 'What counts as study']) {
      expect(find.text(group), findsOneWidget, reason: group);
    }
    expect(find.text('Hand gestures'), findsNothing);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [RoutinesSection(d)]))));
    expect(find.text('Hand gestures'), findsNothing);
    expect(find.text('Daily work limit'), findsNothing);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [BrainSection(d)]))));
    expect(find.text('Pictures of your screen'), findsNothing); // moved to Safety and privacy
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [SafetySection(d)]))));
    expect(find.text('Pictures of your screen'), findsOneWidget);
  });

  test('the work limit in the list reads as hours and minutes', () {
    expect((hoursAndMinutes(180), hoursAndMinutes(150), hoursAndMinutes(45)), ('3 h', '2 h 30 min', '45 min'));
  });

  testWidgets('a voice tile sets the voice; a name is added to the whole list', (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [VoiceSection(d), HearingSection(d)]))));
    expect(find.text('Male 3'), findsOneWidget); // no Phonon name sent for M3: the slot name is shown
    await tester.tap(find.text('Toby')); // D178: M2's tile shows its Phonon voice's name
    await tester.pump();
    expect(pc.calls.last.$1, 'set');
    expect(pc.calls.last.$2, {'key': 'voice.name', 'value': 'M2'});
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [HearingSection(d)])))); // the names on screen
    await tester.enterText(find.byType(TextField).last, 'Dhairy');
    await tester.tap(find.byTooltip('Add to Names'));
    await tester.pump();
    expect(pc.calls.last.$1, 'vocab');
    expect(pc.calls.last.$2, {'names': ['Vikram', 'Dhairy']});
    await tester.pump(const Duration(seconds: 7)); // the "Saved" note's timer runs out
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

  testWidgets('clipboard from the PC: on signs with the fingerprint and starts the service; off stops it (D180)',
      (tester) async {
    final pc = FakePc();
    final d = await loaded(pc);
    final android = <String>[];
    var on = false;
    clipboardSyncOn = () async => on;
    clipboardSyncStart = (details) async {
      android.add('start ${details['fingerprint']} ${details['token']}');
      on = true;
    };
    clipboardSyncStop = () async {
      android.add('stop');
      on = false;
    };
    final info = PcInfo(lan: '192.168.1.5', tailscale: null, port: 8766, fingerprint: 'AB:CD', token: 'tok',
        deviceId: 'dev1');
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [ClipboardSyncRow(d, info: info)]))));
    await tester.pump();
    await tester.tap(find.byType(Switch));
    await tester.pump(const Duration(milliseconds: 300));
    final (command, args) = pc.calls.last;
    expect(command, 'signed');
    expect(jsonDecode(args['payload'] as String), {'command': 'clipboard_sync', 'args': {'on': true}});
    expect(android, ['start AB:CD tok']);
    await tester.tap(find.byType(Switch));
    await tester.pump(const Duration(milliseconds: 300));
    expect(pc.calls.last.$1, 'clipboard_sync');
    expect(pc.calls.last.$2, {'on': false});
    expect(android.last, 'stop');
    await tester.pump(const Duration(seconds: 7));
  });

  testWidgets('a cancelled fingerprint leaves the clipboard switch off', (tester) async {
    final d = await loaded(FakePc(), sign: fakeSign(cancel: true));
    final android = <String>[];
    clipboardSyncOn = () async => false;
    clipboardSyncStart = (details) async => android.add('start');
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [ClipboardSyncRow(d,
        info: PcInfo(lan: null, tailscale: null, port: 8766, fingerprint: 'AB', token: 't', deviceId: 'd'))]))));
    await tester.pump();
    await tester.tap(find.byType(Switch));
    await tester.pump(const Duration(milliseconds: 300));
    expect(android, isEmpty);
    expect(tester.widget<Switch>(find.byType(Switch)).value, isFalse);
    await tester.pump(const Duration(seconds: 7));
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
    expect(find.text('From 0.8 to 1.25'), findsOneWidget);
    expect(pc.calls.where((c) => c.$1 == 'set'), isEmpty);
  });

  test('time and number checks', () {
    expect(checkTime('08:00'), isNull);
    expect(checkTime(''), isNull);
    expect(checkTime('8am'), isNotNull);
    expect(checkNumber({'kind': 'int', 'min': 1, 'max': 5}, '3'), isNull);
    expect(checkNumber({'kind': 'int', 'min': 1, 'max': 5}, '3.5'), 'A whole number');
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
}

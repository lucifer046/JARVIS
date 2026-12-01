/// Tests for Home's quick buttons and the PC tab's cards (v1.32, D179; D185; D187): the quick buttons send their
/// words and sit in an even 3-column grid, the first five on Home and the rest under More; the status cards show
/// the PC's numbers and today, hide what the PC doesn't have, and ask again every 30 s only while the PC tab is
/// shown; today's tiles and the last 7 days' columns (D205, D206).
library;

import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/day_cards.dart';
import 'package:jarvis_phone/home_cards.dart';
import 'package:jarvis_phone/pc_page.dart';
import 'package:jarvis_phone/state.dart';
import 'package:jarvis_phone/theme.dart';
import 'package:jarvis_phone/pc_cards.dart';
import 'package:material_ui/material_ui.dart';

import 'screens_test.dart' show inApp;
import 'package:jarvis_phone/icons.dart';

// a 1 x 1 transparent PNG (a stand-in screenshot)
const _png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=';

const _status = {'battery': null, 'charging': null, 'cpu': 23, 'memory': 61, 'playing': '', 'tasks': 0,
  'level': 'task'};

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  // ---------- the remote and the keypad (D207) ----------

  Widget remote({List<Map<String, dynamic>> buttons = const [], Future<void> Function(String)? onAsk,
      Future<dynamic> Function()? fetchState, Future<void> Function(String, Map<String, dynamic>)? onDo,
      bool online = true, double noLockUntil = 0, Future<void> Function(bool)? onNoLock}) => inApp(Remote(
        buttons: buttons, onAsk: onAsk ?? (t) async {}, fetchState: fetchState ?? () async => const {},
        onDo: onDo ?? (k, a) async {}, online: online, noLockUntil: noLockUntil, onNoLock: onNoLock));

  const pcButtons = [{'label': 'Lock the PC', 'text': 'lock the screen'}, {'label': "What's due", 'text': "what's due"},
    {'label': 'Volume up', 'text': 'volume up'}];

  testWidgets('the remote: play, mute, mic, the first of your buttons, More', (tester) async {
    await tester.pumpWidget(remote(buttons: pcButtons));
    await tester.pump(const Duration(milliseconds: 100));
    final labels = ['Play', 'Mute', 'Mute mic', 'Lock the PC', 'More'];
    for (final w in labels) {
      expect(find.text(w), findsOneWidget);
    }
    final xs = [for (final w in labels) tester.getCenter(find.text(w)).dx];
    expect(xs, [...xs]..sort()); // in that order, left to right
    expect(find.text("What's due"), findsNothing); // the rest wait in the keypad
  });

  testWidgets('one key each for sound, mic and music shows what a tap does, and flips it (D190)', (tester) async {
    var state = {'speaker_muted': true, 'mic_muted': false, 'playing': true};
    final did = <String>[];
    await tester.pumpWidget(remote(fetchState: () async => state, onDo: (kind, args) async {
      did.add('$kind $args');
      state = {...state, 'speaker_muted': false}; // the PC unmuted
    }));
    await tester.pump(const Duration(milliseconds: 100));
    expect(find.text('Unmute'), findsOneWidget); // muted now: a tap unmutes
    expect(find.text('Pause'), findsOneWidget); // playing now
    expect(find.text('Mute'), findsNothing); // never two keys for one thing
    await tester.tap(find.text('Unmute'));
    await tester.pump(const Duration(milliseconds: 100));
    expect(did, ['volume.mute {on: false}']);
    expect(find.text('Mute'), findsOneWidget); // asked again after the tap: now unmuted
    await tester.tap(find.text('Pause'));
    await tester.tap(find.text('Mute mic'));
    await tester.pump(const Duration(milliseconds: 100));
    expect(did.skip(1), ['media.control {op: pause}', 'mic.mute {on: true}']);
  });

  test('the keypad groups buttons by their words', () {
    expect(keypadGroup({'label': 'Volume up', 'text': 'volume up'}), 'Media');
    expect(keypadGroup({'label': 'Next song', 'text': 'next song'}), 'Media');
    expect(keypadGroup({'label': 'Lock the PC', 'text': 'lock the screen'}), 'PC');
    expect(keypadGroup({'label': 'Screenshot', 'text': 'send me a screenshot'}), 'PC');
    expect(keypadGroup({'label': "What's due", 'text': "what's due"}), 'Ask');
  });

  testWidgets('More opens the keypad: grouped, no setting names, a tap runs the button and closes it',
      (tester) async {
    final asked = <String>[];
    await tester.pumpWidget(remote(buttons: pcButtons, onAsk: (t) async => asked.add(t)));
    await tester.tap(find.text('More'));
    await tester.pumpAndSettle();
    for (final heading in ['Media', 'PC', 'Ask']) {
      expect(find.text(heading), findsOneWidget);
    }
    expect(find.textContaining('phone.quick_buttons'), findsNothing);
    await tester.tap(find.text("What's due"));
    await tester.pumpAndSettle();
    expect(asked, ["what's due"]);
    expect(find.text('Ask'), findsNothing); // the sheet closed
  });

  testWidgets('No-lock lives in the keypad: off it turns on, on it shows the end and turns off (D188)',
      (tester) async {
    final asked = <bool>[];
    await tester.pumpWidget(remote(buttons: pcButtons, onNoLock: (on) async => asked.add(on)));
    await tester.tap(find.text('More'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('No-lock'));
    await tester.pumpAndSettle();
    final until = DateTime.now().add(const Duration(hours: 4));
    await tester.pumpWidget(remote(buttons: pcButtons, noLockUntil: until.millisecondsSinceEpoch / 1000,
        onNoLock: (on) async => asked.add(on)));
    await tester.tap(find.text('More'));
    await tester.pumpAndSettle();
    final clock = '${until.hour.toString().padLeft(2, '0')}:${until.minute.toString().padLeft(2, '0')}';
    await tester.tap(find.text('No-lock till $clock'));
    await tester.pumpAndSettle();
    expect(asked, [true, false]);
  });

  testWidgets('no buttons from the PC: the remote shows its own three keys and nothing else', (tester) async {
    await tester.pumpWidget(remote());
    await tester.pump(const Duration(milliseconds: 100));
    expect(find.text('Play'), findsOneWidget);
    expect(find.text('More'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets('the remote fits a 360 px phone with large text, a long name whole', (tester) async {
    await tester.pumpWidget(inApp(MediaQuery(
      data: const MediaQueryData(size: Size(360, 780), textScaler: TextScaler.linear(1.3)),
      child: Center(child: SizedBox(width: 308, child: Remote(buttons: pcButtons, onAsk: (t) async {},
          fetchState: () async => const {}, onDo: (k, a) async {}, online: true))),
    )));
    await tester.pump(const Duration(milliseconds: 100));
    expect(tester.takeException(), isNull);
    expect(tester.widget<Text>(find.text('Lock the PC')).overflow, isNot(TextOverflow.ellipsis)); // never "Lock the …"
  });

  testWidgets('offline: the remote does nothing', (tester) async {
    final did = <String>[];
    await tester.pumpWidget(remote(buttons: pcButtons, online: false, onDo: (k, a) async => did.add(k)));
    await tester.tap(find.text('Play'));
    await tester.pump(const Duration(milliseconds: 100));
    expect(did, isEmpty);
  });

  // ---------- the PC page (D207): the meter panel, the mini player, your day, screen and power ----------

  Widget status(Map<String, dynamic> found, {void Function(String)? onMedia, double width = 390, double scale = 1}) =>
      inApp(MediaQuery(data: MediaQueryData(size: Size(width, 800), textScaler: TextScaler.linear(scale)),
          child: ListView(children: [StatusCard(fetch: () async => found, onMedia: onMedia ?? (_) {})])));

  testWidgets('the meter panel: battery cell, CPU, memory, heat, tasks', (tester) async {
    await tester.pumpWidget(status({..._status, 'battery': 80, 'charging': true, 'heat': 61, 'cpu': 6, 'memory': 64}));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Your PC'), findsOneWidget); // sentence case, never "YOUR PC NOW"
    for (final w in ['80%', '6%', '64%', '61°', 'none']) {
      expect(find.text(w), findsOneWidget);
    }
    expect(find.byIcon(AppIcons.bolt), findsOneWidget); // charging
  });

  testWidgets('no battery, no heat sensor, nothing playing: those parts are left out', (tester) async {
    await tester.pumpWidget(status({..._status, 'heat': null}));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Battery'), findsNothing);
    expect(find.text('Heat'), findsNothing);
    expect(find.byKey(const ValueKey('mini-player')), findsNothing);
    expect(find.textContaining('null'), findsNothing);
    expect(find.text('23%'), findsOneWidget); // CPU still shows
  });

  testWidgets('heat above 85 is coral', (tester) async {
    await tester.pumpWidget(status({..._status, 'heat': 90}));
    await tester.pump(const Duration(seconds: 1));
    final fill = tester.widget<Container>(find.byKey(const ValueKey('meter-Heat')));
    final look = Look.forCharacter('jarvis', true);
    expect((fill.decoration as BoxDecoration).color, look.coral);
  });

  testWidgets('the mini player sends previous, toggle and next; a long title ellipsizes', (tester) async {
    final ops = <String>[];
    await tester.pumpWidget(status({..._status, 'playing': 'OS Concepts Week 7 Live Session by Introduction to the '
        'whole course, part two of many'}, onMedia: ops.add, width: 360));
    await tester.pump(const Duration(seconds: 1));
    expect(find.byKey(const ValueKey('mini-player')), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Previous'));
    await tester.tap(find.bySemanticsLabel('Play or pause'));
    await tester.tap(find.bySemanticsLabel('Next'));
    expect(ops, ['previous', 'toggle', 'next']);
    expect(tester.takeException(), isNull);
  });

  test('short times and the work limit line (D206)', () {
    expect(shortTime(130), '2m');
    expect(shortTime(7800), '2h 10m');
    expect(shortTime(10800), '3h');
    expect(limitWords({'on': true, 'reached': false, 'work_s': 7800, 'limit_s': 10800}), '50m left of 3h');
    expect(limitWords({'on': true, 'reached': true, 'work_s': 12000, 'limit_s': 10800}), 'Time is up · 20m over');
    expect(limitWords({'on': false, 'work_s': 2400, 'limit_s': 10800}), 'Work limit off');
  });

  final week = [
    for (final (i, name) in ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].indexed)
      {'date': '2026-11-${23 + i}', 'day': name, 'work_s': i == 5 ? 2520 : 0, 'study_s': i == 5 ? 13200 : 600,
        'other_s': 0},
  ];

  testWidgets('your day: Today first (tiles and the limit bar), Week behind the switch (D206 in one card)',
      (tester) async {
    await tester.pumpWidget(status({..._status, 'day': {'on': true, 'reached': true, 'work_s': 12000,
        'limit_s': 10800, 'study_s': 2400, 'other_s': 6000, 'week': week}}));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Your day'), findsOneWidget);
    for (final (name, time) in [('Work', '3h 20m'), ('Study', '40m'), ('Other', '1h 40m')]) {
      expect(find.text(name), findsOneWidget);
      expect(find.text(time), findsOneWidget);
    }
    expect(find.text('Time is up · 20m over'), findsOneWidget);
    expect(find.byKey(const ValueKey('limit-bar')), findsOneWidget);
    expect(find.textContaining('7 days:'), findsNothing); // the week waits behind the switch
    await tester.tap(find.text('Week'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('7 days: 42m work · 4h 40m study'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('day-5'))); // Saturday's column: its numbers replace today's
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Yesterday'), findsOneWidget);
    expect(find.text('3h 40m'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('with the work limit off there is no limit bar; a week of zeros draws calmly', (tester) async {
    final zeros = [for (final w in week) {...w, 'work_s': 0, 'study_s': 0}];
    await tester.pumpWidget(status({..._status, 'day': {'on': false, 'work_s': 0, 'limit_s': 10800, 'study_s': 0,
        'other_s': 0, 'week': zeros}}));
    await tester.pump(const Duration(seconds: 1));
    await tester.tap(find.text('Today').first); // the switch's own label (the pick is kept while the app runs: the test before chose Week)
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Work limit off'), findsOneWidget);
    expect(find.byKey(const ValueKey('limit-bar')), findsNothing);
    await tester.tap(find.text('Week'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('7 days: 0m work · 0m study'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('the PC page fits a 360 px phone with large text', (tester) async {
    await tester.pumpWidget(status({..._status, 'battery': 80, 'charging': true, 'heat': 61, 'playing': 'Song by Artist',
        'day': {'on': true, 'reached': false, 'work_s': 600, 'limit_s': 10800, 'study_s': 3600, 'other_s': 60}},
        width: 360, scale: 1.3));
    await tester.pump(const Duration(seconds: 1));
    expect(tester.takeException(), isNull);
  });

  Widget screenPower({Picture? last, double noLockUntil = 0, List<String>? did}) => inApp(ScreenPowerCard(
      last: last, onNew: () => did?.add('new'), onLock: () => did?.add('lock'), onSleep: () => did?.add('sleep'),
      noLockUntil: noLockUntil, onNoLock: (on) => did?.add('nolock $on')));

  testWidgets('screen and power: the last screenshot, New, Lock, Sleep, No-lock', (tester) async {
    final did = <String>[];
    await tester.pumpWidget(screenPower(did: did, last: Picture(base64Decode(_png), 'Workspace 2',
        DateTime(2026, 11, 29, 23, 40).millisecondsSinceEpoch / 1000)));
    expect(find.text('Last screenshot'), findsOneWidget);
    expect(find.byType(Image), findsOneWidget);
    for (final w in ['New', 'Lock', 'Sleep', 'No-lock']) {
      await tester.tap(find.text(w));
    }
    expect(did, ['new', 'lock', 'sleep', 'nolock true']);
  });

  testWidgets('no screenshot yet: only New, no empty picture', (tester) async {
    await tester.pumpWidget(screenPower());
    expect(find.text('Last screenshot'), findsNothing);
    expect(find.byType(Image), findsNothing);
    expect(find.text('New'), findsOneWidget);
  });

  testWidgets('the status card asks every 30 s only while Home is shown', (tester) async {
    var calls = 0;
    final shown = ValueNotifier<bool>(true);
    await tester.pumpWidget(inApp(ValueListenableBuilder<bool>(
      valueListenable: shown,
      builder: (context, on, _) => TickerMode(enabled: on, child: StatusCard(onMedia: (_) {}, fetch: () async {
        calls++;
        return _status;
      })),
    )));
    await tester.pump(const Duration(seconds: 31));
    expect(calls, 2); // at once, then after 30 s
    shown.value = false; // another tab is shown now
    await tester.pump(); // drawn first (pump(d) moves the clock before it draws)
    await tester.pump(const Duration(seconds: 61));
    expect(calls, 2);
    shown.value = true; // back on the PC tab: fresh numbers at once
    await tester.pump(const Duration(seconds: 1));
    expect(calls, 3);
    await tester.pumpWidget(const SizedBox()); // the timer stops with the card
  });

  testWidgets('a PC that does not answer leaves the card empty, no error', (tester) async {
    await tester.pumpWidget(inApp(StatusCard(onMedia: (_) {}, fetch: () async => throw StateError('offline'))));
    await tester.pump(const Duration(seconds: 1));
    expect(tester.takeException(), isNull);
    expect(find.text('Your PC'), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('the agents card shows each agent and reads one when tapped', (tester) async {
    final read = <String>[];
    await tester.pumpWidget(inApp(AgentsCard(
      fetch: () async => {
        'agents': [
          {'key': 'w1:p1', 'label': 'Claude Code in site', 'status': 'working', 'state': 'is working'},
          {'key': 'pid:9', 'label': 'Claude Code in Jarvis', 'status': 'blocked', 'state': 'is waiting for you'},
        ],
      },
      read: (key) async {
        read.add(key);
        return {'status': 'done', 'message': 'Claude Code in site said: Done.'};
      },
    )));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Coding agents'), findsOneWidget);
    expect(find.text('working'), findsOneWidget);
    expect(find.text('waiting for you'), findsOneWidget);
    await tester.tap(find.text('Claude Code in site'));
    await tester.pump(const Duration(seconds: 1));
    expect(read, ['w1:p1']);
    expect(find.text('Claude Code in site said: Done.'), findsOneWidget);
    await tester.pumpWidget(const SizedBox()); // the timer stops with the card
  });

  testWidgets('the agents card is hidden while no agent runs', (tester) async {
    await tester.pumpWidget(inApp(AgentsCard(fetch: () async => {'agents': []}, read: (key) async => {})));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Coding agents'), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });

}

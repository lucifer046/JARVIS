/// The app's changelog (D296): mobile/CHANGELOG.md is read, the update card's Changelog shows what the release brings
/// (from that release's own file on GitHub), and Settings › App › Updates › Changelog shows the copy inside the app.
/// GitHub and the packed file are fakes, except in the test that reads the real file.
library;

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/changelog.dart';
import 'package:jarvis_phone/updates.dart';
import 'package:material_ui/material_ui.dart';

import 'settings_test.dart' show inApp;
import 'updates_test.dart' show fake, release;

const sample = '''# Phone app changelog

Text before the first version is not a change.

## [Unreleased]

### Added
- Not out yet.

## [0.1.44] - 2026-12-12

### Added
- **A changelog** in the app: the update card shows
  what is new.
- See `Settings` and [the manual](../docs/USER-MANUAL.md).

### Fixed
- The pairing no longer drops.

## [0.1.43] - 2026-12-09

### Changed
- No changes to the phone app.

## [0.1.42] - 2026-12-08

- A change with no group heading.
''';

void main() {
  test('versions are read newest first; Unreleased is left out; a change over two lines is one change', () {
    final notes = parseChangelog(sample);
    expect([for (final n in notes) n.version], ['0.1.44', '0.1.43', '0.1.42']);
    expect(notes.first.date, '2026-12-12');
    expect(notes.first.groups.keys, ['Added', 'Fixed']);
    expect(notes.first.groups['Added']!.first, '**A changelog** in the app: the update card shows what is new.');
    expect(notes.last.groups['Changes'], ['A change with no group heading.']);
  });

  test('an update shows every version newer than yours, up to the release (as numbers: 0.1.9 < 0.1.40)', () {
    final notes = parseChangelog(sample);
    expect([for (final n in notesBetween(notes, '0.1.42', '0.1.44')) n.version], ['0.1.44', '0.1.43']);
    expect([for (final n in notesBetween(notes, '0.1.43', '0.1.43')) n.version], isEmpty);
    expect(notesBetween(parseChangelog('## [0.1.40] - x\n- a\n## [0.1.9] - y\n- b\n'), '0.1.9', '0.1.40').single.version,
        '0.1.40');
  });

  test('marks are taken out of the words; bold stays bold', () {
    final spans = spansOf('**Bold** then `code` and [a link](x.md)');
    expect([for (final s in spans) (s as TextSpan).text], ['Bold', ' then code and a link']);
    expect((spans.first as TextSpan).style!.fontWeight, FontWeight.w600);
  });

  test("the release's own changelog is read from GitHub at its tag; yours from inside the app", () async {
    final u = fake('0.1.42', release('v0.1.44'));
    final asked = <String>[];
    u.fetchText = (url) async {
      asked.add(url);
      return sample;
    };
    u.bundled = () async => sample;
    await u.check();
    expect([for (final n in await u.whatsNew()) n.version], ['0.1.44', '0.1.43']);
    expect(asked, ['https://raw.githubusercontent.com/lucifer046/JARVIS/v0.1.44/mobile/CHANGELOG.md']);
    expect([for (final n in await u.installedNotes()) n.version], ['0.1.42']); // yours and older, nothing newer
  });

  testWidgets("the update card's Changelog shows what is new before you install", (tester) async {
    final u = fake('0.1.42', release('v0.1.44'));
    await u.check();
    u.fetchText = (url) async => sample;
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [UpdateSlip(updates: u)]))));
    await tester.tap(find.text('Changelog'));
    await tester.pumpAndSettle();
    expect(find.text("What's new in 0.1.44"), findsOneWidget);
    expect(find.text('0.1.44 · 2026-12-12'), findsOneWidget);
    expect(find.text('0.1.43 · 2026-12-09'), findsOneWidget);
    expect(find.textContaining('The pairing no longer drops.', findRichText: true), findsOneWidget);
    expect(find.textContaining('Not out yet', findRichText: true), findsNothing);
  });

  testWidgets("Settings' Changelog shows the version you have, marked, and says so when GitHub can't be reached",
      (tester) async {
    final u = AppUpdates(version: '0.1.43')..bundled = () async => sample;
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [UpdatesSection(updates: u)]))));
    await tester.tap(find.text('Changelog'));
    await tester.pumpAndSettle();
    expect(find.text('0.1.43 · 2026-12-09 · you have this'), findsOneWidget);
    expect(find.text('0.1.44 · 2026-12-12'), findsNothing); // not installed yet
    await tester.tap(find.text('Done'));
    await tester.pumpAndSettle();
    final offline = fake('0.1.42', release('v0.1.44'));
    await offline.check();
    offline.fetchText = (url) async => throw const SocketException('no network');
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [UpdateSlip(updates: offline)]))));
    await tester.tap(find.text('Changelog'));
    await tester.pumpAndSettle();
    expect(find.textContaining("Couldn't load the changelog from GitHub"), findsOneWidget);
  });

  test('the real changelog reads, and has notes for the version in pubspec.yaml (written before each release)', () {
    final notes = parseChangelog(File('CHANGELOG.md').readAsStringSync());
    final version = RegExp(r'^version: ([\d.]+)', multiLine: true).firstMatch(File('pubspec.yaml').readAsStringSync())!;
    expect(notes.first.version, version.group(1));
    expect(notes.every((n) => n.groups.values.every((changes) => changes.isNotEmpty)), isTrue);
    expect(File('pubspec.yaml').readAsStringSync(), contains('- CHANGELOG.md')); // packed into the app
  });
}

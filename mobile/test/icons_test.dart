/// Tests for the one icon family (D207): no Material icon is left anywhere in the app's code, and the kind
/// tables (file kinds, inbox kinds) give the colours and icons the redesign asks for.
library;

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/icons.dart';
import 'package:jarvis_phone/theme.dart';

void main() {
  test('no Material icons are left in lib/ (one family, never mixed)', () {
    final offenders = [
      for (final file in Directory('lib').listSync().whereType<File>().where((f) => f.path.endsWith('.dart')))
        if (RegExp(r'\bIcons\.').hasMatch(file.readAsStringSync())) file.path,
    ];
    expect(offenders, isEmpty);
  });

  test('inbox kind tints', () {
    final look = Look.forCharacter('jarvis', false);
    expect(kindTint({'kind': 'confirm', 'title': 'Jarvis needs your yes'}, look), look.amber);
    expect(kindTint({'kind': 'task', 'title': 'Task failed'}, look), look.coral);
    expect(kindTint({'kind': 'task', 'title': 'Task finished'}, look), look.green);
    expect(kindTint({'kind': 'nudge_phone', 'title': 'A coding agent needs you'}, look), look.reactor);
    expect(kindTint({'kind': 'timer', 'title': 'Reminder'}, look), look.led);
    expect(kindTint({'kind': 'x', 'title': 'y'}, look), look.ink2); // F251: ink3 was too faint on a dark tile
  });

  test('file kinds by name', () {
    expect(fileKindOf('report.PDF', folder: false), FileKind.pdf);
    expect(fileKindOf('main.py', folder: false), FileKind.code);
    expect(fileKindOf('README.md', folder: false), FileKind.document);
    expect(fileKindOf('a.png', folder: false), FileKind.picture);
    expect(fileKindOf('notes', folder: true), FileKind.folder);
    expect(fileKindOf('x.bin', folder: false), FileKind.other);
    expect(fileKindOf('Makefile', folder: false), FileKind.other); // no extension
  });
}

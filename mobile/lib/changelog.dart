/// The app's changelog (D296): what changed in each release, from `mobile/CHANGELOG.md`.
///
///   final notes = parseChangelog(text);            // every released version, newest first
///   notesBetween(notes, '0.1.42', '0.1.44');       // what is new when updating from 0.1.42 to 0.1.44
///   showChangelog(context, title: …, load: …);     // the sheet: a version's headings and their changes
///
/// Two places show it. The update card's Changelog button: the notes of every version newer than this app, up to the
/// release found, read from that release's own copy of the file on GitHub (raw.githubusercontent.com, at its tag), so
/// what you read is what you install. Settings › App › Updates › Changelog: the copy packed into this app (an asset),
/// so it works offline and always matches the version you have. `## [Unreleased]` is never shown: it isn't out yet.
/// The file is plain markdown; only what it uses is drawn (headings, `- ` lines with indented continuations, `**bold**`,
/// `code`), so no markdown package is needed.
library;

import 'package:flutter/services.dart' show rootBundle;
import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'theme.dart';
import 'widgets.dart';

/// Where the file is in the project, the app's assets and each release on GitHub.
const changelogAsset = 'CHANGELOG.md';
const rawFiles = 'https://raw.githubusercontent.com/lucifer046/JARVIS';

/// The changelog of a release ("0.1.44") at its tag, as GitHub serves the file itself.
String changelogUrl(String version) => '$rawFiles/v$version/mobile/CHANGELOG.md';

/// One version's notes: its number, its date and its groups ("Added" -> the changes, in the file's order).
class VersionNotes {
  VersionNotes(this.version, this.date);
  final String version, date;
  final Map<String, List<String>> groups = {};
}

/// Every released version in the changelog, newest first (as written). Unreleased and the text before the first
/// version are left out; a change that goes on over indented lines is one change.
List<VersionNotes> parseChangelog(String text) {
  final found = <VersionNotes>[];
  VersionNotes? current;
  List<String>? items;
  for (final raw in text.split('\n')) {
    final line = raw.trimRight();
    final version = RegExp(r'^## \[([^\]]+)\](?:\s*-\s*(.+))?$').firstMatch(line);
    if (version != null) {
      // 1. a new version; Unreleased (no number) starts a part that is skipped
      final number = version.group(1)!;
      current = RegExp(r'^\d+(\.\d+)*$').hasMatch(number) ? VersionNotes(number, version.group(2)?.trim() ?? '') : null;
      if (current != null) found.add(current);
      items = null;
    } else if (line.startsWith('## ')) {
      current = null; // any other second-level heading ends the versions
      items = null;
    } else if (current != null && line.startsWith('### ')) {
      // 2. a group inside the version
      items = current.groups.putIfAbsent(line.substring(4).trim(), () => []);
    } else if (current != null && line.startsWith('- ')) {
      // 3. a change; with no group heading it goes under "Changes"
      items ??= current.groups.putIfAbsent('Changes', () => []);
      items.add(line.substring(2).trim());
    } else if (items != null && items.isNotEmpty && raw.startsWith('  ') && line.trim().isNotEmpty) {
      items[items.length - 1] = '${items.last} ${line.trim()}'; // the change goes on
    }
  }
  return found;
}

/// The versions newer than [mine] and not newer than [target]: what an update from [mine] to [target] brings.
/// Versions compare part by part as numbers ("0.1.9" < "0.1.40").
List<VersionNotes> notesBetween(List<VersionNotes> notes, String mine, String target) =>
    [for (final n in notes) if (_compare(n.version, mine) > 0 && _compare(n.version, target) <= 0) n];

int _compare(String a, String b) {
  final x = [for (final p in a.split('.')) int.tryParse(p) ?? 0], y = [for (final p in b.split('.')) int.tryParse(p) ?? 0];
  for (var i = 0; i < x.length || i < y.length; i++) {
    final d = (i < x.length ? x[i] : 0) - (i < y.length ? y[i] : 0);
    if (d != 0) return d.sign;
  }
  return 0;
}

/// The changelog packed into this app (always the installed version's own).
Future<String> bundledChangelog() => rootBundle.loadString(changelogAsset);

// ---------- what you see ----------

/// The changelog sheet: [title], then each version [load] gives (newest first), its date, its groups and changes.
/// [mine] marks the version you have. While it loads a spinner shows; a failure says why ([failed] words first).
Future<void> showChangelog(BuildContext context, {required String title, required Future<List<VersionNotes>> Function() load,
        String mine = '', String failed = "Couldn't load the changelog"}) =>
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.transparent,
      isScrollControlled: true, // long notes may take most of the screen, never all of it
      builder: (sheet) {
        final look = Look.of(sheet);
        return SafeArea(child: Padding(
          padding: const EdgeInsets.all(10),
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheet).height * 0.8),
            child: Surface(kind: Kind.popup, padding: const EdgeInsets.fromLTRB(0, 18, 0, 18), child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(padding: const EdgeInsets.symmetric(horizontal: 20), child: Text(title,
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: look.ink))),
                const SizedBox(height: 8),
                Flexible(child: ChangelogBody(load: load, mine: mine, failed: failed)),
                const SizedBox(height: 12),
                Padding(padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: PressButton(label: 'Done', height: 44, onTap: () => Navigator.of(sheet).pop())),
              ],
            )),
          ),
        ));
      },
    );

/// The sheet's notes: loaded once when it opens (a rebuild never asks GitHub again), a spinner meanwhile, the reason
/// when they can't be had.
class ChangelogBody extends StatefulWidget {
  const ChangelogBody({super.key, required this.load, this.mine = '', this.failed = "Couldn't load the changelog"});
  final Future<List<VersionNotes>> Function() load;
  final String mine, failed;

  @override
  State<ChangelogBody> createState() => _ChangelogBodyState();
}

class _ChangelogBodyState extends State<ChangelogBody> {
  late final Future<List<VersionNotes>> _notes = widget.load();

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return FutureBuilder<List<VersionNotes>>(future: _notes, builder: (context, got) {
      if (got.connectionState != ConnectionState.done) {
        return const Padding(padding: EdgeInsets.all(24),
            child: Center(child: CircularProgressIndicator(strokeWidth: 2.5)));
      }
      final notes = got.data ?? const <VersionNotes>[];
      if (got.hasError || notes.isEmpty) {
        debugPrint('changelog: ${got.error ?? 'no versions in it'}'); // the whole reason, in the phone's log
        return Padding(padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8), child: Text(
            got.hasError ? '${widget.failed}. Check the internet and try again.' : 'No notes for this version yet.',
            style: TextStyle(fontSize: 14, height: 1.4, color: look.ink2)));
      }
      return SingleChildScrollView(padding: const EdgeInsets.fromLTRB(20, 4, 20, 4), child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [for (final n in notes) VersionBlock(notes: n, mine: n.version == widget.mine)]));
    });
  }
}

/// One version in the sheet: "0.1.44 · 2026-12-10" (and "· you have this" for yours), then its groups.
class VersionBlock extends StatelessWidget {
  const VersionBlock({super.key, required this.notes, this.mine = false});
  final VersionNotes notes;
  final bool mine;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final head = [notes.version, if (notes.date.isNotEmpty) notes.date, if (mine) 'you have this'].join(' · ');
    return Padding(
      padding: const EdgeInsets.only(top: 10, bottom: 6),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(head, style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w700, color: look.accent)),
        for (final MapEntry(key: group, value: changes) in notes.groups.entries) ...[
          const SizedBox(height: 8),
          Text(group, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: look.ink2)),
          for (final change in changes) Padding(
            padding: const EdgeInsets.only(top: 5),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              SizedBox(width: 16, child: Text('•', style: TextStyle(fontSize: 14, height: 1.45, color: look.accent))),
              Expanded(child: Text.rich(TextSpan(children: spansOf(change)),
                  style: TextStyle(fontSize: 14, height: 1.45, color: look.ink))),
            ]),
          ),
        ],
      ]),
    );
  }
}

/// A change's words as text spans: `**bold**` is bold; `code` and links lose their marks and keep their words.
List<InlineSpan> spansOf(String change) {
  final plain = change
      .replaceAllMapped(RegExp(r'\[([^\]]+)\]\([^)]*\)'), (m) => m.group(1)!) // [words](link) -> words
      .replaceAll('`', '');
  final spans = <InlineSpan>[];
  for (final (index, part) in plain.split('**').indexed) {
    if (part.isEmpty) continue;
    spans.add(TextSpan(text: part, style: index.isOdd ? const TextStyle(fontWeight: FontWeight.w600) : null));
  }
  return spans;
}

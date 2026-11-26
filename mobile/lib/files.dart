/// The Files tab (v1.32, D179; a tab of its own since D185, it was hidden in the menu): your PC's shared folders.
///
///   FilesPage(link: link, jarvis: jarvis, onAnswer: answer, page: openPage, back: filesBack)   // home.dart
///
/// It asks the PC for its folders the first time the tab is opened (not at app start). Browse the folders the PC
/// shares (`phone.file_folders`: Documents, Downloads, Pictures, Desktop); tap a folder to go in, Up (or the phone's
/// Back, through [FilesPage.back]) to go back; tap a file to download it into the phone's Download/Jarvis (it
/// continues after a broken connection), then Open or Share it; long-press a file to move it to the PC's trash (the PC asks first: a yes from
/// the phone needs the fingerprint, so the question card shows here too); "Send to PC" picks a phone file and puts it
/// in the PC's Downloads/From phone. Every path check is the PC's (phone_files.py); this screen only shows its lists.
library;

import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'android.dart';
import 'controls.dart';
import 'pages.dart';
import 'pc.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

/// "12 KB", "3.4 MB".
String fileSize(num bytes) {
  if (bytes < 1024) return '$bytes B';
  const units = ['KB', 'MB', 'GB', 'TB'];
  var value = bytes / 1024;
  var unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return '${value < 10 ? value.toStringAsFixed(1) : value.round()} ${units[unit]}';
}

/// "25 Nov" from seconds since 1970 ("17:45" when it is today).
String fileDate(num seconds) {
  final t = DateTime.fromMillisecondsSinceEpoch((seconds * 1000).round());
  final now = DateTime.now();
  if (t.year == now.year && t.month == now.month && t.day == now.day) {
    return '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
  }
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return '${t.day} ${months[t.month - 1]}${t.year == now.year ? '' : ' ${t.year}'}';
}

class FilesPage extends StatefulWidget {
  const FilesPage({super.key, required this.link, required this.jarvis, required this.onAnswer, required this.page,
      required this.back});
  final PcLink link;
  final JarvisState jarvis; // for a trash question asked while this tab is open
  final Future<void> Function(Question q, bool yes) onAnswer;
  final ValueListenable<String> page; // the open tab: the folders are first asked for when it is 'files'
  // what the phone's Back does here: up one folder, or null at a folder's top (then Back goes to Home)
  final ValueNotifier<VoidCallback?> back;

  @override
  State<FilesPage> createState() => _FilesPageState();
}

class _FilesPageState extends State<FilesPage> {
  List<String> _folders = [];
  String _folder = '', _path = ''; // the open folder, and the path inside it ("" = its top)
  List<Map<String, dynamic>> _rows = [];
  bool _loading = false, _started = false;
  final _progress = <String, double>{}; // name -> 0..1 while it downloads
  double? _sending; // the upload's progress, or null
  ({String name, String uri, String mime})? _saved; // the last download, for Open / Share

  PcLink get link => widget.link;

  @override
  void initState() {
    super.initState();
    widget.jarvis.notice.addListener(_refreshAfterAction); // e.g. the trash was done after your yes
    widget.page.addListener(_maybeStart);
    widget.link.addListener(_maybeStart); // back online while the tab is open: ask then
    _maybeStart();
  }

  @override
  void dispose() {
    widget.jarvis.notice.removeListener(_refreshAfterAction);
    widget.page.removeListener(_maybeStart);
    widget.link.removeListener(_maybeStart);
    super.dispose();
  }

  /// The first time the tab is open while the PC answers (and again after a try that found nothing): the folders.
  void _maybeStart() {
    if (_started || widget.page.value != 'files' || widget.link.state != LinkState.online) return;
    _started = true;
    _start();
  }

  /// The shared folders, then the first one opened.
  Future<void> _start() async {
    setState(() => _loading = true);
    await _try(() async {
      final found = await link.files('') as Map;
      _folders = [for (final f in (found['folders'] as List? ?? [])) '$f'];
    });
    if (_folders.isNotEmpty) await _open(_folders.first, '');
    _started = _folders.isNotEmpty; // nothing found: ask again the next time the tab is opened
    if (mounted) setState(() => _loading = false);
  }

  /// Show one folder's rows.
  Future<void> _open(String folder, String path) async {
    setState(() => _loading = true);
    await _try(() async {
      final rows = await link.files(folder, path) as List;
      _rows = [for (final r in rows) Map<String, dynamic>.from(r as Map)];
      _folder = folder;
      _path = path;
      widget.back.value = path.isEmpty ? null : _up; // Back goes up while inside a folder
    });
    if (mounted) setState(() => _loading = false);
  }

  void _refreshAfterAction() {
    if (mounted && _folder.isNotEmpty) _open(_folder, _path);
  }

  /// Run [work]; a failure is said in the red note bubble.
  Future<void> _try(Future<void> Function() work) async {
    try {
      await work();
    } catch (error) {
      if (mounted) showBubble(context, error is StateError ? error.message : '$error', tone: Tone.failed);
    }
  }

  String _inside(String name) => _path.isEmpty ? name : '$_path/$name';

  /// Download one file into the app's cache (a broken one continues), then into Download/Jarvis.
  Future<void> _download(String name) async {
    if (_progress.containsKey(name)) return; // already on its way
    setState(() => _progress[name] = 0);
    await _try(() async {
      final folder = Directory('${Directory.systemTemp.path}/jarvis-downloads')..createSync(recursive: true);
      final target = File('${folder.path}/${name.replaceAll('/', '_')}');
      // a fresh start: a leftover of an earlier failed download (maybe another file of the same name, or this one
      // before it changed) must never be continued; download() itself picks up a cut within this one download
      if (target.existsSync()) target.deleteSync();
      await link.download(_folder, _inside(name), target, onProgress: (got, total) {
        if (mounted && total > 0) setState(() => _progress[name] = got / total);
      });
      final mime = mimeOf(name);
      final uri = await saveToDownloads(target.path, name, mime);
      HapticFeedback.lightImpact();
      if (mounted) setState(() => _saved = (name: name, uri: uri, mime: mime));
    });
    if (mounted) setState(() => _progress.remove(name));
  }

  /// Long-press: offer to move the file to the PC's trash (the PC asks before it does).
  Future<void> _trashMenu(String name) async {
    HapticFeedback.mediumImpact();
    final sure = await showModalBottomSheet<bool>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (sheet) => SafeArea(child: Padding(
        padding: const EdgeInsets.all(10),
        child: Surface(kind: Kind.sheet, padding: const EdgeInsets.all(18), child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(name, maxLines: 2, overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: Look.of(sheet).ink)),
            const SizedBox(height: 4),
            Text('Moved to the PC\'s trash, never deleted for good. Jarvis asks first.',
                style: TextStyle(fontSize: 12.5, color: Look.of(sheet).ink2)),
            const SizedBox(height: 14),
            PressButton(label: 'Move to trash', icon: Icons.delete_outline_rounded,
                onTap: () => Navigator.pop(sheet, true)),
          ],
        )),
      )),
    );
    if (sure != true) return;
    await _try(() async {
      // a path under your home folder, as files.trash reads it ("Documents/work/old.pdf")
      final answer = await link.post('do', {'kind': 'files.trash', 'args': {'path': '$_folder/${_inside(name)}'}});
      if (answer is Map && answer['status'] == 'done') _refreshAfterAction();
    });
  }

  /// "Send to PC": pick a phone file, upload it with progress.
  Future<void> _send() async {
    if (_sending != null) return;
    await _try(() async {
      final picked = await pickFile();
      if (picked == null) return;
      setState(() => _sending = 0);
      try {
        final said = await link.upload(File(picked.path), picked.name, onProgress: (sent, total) {
          if (mounted && total > 0) setState(() => _sending = sent / total);
        });
        if (mounted) showBubble(context, said, tone: Tone.done);
      } finally {
        dropPicked(picked.path); // the cache copy
      }
    });
    if (mounted) setState(() => _sending = null);
  }

  void _up() {
    final parts = _path.split('/')..removeLast();
    _open(_folder, parts.join('/'));
  }

  /// The tab: a question, folder pills, path, the rows, the saved file, Send to PC. (The phone's Back goes up one
  /// folder through [FilesPage.back], which home.dart's Back handling asks first.)
  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Column(children: [
      // a trash question asked from here shows here (yes needs the fingerprint)
      ListenableBuilder(listenable: widget.jarvis, builder: (context, _) => Column(children: [
        for (final q in widget.jarvis.questions)
          Padding(padding: const EdgeInsets.fromLTRB(16, 14, 16, 0), child: QuestionCard(q, onAnswer: widget.onAnswer)),
      ])),
      _folderChips(look),
      _pathBar(look),
      Expanded(child: _list(look)),
      if (_saved case final saved?) _savedBar(look, saved),
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 16),
        child: PressButton(
          label: _sending == null ? 'Send to PC' : 'Sending… ${((_sending ?? 0) * 100).round()}%',
          icon: Icons.upload_rounded, strong: true, onTap: _sending == null ? _send : null),
      ),
    ]);
  }

  /// The shared folders as pills; the open one lit.
  Widget _folderChips(Look look) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
        child: Row(children: [
          for (final f in _folders)
            Padding(padding: const EdgeInsets.only(right: 8), child: GestureDetector(
              onTap: () => _open(f, ''),
              child: Surface(
                kind: f == _folder ? Kind.strong : Kind.btn,
                height: 38,
                padding: const EdgeInsets.symmetric(horizontal: 14),
                // centred: a bare Text was stretched to the pill's height and drew its words at the top (the owner)
                child: Center(widthFactor: 1, child: Text(f, style: TextStyle(fontSize: 13.5,
                    fontWeight: FontWeight.w600, color: f == _folder ? look.strongInk : look.ink))),
              ),
            )),
        ]),
      );

  /// "Documents / Taxes 2026" with Up.
  Widget _pathBar(Look look) => Padding(
        padding: const EdgeInsets.fromLTRB(6, 2, 14, 2),
        child: Row(children: [
          IconButton(tooltip: 'Up', onPressed: _path.isEmpty ? null : _up,
              icon: Icon(Icons.arrow_upward_rounded, color: _path.isEmpty ? look.ink3 : look.ink)),
          Expanded(child: Text(_path.isEmpty ? _folder : '$_folder / ${_path.replaceAll('/', ' / ')}',
              overflow: TextOverflow.ellipsis, style: monoStyle(look, size: 12, colour: look.ink2))),
          if (_loading) SizedBox(width: 16, height: 16,
              child: CircularProgressIndicator(strokeWidth: 2, color: look.reactor)),
        ]),
      );

  /// The rows in one card: folders first (as the PC sends them), each with its size and date.
  Widget _list(Look look) {
    if (!_loading && _rows.isEmpty) {
      // offline, nothing could be asked: say that, not "no folders" (the banner above says what to do)
      final words = _folders.isNotEmpty ? 'This folder is empty.'
          : link.state == LinkState.online ? 'The PC shares no folders.' : 'The PC is out of reach.';
      return Center(child: Text(words,
          style: TextStyle(color: look.ink3)));
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
      itemCount: _rows.length,
      separatorBuilder: (_, _) => Divider(height: 1, color: look.line),
      itemBuilder: (context, i) {
        final row = _rows[i];
        final name = '${row['name']}';
        final dir = row['dir'] == true;
        final progress = _progress[name];
        return GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: () => dir ? _open(_folder, _inside(name)) : _download(name),
          onLongPress: dir ? null : () => _trashMenu(name),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 10),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Icon(dir ? Icons.folder_rounded : Icons.insert_drive_file_outlined, size: 22,
                    color: dir ? look.amber : look.ink2),
                const SizedBox(width: 12),
                Expanded(child: Text(name, overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 14.5, color: look.ink))),
                const SizedBox(width: 8),
                Text(dir ? fileDate(row['modified'] as num? ?? 0)
                    : '${fileSize(row['size'] as num? ?? 0)} · ${fileDate(row['modified'] as num? ?? 0)}',
                    style: monoStyle(look, size: 11, colour: look.ink3)),
              ]),
              if (progress != null) Padding(
                padding: const EdgeInsets.only(top: 6, left: 34),
                child: LinearProgressIndicator(value: progress, minHeight: 3, color: look.reactor,
                    backgroundColor: look.line),
              ),
            ]),
          ),
        );
      },
    );
  }

  /// "report.pdf is in Download/Jarvis" with Open and Share, until the next download.
  Widget _savedBar(Look look, ({String name, String uri, String mime}) saved) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
        child: Surface(kind: Kind.choc, radius: 20, padding: const EdgeInsets.fromLTRB(14, 8, 8, 8), child: Row(
          children: [
            Expanded(child: Text('${saved.name} is in Download/Jarvis', maxLines: 2, overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 13, color: look.onChoc))),
            PressButton(label: 'Open', height: 40, onTap: () => _try(() => openFile(saved.uri, saved.mime))),
            const SizedBox(width: 6),
            PressButton(label: 'Share', height: 40, onTap: () => _try(() => shareFile(saved.uri, saved.mime))),
          ],
        )),
      );
}

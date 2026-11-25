/// The Files screen (v1.32, D179): your PC's shared folders on the phone.
///
///   Navigator.push(..., FilesScreen(link: link, jarvis: jarvis, onAnswer: answer))   // from the menu
///
/// Browse the folders the PC shares (`phone.file_folders`: Documents, Downloads, Pictures, Desktop); tap a folder to
/// go in, Up (or the phone's Back) to go back; tap a file to download it into the phone's Download/Jarvis (it continues after a broken
/// connection), then Open or Share it; long-press a file to move it to the PC's trash (the PC asks first: a yes from
/// the phone needs the fingerprint, so the question card shows here too); "Send to PC" picks a phone file and puts it
/// in the PC's Downloads/From phone. Every path check is the PC's (phone_files.py); this screen only shows its lists.
library;

import 'dart:io';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'android.dart';
import 'controls.dart';
import 'frame.dart';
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

class FilesScreen extends StatefulWidget {
  const FilesScreen({super.key, required this.link, required this.jarvis, required this.onAnswer});
  final PcLink link;
  final JarvisState jarvis; // for a trash question asked while this screen is open
  final Future<void> Function(Question q, bool yes) onAnswer;

  @override
  State<FilesScreen> createState() => _FilesScreenState();
}

class _FilesScreenState extends State<FilesScreen> {
  List<String> _folders = [];
  String _folder = '', _path = ''; // the open folder, and the path inside it ("" = its top)
  List<Map<String, dynamic>> _rows = [];
  bool _loading = true;
  final _progress = <String, double>{}; // name -> 0..1 while it downloads
  double? _sending; // the upload's progress, or null
  ({String name, String uri, String mime})? _saved; // the last download, for Open / Share

  PcLink get link => widget.link;

  @override
  void initState() {
    super.initState();
    widget.jarvis.notice.addListener(_refreshAfterAction); // e.g. the trash was done after your yes
    _start();
  }

  @override
  void dispose() {
    widget.jarvis.notice.removeListener(_refreshAfterAction);
    super.dispose();
  }

  /// The shared folders, then the first one opened.
  Future<void> _start() async {
    await _try(() async {
      final found = await link.files('') as Map;
      _folders = [for (final f in (found['folders'] as List? ?? [])) '$f'];
    });
    if (_folders.isNotEmpty) await _open(_folders.first, '');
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

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    // the phone's Back goes up one folder, as in a file manager; at a folder's top it leaves Files (the owner)
    return PopScope<Object?>(
      canPop: _path.isEmpty,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && _path.isNotEmpty) _up();
      },
      child: _screen(look),
    );
  }

  /// The screen itself: title, banner, a question, folder pills, path, the rows, the saved file, Send to PC.
  Widget _screen(Look look) {
    return Scaffold(
      backgroundColor: look.pageB,
      body: SafeArea(child: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(10, 10, 16, 6),
          child: Row(children: [
            IconButton(tooltip: 'Back', onPressed: () => Navigator.of(context).maybePop(),
                icon: Icon(Icons.arrow_back_rounded, color: look.ink)),
            const SizedBox(width: 4),
            Expanded(child: Text('Files on your PC', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700,
                letterSpacing: -0.4, color: look.ink))),
          ]),
        ),
        Padding(padding: const EdgeInsets.symmetric(horizontal: 14), child: OfflineBanner(link: link)),
        // a trash question asked from here shows here (yes needs the fingerprint)
        ListenableBuilder(listenable: widget.jarvis, builder: (context, _) => Column(children: [
          for (final q in widget.jarvis.questions)
            Padding(padding: const EdgeInsets.fromLTRB(14, 8, 14, 0),
                child: QuestionCard(q, onAnswer: widget.onAnswer)),
        ])),
        _folderChips(look),
        _pathBar(look),
        Expanded(child: _list(look)),
        if (_saved case final saved?) _savedBar(look, saved),
        Padding(
          padding: const EdgeInsets.fromLTRB(14, 8, 14, 14),
          child: PressButton(
            label: _sending == null ? 'Send to PC' : 'Sending… ${((_sending ?? 0) * 100).round()}%',
            icon: Icons.upload_rounded, strong: true, onTap: _sending == null ? _send : null),
        ),
      ])),
    );
  }

  /// The shared folders as pills; the open one lit.
  Widget _folderChips(Look look) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.fromLTRB(14, 10, 14, 4),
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
      return Center(child: Text(_folders.isEmpty ? 'The PC shares no folders.' : 'This folder is empty.',
          style: TextStyle(color: look.ink3)));
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(14, 4, 14, 8),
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
        padding: const EdgeInsets.fromLTRB(14, 4, 14, 0),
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

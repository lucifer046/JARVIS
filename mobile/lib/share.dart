/// Share to Jarvis (v1.32, D179): what another app shared with Jarvis, and the sheet that sends it on.
///
///   final shared = await takeShared();                  // android.dart: from Android's share sheet, once
///   if (shared != null && seen.isNew(shared)) showSharedSheet(context, shared, ...);
///
/// A link or text: Summarise, Open on PC, Save note, or your own words, each sent as an ordinary request
/// ("summarise this: https://…"), so Jarvis's brain and browser do the rest exactly as when typed. A photo or file:
/// Send to PC (into ~/Downloads/From phone through the PC's gate), then your words, if any, naming the saved file.
/// While the PC can't be reached the sheet says so and keeps nothing: a share is never sent later by surprise.
library;

import 'dart:io';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'android.dart';
import 'controls.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';
import 'icons.dart';

/// One share from another app: text (a link is text too) and/or files already copied into the app's cache.
class Shared {
  Shared({required this.id, this.text, this.files = const []});
  final String id; // Android's share, numbered, so the same one is never shown twice
  final String? text;
  final List<PickedFile> files;
}

const _channel = MethodChannel('jarvis/android');

/// What another app shared with Jarvis, taken once from MainActivity.kt; null when there is none. Replaceable in
/// tests (as android.dart's hooks).
Future<Shared?> Function() takeShared = () async {
  try {
    final found = await _channel.invokeMapMethod<String, dynamic>('takeShared');
    if (found == null) return null;
    return Shared(id: '${found['id']}', text: found['text'] as String?, files: [
      for (final f in (found['files'] as List? ?? []))
        PickedFile('${(f as Map)['path']}', '${f['name']}', (f['size'] as num?)?.toInt() ?? 0),
    ]);
  } on PlatformException catch (error) {
    throw StateError(error.message ?? 'Android could not hand over the share.');
  } on MissingPluginException {
    return null; // not on Android (tests)
  }
};

/// The shares already shown, so one Android hands over again (the app re-created, a resume) is not shown twice.
class SharesSeen {
  final _ids = <String>{};

  /// True the first time this share is seen.
  bool isNew(Shared shared) => _ids.add(shared.id);
}

/// The request sent for a choice: summarise / open / note, or your own words. With files, the words name what the
/// PC saved ([saved]: the names the PC gave them, which may differ when one already existed).
String askFor(Shared shared, String choice, {List<String>? saved}) {
  final words = switch (choice) {
    'summarise' => 'summarise this',
    'open' => 'open this on my PC',
    'note' => 'save this as a note',
    _ => choice.trim(),
  };
  if (shared.files.isNotEmpty) {
    final names = (saved ?? [for (final f in shared.files) f.name]).map((n) => 'Downloads/From phone/$n');
    return '$words, the file${names.length > 1 ? 's' : ''} I just sent: ${names.join(', ')}';
  }
  return '$words: ${shared.text ?? ''}';
}

/// The name the PC saved a file under, from its answer ("Saved IMG (2).jpg in Downloads, From phone.").
String savedName(String said, String fallback) =>
    RegExp(r'^Saved (.+?) in Downloads').firstMatch(said)?.group(1) ?? fallback;

/// Open the sheet for one share over whatever page is shown.
Future<void> showSharedSheet(BuildContext context, Shared shared, {required bool online,
    required Future<void> Function(String text) ask, required UploadFn upload}) =>
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true, // the text box needs room above the keyboard
      backgroundColor: Colors.transparent,
      builder: (_) => SharedSheet(shared: shared, online: online, ask: ask, upload: upload),
    );

/// PcLink.upload's shape (a fake in tests).
typedef UploadFn = Future<String> Function(File file, String name, {void Function(int sent, int total)? onProgress});

class SharedSheet extends StatefulWidget {
  const SharedSheet({super.key, required this.shared, required this.online, required this.ask,
      required this.upload});
  final Shared shared;
  final bool online;
  final Future<void> Function(String text) ask;
  final UploadFn upload;

  @override
  State<SharedSheet> createState() => _SharedSheetState();
}

class _SharedSheetState extends State<SharedSheet> {
  final _words = TextEditingController();
  double? _sending; // the upload's progress while files go to the PC

  @override
  void dispose() {
    _words.dispose();
    super.dispose();
  }

  /// Send [choice] (or the typed words) and close; a failure is said in the note bubble.
  Future<void> _go(String choice) async {
    HapticFeedback.selectionClick();
    final shared = widget.shared;
    final navigator = Navigator.of(context);
    try {
      List<String>? saved;
      if (shared.files.isNotEmpty) {
        saved = [];
        var done = 0;
        final total = shared.files.fold<int>(0, (sum, f) => sum + f.size);
        setState(() => _sending = 0);
        for (final f in shared.files) {
          final said = await widget.upload(File(f.path), f.name, onProgress: (sent, _) {
            if (mounted && total > 0) setState(() => _sending = (done + sent) / total);
          });
          done += f.size;
          saved.add(savedName(said, f.name));
          dropPicked(f.path); // the cache copy
        }
        if (mounted) {
          showBubble(context, 'Sent ${saved.length == 1 ? saved.single : '${saved.length} files'} '
              'to your PC (Downloads, From phone)', tone: Tone.done);
        }
      }
      if (choice.trim().isNotEmpty) await widget.ask(askFor(shared, choice, saved: saved));
      if (navigator.canPop()) navigator.pop();
    } catch (error) {
      if (mounted) {
        setState(() => _sending = null);
        showBubble(context, error is StateError ? error.message : '$error', tone: Tone.failed);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final shared = widget.shared;
    final files = shared.files.isNotEmpty;
    return Padding(
      padding: EdgeInsets.fromLTRB(10, 0, 10, 10 + MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(child: Surface(
        kind: Kind.popup,
        dots: true,
        padding: const EdgeInsets.fromLTRB(18, 12, 18, 18),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(named('Shared with Jarvis'), style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: look.ink)),
          const SizedBox(height: 10),
          // the preview: the link or the text's first lines, or the file names
          Surface(kind: Kind.well, padding: const EdgeInsets.all(12), child: files
              ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  for (final f in shared.files.take(4))
                    Row(children: [
                      Icon(mimeOf(f.name).startsWith('image/') ? AppIcons.image : AppIcons.file,
                          size: 18, color: look.ink2),
                      const SizedBox(width: 8),
                      Expanded(child: Text(f.name, overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 13.5, color: look.ink))),
                    ]),
                  if (shared.files.length > 4) Text('and ${shared.files.length - 4} more',
                      style: TextStyle(fontSize: 12, color: look.ink3)),
                ])
              : Text(shared.text ?? '', maxLines: 4, overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 13.5, color: look.ink))),
          const SizedBox(height: 14),
          if (!widget.online)
            Text(named('The PC is not reachable, so nothing was sent. Share it again once Jarvis is connected.'),
                style: TextStyle(fontSize: 13, color: look.amberInk))
          else ...[
            // one even row (live test 11-25: wrapped, "Save as note" sat alone on a second line)
            if (!files) Row(children: [
              Expanded(child: PressButton(label: 'Summarise', height: 46, onTap: () => _go('summarise'))),
              const SizedBox(width: 8),
              Expanded(child: PressButton(label: 'Open on PC', height: 46, onTap: () => _go('open'))),
              const SizedBox(width: 8),
              Expanded(child: PressButton(label: 'Save note', height: 46, onTap: () => _go('note'))),
            ]),
            const SizedBox(height: 12),
            // your own words: with a link they are the request; with files they follow the upload
            Surface(kind: Kind.well, radius: 999, padding: const EdgeInsets.fromLTRB(16, 2, 4, 2), child: Row(
              children: [
                Expanded(child: TextField(
                  controller: _words,
                  style: TextStyle(fontSize: 14.5, color: look.ink),
                  decoration: InputDecoration(border: InputBorder.none,
                      hintText: named(files ? 'and tell Jarvis… (optional)' : 'or tell Jarvis…'),
                      hintStyle: TextStyle(color: look.ink3)),
                  onSubmitted: files ? null : (words) => _go(words),
                )),
                if (!files) IconButton(tooltip: named('Send to Jarvis'), icon: Icon(AppIcons.up, color: look.ink),
                    onPressed: () => _go(_words.text)),
              ],
            )),
            if (files) ...[
              const SizedBox(height: 12),
              PressButton(label: _sending == null ? 'Send to PC' : 'Sending… ${((_sending ?? 0) * 100).round()}%',
                  icon: AppIcons.upload, strong: true, onTap: _sending == null ? () => _go(_words.text) : null),
            ],
          ],
        ]),
      )),
    );
  }
}

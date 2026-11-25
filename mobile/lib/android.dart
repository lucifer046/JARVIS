/// The app's own Android code (v1.32, D179, D180), through the "jarvis/android" channel (MainActivity.kt): files,
/// whether the app was opened from the widget or the tile to start listening, and the clipboard service.
///
///   final uri = await saveToDownloads(cachePath, 'report.pdf', 'application/pdf');   // -> Download/Jarvis
///   await openFile(uri, 'application/pdf');  await shareFile(uri, 'application/pdf');
///   final picked = await pickFile();                                               // null if none was picked
///   if (await takeTalk()) listenWhenOnline(link, startTalking);                    // the widget or the tile
///   await clipboardSyncStart(syncDetails(link.info));                             // the PC's clipboard (D180)
///
/// Each is a replaceable function, so the tests run without Android (as picture.dart's Save and Share).
library;

import 'dart:io';

import 'package:flutter/services.dart';

import 'pc.dart';

const _channel = MethodChannel('jarvis/android');

/// A phone file picked to send to the PC, already copied into the app's cache.
class PickedFile {
  PickedFile(this.path, this.name, this.size);
  final String path, name;
  final int size;
}

/// Turn the channel's PlatformException into a StateError with Android's words (the note bubble shows them).
Future<T> _call<T>(Future<T> Function() work) async {
  try {
    return await work();
  } on PlatformException catch (error) {
    throw StateError(error.message ?? 'Android refused.');
  }
}

/// A finished download in the cache -> Download/Jarvis; returns its content URI.
Future<String> Function(String path, String name, String mime) saveToDownloads = (path, name, mime) =>
    _call(() async => (await _channel.invokeMethod<String>('saveToDownloads',
        {'path': path, 'name': name, 'mime': mime}))!);

/// Open a saved file in the app Android picks for it.
Future<void> Function(String uri, String mime) openFile =
    (uri, mime) => _call(() => _channel.invokeMethod<void>('openFile', {'uri': uri, 'mime': mime}));

/// Android's share sheet for a saved file.
Future<void> Function(String uri, String mime) shareFile =
    (uri, mime) => _call(() => _channel.invokeMethod<void>('shareFile', {'uri': uri, 'mime': mime}));

/// Android's file picker; null when nothing was picked.
Future<PickedFile?> Function() pickFile = () => _call(() async {
      final found = await _channel.invokeMapMethod<String, dynamic>('pickFile');
      return found == null ? null : PickedFile(found['path'] as String, found['name'] as String, found['size'] as int);
    });

/// Delete a picked or shared file's cache copy once it is sent, with the folder of its own Kotlin made for it
/// (`cacheDir/picked/<number>/`). Only such a folder is ever removed: any other path loses just the file.
void dropPicked(String path) {
  final file = File(path);
  file.delete().ignore();
  final folder = file.parent;
  if (folder.parent.path.endsWith('/picked')) folder.delete(recursive: true).ignore();
}

/// A rough MIME type from a file name, for Android's "open with" (the app picked by the type).
String mimeOf(String name) {
  final ext = name.contains('.') ? name.split('.').last.toLowerCase() : '';
  return const {
    'pdf': 'application/pdf', 'txt': 'text/plain', 'md': 'text/markdown', 'csv': 'text/csv', 'html': 'text/html',
    'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png', 'gif': 'image/gif', 'webp': 'image/webp',
    'mp3': 'audio/mpeg', 'm4a': 'audio/mp4', 'wav': 'audio/wav', 'mp4': 'video/mp4', 'mkv': 'video/x-matroska',
    'zip': 'application/zip', 'doc': 'application/msword', 'apk': 'application/vnd.android.package-archive',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  }[ext] ?? 'application/octet-stream';
}

// ---------- opened to talk: the widget and the tile ----------

/// True once if the app was opened from the home-screen widget or the quick-settings tile ("talk").
Future<bool> Function() takeTalk = () async {
  try {
    return await _channel.invokeMethod<bool>('takeTalk') ?? false;
  } on MissingPluginException {
    return false; // not on Android (tests)
  }
};

/// Start listening as soon as the PC answers, waiting at most [wait] (the app was usually just opened, so the link
/// is still connecting). True if it started. If the PC isn't there by then, never: the offline banner says why,
/// and the mic must not open by itself minutes later.
Future<bool> listenWhenOnline(PcLink link, void Function() start, {Duration wait = const Duration(seconds: 5)}) async {
  const step = Duration(milliseconds: 100);
  // a count of short waits, not the wall clock: the same in tests' fake time as on the phone
  for (var i = 0; i < wait.inMilliseconds ~/ step.inMilliseconds && link.state != LinkState.online; i++) {
    if (link.state == LinkState.removed) return false;
    await Future<void>.delayed(step);
  }
  if (link.state != LinkState.online) return false;
  start();
  return true;
}

// ---------- the PC's clipboard on this phone (D180) ----------

/// Is the clipboard service switched on (MainActivity → ClipboardSync.kt)?
Future<bool> Function() clipboardSyncOn = () async {
  try {
    return await _channel.invokeMethod<bool>('clipboardSyncOn') ?? false;
  } on MissingPluginException {
    return false; // not on Android (tests)
  }
};

/// Switch it on with what it needs to reach the PC on its own (kept encrypted by Kotlin), and start it.
Future<void> Function(Map<String, dynamic> details) clipboardSyncStart =
    (details) => _call(() => _channel.invokeMethod<void>('clipboardSyncStart', {'details': details}));

/// Switch it off: the service stops and forgets its copy of the details.
Future<void> Function() clipboardSyncStop = () => _call(() => _channel.invokeMethod<void>('clipboardSyncStop'));

/// What the clipboard service needs from the pairing (the same pinned certificate and token as the app).
Map<String, dynamic> syncDetails(PcInfo info) => {'lan': info.lan, 'tailscale': info.tailscale, 'port': info.port,
      'fingerprint': info.fingerprint, 'token': info.token, 'last': info.last};

/// Tests for files between the phone and the PC (v1.32, D179): downloads with progress that continue after a cut,
/// uploads with progress, and listings, against a fake PC (a real TLS server on 127.0.0.1, as in app_test.dart).
library;

import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/android.dart' as android;
import 'package:jarvis_phone/files.dart';
import 'package:jarvis_phone/icons.dart';
import 'package:jarvis_phone/controls.dart';
import 'package:jarvis_phone/pc.dart';
import 'package:jarvis_phone/state.dart';
import 'package:material_ui/material_ui.dart';

import 'app_test.dart' show testCert, testFingerprint, testKey;
import 'screens_test.dart' show inApp;

/// A fake PC for files. [cutFirst]: the first download stops after half the bytes, as when Wi-Fi drops.
class FakeFilesPc {
  FakeFilesPc({this.cutFirst = false});
  final bool cutFirst;
  late HttpServer server;
  final file = Uint8List.fromList(List.generate(200000, (i) => i % 251)); // the PC's file
  final requests = <HttpRequest>[];
  final ranges = <String?>[];
  final rawPaths = <String>[];
  Uint8List? uploaded;
  String? uploadedName;
  final done = <Map<String, dynamic>>[]; // /api/do calls (trash)

  Future<void> start() async {
    final context = SecurityContext()
      ..useCertificateChainBytes(utf8.encode(testCert))
      ..usePrivateKeyBytes(utf8.encode(testKey));
    server = await HttpServer.bindSecure('127.0.0.1', 0, context);
    server.listen(_answer);
  }

  Future<void> _answer(HttpRequest req) async {
    requests.add(req);
    rawPaths.add(req.requestedUri.toString());
    if (req.uri.path.endsWith('/download')) {
      final range = req.headers.value('range');
      ranges.add(range);
      if (cutFirst && ranges.length == 1) {
        // headers promise the whole file, then the connection dies halfway
        final socket = await req.response.detachSocket(writeHeaders: false);
        socket.add(utf8.encode('HTTP/1.1 200 OK\r\nContent-Length: ${file.length}\r\n\r\n'));
        socket.add(file.sublist(0, file.length ~/ 2));
        await socket.flush();
        socket.destroy();
        return;
      }
      final from = range == null ? 0 : int.parse(range.split('=')[1].split('-')[0]);
      req.response.statusCode = from == 0 ? 200 : 206;
      req.response.contentLength = file.length - from;
      req.response.add(file.sublist(from));
      return req.response.close();
    }
    if (req.uri.path == '/files/upload') {
      final body = await req.fold<List<int>>([], (all, chunk) => all..addAll(chunk));
      final boundary = req.headers.contentType!.parameters['boundary']!;
      final text = latin1.decode(body);
      uploadedName = RegExp(r'filename="([^"]*)"').firstMatch(text)!.group(1);
      final start = text.indexOf('\r\n\r\n') + 4;
      final end = text.lastIndexOf('\r\n--$boundary--');
      uploaded = Uint8List.fromList(body.sublist(start, end));
      req.response.write(jsonEncode({'ok': true, 'result': 'Saved IMG 1.jpg in Downloads/From phone.'}));
      return req.response.close();
    }
    if (req.uri.path == '/api/do') {
      done.add(jsonDecode(await utf8.decodeStream(req)) as Map<String, dynamic>);
      req.response.write(jsonEncode({'ok': true, 'result': {'status': 'asked', 'message': 'Move it?', 'token': 't'}}));
      return req.response.close();
    }
    if (req.uri.path == '/files') {
      req.response.write(jsonEncode({'ok': true, 'result': {'folders': ['Documents', 'Downloads']}}));
      return req.response.close();
    }
    if (req.uri.path.startsWith('/files/')) {
      req.response.write(jsonEncode({'ok': true, 'result': [
        {'name': 'Taxes 2026', 'dir': true, 'size': 0, 'modified': 1795500000},
        {'name': 'notes #1?.txt', 'dir': false, 'size': 12, 'modified': 1795500000},
      ]}));
      return req.response.close();
    }
    req.response.statusCode = 404;
    return req.response.close();
  }

  PcLink link() => PcLink(PcInfo(lan: '127.0.0.1', tailscale: null, port: server.port, fingerprint: testFingerprint,
      token: 'good-token', deviceId: 'd'))..base = 'https://127.0.0.1:${server.port}';
}

void main() {
  late Directory temp;
  setUp(() async {
    // widget tests swap every HttpClient for one that answers 400: these talk to the real fake PC above
    HttpOverrides.global = null;
    temp = await Directory.systemTemp.createTemp('jarvis-files-');
  });
  tearDown(() async => temp.delete(recursive: true));

  test('a sent file\'s cache copy goes with its own folder, and never a folder it did not get', () async {
    final own = Directory('${temp.path}/picked/123')..createSync(recursive: true);
    final copy = File('${own.path}/IMG 1.jpg')..writeAsBytesSync([1]);
    android.dropPicked(copy.path);
    await Future<void>.delayed(const Duration(milliseconds: 50));
    expect(own.existsSync(), isFalse);
    final loose = File('${temp.path}/note.txt')..writeAsBytesSync([1]); // not in a picked/<number> folder
    android.dropPicked(loose.path);
    await Future<void>.delayed(const Duration(milliseconds: 50));
    expect((loose.existsSync(), temp.existsSync()), (false, true));
  });

  test('a download writes the file with progress', () async {
    final pc = FakeFilesPc();
    await pc.start();
    final link = pc.link();
    final target = File('${temp.path}/report.pdf');
    final seen = <int>[];
    await link.download('Documents', 'work/report.pdf', target, onProgress: (got, total) => seen.add(got));
    expect(await target.readAsBytes(), pc.file);
    expect(seen.last, pc.file.length);
    expect(pc.ranges, [null]);
    await link.close();
    await pc.server.close(force: true);
  });

  test('a cut-off download resumes with a range and ends identical', () async {
    final pc = FakeFilesPc(cutFirst: true);
    await pc.start();
    final link = pc.link();
    final target = File('${temp.path}/big.bin');
    await link.download('Downloads', 'big.bin', target);
    expect(pc.ranges, [null, 'bytes=${pc.file.length ~/ 2}-']);
    expect(await target.readAsBytes(), pc.file);
    await link.close();
    await pc.server.close(force: true);
  });

  test('an upload sends multipart with progress', () async {
    final pc = FakeFilesPc();
    await pc.start();
    final link = pc.link();
    final file = File('${temp.path}/photo.jpg')..writeAsBytesSync(List.generate(50000, (i) => i % 7));
    final seen = <int>[];
    final said = await link.upload(file, 'IMG 1.jpg', onProgress: (sent, total) => seen.add(sent));
    expect(said, contains('From phone'));
    expect(pc.uploadedName, 'IMG 1.jpg');
    expect(pc.uploaded, await file.readAsBytes());
    expect(seen.last, 50000);
    await link.close();
    await pc.server.close(force: true);
  });

  test('a listing asks with the path encoded', () async {
    final pc = FakeFilesPc();
    await pc.start();
    final link = pc.link();
    final rows = await link.files('Documents', 'Taxes 2026/notes #1?');
    expect((rows as List).length, 2);
    expect(pc.rawPaths.single, contains('/files/Documents?path=Taxes+2026%2Fnotes+%231%3F'));
    await link.close();
    await pc.server.close(force: true);
  });

  // ---------- the Files tab (D185) ----------

  /// What the phone's Back does on the Files tab (home.dart asks it first): up a folder, or null at the top.
  final back = ValueNotifier<VoidCallback?>(null);

  /// The Files tab, open, on a fake PC; waits for real network answers (runAsync) between taps.
  Future<FakeFilesPc> openFiles(WidgetTester tester, {JarvisState? jarvis}) async {
    FlutterSecureStorage.setMockInitialValues({});
    final pc = FakeFilesPc();
    await tester.runAsync(pc.start);
    final link = (await tester.runAsync(() async => pc.link()))!; // its HttpClient in the real zone
    link.state = LinkState.online; // the tab asks for the folders only while the PC answers
    back.value = null;
    await tester.runAsync(() async {
      await tester.pumpWidget(inApp(Scaffold(body: FilesPage(link: link, jarvis: jarvis ?? JarvisState(),
          onAnswer: (q, yes) async {}, page: ValueNotifier('files'), back: back))));
      await Future<void>.delayed(const Duration(milliseconds: 600));
    });
    await tester.pump();
    return pc;
  }

  testWidgets('Files lists the folders, goes in and back up', (tester) async {
    final pc = await openFiles(tester);
    expect(find.text('Documents'), findsWidgets);
    expect(find.text('Taxes 2026'), findsOneWidget); // the first folder is open
    await tapReal(tester, find.text('Taxes 2026'));
    expect(pc.rawPaths.last, contains('path=Taxes+2026'));
    // D207: the path bar says where you are, part by part
    final bar = find.byKey(const ValueKey('path-bar'));
    expect(find.descendant(of: bar, matching: find.text('Taxes 2026')), findsOneWidget);
    await tapReal(tester, find.bySemanticsLabel('Up'));
    expect(pc.rawPaths.last, endsWith('/files/Documents?path')); // the top of the folder: path empty
    await tester.runAsync(() => pc.server.close(force: true));
  });

  testWidgets('the phone\'s Back goes up a folder, and goes to Home only at the top (the owner, 11-25; D185)',
      (tester) async {
    final pc = await openFiles(tester);
    expect(back.value, isNull); // at the top: Back goes to Home
    await tapReal(tester, find.text('Taxes 2026'));
    expect(find.descendant(of: find.byKey(const ValueKey('path-bar')), matching: find.text('Taxes 2026')),
        findsOneWidget);
    // Android's Back, as a file manager does it (home.dart calls this while the Files tab is open)
    await tester.runAsync(() async {
      back.value!();
      await Future<void>.delayed(const Duration(milliseconds: 700));
    });
    await tester.pump();
    expect(pc.rawPaths.last, endsWith('/files/Documents?path')); // back at the folder's top
    expect(back.value, isNull); // the next Back goes to Home
    await tester.runAsync(() => pc.server.close(force: true));
  });

  testWidgets("at a folder's top there is no Up chevron, and the folder names are whole (F251)", (tester) async {
    final pc = await openFiles(tester);
    expect(find.bySemanticsLabel('Up'), findsNothing);
    for (final text in tester.widgetList<Text>(find.descendant(of: find.byType(Seg<String>), matching: find.byType(Text)))) {
      expect(text.overflow, isNot(TextOverflow.ellipsis), reason: '${text.data}');
    }
    await tapReal(tester, find.text('Taxes 2026'));
    expect(find.bySemanticsLabel('Up'), findsOneWidget); // inside a folder it is there
    await tester.runAsync(() => pc.server.close(force: true));
  });

  testWidgets('the folders are one switch, and send-to-PC is a key beside it (D207)', (tester) async {
    final pc = await openFiles(tester);
    expect(find.byType(Seg<String>), findsOneWidget);
    expect(find.text('Send to PC'), findsNothing); // no floating button over the list
    expect(find.bySemanticsLabel('Send a file to the PC'), findsOneWidget);
    await tester.runAsync(() => pc.server.close(force: true));
  });

  testWidgets('each row: a tinted kind tile, its name, its date and size', (tester) async {
    final pc = await openFiles(tester);
    expect(find.byIcon(AppIcons.folder), findsWidgets); // Taxes 2026
    expect(find.byIcon(AppIcons.fileText), findsOneWidget); // notes #1?.txt is a document
    expect(find.textContaining('12 B'), findsOneWidget);
    await tester.runAsync(() => pc.server.close(force: true));
  });

  test('plain dates: Today, Yesterday, then the day and month', () {
    final now = DateTime(2026, 11, 30, 10);
    double at(DateTime t) => t.millisecondsSinceEpoch / 1000;
    expect(friendlyDate(at(DateTime(2026, 11, 30, 0, 0)), now), 'Today'); // never "00:00"
    expect(friendlyDate(at(DateTime(2026, 11, 29, 18)), now), 'Yesterday');
    expect(friendlyDate(at(DateTime(2026, 11, 27, 9)), now), '27 Nov');
    expect(friendlyDate(at(DateTime(2025, 11, 27, 9)), now), '27 Nov 2025');
  });

  testWidgets('a long file name ellipsizes on a narrow phone', (tester) async {
    await tester.pumpWidget(inApp(MediaQuery(data: const MediaQueryData(size: Size(360, 780)), child: ListView(children: [
      FileRow(row: const {'name': 'a very long file name for the WEB II project report, final version, really final.pdf',
        'dir': false, 'size': 1258291, 'modified': 1795500000}, onTap: () {}),
    ]))));
    expect(tester.takeException(), isNull);
    expect(find.textContaining('1.2 MB'), findsOneWidget);
  });

  testWidgets('the folder switch fits a 360 px phone with large text', (tester) async {
    await tester.pumpWidget(inApp(MediaQuery(
      data: const MediaQueryData(size: Size(360, 780), textScaler: TextScaler.linear(1.3)),
      child: Center(child: SizedBox(width: 300, child: Seg<String>(
          choices: const [Choice('Documents', 'Documents'), Choice('Downloads', 'Downloads'),
            Choice('Pictures', 'Pictures'), Choice('Desktop', 'Desktop')],
          value: 'Documents', onChanged: (_) {}))),
    )));
    expect(tester.takeException(), isNull);
  });

  testWidgets('tapping a file downloads it and offers Open and Share', (tester) async {
    final saved = <String>[];
    android.saveToDownloads = (path, name, mime) async {
      saved.add('$name $mime');
      return 'content://media/1';
    };
    final pc = await openFiles(tester);
    await tapReal(tester, find.text('notes #1?.txt'));
    expect(saved, ['notes #1?.txt text/plain']);
    expect(find.text('Open'), findsOneWidget);
    expect(find.text('Share'), findsOneWidget);
    await tester.runAsync(() => pc.server.close(force: true));
  });

  testWidgets('a new download never continues an old leftover of the same name', (tester) async {
    // a download that failed earlier left part of another file under the same name in the cache
    final leftover = File('${Directory.systemTemp.path}/jarvis-downloads/notes #1?.txt')
      ..createSync(recursive: true)
      ..writeAsBytesSync(List.filled(500, 7));
    List<int>? saved;
    android.saveToDownloads = (path, name, mime) async {
      saved = File(path).readAsBytesSync();
      return 'content://media/2';
    };
    final pc = await openFiles(tester);
    await tapReal(tester, find.text('notes #1?.txt'));
    expect(pc.ranges, [null]); // asked for the whole file, not "the rest" after the leftover
    expect(saved, pc.file);
    leftover.parent.deleteSync(recursive: true);
    await tester.runAsync(() => pc.server.close(force: true));
  });

  testWidgets('long-press asks to trash and sends files.trash', (tester) async {
    final pc = await openFiles(tester);
    await tester.longPress(find.text('notes #1?.txt'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Move to trash'));
    await tester.pumpAndSettle(); // the sheet closes; then the request goes out
    await waitReal(tester);
    expect(pc.done.single, {'kind': 'files.trash', 'args': {'path': 'Documents/notes #1?.txt'}});
    await tester.runAsync(() => pc.server.close(force: true));
    await tester.pump(const Duration(seconds: 16)); // the HTTP client's idle-connection timer runs out
  });

  testWidgets('Send to PC uploads the picked file', (tester) async {
    final file = File('${temp.path}/IMG 1.jpg')..writeAsBytesSync([1, 2, 3]);
    android.pickFile = () async => android.PickedFile(file.path, 'IMG 1.jpg', 3);
    final pc = await openFiles(tester);
    await tapReal(tester, find.bySemanticsLabel('Send a file to the PC'));
    expect(pc.uploadedName, 'IMG 1.jpg');
    expect(find.textContaining('From phone'), findsOneWidget);
    await tester.runAsync(() => pc.server.close(force: true));
  });
}

/// Tap in real time, so the network and file work the tap starts can finish, then draw what came of it.
Future<void> tapReal(WidgetTester tester, Finder finder) async {
  await tester.runAsync(() async {
    await tester.tap(finder);
    await Future<void>.delayed(const Duration(milliseconds: 700));
  });
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 300));
}

/// Real time in small steps, drawing between them: work started in the test's fake time (after a sheet closed)
/// needs both to finish (the socket in real time, its Dart side when drawn).
Future<void> waitReal(WidgetTester tester) async {
  for (var i = 0; i < 8; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 120)));
    await tester.pump(const Duration(milliseconds: 50));
  }
}

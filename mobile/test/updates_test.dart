/// The app's own updates (v1.42, D279): GitHub's latest release is compared with this app's version; Update downloads
/// it, checks its SHA-256 and hands it to Android's installer; a failure offers GitHub instead. GitHub, the download
/// and Android are fakes: no network, no installer.
library;

import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis_phone/android.dart' as android;
import 'package:jarvis_phone/settings_pages.dart' show PhoneSection;
import 'package:jarvis_phone/updates.dart';
import 'package:material_ui/material_ui.dart';

import 'settings_test.dart' show inApp;

Map<String, dynamic> release(String tag, {bool sha = true}) => {
      'tag_name': tag,
      'html_url': 'https://github.com/example/releases/tag/$tag',
      'assets': [
        {'name': 'jarvis-android-arm64.apk', 'browser_download_url': 'https://example.test/app.apk'},
        if (sha) {'name': 'jarvis-android-arm64.apk.sha256', 'browser_download_url': 'https://example.test/app.apk.sha256'},
      ],
    };

/// An [AppUpdates] at [version] whose GitHub answers [latest], and whose download writes [bytes].
AppUpdates fake(String version, Map<String, dynamic> latest, {List<int> bytes = const [1, 2, 3], String? sha}) {
  final u = AppUpdates(version: version);
  u.fetchLatest = () async => latest;
  u.download = (url, file, onProgress) async {
    await file.writeAsBytes(bytes);
    onProgress(1);
  };
  u.fetchText = (url) async => '${sha ?? sha256.convert(bytes)}  jarvis-android-arm64.apk\n';
  return u;
}

void main() {
  final installed = <String>[];
  setUp(() {
    installed.clear();
    android.saveToDownloads = (path, name, mime) async => 'content://downloads/$name';
    android.installApk = (uri) async {
      installed.add(uri);
      return 'opened';
    };
    android.sameSigner = (path) async => true;
  });

  test('an update signed with a new key says what to do instead of handing it to Android', () async {
    android.sameSigner = (path) async => false; // F516: Android would refuse it ("conflicts with an existing package")
    final u = fake('0.1.40', release('v0.1.41'));
    await u.check();
    await u.install();
    expect(u.state, UpdateState.failed);
    expect(u.problem, contains('signed with a new key'));
    expect(u.problem, contains('Uninstall Jarvis once'));
    expect(installed, isEmpty);
  });

  test('versions compare part by part; a tag that is not a version is never newer', () {
    expect(isNewer('0.1.41', '0.1.40'), isTrue);
    expect(isNewer('v0.2.0', '0.1.99'), isTrue);
    expect(isNewer('0.1.40', '0.1.40'), isFalse);
    expect(isNewer('0.1.9', '0.1.40'), isFalse); // 9 < 40, not "9" > "4"
    expect(isNewer('nightly', '0.1.40'), isFalse);
  });

  test('a release without the Android app is no update', () {
    expect(releaseFrom({'tag_name': 'v0.1.41', 'assets': []}), isNull);
    expect(releaseFrom(release('v0.1.41'))!.version, '0.1.41');
  });

  test('a newer release is ready; the same one is "the latest"; a build without a version never looks', () async {
    final newer = fake('0.1.40', release('v0.1.41'));
    await newer.check();
    expect(newer.state, UpdateState.ready);
    final same = fake('0.1.41', release('v0.1.41'));
    await same.check(force: true);
    expect(same.release, isNull);
    expect(same.said, 'You have the latest version (0.1.41).');
    var asked = false;
    final dev = AppUpdates(version: '')..fetchLatest = () async {
      asked = true;
      return release('v9.9.9');
    };
    await dev.check(force: true);
    expect(asked, isFalse);
  });

  test('Update downloads, checks the SHA-256, keeps it in Download/Jarvis and opens the installer', () async {
    final u = fake('0.1.40', release('v0.1.41'));
    await u.check();
    await u.install();
    expect(u.state, UpdateState.installing);
    expect(installed, ['content://downloads/Jarvis-0.1.41.apk']);
  });

  test('a download that does not match its checksum is never installed', () async {
    final u = fake('0.1.40', release('v0.1.41'), sha: 'f' * 64);
    await u.check();
    await u.install();
    expect(u.state, UpdateState.failed);
    expect(u.problem, contains('checksum'));
    expect(installed, isEmpty);
  });

  test('the first time, Android must be told Jarvis may install apps', () async {
    android.installApk = (uri) async => 'permission';
    final u = fake('0.1.40', release('v0.1.41'));
    await u.check();
    await u.install();
    expect(u.state, UpdateState.needsPermission);
  });

  test('a release without a checksum file is not installed from the app', () async {
    final u = fake('0.1.40', release('v0.1.41', sha: false));
    await u.check();
    await u.install();
    expect(u.state, UpdateState.failed);
    expect(installed, isEmpty);
  });

  testWidgets('Home\'s card: Later and Update; after a failure, Try again and From GitHub', (tester) async {
    final u = fake('0.1.40', release('v0.1.41'));
    await u.check();
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [UpdateSlip(updates: u)]))));
    expect(find.text('Update 0.1.41 is ready'), findsOneWidget);
    expect(find.text('Later'), findsOneWidget);
    await tester.tap(find.text('Later'));
    await tester.pump();
    expect(find.text('Update 0.1.41 is ready'), findsNothing); // until the app starts again
    u.later = false;
    u.problem = 'The download failed.';
    u.state = UpdateState.failed;
    u.notifyListeners();
    await tester.pump();
    expect(find.text('From GitHub'), findsOneWidget);
    expect(find.text('Try again'), findsOneWidget);
  });

  testWidgets('Updates is a section of its own: version, Check for updates, the card; PC and phone has none of it',
      (tester) async {
    final u = fake('0.1.40', release('v0.1.41'));
    await u.check();
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [UpdatesSection(updates: u)]))));
    expect(find.text('Check for updates'), findsOneWidget);
    expect(find.text('Update 0.1.41 is ready'), findsOneWidget);
    expect(updatesSummary(u), 'Development build'); // a test build has no version
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [PhoneSection()]))));
    expect(find.text('Check for updates'), findsNothing);
  });

  test('the newest release is read from where releases/latest redirects (not the rate-limited API)', () {
    final latest = releaseFrom(latestFromRedirect(302, 'https://github.com/lucifer046/JARVIS/releases/tag/v0.1.41'))!;
    expect(latest.version, '0.1.41');
    expect(latest.apkUrl, 'https://github.com/lucifer046/JARVIS/releases/download/v0.1.41/jarvis-android-arm64.apk');
    expect(latest.shaUrl, endsWith('/v0.1.41/jarvis-android-arm64.apk.sha256'));
    expect(() => latestFromRedirect(403, ''), throwsA(isA<HttpException>()));
    expect(reason(const HttpException('GitHub answered 403')), contains('limits checks'));
  });

  testWidgets('while it checks, the button turns and a second tap is not a second check', (tester) async {
    var asked = 0;
    final u = AppUpdates(version: '0.1.40')..fetchLatest = () async {
      asked++;
      await Future<void>.delayed(const Duration(milliseconds: 50));
      return release('v0.1.40');
    };
    await tester.pumpWidget(inApp(Scaffold(body: ListView(children: [UpdatesSection(updates: u)]))));
    await tester.tap(find.text('Check for updates'));
    await tester.pump();
    expect(find.text('Checking…'), findsOneWidget);
    await tester.tap(find.text('Checking…'));
    await tester.pump(const Duration(milliseconds: 100));
    await tester.pumpAndSettle();
    expect(asked, 1);
    expect(find.text('You have the latest version (0.1.40).'), findsOneWidget);
  });

  test('the GitHub answer is read as JSON', () {
    // the same shape GitHub sends for releases/latest
    final body = jsonDecode(jsonEncode(release('v0.1.41'))) as Map<String, dynamic>;
    expect(releaseFrom(body)!.apkUrl, 'https://example.test/app.apk');
    expect(Directory.systemTemp.existsSync(), isTrue);
  });
}

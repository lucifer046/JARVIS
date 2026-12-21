/// The app's own updates (v1.42, D279): a new release on GitHub is found, shown on Home, and installed from inside the
/// app; when that can't be done, GitHub's download opens in the browser with the steps to install it.
///
///   appUpdates.check();               // at start and back in front (at most every 6 hours; force: Settings' button)
///   UpdateSlip()                      // Home's card while one is ready: Later, Update (or Try again, From GitHub)
///   UpdatesSection()                  // Settings › App › Updates: the version, Check for updates, the card
///   appUpdates.whatsNew()             // D296: the release's changelog since this version (the card's Changelog)
///   appUpdates.installedNotes()       // D296: this app's own changelog (Settings' Changelog), offline
///
/// Where it comes from: the latest release of the project on GitHub, its `jarvis-android-arm64.apk` and that file's
/// `.sha256`. The release is found by GitHub's website, not its API: `github.com/…/releases/latest` redirects to the
/// newest release's page (`…/releases/tag/v0.1.41`), and its files are at `…/releases/download/<tag>/<file>`. The API
/// allows 60 checks an hour per address, shared by everyone behind the same VPN: on the owner's phone it answered
/// 403 (12-08), the website did not. Its tag (v0.1.41) is compared with this app's version, set
/// when the app is built (`--dart-define=JARVIS_VERSION=0.1.41`, usertests/phone_app.py); a build without one (a
/// test, `flutter run`) never looks.
/// Installing (option 1): the APK is downloaded into the cache, checked against its SHA-256, kept in Download/Jarvis,
/// then handed to Android's installer. Android always asks "Install this update?" itself (no app outside the Play
/// Store installs silently), and the first time it asks you to allow installs from Jarvis. The release is signed with
/// the same key as this app, so it installs over it and the pairing stays.
/// The fallback (option 2): GitHub's download opens in the browser, and a sheet says how to install it.
library;

import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:material_ui/material_ui.dart';

import 'android.dart';
import 'changelog.dart';
import 'controls.dart';
import 'icons.dart';
import 'settings.dart' show Group, ReadOnlyRow;
import 'theme.dart';
import 'widgets.dart';

/// This app's version, given when it is built ('' in a build without one: then no update is ever looked for).
const appVersion = String.fromEnvironment('JARVIS_VERSION');
const project = 'https://github.com/lucifer046/JARVIS';
const latestUrl = '$project/releases/latest'; // redirects to the newest release's page
const apkName = 'jarvis-android-arm64.apk';
const apkMime = 'application/vnd.android.package-archive';
const checkEvery = Duration(hours: 6); // a release a day at most: no need to ask GitHub more often

/// One release on GitHub that this app could update to.
class Release {
  Release(this.version, this.apkUrl, this.shaUrl, this.pageUrl);
  final String version; // "0.1.41"
  final String apkUrl, pageUrl;
  final String? shaUrl; // null when the release has no checksum file (then it is not installed from the app)
}

/// "0.1.41" is newer than "0.1.40"? Each part compared as a number; anything that isn't a version is never newer.
bool isNewer(String found, String mine) {
  List<int>? parts(String v) {
    final bits = v.trim().replaceFirst(RegExp(r'^v'), '').split('.');
    final numbers = [for (final b in bits) int.tryParse(b)];
    return numbers.contains(null) || numbers.isEmpty ? null : numbers.cast<int>();
  }

  final a = parts(found), b = parts(mine);
  if (a == null || b == null) return false;
  for (var i = 0; i < a.length || i < b.length; i++) {
    final x = i < a.length ? a[i] : 0, y = i < b.length ? b[i] : 0;
    if (x != y) return x > y;
  }
  return false;
}

/// The release in GitHub's answer to `releases/latest`, or null when it has no Android app attached.
Release? releaseFrom(Map<String, dynamic> body) {
  final assets = [for (final a in (body['assets'] as List? ?? const [])) a as Map<String, dynamic>];
  String? url(String name) => assets.where((a) => a['name'] == name).map((a) => '${a['browser_download_url']}').firstOrNull;
  final apk = url(apkName);
  if (apk == null || body['tag_name'] == null) return null;
  return Release('${body['tag_name']}'.replaceFirst(RegExp(r'^v'), ''), apk, url('$apkName.sha256'),
      '${body['html_url'] ?? latestUrl}');
}

/// What the update card shows.
enum UpdateState { none, ready, downloading, installing, needsPermission, failed }

/// F516: what to do when a release is signed with a new key (0.1.47 was, after the PC that builds Jarvis changed).
const newKey = 'This update is signed with a new key, so Android won\'t install it over this app. Uninstall Jarvis '
    'once, install the new version (From GitHub), then pair it with your PC again.';

/// The update, found and installed. One for the app ([appUpdates]); Home's card and Settings' row listen to it.
class AppUpdates extends ChangeNotifier {
  AppUpdates({this.version = appVersion});
  final String version; // this app's (tests give their own)

  Release? release; // the newer one found, or null
  UpdateState state = UpdateState.none;
  double progress = 0; // 0..1 while downloading
  String problem = ''; // why the last try failed, in plain words
  String said = ''; // Settings' line after Check for updates ("You have the latest", "Couldn't reach GitHub")
  bool later = false; // "Later": the card waits until the app starts again
  bool checking = false; // asking GitHub now: the button turns and a second tap waits for this one
  DateTime? _checked;

  // tests replace these: no network and no Android in a test
  Future<Map<String, dynamic>> Function() fetchLatest = _fetchLatest;
  Future<void> Function(String url, File target, void Function(double) onProgress) download = _download;
  Future<String> Function(String url) fetchText = _fetchText;
  Future<String> Function() bundled = bundledChangelog; // the changelog packed into this app

  /// D296: what the release found brings, from that release's own changelog on GitHub: every version newer than this
  /// app, up to it, newest first. Read when the card's Changelog button is tapped, not at every check.
  Future<List<VersionNotes>> whatsNew() async {
    final r = release;
    if (r == null) return const [];
    return notesBetween(parseChangelog(await fetchText(changelogUrl(r.version))), version, r.version);
  }

  /// D296: this app's own changelog (packed into it, so it works offline): its version and the ones before it. A
  /// development build has no version, so it shows them all.
  Future<List<VersionNotes>> installedNotes() async {
    final notes = parseChangelog(await bundled());
    return version.isEmpty ? notes : notesBetween(notes, '0', version);
  }

  /// Ask GitHub for the latest release, at most every [checkEvery] unless [force]d. Quiet on failure (no network):
  /// only Settings' button says why.
  Future<void> check({bool force = false}) async {
    if (version.isEmpty) {
      said = 'This build has no version (a development build): it never looks for updates.';
      notifyListeners();
      return;
    }
    if (checking) return; // one at a time: taps while it asks are not new checks
    if (!force && _checked != null && DateTime.now().difference(_checked!) < checkEvery) return;
    _checked = DateTime.now();
    checking = true;
    said = '';
    notifyListeners();
    try {
      final found = releaseFrom(await fetchLatest());
      if (found != null && isNewer(found.version, version)) {
        release = found;
        if (state == UpdateState.none) state = UpdateState.ready;
        if (force) later = false;
        said = 'Version ${found.version} is ready: see Home.';
      } else {
        said = 'You have the latest version ($version).';
      }
      debugPrint('updates: GitHub has ${found?.version ?? 'no Android app'}, this app is $version');
    } catch (error) {
      debugPrint('updates: check failed: $error'); // the whole reason, in the phone's log
      said = "Couldn't reach GitHub: ${reason(error)}.";
    } finally {
      checking = false;
    }
    notifyListeners();
  }

  /// Option 1: download, check the SHA-256, keep it in Download/Jarvis, hand it to Android's installer.
  Future<void> install() async {
    final r = release;
    if (r == null || state == UpdateState.downloading) return;
    if (r.shaUrl == null) return _fail('This release has no checksum, so it is not installed from here.');
    state = UpdateState.downloading;
    progress = 0;
    problem = '';
    notifyListeners();
    try {
      // 1. the APK into the cache, a fresh file each time
      final folder = Directory('${Directory.systemTemp.path}/jarvis-update')..createSync(recursive: true);
      final file = File('${folder.path}/jarvis-${r.version}.apk');
      if (file.existsSync()) file.deleteSync();
      await download(r.apkUrl, file, (p) {
        progress = p;
        notifyListeners();
      });
      // 2. the checksum: a broken or swapped download is never handed to the installer
      final expected = (await fetchText(r.shaUrl!)).trim().split(RegExp(r'\s+')).first.toLowerCase();
      final actual = sha256.convert(await file.readAsBytes()).toString();
      if (expected != actual) {
        file.deleteSync();
        return _fail("The download didn't match its checksum, so it wasn't installed.");
      }
      // F516: an update signed with another key is refused by Android ("conflicts with an existing package"):
      // said here, with what to do, instead of Android's bare refusal
      if (!await sameSigner(file.path)) return _fail(newKey);
      // 3. kept in Download/Jarvis (so it can be installed again by hand), then Android's installer
      final uri = await saveToDownloads(file.path, 'Jarvis-${r.version}.apk', apkMime);
      final answer = await installApk(uri);
      if (answer == 'permission') {
        // Android's "Install unknown apps" screen is open: allow Jarvis, come back, tap Update again
        state = UpdateState.needsPermission;
      } else {
        state = UpdateState.installing;
      }
      notifyListeners();
    } catch (error) {
      _fail('The update could not be downloaded ($error).');
    }
  }

  /// Option 2, the fallback: the browser downloads it from GitHub; the steps sheet says the rest.
  Future<void> fromGitHub(BuildContext context) async {
    final r = release;
    final url = r?.apkUrl ?? '$latestUrl/download/$apkName';
    try {
      await openUrl(url);
    } catch (_) {
      // no browser answered: the steps still show the address
    }
    if (context.mounted) await showInstallSteps(context, url);
  }

  /// "Later": the card goes until the app starts again (the next start asks again).
  void putOff() {
    later = true;
    notifyListeners();
  }

  void _fail(String why) {
    state = UpdateState.failed;
    problem = why;
    notifyListeners();
  }
}

/// Why a check failed, in a few plain words (the whole error goes to the phone's log).
String reason(Object error) {
  final text = '$error';
  if (error is HandshakeException || text.contains('CERTIFICATE')) return 'its secure connection was refused';
  if (error is SocketException) return 'no connection (check the internet)';
  if (text.contains('answered 403') || text.contains('answered 429')) return 'it limits checks; try again in an hour';
  if (text.contains('TimeoutException')) return "it didn't answer in time";
  if (error is FormatException) return 'its answer could not be read';
  return text.length > 80 ? '${text.substring(0, 80)}…' : text;
}

/// The app's one [AppUpdates].
final appUpdates = AppUpdates();

// ---------- the network ----------

HttpClient _client() => HttpClient()
  ..connectionTimeout = const Duration(seconds: 10)
  ..userAgent = 'jarvis-phone-app'; // GitHub asks every client for a User-Agent; a generic one, nothing personal

/// The newest release, in the shape of GitHub's API answer (so [releaseFrom] reads both): its tag from where
/// `releases/latest` redirects, its files at their fixed addresses.
Future<Map<String, dynamic>> _fetchLatest() async {
  final client = _client();
  try {
    final request = await client.getUrl(Uri.parse(latestUrl));
    request.followRedirects = false; // the redirect itself is the answer
    final response = await request.close().timeout(const Duration(seconds: 15));
    await response.drain<void>();
    return latestFromRedirect(response.statusCode, response.headers.value(HttpHeaders.locationHeader) ?? '');
  } finally {
    client.close();
  }
}

/// `releases/latest`'s answer ([status], and where it redirects) as GitHub's API would give it; HttpException when it
/// didn't redirect to a release (no release yet, or GitHub refused).
Map<String, dynamic> latestFromRedirect(int status, String where) {
  final tag = where.contains('/releases/tag/') ? Uri.parse(where).pathSegments.last : '';
  if (status < 300 || status > 399 || tag.isEmpty) {
    throw HttpException('GitHub answered $status${where.isEmpty ? '' : ' to $where'}');
  }
  final files = '$project/releases/download/$tag';
  return {
    'tag_name': tag,
    'html_url': where,
    'assets': [
      {'name': apkName, 'browser_download_url': '$files/$apkName'},
      {'name': '$apkName.sha256', 'browser_download_url': '$files/$apkName.sha256'},
    ],
  };
}

Future<String> _fetchText(String url) async {
  final client = _client();
  try {
    final request = await client.getUrl(Uri.parse(url));
    final response = await request.close().timeout(const Duration(seconds: 15));
    if (response.statusCode != 200) throw HttpException('GitHub answered ${response.statusCode}');
    return await response.transform(utf8.decoder).join();
  } finally {
    client.close();
  }
}

/// Download [url] (GitHub's link redirects to its file server; HttpClient follows it) into [target].
Future<void> _download(String url, File target, void Function(double) onProgress) async {
  final client = _client();
  try {
    final response = await (await client.getUrl(Uri.parse(url))).close();
    if (response.statusCode != 200) throw HttpException('GitHub answered ${response.statusCode}');
    final total = response.contentLength;
    var got = 0;
    final sink = target.openWrite();
    await for (final chunk in response) {
      sink.add(chunk);
      got += chunk.length;
      if (total > 0) onProgress(got / total);
    }
    await sink.close();
  } finally {
    client.close();
  }
}

// ---------- what you see ----------

/// Home's card while an update is ready, in ApprovalSlip's shape with the accent instead of the amber: what is new,
/// a Changelog button (D296: that release's notes), then Later and Update; a progress line while it downloads; what
/// went wrong, Try again and From GitHub after a failure.
class UpdateSlip extends StatelessWidget {
  const UpdateSlip({super.key, this.updates});
  final AppUpdates? updates; // tests give their own; the app uses [appUpdates]

  @override
  Widget build(BuildContext context) {
    final u = updates ?? appUpdates;
    return ListenableBuilder(listenable: u, builder: (context, _) {
      final r = u.release;
      if (r == null || u.later || u.state == UpdateState.none) return const SizedBox.shrink();
      final look = Look.of(context);
      final (title, body) = switch (u.state) {
        UpdateState.downloading => ('Downloading ${r.version}', 'Keep the app open; it takes a moment.'),
        UpdateState.installing => ('Installing ${r.version}', 'Android asks you to confirm. Your pairing stays.'),
        UpdateState.needsPermission => ('Allow installs from Jarvis',
            'Turn on "Allow from this source" on the screen Android opened, come back, and tap Update again.'),
        UpdateState.failed => ('Update ${r.version} didn\'t install', u.problem),
        _ => ('Update ${r.version} is ready', 'You have $appVersionShown. It installs over this app; your pairing and '
            'settings stay.'),
      };
      return Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: Surface(
          kind: Kind.card,
          padding: EdgeInsets.zero,
          child: Container(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
            decoration: BoxDecoration(
              color: look.mintSoft,
              borderRadius: BorderRadius.circular(rCard),
              border: Border(left: BorderSide(color: look.accent, width: 4)),
            ),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Icon(AppIcons.download, size: 15, color: look.accent),
                const SizedBox(width: 6),
                Text('App update', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: look.accent)),
              ]),
              const SizedBox(height: 7),
              Text(title, style: TextStyle(fontSize: 16.5, fontWeight: FontWeight.w600, height: 1.35, color: look.ink)),
              const SizedBox(height: 4),
              Text(body, style: TextStyle(fontSize: 13.5, height: 1.4, color: look.ink2)),
              if (u.state == UpdateState.downloading) ...[
                const SizedBox(height: 12),
                ClipRRect(borderRadius: BorderRadius.circular(4), child: LinearProgressIndicator(
                    value: u.progress > 0 ? u.progress : null, minHeight: 6, color: look.accent,
                    backgroundColor: look.cream3)),
              ] else ...[
                const SizedBox(height: 13),
                // D296: what this update changes, before you install it
                PressButton(label: 'Changelog', icon: AppIcons.notes, height: 40, onTap: () => showChangelog(context,
                    title: "What's new in ${r.version}", load: u.whatsNew, failed: "Couldn't load the changelog from GitHub")),
                const SizedBox(height: 10),
                Row(children: [
                  if (u.state == UpdateState.failed)
                    Expanded(child: PressButton(label: 'From GitHub', height: 44, onTap: () => u.fromGitHub(context)))
                  else
                    Expanded(child: PressButton(label: 'Later', height: 44, onTap: u.putOff)),
                  const SizedBox(width: 10),
                  Expanded(child: PressButton(label: u.state == UpdateState.failed ? 'Try again' : 'Update',
                      icon: AppIcons.download, own: true, height: 44, onTap: u.install)),
                ]),
              ],
            ]),
          ),
        ),
      );
    });
  }
}

/// The version as shown ("0.1.40", or "a development build").
String get appVersionShown => appVersion.isEmpty ? 'a development build' : appVersion;

/// The Updates section's first group: this app's version, a Check for updates key with what it found, and the
/// Changelog of the version you have (D296).
class UpdateRow extends StatelessWidget {
  const UpdateRow({super.key, this.updates});
  final AppUpdates? updates;

  @override
  Widget build(BuildContext context) {
    final u = updates ?? appUpdates;
    final look = Look.of(context);
    return ListenableBuilder(listenable: u, builder: (context, _) => Group('This app', [
          ReadOnlyRow(label: 'Version', value: appVersionShown, why: 'Updates come from GitHub; Android asks first'),
          PressButton(label: u.checking ? 'Checking…' : 'Check for updates', icon: AppIcons.refresh, height: 44,
              busy: u.checking, onTap: () => u.check(force: true)),
          const SizedBox(height: 8),
          // D296: what changed in the version you have (and before), from the copy inside the app
          PressButton(label: 'Changelog', icon: AppIcons.notes, height: 44, onTap: () => showChangelog(context,
              title: 'Changelog', load: u.installedNotes, mine: u.version)),
          if (u.said.isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 8),
                child: Text(u.said, style: TextStyle(fontSize: 13, color: look.ink2))),
        ]));
  }
}

/// Settings › App › Updates (the owner, 12-08: updates are a section of their own, not part of PC and phone): the
/// version and Check for updates, then the same card as Home's while one is ready, so it can be installed from here.
class UpdatesSection extends StatelessWidget {
  const UpdatesSection({super.key, this.updates});
  final AppUpdates? updates;

  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        UpdateRow(updates: updates),
        const SizedBox(height: 12),
        UpdateSlip(updates: updates),
      ]);
}

/// The Updates section's line in the Settings list: the version, and whether a newer one is ready.
String updatesSummary([AppUpdates? updates]) {
  final u = updates ?? appUpdates;
  final ready = u.release == null ? 'up to date' : '${u.release!.version} is ready';
  return appVersion.isEmpty ? 'Development build' : 'Version $appVersion · $ready';
}

/// Option 2's steps, under the browser that is downloading the APK.
Future<void> showInstallSteps(BuildContext context, String url) => showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (sheet) {
        final look = Look.of(sheet);
        final steps = [
          'Your browser is downloading $apkName from GitHub.',
          'Open it from the download notification, or from Files › Downloads.',
          'If Android asks, allow your browser to install apps.',
          'Tap Update. Your pairing and settings stay.',
        ];
        return SafeArea(child: Padding(
          padding: const EdgeInsets.all(10),
          child: Surface(kind: Kind.popup, padding: const EdgeInsets.fromLTRB(20, 18, 20, 20), child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Install the update', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: look.ink)),
              const SizedBox(height: 12),
              for (final (n, step) in steps.indexed) Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  SizedBox(width: 24, child: Text('${n + 1}.', style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700,
                      color: look.accent))),
                  Expanded(child: Text(step, style: TextStyle(fontSize: 14.5, height: 1.4, color: look.ink))),
                ]),
              ),
              const SizedBox(height: 4),
              SelectableText(url, style: TextStyle(fontSize: 12, color: look.ink3)),
              const SizedBox(height: 14),
              PressButton(label: 'Done', height: 44, onTap: () => Navigator.of(sheet).pop()),
            ],
          )),
        ));
      },
    );

/// The inbox under the bell (v1.32, D179): what happened while the app was closed, instead of push notifications
/// (those would need a second app, ntfy, on the phone: the owner's choice).
///
///   final inbox = Inbox(fetch: () => link.post('inbox', {'after': 0}));
///   await inbox.load();          // on every connect: the bell counts what is new since you last looked
///   inbox.arrived(item, seen: inFront);   // an "inbox" message from the PC while connected
///   showInboxSheet(context, inbox, jarvis, answer);   // the bell: questions first, then the items; all seen
///
/// The PC keeps the last 50 items, titles only ("Reminder", "Task finished", "Jarvis needs your yes"), except that a
/// question also carries what Jarvis asked (`detail`, D207). The phone keeps the id of the newest one you have seen
/// (secure storage, "inbox_seen"), so a restart doesn't show them again.
///
/// The sheet (D207): a question still waiting sits on top as an approval slip; the rest is grouped by day ("Today",
/// "Yesterday", "Thursday", "10 Nov"); items of the same kind on the same day fold into one row with a count and
/// the time span ("Jarvis needs your yes · 13:00 – 17:45 · 4×"), which opens to each one; every kind has its own
/// tinted icon (icons.dart kindTint / kindIcon).
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:material_ui/material_ui.dart';

import 'chat.dart' show chatDay;
import 'icons.dart';
import 'pages.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

const _storage = FlutterSecureStorage();
const _seenKey = 'inbox_seen';

/// The PC's recent items and how many you haven't seen. Notifies when either changes (the bell redraws).
class Inbox extends ChangeNotifier {
  Inbox({required this.fetch});
  final Future<dynamic> Function() fetch; // the `inbox` command (all 50: the sheet lists the recent ones)

  List<Map<String, dynamic>> items = []; // newest first
  int _seen = 0; // the newest id you have seen

  /// How many items came after the last one you saw.
  int get unseen => items.where((i) => (i['id'] as num) > _seen).length;

  /// Ask the PC (a failure keeps what was shown). The very first time, what is already there counts as seen: a
  /// new phone should not open on a pile of old reminders.
  Future<void> load() async {
    try {
      final found = await fetch();
      if (found is! List) return;
      items = [for (final i in found.reversed) Map<String, dynamic>.from(i as Map)];
      final stored = await _storage.read(key: _seenKey);
      _seen = int.tryParse(stored ?? '') ?? -1;
      if (_seen < 0) await markSeen(notify: false);
      notifyListeners();
    } catch (_) {
      // offline or refused: the bell keeps its count
    }
  }

  /// One item the PC sent live (an "inbox" message). [seen]: the app was in front, so you saw it come (a note
  /// bubble showed it); in the background it adds to the bell's count. The same item twice is kept once.
  void arrived(Map<String, dynamic> item, {required bool seen}) {
    if (items.any((i) => i['id'] == item['id'])) return;
    items.insert(0, item);
    if (items.length > 50) items.removeLast(); // as many as the PC keeps
    if (seen && (item['id'] as num) > _seen) {
      _seen = item['id'] as int;
      _storage.write(key: _seenKey, value: '$_seen');
    }
    notifyListeners();
  }

  /// Everything listed is seen now (the sheet was opened).
  Future<void> markSeen({bool notify = true}) async {
    _seen = items.isEmpty ? (_seen < 0 ? 0 : _seen) : items.first['id'] as int;
    await _storage.write(key: _seenKey, value: '$_seen');
    if (notify) notifyListeners();
  }
}

// ---------- grouping ----------

/// One row of the sheet: every item of one kind on one day (newest first); one item, or several folded together.
class InboxRow {
  InboxRow(this.kind, this.title, this.items);
  final String kind, title;
  final List<Map<String, dynamic>> items;
}

/// The items (newest first) grouped by day label, newest day first; inside a day, one row per kind, in the order
/// each kind first appears.
List<(String, List<InboxRow>)> inboxDays(List<Map<String, dynamic>> items, DateTime now) {
  final days = <String, Map<String, InboxRow>>{}; // insertion order = newest first
  for (final item in items) {
    final at = DateTime.fromMillisecondsSinceEpoch((((item['at'] as num?) ?? 0) * 1000).round());
    final rows = days.putIfAbsent(chatDay(at, now), () => {});
    final kind = '${item['kind']}';
    rows.putIfAbsent(kind, () => InboxRow(kind, '${item['title']}', [])).items.add(item);
  }
  return [for (final MapEntry(key: day, value: rows) in days.entries) (day, rows.values.toList())];
}

/// Open the inbox over the page; everything in it counts as seen once it is open.
Future<void> showInboxSheet(BuildContext context, Inbox inbox, JarvisState jarvis,
    Future<void> Function(Question q, bool yes) onAnswer) async {
  final fresh = inbox.unseen; // said in the header ("3 new"), before opening marks them seen
  final shown = showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => InboxSheet(inbox: inbox, jarvis: jarvis, onAnswer: onAnswer, fresh: fresh),
  );
  await inbox.markSeen();
  return shown;
}

/// The inbox sheet: "Inbox" and how many are new, questions waiting (approval slips), then the items by day.
class InboxSheet extends StatelessWidget {
  const InboxSheet({super.key, required this.inbox, required this.jarvis, required this.onAnswer, this.fresh,
      this.now = DateTime.now});
  final Inbox inbox;
  final JarvisState jarvis;
  final Future<void> Function(Question q, bool yes) onAnswer;
  final int? fresh; // how many were new when the sheet opened (null: count them now)
  final DateTime Function() now; // the clock the day headings read (a fixed one in the tests)

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return SafeArea(child: Padding(
      padding: const EdgeInsets.fromLTRB(10, 0, 10, 10),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.78),
        child: Surface(
          kind: Kind.popup,
          dots: true,
          // F250 (owner, 11-30): the list's own edges were the cards' edges, so it cut their shadows off in a
          // straight line at both sides; the side margin is now inside the list. Its top and bottom stay a little
          // inside the sheet, so a card scrolling out is cut by the list's plain straight edge before it reaches
          // the sheet's round corners (F252: a rounded clip here cost about 4 ms a frame on the phone)
          padding: const EdgeInsets.fromLTRB(0, 10, 0, 12),
          child: ListenableBuilder(
            listenable: Listenable.merge([jarvis, inbox]),
            builder: (context, _) {
              final count = fresh ?? inbox.unseen;
              final days = inboxDays(inbox.items, now());
              return ListView(shrinkWrap: true, padding: const EdgeInsets.symmetric(horizontal: 16), children: [
                // the grab handle: it says the sheet can be pulled down
                Center(child: Container(width: 38, height: 4, decoration: BoxDecoration(
                    color: look.ink3.withValues(alpha: 0.35), borderRadius: BorderRadius.circular(2)))),
                const SizedBox(height: 10),
                Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
                  Expanded(child: Text('Inbox', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700,
                      letterSpacing: -0.3, color: look.ink))),
                  if (count > 0) Text('$count new', style: TextStyle(fontSize: 12.5, color: look.ink3)),
                ]),
                const SizedBox(height: 12),
                for (final q in jarvis.questions) ...[
                  ApprovalSlip(q, onAnswer: onAnswer),
                  const SizedBox(height: 10),
                ],
                if (inbox.items.isEmpty && jarvis.questions.isEmpty)
                  Padding(padding: const EdgeInsets.symmetric(vertical: 18), child: Text(
                      'Nothing new. Reminders, finished tasks and questions from while the app was closed show here.',
                      style: TextStyle(fontSize: 13, color: look.ink3))),
                for (final (day, rows) in days) ...[
                  Padding(padding: const EdgeInsets.fromLTRB(4, 8, 4, 8), child: Text(day,
                      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: look.ink2))),
                  Surface(
                    kind: Kind.card,
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 2),
                    child: Column(children: [
                      for (final (i, row) in rows.indexed) ...[
                        if (i > 0) Divider(height: 1, color: look.line),
                        _Row(row),
                      ],
                    ]),
                  ),
                ],
              ]);
            },
          ),
        ),
      ),
    ));
  }
}

/// One row: the kind's tinted round icon, then what happened. One item: its words (a question's own words) and its
/// time. Several: the title, the time span and the count; a tap opens it to each item's words and time.
class _Row extends StatefulWidget {
  const _Row(this.row);
  final InboxRow row;

  @override
  State<_Row> createState() => _RowState();
}

class _RowState extends State<_Row> {
  bool _open = false;

  /// What one item says: a question's own words when it has them, else its title.
  static String _words(Map<String, dynamic> item) {
    final detail = '${item['detail'] ?? ''}'.trim();
    return detail.isNotEmpty ? detail : '${item['title']}';
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final items = widget.row.items, first = items.first; // newest first
    final many = items.length > 1;
    final tabular = TextStyle(fontSize: 11.5, color: look.ink3, fontFeatures: const [FontFeature.tabularFigures()]);
    final when = many ? '${clock(items.last['at'] as num?)} – ${clock(first['at'] as num?)}' : clock(first['at'] as num?);
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: many ? () => setState(() => _open = !_open) : null,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            tintTile(kindIcon(first), kindTint(first, look), size: 30, round: true),
            const SizedBox(width: 11),
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(many ? widget.row.title : _words(first),
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w500, height: 1.3, color: look.ink)),
              const SizedBox(height: 2),
              Text(when, style: tabular),
            ])),
            if (many) ...[
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(color: look.line, borderRadius: BorderRadius.circular(99)),
                child: Text('${items.length}×', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700,
                    color: look.ink2)),
              ),
            ],
          ]),
          // opened: each item, oldest first, with its time
          if (many && _open)
            for (final item in items.reversed)
              Padding(
                padding: const EdgeInsets.only(left: 41, top: 8),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  SizedBox(width: 44, child: Text(clock(item['at'] as num?), style: tabular)),
                  Expanded(child: Text(_words(item), style: TextStyle(fontSize: 13, height: 1.35, color: look.ink2))),
                ]),
              ),
        ]),
      ),
    );
  }
}

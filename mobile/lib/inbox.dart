/// The inbox under the bell (v1.32, D179): what happened while the app was closed, instead of push notifications
/// (those would need a second app, ntfy, on the phone: the owner's choice).
///
///   final inbox = Inbox(fetch: () => link.post('inbox', {'after': 0}));
///   await inbox.load();          // on every connect: the bell counts what is new since you last looked
///   inbox.arrived(item, seen: inFront);   // an "inbox" message from the PC while connected
///   showInboxSheet(context, inbox, jarvis, answer);   // the bell: questions first, then the items; all seen
///
/// The PC keeps the last 50 items, titles only ("Reminder", "Task finished", "Jarvis needs your yes"). The phone
/// keeps the id of the newest one you have seen (secure storage, "inbox_seen"), so a restart doesn't show them again.
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:material_ui/material_ui.dart';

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

/// Open the inbox over the page; everything in it counts as seen once it is open.
Future<void> showInboxSheet(BuildContext context, Inbox inbox, JarvisState jarvis,
    Future<void> Function(Question q, bool yes) onAnswer) async {
  final shown = showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => InboxSheet(inbox: inbox, jarvis: jarvis, onAnswer: onAnswer),
  );
  await inbox.markSeen();
  return shown;
}

/// Questions waiting (with No / fingerprint Yes), then the items, newest first, each with its time.
class InboxSheet extends StatelessWidget {
  const InboxSheet({super.key, required this.inbox, required this.jarvis, required this.onAnswer});
  final Inbox inbox;
  final JarvisState jarvis;
  final Future<void> Function(Question q, bool yes) onAnswer;

  /// The icon for an item's kind.
  static IconData _icon(String kind) => switch (kind) {
        'timer' => Icons.alarm_rounded,
        'task' => Icons.task_alt_rounded,
        'confirm' => Icons.help_outline_rounded,
        'phone_pairing' => Icons.phonelink_lock_rounded,
        _ => Icons.circle_outlined,
      };

  /// "17:45" today, else "24 Nov 17:45".
  static String _when(num seconds) {
    final t = DateTime.fromMillisecondsSinceEpoch((seconds * 1000).round());
    final now = DateTime.now();
    final clock = '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
    if (t.year == now.year && t.month == now.month && t.day == now.day) return clock;
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return '${t.day} ${months[t.month - 1]} $clock';
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return SafeArea(child: Padding(
      padding: const EdgeInsets.fromLTRB(10, 0, 10, 10),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.75),
        child: Surface(
          kind: Kind.sheet,
          dots: true,
          padding: const EdgeInsets.fromLTRB(18, 12, 18, 12),
          child: ListenableBuilder(
            listenable: Listenable.merge([jarvis, inbox]),
            builder: (context, _) => ListView(shrinkWrap: true, children: [
              Text('Inbox', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: look.ink)),
              const SizedBox(height: 10),
              for (final q in jarvis.questions) ...[
                QuestionCard(q, onAnswer: onAnswer),
                const SizedBox(height: 10),
              ],
              if (inbox.items.isEmpty && jarvis.questions.isEmpty)
                Padding(padding: const EdgeInsets.symmetric(vertical: 18), child: Text(
                    'Nothing new. Reminders, finished tasks and questions from while the app was closed show here.',
                    style: TextStyle(fontSize: 13, color: look.ink3))),
              for (final item in inbox.items)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 9),
                  child: Row(children: [
                    Icon(_icon('${item['kind']}'), size: 20, color: look.ink2),
                    const SizedBox(width: 12),
                    Expanded(child: Text('${item['title']}', style: TextStyle(fontSize: 14.5, color: look.ink))),
                    Text(_when(item['at'] as num? ?? 0), style: monoStyle(look, size: 11, colour: look.ink3)),
                  ]),
                ),
            ]),
          ),
        ),
      ),
    ));
  }
}

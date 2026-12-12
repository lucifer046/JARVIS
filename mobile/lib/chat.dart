/// The Chat page (D207; split out of pages.dart): the conversation and the one place to type.
///
///   ChatPage(jarvis: jarvis, onReload: loadHistory, text: text, focus: focus, status: jarvis.status,
///            online: online, talking: talking, onSend: send, onStop: stop, onRetry: ask)   // home.dart
///
/// Your words sit on dark raised bubbles on the right (the look's strong colour in dark looks), Jarvis's replies on
/// cards on the left with today's small reactor beside them. A divider per day ("Today", "Yesterday", "Thursday",
/// "10 Nov") replaces a time label on every bubble; a button press (a turn whose text is an action's name, e.g.
/// `media.control`) is one small centred line in plain words, never its name; a failed reply offers Try again.
/// Pull down to reload, hold a bubble to copy, "Latest" jumps back down; only the bubbles on screen are built (F151).
library;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'icons.dart';
import 'orb.dart';
import 'pages.dart' show clock;
import 'picture.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

// ---------- words ----------

const _weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/// The divider for a day: "Today", "Yesterday", the weekday within the last 6 days, else "10 Nov" ("10 Nov 2025"
/// in another year). Also the inbox's day headings (inbox.dart).
String chatDay(DateTime day, DateTime now) {
  final d = DateTime(day.year, day.month, day.day), today = DateTime(now.year, now.month, now.day);
  final back = today.difference(d).inDays;
  if (back == 0) return 'Today';
  if (back == 1) return 'Yesterday';
  if (back > 1 && back < 7) return _weekdays[d.weekday - 1];
  return '${d.day} ${_months[d.month - 1]}${d.year == now.year ? '' : ' ${d.year}'}';
}

// an action's name ("media.control"): lower-case words joined by one dot, nothing else (your words never match)
final _actionName = RegExp(r'^[a-z_]+\.[a-z_]+$');

/// A turn that was a button press, in plain words ("Music control"), or null when the turn is your own words.
String? actionLine(Map<String, dynamic> turn) {
  final text = '${turn['text'] ?? ''}'.trim();
  if (!_actionName.hasMatch(text)) return null;
  const words = {'media.control': 'Music control', 'volume.mute': 'Sound muted', 'mic.mute': 'Mic muted',
    'session.lock': 'Locked the PC', 'session.no_lock': 'No-lock'};
  if (words[text] case final known?) return named(known); // "Locked the Mac" on a Mac
  final title = '${turn['title'] ?? ''}'.trim();
  return title.isNotEmpty ? title : 'Done';
}

// ---------- the page ----------

enum _Kind { you, jarvis, action, day, picture }

/// One row of the chat. [retry]: the words to send again when this is a failed reply.
typedef _Line = ({_Kind kind, String text, bool spoken, String when, Picture? picture, String? retry});

/// The conversation: the PC's recent turns (history), then the turn happening now, and the composer under them.
class ChatPage extends StatefulWidget {
  const ChatPage({super.key, required this.jarvis, required this.onReload, required this.text, required this.focus,
      required this.status, required this.online, required this.talking, required this.onSend, required this.onStop,
      required this.onRetry, this.now = DateTime.now});
  final JarvisState jarvis;
  final Future<void> Function() onReload;
  final TextEditingController text; // home.dart's: it sends, and the quick buttons share the same ask path
  final FocusNode focus; // home.dart focuses it: a second tap on Chat, or a call holding the mic (F220)
  final ValueListenable<String> status; // Jarvis's state: Stop instead of Send while busy
  final bool online;
  final ValueListenable<bool> talking; // the mic is open: the box waits
  final VoidCallback onSend, onStop;
  final Future<void> Function(String words) onRetry; // Try again: the same words asked again
  final DateTime Function() now; // the clock the day dividers read (a fixed one in the tests)

  @override
  State<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends State<ChatPage> {
  final _scroll = ScrollController();
  final _away = ValueNotifier<bool>(false); // scrolled up from the newest: show "Latest"
  double _pull = 0; // how far you have pulled past the top
  bool _reloading = false;

  @override
  void initState() {
    super.initState();
    // the list is reversed: offset 0 is the newest message at the bottom
    _scroll.addListener(() => _away.value = _scroll.offset > 400);
  }

  @override
  void dispose() {
    _scroll.dispose();
    _away.dispose();
    super.dispose();
  }

  /// The rows to show, newest first (the list is reversed): each turn's words (or its action line) and reply,
  /// screenshots among them by time, a divider where the day changes, then the turn going on now.
  List<_Line> _lines() {
    final jarvis = widget.jarvis;
    final timed = <(double, _Line)>[];
    for (final t in jarvis.turns) {
      final text = '${t['text'] ?? ''}', reply = '${t['reply'] ?? ''}';
      final at = ((t['at'] as num?) ?? 0).toDouble();
      final when = clock(at);
      final action = actionLine(t);
      final failed = t['status'] == 'failed';
      if (action != null) {
        timed.add((at, (kind: _Kind.action, text: action, spoken: false, when: when, picture: null, retry: null)));
      } else if (text.isNotEmpty) {
        timed.add((at, (kind: _Kind.you, text: text, spoken: t['kind'] == 'voice', when: when, picture: null,
            retry: null)));
      }
      // an action's reply ("Playing.") is said by its line already; a failed one still shows, with Try again
      if (reply.isNotEmpty && (action == null || failed)) {
        timed.add((at, (kind: _Kind.jarvis, text: reply, spoken: false, when: when, picture: null,
            retry: failed && action == null && text.isNotEmpty ? text : null)));
      }
    }
    final lastAt = timed.isEmpty ? 0.0 : timed.last.$1;
    final newer = <_Line>[]; // pictures after the last finished turn: they belong to the turn now
    for (final p in jarvis.pictures) {
      final line = (kind: _Kind.picture, text: p.caption, spoken: false, when: clock(p.at), picture: p, retry: null);
      p.at > lastAt ? newer.add(line) : timed.add((p.at, line));
    }
    timed.sort((a, b) => a.$1.compareTo(b.$1)); // stable: a turn's words stay before its reply
    // a divider before the first row of each day
    final now = widget.now();
    final lines = <_Line>[];
    String? shownDay;
    for (final (at, line) in timed) {
      final day = chatDay(DateTime.fromMillisecondsSinceEpoch((at * 1000).round()), now);
      if (day != shownDay) {
        lines.add((kind: _Kind.day, text: day, spoken: false, when: '', picture: null, retry: null));
        shownDay = day;
      }
      lines.add(line);
    }
    // the turn now, until it is finished and arrives in the history
    final last = jarvis.turns.isEmpty ? null : jarvis.turns.last['text'];
    if (jarvis.heard.isNotEmpty && jarvis.heard != last) {
      if (shownDay != 'Today') {
        lines.add((kind: _Kind.day, text: 'Today', spoken: false, when: '', picture: null, retry: null));
      }
      lines.add((kind: _Kind.you, text: jarvis.heard, spoken: jarvis.spoken, when: 'now', picture: null, retry: null));
      if (jarvis.reply.isNotEmpty) {
        lines.add((kind: _Kind.jarvis, text: jarvis.reply, spoken: false, when: 'now', picture: null, retry: null));
      }
    }
    return [...lines, ...newer].reversed.toList();
  }

  /// Pulled far enough past the top and let go: reload the history from the PC.
  bool _scrolled(ScrollNotification n) {
    // reversed list: the top (oldest) is the end of the scroll extent, so pulling down there overscrolls past it
    if (n is OverscrollNotification && n.metrics.extentAfter == 0 && n.overscroll > 0) _pull += n.overscroll;
    if (n is ScrollEndNotification) {
      if (_pull > 70 && !_reloading) _reload();
      _pull = 0;
    }
    return false;
  }

  Future<void> _reload() async {
    HapticFeedback.selectionClick();
    setState(() => _reloading = true);
    await widget.onReload();
    if (mounted) setState(() => _reloading = false);
  }

  void _latest() => MediaQuery.disableAnimationsOf(context)
      ? _scroll.jumpTo(0)
      : _scroll.animateTo(0, duration: mid, curve: slide);

  /// One row: a divider, an action line, a picture or a bubble.
  Widget _row(_Line line) => switch (line.kind) {
        _Kind.day => _Divider(line.text),
        _Kind.action => _ActionLine(line),
        _Kind.picture => PictureBubble(line.picture!),
        _ => _Bubble(line, onRetry: widget.onRetry),
      };

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (_reloading)
        Padding(padding: const EdgeInsets.only(top: 10), child: Text('Reloading…', textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12, color: look.ink3))),
      Expanded(child: ListenableBuilder(listenable: widget.jarvis, builder: (context, _) {
        final lines = _lines();
        if (lines.isEmpty) {
          return Center(child: Text('Nothing said yet. Talk, or type below.', style: TextStyle(color: look.ink2)));
        }
        return Stack(children: [
          NotificationListener<ScrollNotification>(
            onNotification: _scrolled,
            child: ListView.builder(
              controller: _scroll,
              reverse: true, // newest at the bottom, and the list starts there
              // always scrollable, so a short chat can still be pulled down to reload
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
              itemCount: lines.length,
              itemBuilder: (context, i) => Padding(padding: const EdgeInsets.only(top: 10), child: _row(lines[i])),
            ),
          ),
          // "Latest": back to the newest message after scrolling up
          Positioned(right: 14, bottom: 14, child: ValueListenableBuilder<bool>(
            valueListenable: _away,
            builder: (context, away, _) => IgnorePointer(ignoring: !away, child: AnimatedOpacity(
              opacity: away ? 1 : 0,
              duration: motion(context, fast),
              child: PressButton(label: 'Latest', icon: AppIcons.down, height: 40, onTap: _latest),
            )),
          )),
        ]);
      })),
      _Composer(text: widget.text, focus: widget.focus, status: widget.status, online: widget.online,
          talking: widget.talking, onSend: widget.onSend, onStop: widget.onStop),
    ]);
  }
}

// ---------- rows ----------

/// "Yesterday", centred between two hairlines.
class _Divider extends StatelessWidget {
  const _Divider(this.day);
  final String day;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final rule = Expanded(child: Container(height: 1, color: look.line));
    return Padding(padding: const EdgeInsets.symmetric(vertical: 2), child: Row(children: [
      rule,
      Padding(padding: const EdgeInsets.symmetric(horizontal: 10), child: Text(day,
          style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: look.ink3))),
      rule,
    ]));
  }
}

/// A button press: one small centred line ("Music control · 14:53") on a faint pill.
class _ActionLine extends StatelessWidget {
  const _ActionLine(this.line);
  final _Line line;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Center(child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 4),
      decoration: BoxDecoration(color: look.line, borderRadius: BorderRadius.circular(99)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(line.text == 'Music control' ? AppIcons.play : AppIcons.check, size: 13, color: look.ink2),
        const SizedBox(width: 6),
        Flexible(child: Text('${line.text} · ${line.when}', overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 11.5, color: look.ink2, fontFeatures: const [FontFeature.tabularFigures()]))),
      ]),
    ));
  }
}

/// One bubble: yours on the right on a dark raised key (the strong colour in dark looks), Jarvis's on the left on a
/// card with the small reactor; a failed reply gets a coral edge and Try again. Hold to copy.
class _Bubble extends StatelessWidget {
  const _Bubble(this.line, {required this.onRetry});
  final _Line line;
  final Future<void> Function(String) onRetry;

  /// Copy the bubble's text, with a buzz and a short note bubble.
  void _copy(BuildContext context) {
    Clipboard.setData(ClipboardData(text: line.text));
    HapticFeedback.mediumImpact();
    showBubble(context, 'Copied');
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final mine = line.kind == _Kind.you;
    final ink = mine ? (look.dark ? look.strongInk : look.onChoc) : look.ink;
    final meta = mine ? (look.dark ? look.strongInk2 : look.onChoc2) : look.ink3;
    final tabular = const [FontFeature.tabularFigures()];
    final body = Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Text(line.text, style: TextStyle(fontSize: 14.5, height: 1.4, color: ink)),
      const SizedBox(height: 4),
      if (mine)
        Row(mainAxisSize: MainAxisSize.min, children: [
          if (line.spoken) ...[Icon(AppIcons.mic, size: 12, color: meta), const SizedBox(width: 4)],
          Text(line.when, style: TextStyle(fontSize: 10.5, color: meta, fontFeatures: tabular)),
        ])
      else if (line.retry != null)
        GestureDetector(
          onTap: () => onRetry(line.retry!),
          behavior: HitTestBehavior.opaque,
          child: Padding(padding: const EdgeInsets.only(top: 2), child: Row(mainAxisSize: MainAxisSize.min, children: [
            Icon(AppIcons.retry, size: 13, color: look.coral),
            const SizedBox(width: 5),
            Text('Try again', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: look.coral)),
          ])),
        )
      else
        Text(line.when, style: TextStyle(fontSize: 10.5, color: meta, fontFeatures: tabular)),
    ]);
    final bubble = GestureDetector(
      onLongPress: () => _copy(context),
      child: Surface(
        kind: mine ? (look.dark ? Kind.strong : Kind.choc) : Kind.card,
        radius: 18,
        padding: const EdgeInsets.fromLTRB(13, 9, 13, 8),
        // a failed reply: a coral edge down its left side
        child: line.retry == null ? body : Container(
          padding: const EdgeInsets.only(left: 10),
          decoration: BoxDecoration(border: Border(left: BorderSide(color: look.coral, width: 3))),
          child: body,
        ),
      ),
    );
    final width = MediaQuery.sizeOf(context).width;
    if (mine) {
      return Align(alignment: Alignment.centerRight,
          child: ConstrainedBox(constraints: BoxConstraints(maxWidth: width * 0.74), child: bubble));
    }
    return Align(alignment: Alignment.centerLeft, child: ConstrainedBox(
      constraints: BoxConstraints(maxWidth: width * 0.82),
      child: Row(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.end, children: [
        // today's reactor, small and still (twenty of them cost nothing: none animates)
        const TickerMode(enabled: false, child: Orb(state: 'idle', size: 22)),
        const SizedBox(width: 7),
        Flexible(child: bubble),
      ]),
    ));
  }
}

// ---------- the composer ----------

/// The box at the bottom of the chat: a sunken pill and a round dark key that sends, or stops Jarvis while it is
/// busy and nothing is typed (D185's rule). Off while the PC is out of reach or the mic is open. Only the key
/// redraws as you type (F151).
class _Composer extends StatelessWidget {
  const _Composer({required this.text, required this.focus, required this.status, required this.online,
      required this.talking, required this.onSend, required this.onStop});
  final TextEditingController text;
  final FocusNode focus;
  final ValueListenable<String> status;
  final bool online;
  final ValueListenable<bool> talking;
  final VoidCallback onSend, onStop;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
      child: Row(children: [
        Expanded(child: Surface(
          kind: Kind.well,
          height: 46,
          radius: 23,
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Center(child: ValueListenableBuilder<bool>(
            valueListenable: talking,
            builder: (context, talking, _) => TextField(
              controller: text,
              focusNode: focus,
              enabled: online && !talking,
              textInputAction: TextInputAction.send,
              onSubmitted: (_) => onSend(),
              style: TextStyle(color: look.ink, fontSize: 15),
              decoration: InputDecoration.collapsed(
                hintText: talking ? 'Listening… let go to send' : named('Ask Jarvis…'),
                hintStyle: TextStyle(color: look.ink3, fontSize: 15),
              ),
            ),
          )),
        )),
        const SizedBox(width: 8),
        ListenableBuilder(
          listenable: Listenable.merge([status, text]),
          builder: (context, _) {
            final stop = const {'thinking', 'working', 'speaking'}.contains(status.value) && text.text.trim().isEmpty;
            return Semantics(
              button: true,
              label: stop ? 'Stop' : 'Send',
              child: GestureDetector(
                onTap: online ? (stop ? onStop : onSend) : null,
                behavior: HitTestBehavior.opaque,
                child: ExcludeSemantics(child: Surface(
                  kind: look.dark ? Kind.strong : Kind.choc,
                  width: 46,
                  height: 46,
                  radius: 23,
                  child: Center(child: Icon(stop ? AppIcons.stop : AppIcons.send, size: 20,
                      color: look.dark ? look.strongInk : look.onChoc)),
                )),
              ),
            );
          },
        ),
      ]),
    );
  }
}

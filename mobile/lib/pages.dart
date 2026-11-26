/// The pages inside the sheet (v1.33, D168): Home and Chat, the question card, the notes, and the menu.
///
/// Home is the web's Home status card for a phone: a greeting, the full reactor, the state, what you said and
/// what Jarvis answered, questions waiting for you, and where the reply plays. Chat is the web's Chat page: your
/// turns in the strong colour, Jarvis's on cards, spoken ones marked; pull down to reload, hold a bubble to copy. They only show what state.dart's
/// JarvisState holds; answering and the talk knob live in home.dart.
library;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'orb.dart';
import 'pc.dart';
import 'picture.dart';
import 'state.dart';
import 'theme.dart';
import 'controls.dart';
import 'home_cards.dart';
import 'widgets.dart';

// ---------- small helpers ----------

const _days = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];
const _months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];

/// "TUE 24 NOV": the date in the readout style.
String shortDate(DateTime d) => '${_days[d.weekday - 1]} ${d.day} ${_months[d.month - 1]}';

/// "Good morning" until noon, "Good afternoon" until 5 pm, then "Good evening" (as the web).
String greeting(DateTime d) => d.hour < 12 ? 'Good morning' : d.hour < 17 ? 'Good afternoon' : 'Good evening';

/// "21:32" for a PC time in seconds.
String clock(num? seconds) {
  if (seconds == null) return '';
  final t = DateTime.fromMillisecondsSinceEpoch((seconds * 1000).round());
  return '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
}

/// A page's title row: a big title and a small monospace note on the right.
class _Heading extends StatelessWidget {
  const _Heading(this.title, this.note);
  final String title, note;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
      Expanded(child: Text(title, overflow: TextOverflow.ellipsis,
          style: TextStyle(fontSize: 21, fontWeight: FontWeight.w700, letterSpacing: -0.4, color: look.ink))),
      Text(note, style: monoStyle(look, size: 11, colour: look.ink2)),
    ]);
  }
}

/// A coloured note inside a page: red for an error (the pairing screen). "PC unreachable" is frame.dart's
/// OfflineBanner (D179).
class Note extends StatelessWidget {
  const Note(this.text, {super.key, this.error = false, this.light = true});
  final String text;
  final bool error, light;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(color: error ? look.redSoft : look.amberSoft, borderRadius: BorderRadius.circular(16)),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Padding(padding: const EdgeInsets.only(top: 5),
            child: Led(colour: error ? look.red : null, off: !light)),
        const SizedBox(width: 10),
        Expanded(child: Text(text, style: TextStyle(fontSize: 13, height: 1.4,
            color: error ? look.red : look.amberInk))),
      ]),
    );
  }
}

// ---------- Home ----------

/// The Home page. It listens to the JarvisState itself, so a change redraws only this page (F151); the reactor
/// listens to the loudness on its own; the Phone / PC / Both switch only to where the reply plays (F152).
class HomePage extends StatelessWidget {
  const HomePage({super.key, required this.jarvis, required this.link, required this.online, required this.sayOn, required this.onSayOn, required this.onAnswer, required this.talking,
      required this.micLevel, this.onAsk});
  final JarvisState jarvis;
  final PcLink link;
  final bool online;
  final ValueListenable<String> sayOn;
  final ValueListenable<bool> talking;
  final void Function(String) onSayOn;
  final Future<void> Function(Question q, bool yes) onAnswer;
  final ValueListenable<double> micLevel;
  final Future<void> Function(String text)? onAsk; // the quick buttons' words, run as if typed (D179)

  @override
  Widget build(BuildContext context) => Column(children: [
        // F174: only the part above the switch scrolls. It used to be one list with the switch at its end, so a long
        // reply pushed the switch down out of sight, and while scrolling it slid across the sheet's rounded bottom
        // corners (the sheet clips with a plain rectangle, F152), poking out past them.
        Expanded(child: Stack(children: [
          _scrolling(),
          // a soft edge where the list meets the switch, instead of a hard cut through a card
          Positioned(left: 0, right: 0, bottom: 0, height: 18, child: IgnorePointer(child: DecoratedBox(
            decoration: BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter,
                colors: [_sheet(context).withValues(alpha: 0), _sheet(context)])),
          ))),
        ])),
        _SayOn(sayOn: sayOn, onSayOn: onSayOn),
      ]);

  /// The sheet's colour under the dots (the middle of its two, as the sheet's tile paints it).
  static Color _sheet(BuildContext context) => Color.lerp(Look.of(context).sheetA, Look.of(context).sheetB, 0.5)!;

  /// Everything above the switch: greeting, reactor, state, a question, the last turn. Scrolls when it is too tall.
  Widget _scrolling() => ListenableBuilder(
      listenable: Listenable.merge([jarvis, talking]),
      builder: (context, _) {
        final look = Look.of(context);
        final now = DateTime.now();
        final mine = talking.value;
        final state = mine ? 'listening' : online ? jarvis.state : 'off';
        final asking = jarvis.questions.isNotEmpty;
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 18, 16, 18),
          children: [
            _Heading('${greeting(now)}${jarvis.userName.isEmpty ? '' : ', ${jarvis.userName}'}', shortDate(now)),
            const SizedBox(height: 14),
            // the reactor: your loudness lights its coils while you talk, Jarvis's voice swells it while it speaks.
            // It shrinks smoothly to make room for a question (F153): drawn at one size and scaled, so its picture
            // is never redrawn for the in-between sizes.
            Center(child: AnimatedContainer(
              duration: motion(context, mid),
              curve: slide,
              width: asking ? 112 : 150,
              height: asking ? 112 : 150,
              child: FittedBox(child: Orb(state: state, level: mine ? micLevel : jarvis.level, size: 150)),
            )),
            const SizedBox(height: 8),
            Text(stateWords(state), textAlign: TextAlign.center,
                style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700, letterSpacing: -0.4, color: look.ink)),
            if (online && (jarvis.brain.isNotEmpty || jarvis.safety.isNotEmpty)) ...[
              const SizedBox(height: 8),
              Wrap(alignment: WrapAlignment.center, spacing: 6, runSpacing: 6, children: [
                if (jarvis.brain.isNotEmpty) InfoChip(jarvis.brain),
                if (jarvis.safety.isNotEmpty) InfoChip('level ${jarvis.safety}'),
              ]),
            ],
            const SizedBox(height: 16),
            // D179: the PC's one-tap buttons, two rows that scroll sideways
            if (online && onAsk != null && link.quickButtons.isNotEmpty) ...[
              QuickButtons(key: const ValueKey('quick'), buttons: link.quickButtons, onAsk: onAsk!,
                  extras: clipboardExtras(context, post: link.post, deviceId: link.info.deviceId)),
              const SizedBox(height: 14),
            ],
            // a question that arrives rises in (the only thing on the page that animates in)
            for (final q in jarvis.questions) ...[
              Rise(key: ValueKey(q.token), child: QuestionCard(q, onAnswer: onAnswer)),
              const SizedBox(height: 12),
            ],
            ?_lastTurn(jarvis, live: mine || state == 'listening'),
            // D179: the PC's battery, CPU, memory, tasks and music; keyed so it keeps its numbers and its timer
            // when a question card above it comes and goes
            if (online) ...[
              const SizedBox(height: 14),
              StatusCard(key: const ValueKey('status'), fetch: () => link.post('pc_status')),
            ],
          ],
        );
      });
}

/// "Jarvis answers on" Phone / PC / Both, fixed at the bottom of Home's sheet (F174). Kept 16 px in from the
/// sheet's edges, inside its rounded corners; only the switch itself redraws when you pick (F152).
class _SayOn extends StatelessWidget {
  const _SayOn({required this.sayOn, required this.onSayOn});
  final ValueListenable<String> sayOn;
  final void Function(String) onSayOn;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 2, 16, 16),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: [
        Padding(padding: const EdgeInsets.only(left: 4, bottom: 8), child: Text('Jarvis answers on',
            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w500, color: look.ink2))),
        ValueListenableBuilder<String>(
          valueListenable: sayOn,
          builder: (context, where, _) => Seg<String>(
            choices: const [
              Choice('phone', 'Phone', Icons.smartphone_rounded),
              Choice('pc', 'PC', Icons.computer_rounded),
              Choice('both', 'Both', Icons.devices_rounded),
            ],
            value: where,
            onChanged: onSayOn,
          ),
        ),
      ]),
    );
  }
}

/// The "Last turn" card: the turn happening now, or else the newest one in the PC's history (so Home is not
/// half empty after the app restarts, F153); null when there is none yet.
Widget? _lastTurn(JarvisState jarvis, {required bool live}) {
  if (jarvis.heard.isNotEmpty || jarvis.reply.isNotEmpty) {
    return _LastTurn(heard: jarvis.heard, reply: jarvis.reply, when: '',
        who: live ? 'YOU · NOW' : jarvis.spoken ? 'YOU · SPOKEN' : 'YOU · TYPED');
  }
  for (final t in jarvis.turns.reversed) {
    final text = (t['text'] as String?) ?? '', reply = (t['reply'] as String?) ?? '';
    if (text.isEmpty && reply.isEmpty) continue;
    return _LastTurn(heard: text, reply: reply, when: clock(t['at'] as num?),
        who: t['kind'] == 'voice' ? 'YOU · SPOKEN' : 'YOU · TYPED');
  }
  return null;
}

/// The last turn: what you said and what Jarvis answered; [when] is its time for an older turn. (What an action
/// did shows in the note bubble above the dock, which hides by itself: F172.)
class _LastTurn extends StatelessWidget {
  const _LastTurn({required this.heard, required this.reply, required this.who, required this.when});
  final String heard, reply, who, when;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    Widget said(String label, String text, {bool muted = false}) => Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: monoStyle(look, size: 10).copyWith(letterSpacing: 0.8)),
            const SizedBox(height: 3),
            Text(text, style: TextStyle(fontSize: 14.5, height: 1.4, color: muted ? look.ink2 : look.ink)),
          ],
        );
    return Brackets(child: Surface(
      kind: Kind.card,
      // 18 px at the bottom right: the corner bracket reaches 19 px in, so it never touches the box inside
      padding: const EdgeInsets.fromLTRB(14, 12, 18, 18),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Expanded(child: Text('Last turn', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: look.ink2))),
          if (when.isNotEmpty) Text(when, style: monoStyle(look, size: 11)),
        ]),
        const SizedBox(height: 8),
        Surface(kind: Kind.well, padding: const EdgeInsets.fromLTRB(12, 10, 12, 12), child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (heard.isNotEmpty) said(who, heard),
            if (heard.isNotEmpty && reply.isNotEmpty) const SizedBox(height: 10),
            if (reply.isNotEmpty) said('JARVIS', reply, muted: true),
          ],
        )),
      ]),
    ));
  }
}

/// A question waiting for you: a blinking coral light, what Jarvis wants to do, No at once, Yes with your finger.
class QuestionCard extends StatelessWidget {
  const QuestionCard(this.q, {super.key, required this.onAnswer});
  final Question q;
  final Future<void> Function(Question q, bool yes) onAnswer;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Brackets(child: Surface(
      kind: Kind.card,
      padding: const EdgeInsets.all(18),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Led(colour: look.coral, blink: true),
          const SizedBox(width: 8),
          Text('Jarvis asks', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: look.ink2)),
        ]),
        const SizedBox(height: 10),
        Text(q.question, style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600, height: 1.35, color: look.ink)),
        const SizedBox(height: 14),
        Row(children: [
          Expanded(flex: 10, child: PressButton(label: 'No', onTap: () => onAnswer(q, false))),
          const SizedBox(width: 10),
          Expanded(flex: 14, child: PressButton(label: 'Yes', icon: Icons.fingerprint_rounded, strong: true,
              onTap: () => onAnswer(q, true))),
        ]),
      ]),
    ));
  }
}

// ---------- Chat ----------

/// One line of the chat: your words or Jarvis's, with the time; or a screenshot the PC sent (D177).
typedef _Line = ({String text, bool mine, bool spoken, String when, Picture? picture});

/// The conversation: the PC's recent turns (history), then the turn happening now. Newest at the bottom, and only
/// the bubbles on screen are built (F151). Pull down at the top to reload; "Latest" jumps back down; hold a bubble
/// to copy its text.
class ChatPage extends StatefulWidget {
  const ChatPage({super.key, required this.jarvis, required this.onReload});
  final JarvisState jarvis;
  final Future<void> Function() onReload;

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

  /// The lines to show, newest first (the list is reversed). Screenshots sit among the turns by time; one that came
  /// during the turn still going on shows after that turn's words.
  List<_Line> _lines() {
    final jarvis = widget.jarvis;
    final timed = <(double, _Line)>[];
    for (final t in jarvis.turns) {
      final text = (t['text'] as String?) ?? '';
      final reply = (t['reply'] as String?) ?? '';
      final at = ((t['at'] as num?) ?? 0).toDouble();
      final when = clock(at);
      if (text.isNotEmpty) {
        timed.add((at, (text: text, mine: true, spoken: t['kind'] == 'voice', when: when, picture: null)));
      }
      if (reply.isNotEmpty) timed.add((at, (text: reply, mine: false, spoken: false, when: when, picture: null)));
    }
    final lastAt = timed.isEmpty ? 0.0 : timed.last.$1;
    final newer = <_Line>[]; // pictures after the last finished turn: they belong to the turn now
    for (final p in jarvis.pictures) {
      final line = (text: p.caption, mine: false, spoken: false, when: clock(p.at), picture: p);
      p.at > lastAt ? newer.add(line) : timed.add((p.at, line));
    }
    timed.sort((a, b) => a.$1.compareTo(b.$1)); // stable: a turn's words stay before its reply
    final lines = [for (final t in timed) t.$2];
    // the turn now, until it is finished and arrives in the history
    final last = jarvis.turns.isEmpty ? null : jarvis.turns.last['text'];
    if (jarvis.heard.isNotEmpty && jarvis.heard != last) {
      lines.add((text: jarvis.heard, mine: true, spoken: jarvis.spoken, when: 'now', picture: null));
      if (jarvis.reply.isNotEmpty) {
        lines.add((text: jarvis.reply, mine: false, spoken: false, when: 'now', picture: null));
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

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Padding(padding: const EdgeInsets.fromLTRB(16, 18, 16, 8),
          child: _Heading('Chat', _reloading ? 'RELOADING…' : 'RECENT')),
      Expanded(child: ListenableBuilder(listenable: widget.jarvis, builder: (context, _) {
        final lines = _lines();
        if (lines.isEmpty) {
          return Center(child: Text('Nothing said yet. Talk or type below.', style: TextStyle(color: look.ink2)));
        }
        return Stack(children: [
          NotificationListener<ScrollNotification>(
            onNotification: _scrolled,
            child: ListView.builder(
              controller: _scroll,
              reverse: true, // newest at the bottom, and the list starts there
              // always scrollable, so a short chat can still be pulled down to reload
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(14, 6, 14, 16),
              itemCount: lines.length,
              itemBuilder: (context, i) => Padding(padding: const EdgeInsets.only(top: 10),
                  child: lines[i].picture != null ? PictureBubble(lines[i].picture!) : _Bubble(lines[i])),
            ),
          ),
          // "Latest": back to the newest message after scrolling up
          Positioned(right: 14, bottom: 14, child: ValueListenableBuilder<bool>(
            valueListenable: _away,
            builder: (context, away, _) => IgnorePointer(ignoring: !away, child: AnimatedOpacity(
              opacity: away ? 1 : 0,
              duration: motion(context, fast),
              child: PressButton(label: 'Latest', icon: Icons.arrow_downward_rounded, height: 40, onTap: _latest),
            )),
          )),
        ]);
      })),
    ]);
  }
}

/// One chat bubble: yours on the right in the strong colour, Jarvis's on the left on a card. Hold to copy.
class _Bubble extends StatelessWidget {
  const _Bubble(this.line);
  final _Line line;

  /// Copy the bubble's text, with a buzz and a short note bubble above the dock.
  void _copy(BuildContext context) {
    Clipboard.setData(ClipboardData(text: line.text));
    HapticFeedback.mediumImpact();
    showBubble(context, 'Copied');
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final mine = line.mine;
    final ink = mine ? look.strongInk : look.ink;
    final meta = mine ? look.strongInk2 : look.ink3;
    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * 0.72),
        child: GestureDetector(
          onLongPress: () => _copy(context),
          child: Surface(
            kind: mine ? Kind.strong : Kind.card,
            radius: 20,
            padding: const EdgeInsets.fromLTRB(14, 10, 14, 8),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
              Text(line.text, style: TextStyle(fontSize: 14.5, height: 1.4, color: ink)),
              const SizedBox(height: 4),
              Row(mainAxisSize: MainAxisSize.min, children: [
                if (mine) ...[
                  Icon(line.spoken ? Icons.mic_none_rounded : Icons.keyboard_outlined, size: 12, color: meta),
                  const SizedBox(width: 4),
                ],
                Text(mine ? '${line.spoken ? 'spoken' : 'typed'} · ${line.when}' : line.when,
                    style: monoStyle(look, size: 10.5, colour: meta)),
              ]),
            ]),
          ),
        ),
      ),
    );
  }
}

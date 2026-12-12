/// Home, the page inside the sheet you land on (v1.33, D168; D185; D207), with the question card and the notes.
/// Chat is chat.dart (D207), the PC tab pc_page.dart, Files files.dart.
///
/// Home is for talking and answering, nothing else (D185): a greeting, the full reactor, questions waiting for
/// you (first), what you said and what Jarvis answered, and a few quick buttons. Jarvis's state is said once, in
/// the top bar; the PC's numbers and the agents are on the PC tab. Chat is the web's Chat page: your
/// turns in the strong colour, Jarvis's on cards, spoken ones marked; pull down to reload, hold a bubble to copy. They only show what state.dart's
/// JarvisState holds; answering and the talk knob live in home.dart.
library;

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'orb.dart';
import 'pc.dart';
import 'state.dart';
import 'theme.dart';
import 'controls.dart';
import 'home_cards.dart';
import 'pc_page.dart' show Polling;
import 'updates.dart';
import 'widgets.dart';
import 'icons.dart';

// ---------- small helpers ----------

const _days = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];
const _months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];

/// "TUE 24 NOV": the date in the readout style (the pairing screen; Home says it in words since D207).
String shortDate(DateTime d) => '${_days[d.weekday - 1]} ${d.day} ${_months[d.month - 1]}';

const _dayNames = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const _monthNames = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];

/// "Monday 30 November": Home's date, in words (D207).
String longDate(DateTime d) => '${_dayNames[d.weekday - 1]} ${d.day} ${_monthNames[d.month - 1]}';

/// What is running, for the line under Home's greeting (D207): "Study mode until 01:51", else "Focus until 16:45",
/// else "" (from the PC's `modes`: epoch seconds, 0 = not running; a time already past counts as over).
String runningLine(Map<dynamic, dynamic> modes, DateTime now) {
  String at(num seconds) => clock(seconds);
  final nowS = now.millisecondsSinceEpoch / 1000;
  final study = (modes['study_until'] as num?) ?? 0, focus = (modes['focus_until'] as num?) ?? 0;
  if (study > nowS) return 'Study mode until ${at(study)}';
  if (focus > nowS) return 'Focus until ${at(focus)}';
  return '';
}

/// "Good morning" until noon, "Good afternoon" until 5 pm, then "Good evening" (as the web).
String greeting(DateTime d) => d.hour < 12 ? 'Good morning' : d.hour < 17 ? 'Good afternoon' : 'Good evening';

/// "21:32" for a PC time in seconds.
String clock(num? seconds) {
  if (seconds == null) return '';
  final t = DateTime.fromMillisecondsSinceEpoch((seconds * 1000).round());
  return '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
}

/// Home's greeting: "Good morning, Alex" and under it the date in words, then what is running when something is
/// ("Monday 30 November · Study mode until 01:51"). It asks the PC's `modes` every minute while Home is shown
/// (D207; nothing else told the phone that study mode or focus runs).
class _Greeting extends StatefulWidget {
  const _Greeting({required this.title, required this.link, required this.online});
  final String title;
  final PcLink link;
  final bool online;

  @override
  State<_Greeting> createState() => _GreetingState();
}

class _GreetingState extends State<_Greeting> with WidgetsBindingObserver, Polling {
  @override
  Duration get every => const Duration(minutes: 1);
  Map<dynamic, dynamic> _modes = const {};

  @override
  Future<void> poll() async {
    if (!widget.online) return;
    try {
      final found = await widget.link.post('modes');
      if (mounted && found is Map) setState(() => _modes = found);
    } catch (_) {
      // offline or an older PC without `modes`: the line just says the date
    }
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final now = DateTime.now();
    final running = runningLine(_modes, now);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(widget.title, maxLines: 2, overflow: TextOverflow.ellipsis,
          style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700, letterSpacing: -0.4, color: look.ink)),
      const SizedBox(height: 3),
      Text(running.isEmpty ? longDate(now) : '${longDate(now)} · $running',
          style: TextStyle(fontSize: 13, color: look.ink3)),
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
        Expanded(child: Text(named(text), style: TextStyle(fontSize: 13, height: 1.4,
            color: error ? look.red : look.amberInk))),
      ]),
    );
  }
}

// ---------- Home ----------

/// The Home page (D207): the greeting, the reactor, questions waiting (approval slips), the last turn and the
/// remote. It listens to the JarvisState itself, so a change redraws only this page (F151); the reactor listens to
/// the loudness on its own (F152).
class HomePage extends StatelessWidget {
  const HomePage({super.key, required this.jarvis, required this.link, required this.online, required this.onAnswer,
      required this.talking, required this.micLevel, this.onAsk});
  final JarvisState jarvis;
  final PcLink link;
  final bool online;
  final ValueListenable<bool> talking;
  final Future<void> Function(Question q, bool yes) onAnswer;
  final ValueListenable<double> micLevel;
  final Future<void> Function(String text)? onAsk; // the quick buttons' words, run as if typed (D179)

  @override
  Widget build(BuildContext context) => _scrolling();

  /// Greeting, reactor, questions, the last turn, then the remote at the bottom of the card. Scrolls when it is too
  /// tall. F249 (owner, 11-30): the remote sat in the middle of the card under a short last turn; the space left over
  /// now goes above it (SliverFillRemaining), so it stays at the card's bottom edge however long the reply is.
  Widget _scrolling() => ListenableBuilder(
      listenable: Listenable.merge([jarvis, talking]),
      builder: (context, _) {
        final now = DateTime.now();
        final mine = talking.value;
        final state = mine ? 'listening' : online ? jarvis.state : 'off';
        final asking = jarvis.questions.isNotEmpty;
        return CustomScrollView(slivers: [
          SliverPadding(padding: const EdgeInsets.fromLTRB(16, 18, 16, 0), sliver: SliverList.list(children: [
            _Greeting(title: '${greeting(now)}${jarvis.userName.isEmpty ? '' : ', ${jarvis.userName}'}',
                link: link, online: online),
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
            const SizedBox(height: 18),
            // v1.42 (D279): a newer app on GitHub; nothing at all while there is none
            const UpdateSlip(),
            // a question that arrives rises in (the only thing on the page that animates in)
            for (final q in jarvis.questions) ...[
              Rise(key: ValueKey(q.token), child: ApprovalSlip(q, onAnswer: onAnswer)),
              const SizedBox(height: 12),
            ],
            ?_lastTurn(jarvis, live: mine || state == 'listening'),
          ])),
          // D207: the remote: play, mute, mic, the PC's first button, More (the keypad: every button, grouped,
          // and No-lock, D188). Shown offline too, its keys off, so the page doesn't jump when the PC comes back.
          // F249: it fills what is left of the card and sits at its bottom
          SliverFillRemaining(hasScrollBody: false, child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 18, 16, 18),
            child: onAsk == null ? null : Align(alignment: Alignment.bottomCenter, child: Remote(
                key: const ValueKey('remote'), buttons: link.quickButtons, onAsk: onAsk!, online: online,
                noLockUntil: jarvis.noLockUntil,
                onNoLock: (on) => _do(context, link, 'session.no_lock', {'on': on}),
                fetchState: () => link.post('quick_state'),
                onDo: (kind, args) => _do(context, link, kind, args))),
          )),
        ]);
      });
}

/// One of Home's switches through the gate: No-lock (D188), the sound, the mic, the music (D190). The result arrives
/// as the note bubble (the action event); only a failure to reach the PC is said here.
Future<void> _do(BuildContext context, PcLink link, String kind, Map<String, dynamic> args) async {
  try {
    await link.post('do', {'kind': kind, 'args': args});
  } catch (error) {
    if (context.mounted) showBubble(context, error is StateError ? error.message : '$error', tone: Tone.failed);
  }
}

/// The last turn card: the turn happening now, or else the newest one in the PC's history (so Home is not half
/// empty after the app restarts, F153); null when there is none yet.
Widget? _lastTurn(JarvisState jarvis, {required bool live}) {
  if (jarvis.heard.isNotEmpty || jarvis.reply.isNotEmpty) {
    return _LastTurn(heard: jarvis.heard, reply: jarvis.reply, when: live ? 'now' : 'just now');
  }
  for (final t in jarvis.turns.reversed) {
    final text = (t['text'] as String?) ?? '', reply = (t['reply'] as String?) ?? '';
    if (text.isEmpty && reply.isEmpty) continue;
    return _LastTurn(heard: text, reply: reply, when: clock(t['at'] as num?));
  }
  return null;
}

/// The last turn (D207): one small line with what you said ("You · 23:51 · Turn on study mode"), then Jarvis's
/// answer as the main text. No inside labels (which brain answered, spoken or typed) and no HUD corners. (What an
/// action did shows in the note bubble, which hides by itself: F172.)
class _LastTurn extends StatelessWidget {
  const _LastTurn({required this.heard, required this.reply, required this.when});
  final String heard, reply, when;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.card,
      padding: const EdgeInsets.fromLTRB(15, 13, 15, 15),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (heard.isNotEmpty)
          Text.rich(TextSpan(children: [
            TextSpan(text: 'You', style: TextStyle(fontWeight: FontWeight.w600, color: look.ink2)),
            TextSpan(text: '${when.isEmpty ? '' : ' · $when'} · $heard'),
          ]), maxLines: 2, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 12.5, color: look.ink3,
              fontFeatures: const [FontFeature.tabularFigures()])),
        if (heard.isNotEmpty && reply.isNotEmpty) const SizedBox(height: 7),
        if (reply.isNotEmpty) Text(reply, style: TextStyle(fontSize: 15.5, height: 1.45, color: look.ink)),
      ]),
    );
  }
}

/// A question waiting for you (D207, an "approval slip"): a warm card with an amber edge, "Jarvis needs your yes",
/// what Jarvis wants to do in bold (it wraps), then No (a light key) and Yes (your own action: a dark key, with
/// the fingerprint it needs). Home and the inbox both show it.
class ApprovalSlip extends StatelessWidget {
  const ApprovalSlip(this.q, {super.key, required this.onAnswer});
  final Question q;
  final Future<void> Function(Question q, bool yes) onAnswer;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.card,
      padding: EdgeInsets.zero,
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
        // the warm tint and the amber edge down its left side
        decoration: BoxDecoration(
          color: look.amberSoft,
          borderRadius: BorderRadius.circular(rCard),
          border: Border(left: BorderSide(color: look.amber, width: 4)),
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            Icon(AppIcons.question, size: 15, color: look.amberInk),
            const SizedBox(width: 6),
            Text(named('Jarvis needs your yes'), style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600,
                color: look.amberInk)),
          ]),
          const SizedBox(height: 7),
          Text(q.question, style: TextStyle(fontSize: 16.5, fontWeight: FontWeight.w600, height: 1.35, color: look.ink)),
          const SizedBox(height: 13),
          Row(children: [
            // one width each (D189); Yes stands out by its dark key and the fingerprint
            Expanded(child: PressButton(label: 'No', height: 44, onTap: () => onAnswer(q, false))),
            const SizedBox(width: 10),
            Expanded(child: PressButton(label: 'Yes', icon: AppIcons.fingerprint, own: true, height: 44,
                onTap: () => onAnswer(q, true))),
          ]),
        ]),
      ),
    );
  }
}

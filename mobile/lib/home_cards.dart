/// Home's two cards from the rest of v1.32 (D179): the quick buttons and the PC status card.
///
///   QuickButtons(buttons: link.quickButtons, onAsk: (text) => link.post('ask', {'text': text}))
///   StatusCard(fetch: () => link.post('pc_status'))
///   QuickButtons(..., extras: clipboardExtras(context, post: link.post, deviceId: id));  takeClipboard(context, text)
///
/// The quick buttons are the PC's list (`phone.quick_buttons`, changed in the web UI), drawn as two rows that scroll
/// sideways; a tap runs the button's words exactly as if typed, and the result comes back in the note bubble. The
/// status card asks the PC for its numbers when it appears and every 30 s, but only while its page is the one shown
/// (TickerMode, set by home.dart's _Shown) and the app is in front: never in the background (battery).
library;

import 'dart:async';
import 'dart:math';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'theme.dart';
import 'widgets.dart';

// ---------- quick buttons ----------

/// A button the app itself adds after the PC's list (the clipboard buttons, part C).
class QuickExtra {
  QuickExtra(this.label, this.icon, this.onTap);
  final String label;
  final IconData icon;
  final Future<void> Function() onTap;
}

/// An icon for a button from its words ("volume up" -> a speaker); a small dot when none fits.
IconData quickIcon(String words) {
  final w = words.toLowerCase();
  for (final (key, icon) in const [
    ('volume up', Icons.volume_up_rounded), ('volume down', Icons.volume_down_rounded),
    ('mute', Icons.volume_off_rounded), ('pause', Icons.pause_rounded), ('play', Icons.play_arrow_rounded),
    ('next', Icons.skip_next_rounded), ('lock', Icons.lock_rounded), ('screenshot', Icons.screenshot_monitor_rounded),
    ('standby', Icons.bedtime_rounded), ('messag', Icons.chat_bubble_outline_rounded), ('due', Icons.event_rounded),
    ('running', Icons.memory_rounded),
  ]) {
    if (w.contains(key)) return icon;
  }
  return Icons.circle_outlined;
}

/// The one-tap buttons: two rows that scroll sideways together, the PC's list first, then [extras].
class QuickButtons extends StatelessWidget {
  const QuickButtons({super.key, required this.buttons, required this.onAsk, this.extras = const []});
  final List<Map<String, dynamic>> buttons;
  final Future<void> Function(String text) onAsk;
  final List<QuickExtra> extras;

  @override
  Widget build(BuildContext context) {
    final all = <Widget>[
      for (final b in buttons)
        PressButton(label: '${b['label']}', icon: quickIcon('${b['text']} ${b['label']}'),
            onTap: () => onAsk('${b['text']}')),
      for (final e in extras) PressButton(label: e.label, icon: e.icon, onTap: e.onTap),
    ];
    if (all.isEmpty) return const SizedBox.shrink();
    // two rows of about half each, so a dozen buttons need little sideways scrolling
    final half = (all.length / 2).ceil();
    Widget row(List<Widget> items) => Row(children: [
          for (final item in items) Padding(padding: const EdgeInsets.only(right: 8), child: item),
        ]);
    // The scroller clips what it holds to its own rectangle, shadows included: it is made [side] px wider than the
    // page's column on each side and [below] px taller, so the buttons' soft shadows (7 px at the sides, 11 below)
    // fit inside it, while the buttons themselves still line up with the cards (live test 11-25: a pale band).
    const side = 10.0, below = 14.0;
    final rows = all.length > half ? 2 : 1;
    return SizedBox(
      height: rows * 48 + (rows - 1) * 8 + 4 + below, // 48 = a PressButton's height
      child: LayoutBuilder(builder: (context, room) => OverflowBox(
        minWidth: room.maxWidth + 2 * side,
        maxWidth: room.maxWidth + 2 * side,
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.fromLTRB(side, 4, side, below),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            row(all.sublist(0, half)),
            if (all.length > half) ...[const SizedBox(height: 8), row(all.sublist(half))],
          ]),
        ),
      )),
    );
  }
}

// ---------- the clipboard both ways (part C, D179) ----------

/// The two clipboard buttons at the end of the quick buttons: "Send clipboard to PC" (the phone's text onto the
/// PC's clipboard, the gate's clipboard.copy) and "Get PC clipboard" (clipboard.to_phone for this phone: the PC asks
/// first, so a question card follows; the text then arrives as a "clipboard" message, see [takeClipboard]).
List<QuickExtra> clipboardExtras(BuildContext context,
    {required Future<dynamic> Function(String command, Map<String, dynamic> args) post, required String deviceId}) {
  /// Say how it went in the note bubble (a failure in red).
  Future<void> run(Future<String?> Function() work) async {
    try {
      final said = await work();
      if (said != null && context.mounted) showBubble(context, said, tone: Tone.done);
    } catch (error) {
      if (context.mounted) showBubble(context, error is StateError ? error.message : '$error', tone: Tone.failed);
    }
  }

  return [
    QuickExtra('Send clipboard to PC', Icons.content_paste_go_rounded, () => run(() async {
      final text = (await Clipboard.getData(Clipboard.kTextPlain))?.text ?? '';
      if (text.isEmpty) {
        if (context.mounted) showBubble(context, "Your phone's clipboard is empty");
        return null;
      }
      if (text.length > clipboardMax) throw StateError('That text is too long to send (over 100,000 characters).');
      await post('do', {'kind': 'clipboard.copy', 'args': {'text': text}});
      return 'Copied to your PC (${text.length} characters)';
    })),
    QuickExtra('Get PC clipboard', Icons.content_paste_rounded, () => run(() async {
      await post('do', {'kind': 'clipboard.to_phone', 'args': {'device': deviceId}});
      return null; // the question card, then the text itself, say the rest
    })),
  ];
}

const clipboardMax = 100000; // characters, each way (the PC refuses more too)

/// The PC sent its clipboard (a "clipboard" message): onto the phone's clipboard, with a note.
Future<void> takeClipboard(BuildContext context, String text) async {
  await Clipboard.setData(ClipboardData(text: text));
  if (context.mounted) showBubble(context, 'Copied from your PC', tone: Tone.done);
}

// ---------- the PC status card ----------

/// The PC's battery, CPU, memory and running tasks as four small gauges, and what's playing. Shows nothing until
/// the PC has answered once (or when it can't be reached: the offline banner says so).
class StatusCard extends StatefulWidget {
  const StatusCard({super.key, required this.fetch});
  final Future<dynamic> Function() fetch; // the `pc_status` command (PcLink.post in the app, a fake in tests)

  @override
  State<StatusCard> createState() => _StatusCardState();
}

class _StatusCardState extends State<StatusCard> with WidgetsBindingObserver {
  static const every = Duration(seconds: 30); // the spec's refresh, only while Home is shown
  Map<String, dynamic>? _found;
  Timer? _timer;
  bool _shown = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // TickerMode is off while another page is shown (home.dart _Shown): stop asking then
    final shown = TickerMode.valuesOf(context).enabled; // also makes this card hear when the page changes
    if (shown == _shown) return;
    _shown = shown;
    _timer?.cancel();
    if (shown) {
      _ask(); // fresh numbers at once when Home comes back
      _timer = Timer.periodic(every, (_) => _ask());
    }
  }

  /// Back in front from the background: fresh numbers (the timer skipped its ticks meanwhile).
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && _shown) _ask();
  }

  /// One question to the PC; a failure keeps what was shown (the offline banner tells the rest).
  Future<void> _ask() async {
    final life = WidgetsBinding.instance.lifecycleState;
    if (life != null && life != AppLifecycleState.resumed) return; // in the background: never
    try {
      final found = await widget.fetch();
      if (mounted && found is Map) setState(() => _found = Map<String, dynamic>.from(found));
    } catch (_) {
      // offline or refused: nothing to show yet
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final f = _found;
    if (f == null) return const SizedBox.shrink();
    final look = Look.of(context);
    final battery = f['battery'] as num?;
    final playing = '${f['playing'] ?? ''}';
    return Surface(
      kind: Kind.card,
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text('Your PC', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: look.ink2)),
        const SizedBox(height: 10),
        Row(mainAxisAlignment: MainAxisAlignment.spaceAround, children: [
          if (battery != null)
            _Gauge(label: 'Battery', value: battery / 100, text: '${battery.round()}%',
                // low battery in red, unless it is charging
                warn: battery < 15 && f['charging'] != true, badge: f['charging'] == true ? Icons.bolt_rounded : null),
          _Gauge(label: 'CPU', value: (f['cpu'] as num? ?? 0) / 100, text: '${f['cpu'] ?? 0}%',
              warn: (f['cpu'] as num? ?? 0) > 85),
          _Gauge(label: 'Memory', value: (f['memory'] as num? ?? 0) / 100, text: '${f['memory'] ?? 0}%',
              warn: (f['memory'] as num? ?? 0) > 85),
          _Gauge(label: 'Tasks', value: min(1, (f['tasks'] as num? ?? 0) / 4), text: '${f['tasks'] ?? 0}'),
        ]),
        if (playing.isNotEmpty) ...[
          const SizedBox(height: 10),
          Row(children: [
            Icon(Icons.music_note_rounded, size: 16, color: look.ink3),
            const SizedBox(width: 6),
            Expanded(child: Text(playing, overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 13, color: look.ink2))),
          ]),
        ],
      ]),
    );
  }
}

/// One small round gauge in a sunken well: a ring filled to [value] (0-1), the number inside, the label under it.
class _Gauge extends StatelessWidget {
  const _Gauge({required this.label, required this.value, required this.text, this.warn = false, this.badge});
  final String label, text;
  final double value;
  final bool warn; // past the comfortable range: the ring turns red
  final IconData? badge; // e.g. the charging bolt

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Column(mainAxisSize: MainAxisSize.min, children: [
      Surface(
        kind: Kind.well,
        radius: 999,
        width: 58,
        height: 58,
        child: CustomPaint(
          painter: _RingPainter(value.clamp(0, 1).toDouble(), warn ? look.red : look.reactor, look.line),
          child: Center(child: Row(mainAxisSize: MainAxisSize.min, children: [
            if (badge != null) Icon(badge, size: 12, color: look.amber),
            Text(text, style: monoStyle(look, size: 12.5, colour: look.ink)),
          ])),
        ),
      ),
      const SizedBox(height: 5),
      Text(label, style: monoStyle(look, size: 10, colour: look.ink3)),
    ]);
  }
}

/// The gauge's ring: a faint full circle and the filled part from the top, clockwise.
class _RingPainter extends CustomPainter {
  _RingPainter(this.value, this.colour, this.track);
  final double value;
  final Color colour, track;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Rect.fromLTWH(5, 5, size.width - 10, size.height - 10);
    final pen = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.5
      ..strokeCap = StrokeCap.round;
    canvas.drawArc(rect, 0, 2 * pi, false, pen..color = track);
    if (value > 0) canvas.drawArc(rect, -pi / 2, 2 * pi * value, false, pen..color = colour);
  }

  @override
  bool shouldRepaint(_RingPainter old) => old.value != value || old.colour != colour || old.track != track;
}

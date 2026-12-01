/// The PC tab (D185): everything about the PC itself, in one place, instead of at the bottom of Home.
///
///   PcPage(link: link, online: online, onAsk: ask)
///
/// Your PC now (battery, CPU, memory, tasks, what's playing), Today (work and study time against the work limit,
/// v1.35), the coding agents while one runs (v1.34), and the PC's tools: a screenshot of its screen sent here and
/// the clipboard both ways. The cards ask the PC when the tab appears and then now and then, but only while this
/// tab is the one shown (TickerMode, set by home.dart's _Shown) and the app is in front: never in the background
/// (battery). The agents card asks every 10 s (an agent finishes sooner than a battery drains) and shows only when
/// an agent runs; tapping one reads what it said last (agent.read through the PC's gate, like saying it).
library;

import 'dart:async';
import 'dart:math';

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'home_cards.dart';
import 'pc.dart';
import 'theme.dart';
import 'widgets.dart';

// ---------- the page ----------

/// The PC tab's cards, top to bottom: now, today, agents, tools.
class PcPage extends StatelessWidget {
  const PcPage({super.key, required this.link, required this.online, required this.onAsk});
  final PcLink link;
  final bool online;
  final Future<void> Function(String text) onAsk; // as if typed: "send me a screenshot"

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    if (!online) {
      // the offline banner above the sheet says what to do
      return Center(child: Text('Nothing to show while the PC is out of reach.', style: TextStyle(color: look.ink3)));
    }
    final clipboard = clipboardActions(context, post: link.post, deviceId: link.info.deviceId);
    return ListView(padding: const EdgeInsets.fromLTRB(16, 18, 16, 18), children: [
      StatusCard(key: const ValueKey('status'), fetch: () => link.post('pc_status')),
      // only while an agent runs: it takes no room otherwise
      AgentsCard(key: const ValueKey('agents'), fetch: () => link.post('agents'),
          read: (key) => link.post('do', {'kind': 'agent.read', 'args': {'key': key}})),
      CardTitle('Screen'),
      // the same words as saying it: the picture comes to this phone and opens full screen (D177)
      PressButton(label: 'Send me a screenshot', icon: Icons.screenshot_monitor_rounded,
          onTap: () => onAsk('send me a screenshot')),
      CardTitle('Clipboard'),
      for (final c in clipboard) ...[
        PressButton(label: c.label, icon: c.icon, onTap: c.onTap),
        const SizedBox(height: 8),
      ],
    ]);
  }
}

/// A small heading over a group of the page's cards or buttons (the same style as the Settings list's headings).
class CardTitle extends StatelessWidget {
  const CardTitle(this.text, {super.key, this.first = false});
  final String text;
  final bool first; // the page's first heading: no gap above it (the list has its own)

  @override
  Widget build(BuildContext context) => Padding(
        padding: EdgeInsets.fromLTRB(6, first ? 0 : 18, 6, 8),
        child: Text(text.toUpperCase(), style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600,
            letterSpacing: 0.6, color: Look.of(context).ink3)),
      );
}

// ---------- asking the PC now and then, only while shown (both cards) ----------

/// A card that asks the PC when it appears and every [every], but only while its page is shown (TickerMode, set by
/// home.dart's _Shown) and the app is in front: never in the background (battery). Shared by the two cards below.
mixin Polling<T extends StatefulWidget> on State<T>, WidgetsBindingObserver {
  Duration get every;
  Timer? _timer;
  bool _shown = false;

  /// One question to the PC (each card says which and keeps the answer).
  Future<void> poll();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // TickerMode is off while another page is shown: stop asking then
    final shown = TickerMode.valuesOf(context).enabled; // also makes this card hear when the page changes
    if (shown == _shown) return;
    _shown = shown;
    _timer?.cancel();
    if (shown) {
      _ask(); // fresh at once when Home comes back
      _timer = Timer.periodic(every, (_) => _ask());
    }
  }

  /// Back in front from the background: fresh at once (the timer skipped its ticks meanwhile).
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && _shown) _ask();
  }

  void _ask() {
    final life = WidgetsBinding.instance.lifecycleState;
    if (life != null && life != AppLifecycleState.resumed) return; // in the background: never
    poll();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    super.dispose();
  }
}

// ---------- the PC status card ----------

/// Two cards from one question to the PC: "Your PC now" (battery, CPU, memory and running tasks as four small
/// gauges, and what's playing) and "Today" (v1.35: work time against the limit, with a bar, and study time). Shows
/// nothing until the PC has answered once (or when it can't be reached: the offline banner says so).
class StatusCard extends StatefulWidget {
  const StatusCard({super.key, required this.fetch});
  final Future<dynamic> Function() fetch; // the `pc_status` command (PcLink.post in the app, a fake in tests)

  @override
  State<StatusCard> createState() => _StatusCardState();
}

class _StatusCardState extends State<StatusCard> with WidgetsBindingObserver, Polling {
  @override
  Duration get every => const Duration(seconds: 30); // the spec's refresh, only while Home is shown
  Map<String, dynamic>? _found;

  /// One question to the PC; a failure keeps what was shown (the offline banner tells the rest).
  @override
  Future<void> poll() async {
    try {
      final found = await widget.fetch();
      if (mounted && found is Map) setState(() => _found = Map<String, dynamic>.from(found));
    } catch (_) {
      // offline or refused: nothing to show yet
    }
  }

  @override
  Widget build(BuildContext context) {
    final f = _found;
    if (f == null) return const SizedBox.shrink();
    final battery = f['battery'] as num?;
    final playing = '${f['playing'] ?? ''}';
    final day = f['day'] is Map ? Map<String, dynamic>.from(f['day'] as Map) : null;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const CardTitle('Your PC now', first: true),
      Surface(
        kind: Kind.card,
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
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
            _Line(icon: Icons.music_note_rounded, text: playing),
          ],
        ]),
      ),
      if (day != null) ...[
        const CardTitle('Today'),
        _Today(day),
      ],
    ]);
  }
}

/// One line of a card: a small icon and its words, coral when it needs your eye.
class _Line extends StatelessWidget {
  const _Line({required this.icon, required this.text, this.warn = false});
  final IconData icon;
  final String text;
  final bool warn;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Row(children: [
      Icon(icon, size: 16, color: warn ? look.coral : look.ink3),
      const SizedBox(width: 6),
      Expanded(child: Text(text, overflow: TextOverflow.ellipsis,
          style: TextStyle(fontSize: 13, color: warn ? look.coral : look.ink2))),
    ]);
  }
}

/// Today at the PC (v1.35): work against the limit with a bar that fills (coral once the time is up), and study.
class _Today extends StatelessWidget {
  const _Today(this.day);
  final Map<String, dynamic> day;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final work = workLine(day), up = day['reached'] == true;
    final limit = (day['limit_s'] as num? ?? 0).toDouble();
    return Surface(
      kind: Kind.card,
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _Line(icon: Icons.work_outline_rounded, text: work.isEmpty ? 'No work yet' : work, warn: up),
        if (day['on'] == true && limit > 0) ...[
          const SizedBox(height: 8),
          ClipRRect(borderRadius: BorderRadius.circular(3), child: LinearProgressIndicator(
              value: ((day['work_s'] as num? ?? 0) / limit).clamp(0.0, 1.0).toDouble(), minHeight: 6,
              color: up ? look.coral : look.reactor, backgroundColor: look.line)),
        ],
        const SizedBox(height: 10),
        _Line(icon: Icons.school_outlined, text: 'Study ${minutesWords(day['study_s'] as num?)}'),
      ]),
    );
  }
}

/// 130 s -> "2 m", 7800 s -> "2 h 10 m": the day's times, as workLine writes them.
String minutesWords(num? seconds) {
  final minutes = ((seconds ?? 0) / 60).floor();
  return minutes >= 60 ? '${minutes ~/ 60} h ${minutes % 60} m' : '$minutes m';
}

/// "Work 2 h 10 m of 3 h", "Work 3 h 20 m: time is up", "Work 40 m" (limit off); "" before any work today.
String workLine(Map<String, dynamic> day) {
  const hm = minutesWords;
  final work = day['work_s'] as num? ?? 0;
  if (day['on'] != true) return work >= 60 ? 'Work ${hm(work)}' : '';
  if (day['reached'] == true) return 'Work ${hm(work)}: time is up';
  return 'Work ${hm(work)} of ${hm(day['limit_s'] as num?)}';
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


// ---------- the coding agents card (v1.34 part 3, D182) ----------

/// Each coding agent on the PC (Claude Code, Codex …) with a lamp for its state, and what it said last when tapped.
/// Hidden while no agent runs. Agents' words are shown as plain text.
class AgentsCard extends StatefulWidget {
  const AgentsCard({super.key, required this.fetch, required this.read});
  final Future<dynamic> Function() fetch; // the `agents` command
  final Future<dynamic> Function(String key) read; // `do` agent.read for one agent (through the PC's gate)

  @override
  State<AgentsCard> createState() => _AgentsCardState();
}

class _AgentsCardState extends State<AgentsCard> with WidgetsBindingObserver, Polling {
  @override
  Duration get every => const Duration(seconds: 10);
  List<Map<String, dynamic>> _agents = [];
  String _said = ''; // what the tapped agent said last

  @override
  Future<void> poll() async {
    try {
      final found = await widget.fetch();
      final list = found is Map ? found['agents'] : null;
      if (mounted && list is List) {
        setState(() => _agents = [for (final a in list) if (a is Map) Map<String, dynamic>.from(a)]);
      }
    } catch (_) {
      // offline or refused: keep what was shown
    }
  }

  Future<void> _read(String key) async {
    try {
      final found = await widget.read(key);
      if (mounted && found is Map) setState(() => _said = '${found['message'] ?? ''}');
    } catch (error) {
      if (mounted) setState(() => _said = '$error');
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_agents.isEmpty) return const SizedBox.shrink();
    final look = Look.of(context);
    // an agent's state -> its lamp: working amber (blinking), waiting for you coral, ready green
    Color lamp(String status) => switch (status) {
          'working' => look.amber,
          'blocked' => look.coral,
          'idle' || 'done' => look.green,
          _ => look.ink3,
        };
    // the heading sits above the card, as on the rest of the PC tab
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const CardTitle('Coding agents'),
      Surface(
      kind: Kind.card,
      padding: const EdgeInsets.fromLTRB(14, 6, 14, 10),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        for (final a in _agents)
          InkWell(
            key: ValueKey('agent-${a['key']}'),
            borderRadius: BorderRadius.circular(10),
            onTap: () => _read('${a['key']}'),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Row(children: [
                Led(colour: lamp('${a['status']}'), blink: a['status'] == 'working'),
                const SizedBox(width: 10),
                Expanded(child: Text('${a['label']}', maxLines: 1, overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 14, color: look.ink))),
                const SizedBox(width: 8),
                Text('${a['state']}'.replaceFirst(RegExp(r'^(is|has) '), ''),
                    style: TextStyle(fontSize: 12, color: a['status'] == 'blocked' ? look.coral : look.ink3)),
              ]),
            ),
          ),
        if (_said.isNotEmpty) ...[
          const SizedBox(height: 6),
          Text(_said, maxLines: 6, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 13, color: look.ink2)),
        ],
      ]),
    ),
    ]);
  }
}

/// The PC tab (D185): everything about the PC itself, in one place, instead of at the bottom of Home.
///
///   PcPage(link: link, online: online, onAsk: ask)
///
/// D207, top to bottom: Your PC (the meter panel and the mini player, pc_cards.dart), Your day (Today | Week in one
/// card, day_cards.dart: work and study against the work limit, v1.35, D206), the coding agents while one runs
/// (v1.34), WhatsApp (a button to its page, v1.46 part 13) and Screen and power (the last screenshot, New, Lock, Sleep, No-lock). The cards ask the PC when the tab appears and then now and then, but only while this
/// tab is the one shown (TickerMode, set by home.dart's _Shown) and the app is in front: never in the background
/// (battery). The agents card asks every 10 s (an agent finishes sooner than a battery drains) and shows only when
/// an agent runs; tapping one reads what it said last (agent.read through the PC's gate, like saying it).
library;

import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'icons.dart';
import 'pc_cards.dart';
import 'day_cards.dart';
import 'pc.dart';
import 'settings.dart';
import 'state.dart';
import 'theme.dart';
import 'whatsapp_page.dart';
import 'widgets.dart';

// ---------- the page ----------

/// The PC tab's cards, top to bottom: your PC, your day, agents, screen and power.
class PcPage extends StatelessWidget {
  const PcPage({super.key, required this.link, required this.jarvis, required this.online, required this.onAsk,
      this.settings});
  final PcLink link;
  final JarvisState jarvis; // the last screenshot and the No-lock end time
  final bool online;
  final Future<void> Function(String text) onAsk; // as if typed: "send me a screenshot", "lock the screen"
  final SettingsData? settings; // the WhatsApp page's data (v1.46 part 13); without it the WhatsApp button is left out

  /// One action through the PC's gate (media control, No-lock); its result comes back in the note bubble.
  Future<void> _do(String kind, Map<String, dynamic> args) async {
    try {
      await link.post('do', {'kind': kind, 'args': args});
    } catch (_) {
      // offline: the banner says so
    }
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    if (!online) {
      // the offline banner above the sheet says what to do
      return Center(child: Text(named('Nothing to show while the PC is out of reach.'), style: TextStyle(color: look.ink3)));
    }
    return ListView(padding: const EdgeInsets.fromLTRB(16, 18, 16, 18), children: [
      StatusCard(key: const ValueKey('status'), fetch: () => link.post('pc_status'),
          onMedia: (op) => _do('media.control', {'op': op})),
      // only while an agent runs: it takes no room otherwise
      AgentsCard(key: const ValueKey('agents'), fetch: () => link.post('agents'),
          read: (key) => link.post('do', {'kind': 'agent.read', 'args': {'key': key}})),
      // v1.46 part 13 (D314): the replies waiting, the scheduled sends and the groups, on their own page
      if (settings != null) ...[
        const CardTitle('WhatsApp'),
        Surface(kind: Kind.card, padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
            child: Row(children: [
              Expanded(child: Text(named('Replies waiting, scheduled sends and groups'),
                  style: TextStyle(fontSize: 14, color: look.ink))),
              PressButton(label: 'Open', icon: AppIcons.chat, height: 38,
                  onTap: () => openWhatsAppPage(context, settings!, link)),
            ])),
      ],
      const CardTitle('Screen and power'),
      // the same words as saying them (the quick buttons send these too); a screenshot opens full screen (D177)
      ListenableBuilder(listenable: jarvis, builder: (context, _) => ScreenPowerCard(
          last: jarvis.pictures.isEmpty ? null : jarvis.pictures.last,
          onNew: () => onAsk('send me a screenshot'), onLock: () => onAsk('lock the screen'),
          onSleep: () => onAsk('standby'), noLockUntil: jarvis.noLockUntil,
          onNoLock: (on) => _do('session.no_lock', {'on': on}))),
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
        // D207: sentence case, never uppercase-spaced
        child: Text(named(text), style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Look.of(context).ink2)),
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

/// Two cards from one question to the PC (D207): "Your PC" (the meter panel, and the mini player while something
/// plays) and "Your day" (Today | Week, v1.35, D206). Shows nothing until the PC has answered once (or when it
/// can't be reached: the offline banner says so).
class StatusCard extends StatefulWidget {
  const StatusCard({super.key, required this.fetch, required this.onMedia});
  final Future<dynamic> Function() fetch; // the `pc_status` command (PcLink.post in the app, a fake in tests)
  final void Function(String op) onMedia; // the mini player: media.control previous | toggle | next

  @override
  State<StatusCard> createState() => _StatusCardState();
}

class _StatusCardState extends State<StatusCard> with WidgetsBindingObserver, Polling {
  @override
  Duration get every => const Duration(seconds: 30); // the spec's refresh, only while the PC tab is shown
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
    final playing = '${f['playing'] ?? ''}';
    final day = f['day'] is Map ? Map<String, dynamic>.from(f['day'] as Map) : null;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const CardTitle('Your PC', first: true),
      Surface(
        kind: Kind.card,
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          MeterPanel(f),
          if (playing.isNotEmpty) ...[
            const SizedBox(height: 12),
            MiniPlayer(playing: playing, onMedia: widget.onMedia),
          ],
        ]),
      ),
      if (day != null) ...[
        const CardTitle('Your day'),
        DayCard(day),
      ],
    ]);
  }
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

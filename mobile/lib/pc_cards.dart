/// The PC page's own cards (D207): the meter panel, the mini player, and screen and power.
///
///   MeterPanel(pcStatus)        battery as a cell, then CPU, memory, heat and tasks as meters, in a sunken panel
///   MiniPlayer(playing: 'Song by Artist', onMedia: (op) => …)     previous / play-pause / next
///   ScreenPowerCard(last: jarvis.pictures.lastOrNull, onNew: …, onLock: …, onSleep: …, noLockUntil: …, onNoLock: …)
///
/// What the PC can't tell is left out, never shown as an empty box: no battery (a desktop), no heat sensor, nothing
/// playing, no screenshot yet. Readings sit sunken (you read them); keys are raised (you press them).
library;

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'icons.dart';
import 'pages.dart' show clock;
import 'picture.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

const _tabular = [FontFeature.tabularFigures()]; // numbers that don't jump as they change

// ---------- the meter panel ----------

/// The PC's readings in one sunken panel: the battery drawn as a battery (left out without one), then a 2 × 2 grid
/// of meters: CPU %, memory %, heat °C (left out without a sensor) and tasks ("none" for 0).
class MeterPanel extends StatelessWidget {
  const MeterPanel(this.pc, {super.key});
  final Map<String, dynamic> pc; // the `pc_status` answer

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final battery = pc['battery'] as num?, heat = pc['heat'] as num?;
    final cpu = pc['cpu'] as num? ?? 0, memory = pc['memory'] as num? ?? 0, tasks = pc['tasks'] as num? ?? 0;
    final meters = [
      _Meter('CPU', '${cpu.round()}%', cpu / 100, cpu > 85 ? look.coral : look.reactor),
      _Meter('Memory', '${memory.round()}%', memory / 100, memory > 85 ? look.coral : look.reactor),
      // the PC's heat warning uses the same line (85 °C)
      if (heat != null) _Meter('Heat', '${heat.round()}°', heat / 100, heat > 85 ? look.coral : look.led),
      _Meter('Tasks', tasks == 0 ? 'none' : '$tasks', (tasks / 4).clamp(0, 1).toDouble(), look.reactor),
    ];
    return Surface(
      kind: Kind.well,
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 12),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (battery != null) ...[
          _BatteryRow(level: battery, charging: pc['charging'] == true),
          const SizedBox(height: 12),
        ],
        for (var i = 0; i < meters.length; i += 2) ...[
          if (i > 0) const SizedBox(height: 10),
          Row(children: [
            Expanded(child: meters[i]),
            const SizedBox(width: 14),
            Expanded(child: i + 1 < meters.length ? meters[i + 1] : const SizedBox()),
          ]),
        ],
      ]),
    );
  }
}

/// "Battery", a battery cell filled to [level] (red under 15 % unless charging), the percent and a bolt while charging.
class _BatteryRow extends StatelessWidget {
  const _BatteryRow({required this.level, required this.charging});
  final num level;
  final bool charging;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final fill = level < 15 && !charging ? look.red : look.green;
    return Row(children: [
      SizedBox(width: 56, child: Text('Battery', style: TextStyle(fontSize: 11.5, color: look.ink3))),
      Expanded(child: Row(children: [
        Expanded(child: Container(
          height: 22,
          padding: const EdgeInsets.all(2.5),
          decoration: BoxDecoration(borderRadius: BorderRadius.circular(6),
              border: Border.all(color: look.ink3.withValues(alpha: 0.7), width: 1.6)),
          child: LayoutBuilder(builder: (context, box) => Align(alignment: Alignment.centerLeft, child: Container(
              width: box.maxWidth * (level / 100).clamp(0.0, 1.0), height: double.infinity,
              decoration: BoxDecoration(color: fill, borderRadius: BorderRadius.circular(3))))),
        )),
        // the cell's terminal nub
        Container(width: 3.5, height: 9, decoration: BoxDecoration(color: look.ink3.withValues(alpha: 0.7),
            borderRadius: const BorderRadius.horizontal(right: Radius.circular(2)))),
      ])),
      const SizedBox(width: 10),
      Text('${level.round()}%', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: look.ink,
          fontFeatures: _tabular)),
      if (charging) ...[const SizedBox(width: 3), Icon(AppIcons.bolt, size: 14, color: look.green)],
    ]);
  }
}

/// One meter: its name and value on a line, a thin sunken track filled to [fraction] in [colour] under it.
class _Meter extends StatelessWidget {
  const _Meter(this.label, this.value, this.fraction, this.colour);
  final String label, value;
  final double fraction;
  final Color colour;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
        Expanded(child: Text(label, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 11.5, color: look.ink3))),
        Text(value, style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: look.ink, fontFeatures: _tabular)),
      ]),
      const SizedBox(height: 5),
      LayoutBuilder(builder: (context, box) => Container(
        height: 6,
        alignment: Alignment.centerLeft,
        decoration: BoxDecoration(color: look.line, borderRadius: BorderRadius.circular(99)),
        child: Container(key: ValueKey('meter-$label'), width: box.maxWidth * fraction.clamp(0.0, 1.0), height: 6,
            decoration: BoxDecoration(color: colour, borderRadius: BorderRadius.circular(99))),
      )),
    ]);
  }
}

// ---------- the mini player ----------

/// What's playing on the PC, with previous, play/pause (your own action: the dark key) and next.
class MiniPlayer extends StatelessWidget {
  const MiniPlayer({super.key, required this.playing, required this.onMedia});
  final String playing; // "Song by Artist"; empty: nothing (the caller leaves the player out)
  final void Function(String op) onMedia; // media.control's op: previous | toggle | next

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Row(key: const ValueKey('mini-player'), children: [
      Container(width: 40, height: 40, decoration: BoxDecoration(color: look.barA, borderRadius: BorderRadius.circular(10)),
          child: Icon(AppIcons.music, size: 19, color: look.onChoc2)),
      const SizedBox(width: 10),
      Expanded(child: Text(playing, maxLines: 1, overflow: TextOverflow.ellipsis,
          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600, color: look.ink))),
      const SizedBox(width: 6),
      _PlayerKey(label: 'Previous', icon: AppIcons.previous, onTap: () => onMedia('previous')),
      const SizedBox(width: 6),
      _PlayerKey(label: 'Play or pause', icon: AppIcons.pause, own: true, onTap: () => onMedia('toggle')),
      const SizedBox(width: 6),
      _PlayerKey(label: 'Next', icon: AppIcons.next, onTap: () => onMedia('next')),
    ]);
  }
}

/// One round key of the mini player; [own] = the dark key (strong in dark looks).
class _PlayerKey extends StatelessWidget {
  const _PlayerKey({required this.label, required this.icon, required this.onTap, this.own = false});
  final String label;
  final IconData icon;
  final VoidCallback onTap;
  final bool own;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final kind = own ? (look.dark ? Kind.strong : Kind.choc) : Kind.btn;
    final ink = own ? (look.dark ? look.strongInk : look.onChoc) : look.ink;
    return Semantics(button: true, label: label, child: GestureDetector(
      onTap: onTap,
      behavior: HitTestBehavior.opaque,
      child: ExcludeSemantics(child: Surface(kind: kind, width: 34, height: 34,
          child: Center(child: Icon(icon, size: 15, color: ink)))),
    ));
  }
}

// ---------- screen and power ----------

/// The last screenshot (tap: full screen) with a New key, then Lock, Sleep and No-lock (D188) as keys. No
/// screenshot yet: the New key alone, no empty picture.
class ScreenPowerCard extends StatelessWidget {
  const ScreenPowerCard({super.key, required this.last, required this.onNew, required this.onLock,
      required this.onSleep, required this.noLockUntil, required this.onNoLock});
  final Picture? last; // the newest screenshot sent to this phone
  final VoidCallback onNew, onLock, onSleep;
  final double noLockUntil; // when the PC's No-lock mode ends (epoch seconds; 0 or past = off)
  final void Function(bool on) onNoLock;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final picture = last;
    // the PC's clock and the phone's agree closely enough to tell "still on" from "over" here
    final until = DateTime.fromMillisecondsSinceEpoch((noLockUntil * 1000).round());
    final noLock = until.isAfter(DateTime.now());
    final newKey = PressButton(label: 'New', icon: AppIcons.screenshot, own: true, height: 38, onTap: onNew);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Surface(
        kind: Kind.card,
        padding: const EdgeInsets.all(12),
        child: Row(children: [
          if (picture != null) ...[
            GestureDetector(
              onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => PictureViewer(picture))),
              child: ClipRRect(borderRadius: BorderRadius.circular(9), child: Image.memory(picture.jpeg,
                  width: 84, height: 52, fit: BoxFit.cover, gaplessPlayback: true)),
            ),
            const SizedBox(width: 12),
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Last screenshot', style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600, color: look.ink)),
              const SizedBox(height: 2),
              Text(clock(picture.at), style: TextStyle(fontSize: 12, color: look.ink3, fontFeatures: _tabular)),
            ])),
          ] else ...[
            Icon(AppIcons.screenshot, size: 20, color: look.ink2),
            const SizedBox(width: 10),
            Expanded(child: Text("Your PC's screen", style: TextStyle(fontSize: 13.5, color: look.ink2))),
          ],
          newKey,
        ]),
      ),
      const SizedBox(height: 10),
      evenGrid([
        PressButton(stacked: true, label: 'Lock', icon: AppIcons.lock, onTap: onLock),
        PressButton(stacked: true, label: 'Sleep', icon: AppIcons.sleep, onTap: onSleep),
        PressButton(stacked: true, strong: noLock, icon: AppIcons.noLock, onTap: () => onNoLock(!noLock),
            label: noLock ? 'No-lock till ${until.hour.toString().padLeft(2, '0')}:'
                '${until.minute.toString().padLeft(2, '0')}' : 'No-lock'),
      ], 3),
    ]);
  }
}

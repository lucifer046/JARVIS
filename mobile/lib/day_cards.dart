/// The day at the PC on the phone's PC tab (v1.35; redesigned 2026-11-30, D206): today's work, study and other
/// time, and the last 7 days.
///
///   DayCard(day)            one card with a Today | Week switch (D207): opens on Today, keeps the pick while
///                           the app runs
///   TodayCard(day)          three number tiles (work, study, other) and the work limit as one progress line
///   WeekCard(day['week'])   a column per day (work under study, one scale), tap a day to read its numbers
///
/// `day` is the PC's `day` status (actions/day.py status()): work_s, study_s, other_s, limit_s, on, reached, week.
/// Every size here is fixed (no flex of 0, no box without a height), so nothing can collapse to nothing: the first
/// week list drew its bars with no height, and its times wrapped onto two lines (the owner's screenshot, 11-30).
library;

import 'dart:math';

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'theme.dart';
import 'widgets.dart';
import 'icons.dart';

// ---------- words for times ----------

/// 130 s -> "2m", 7800 s -> "2h 10m", 10800 s -> "3h": short enough to stay on one line next to a label.
String shortTime(num? seconds) {
  final minutes = ((seconds ?? 0) / 60).floor();
  if (minutes < 60) return '${minutes}m';
  final rest = minutes % 60;
  return rest == 0 ? '${minutes ~/ 60}h' : '${minutes ~/ 60}h ${rest}m';
}

/// The line under today's work bar: "2h 10m left of 3h", "Time is up · 20m over", "Work limit off".
String limitWords(Map<String, dynamic> day) {
  final work = day['work_s'] as num? ?? 0, limit = day['limit_s'] as num? ?? 0;
  if (day['on'] != true || limit <= 0) return 'Work limit off';
  if (day['reached'] == true) return work > limit ? 'Time is up · ${shortTime(work - limit)} over' : 'Time is up';
  return '${shortTime(limit - work)} left of ${shortTime(limit)}';
}

num _secs(Map d, String key) => d[key] as num? ?? 0;

/// A card around [child], or the child alone when [flat] (inside [DayCard]'s one card).
Widget _wrap(bool flat, EdgeInsets padding, Widget child) =>
    flat ? child : Surface(kind: Kind.card, padding: padding, child: child);

// ---------- today and the week in one card (D207) ----------

/// Your day: a Today | Week switch over today's tiles or the week's chart, in one card. It opens on Today and keeps
/// the pick while the app runs (a static, not saved: the next start opens on Today again).
class DayCard extends StatefulWidget {
  const DayCard(this.day, {super.key});
  final Map<String, dynamic> day;

  static bool _week = false; // the pick, kept while the app runs

  @override
  State<DayCard> createState() => _DayCardState();
}

class _DayCardState extends State<DayCard> {
  @override
  Widget build(BuildContext context) {
    final week = widget.day['week'] is List ? widget.day['week'] as List : const [];
    final showWeek = DayCard._week && week.isNotEmpty;
    return Surface(
      kind: Kind.card,
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (week.isNotEmpty) ...[
          Seg<bool>(choices: const [Choice(false, 'Today'), Choice(true, 'Week')], value: showWeek,
              onChanged: (w) => setState(() => DayCard._week = w)),
          const SizedBox(height: 14),
        ],
        showWeek ? WeekCard(week, flat: true) : TodayCard(widget.day, flat: true),
      ]),
    );
  }
}

// ---------- today ----------

/// Today: a tile each for work, study and other, then the work limit as a bar (coral once the time is up).
class TodayCard extends StatelessWidget {
  const TodayCard(this.day, {super.key, this.flat = false});
  final Map<String, dynamic> day;
  final bool flat; // inside DayCard: no card of its own

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final up = day['reached'] == true, on = day['on'] == true;
    final work = _secs(day, 'work_s'), limit = _secs(day, 'limit_s');
    return _wrap(flat, const EdgeInsets.fromLTRB(14, 14, 14, 14), Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Expanded(child: _Tile(label: 'Work', seconds: work, color: up ? look.coral : look.led)),
          const SizedBox(width: 8),
          Expanded(child: _Tile(label: 'Study', seconds: _secs(day, 'study_s'), color: look.reactor)),
          const SizedBox(width: 8),
          Expanded(child: _Tile(label: 'Other', seconds: _secs(day, 'other_s'), color: look.taupe)),
        ]),
        const SizedBox(height: 14),
        // the work limit: how much of it is used, as one bar (only while the limit is on)
        if (on && limit > 0) ...[
          _Bar(key: const ValueKey('limit-bar'), fraction: (work / limit).clamp(0.0, 1.0).toDouble(),
              color: up ? look.coral : look.led),
          const SizedBox(height: 6),
        ],
        Row(children: [
          Icon(up ? AppIcons.timerOff : AppIcons.timer, size: 14, color: up ? look.coral : look.ink3),
          const SizedBox(width: 6),
          Text(limitWords(day), style: TextStyle(fontSize: 12.5, color: up ? look.coral : look.ink3)),
        ]),
      ]),
    );
  }
}

/// One of today's numbers: a coloured dot and its name, the time large under it.
class _Tile extends StatelessWidget {
  const _Tile({required this.label, required this.seconds, required this.color});
  final String label;
  final num seconds;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 10, 8, 10),
      decoration: BoxDecoration(color: look.line, borderRadius: BorderRadius.circular(14)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
          const SizedBox(width: 6),
          Text(label, style: TextStyle(fontSize: 12, color: look.ink3)),
        ]),
        const SizedBox(height: 4),
        // FittedBox: "10h 45m" still fits a narrow phone on one line
        FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft,
            child: Text(shortTime(seconds), style: TextStyle(fontSize: 22, fontWeight: FontWeight.w600,
                color: look.ink))),
      ]),
    );
  }
}

/// A rounded track 8 px high, filled to [fraction] (0-1) in [color].
class _Bar extends StatelessWidget {
  const _Bar({super.key, required this.fraction, required this.color});
  final double fraction;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return LayoutBuilder(builder: (context, box) => Container(
      height: 8,
      alignment: Alignment.centerLeft,
      decoration: BoxDecoration(color: look.line, borderRadius: BorderRadius.circular(99)),
      child: Container(width: box.maxWidth * fraction, height: 8,
          decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(99))),
    ));
  }
}

// ---------- the last 7 days ----------

/// The last 7 days as columns, oldest on the left and today on the right, each work (bottom) under study (top) on
/// the week's own scale. Tapping a column shows that day's numbers under the chart; today is shown at first.
class WeekCard extends StatefulWidget {
  const WeekCard(this.days, {super.key, this.flat = false});
  final List days; // the PC's [{date, day: "Mon", work_s, study_s, other_s}], oldest first
  final bool flat; // inside DayCard: no card of its own

  @override
  State<WeekCard> createState() => _WeekCardState();
}

class _WeekCardState extends State<WeekCard> {
  int? _picked; // the tapped column; null = today (the last one)

  static const _chartHeight = 110.0;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final days = widget.days.whereType<Map>().toList();
    if (days.isEmpty) return const SizedBox.shrink();
    final picked = (_picked ?? days.length - 1).clamp(0, days.length - 1);
    final top = days.map((d) => _secs(d, 'work_s') + _secs(d, 'study_s')).fold<num>(1, max).toDouble();
    final work = days.fold<num>(0, (sum, d) => sum + _secs(d, 'work_s'));
    final study = days.fold<num>(0, (sum, d) => sum + _secs(d, 'study_s'));
    final chosen = days[picked];
    final back = days.length - 1 - picked;
    final name = back == 0 ? 'Today' : back == 1 ? 'Yesterday' : '${chosen['day'] ?? ''}';
    return _wrap(widget.flat, const EdgeInsets.fromLTRB(14, 14, 14, 12), Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        // 1. the chart: one tappable column per day
        SizedBox(
          height: _chartHeight + 32,  // the lane (column + 6), the gap and the day name
          child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
            for (final (i, d) in days.indexed)
              Expanded(child: GestureDetector(
                key: ValueKey('day-$i'),
                behavior: HitTestBehavior.opaque,
                onTap: () => setState(() => _picked = i),
                child: _Column(work: _secs(d, 'work_s') / top, study: _secs(d, 'study_s') / top,
                    label: i == days.length - 1 ? 'Today' : '${d['day'] ?? ''}', picked: i == picked,
                    height: _chartHeight),
              )),
          ]),
        ),
        const SizedBox(height: 12),
        // 2. the picked day's numbers
        Container(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
          decoration: BoxDecoration(color: look.line, borderRadius: BorderRadius.circular(12)),
          child: Row(children: [
            Expanded(child: Text(name, overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: look.ink))),
            _Amount(color: look.led, text: shortTime(_secs(chosen, 'work_s')), label: 'work'),
            const SizedBox(width: 14),
            _Amount(color: look.reactor, text: shortTime(_secs(chosen, 'study_s')), label: 'study'),
          ]),
        ),
        const SizedBox(height: 10),
        // 3. the week's totals
        Text('7 days: ${shortTime(work)} work · ${shortTime(study)} study', textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12, color: look.ink3)),
      ]),
    );
  }
}

/// One day's column: study stacked on work, a stub for an empty day, and the day's name under it.
class _Column extends StatelessWidget {
  const _Column({required this.work, required this.study, required this.label, required this.picked,
      required this.height});
  final double work, study; // parts of the week's scale (0-1)
  final String label;
  final bool picked;
  final double height; // the tallest column

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final workH = work * height, studyH = study * height;
    final empty = workH + studyH < 3;
    return Column(mainAxisAlignment: MainAxisAlignment.end, children: [
      AnimatedContainer(
        duration: MediaQuery.disableAnimationsOf(context) ? Duration.zero : const Duration(milliseconds: 200),
        width: 28,
        height: height + 6,
        padding: const EdgeInsets.fromLTRB(4, 0, 4, 3),
        alignment: Alignment.bottomCenter,
        decoration: BoxDecoration(
          // the picked day sits in a faint full-height lane, so it is clear which day the numbers below are
          color: picked ? look.line : Colors.transparent,
          borderRadius: BorderRadius.circular(10),
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(6),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (empty) Container(height: 3, color: look.ink3.withValues(alpha: 0.35)),
            if (!empty && studyH > 0) Container(height: studyH, color: look.reactor),
            if (!empty && workH > 0) Container(height: workH, color: look.led),
          ]),
        ),
      ),
      const SizedBox(height: 6),
      Text(label, maxLines: 1, overflow: TextOverflow.clip,
          style: TextStyle(fontSize: 11, color: picked ? look.ink : look.ink3,
              fontWeight: picked ? FontWeight.w600 : FontWeight.w400)),
    ]);
  }
}

/// "● 42m work": a time with its colour dot, for the picked day's line.
class _Amount extends StatelessWidget {
  const _Amount({required this.color, required this.text, required this.label});
  final Color color;
  final String text, label;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
      const SizedBox(width: 5),
      Text(text, style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: look.ink)),
      const SizedBox(width: 3),
      Text(label, style: TextStyle(fontSize: 12, color: look.ink3)),
    ]);
  }
}

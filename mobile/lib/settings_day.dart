/// The "Your day" Settings sections (D184): Work and study, Speaking up and Routines. Before, all three and the
/// hand gestures sat in one Routines screen; each is its own screen now, with only what belongs to it.
///
/// Work-limit changes go through [SettingsData.setWork]: once today's work time is used up, the PC refuses a change
/// that loosens the limit (switching it off, more minutes, a profile off the work list, a site excluded) and the
/// fingerprint prompt opens (D183). Everything else is a plain [SettingsData.set].
library;

import 'package:material_ui/material_ui.dart';

import 'settings.dart';
import 'settings_pages.dart';

bool _on(Object? v) => v == true;

/// A list setting as words for a [WordsRow] ("worktime.profiles" -> ["Work"]).
List<String> _words(SettingsData d, String key) => [for (final w in (d[key] as List?) ?? const []) '$w'];

/// 180 -> "3 h", 150 -> "2 h 30 min", 45 -> "45 min": the limit in the section list.
String hoursAndMinutes(int minutes) {
  final (h, m) = (minutes ~/ 60, minutes % 60);
  if (h == 0) return '$m min';
  return m == 0 ? '$h h' : '$h h $m min';
}

// ---------- Work and study ----------

/// The daily work limit and what counts as work or study (v1.35, D183).
class WorkSection extends StatelessWidget {
  const WorkSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('Work limit', [
          SwitchRow(label: 'Daily work limit', help: 'Starts again at midnight', value: _on(d['worktime.enabled']),
              onChanged: (v) => d.setWork('worktime.enabled', v)),
          TextRow(label: 'Minutes of work a day', help: '180 = 3 hours', number: true, short: true,
              check: checkWhole(15, 960), value: '${d['worktime.limit_minutes'] ?? 180}',
              onSave: (v) => d.setWork('worktime.limit_minutes', int.parse(v))),
        ]),
        Group('Once the time is up', [
          TextRow(label: 'Remind again every', help: 'Minutes, while work is in front', number: true, short: true,
              check: checkWhole(1, 60), value: '${d['worktime.repeat_minutes'] ?? 10}',
              onSave: (v) => d.setWork('worktime.repeat_minutes', int.parse(v))),
          TextRow(label: 'Offer to put work away', help: 'Minutes past the limit; 0 = never', number: true,
              short: true, check: checkWhole(0, 240), value: '${d['worktime.offer_after_minutes'] ?? 30}',
              onSave: (v) => d.setWork('worktime.offer_after_minutes', int.parse(v))),
        ]),
        // these used to be only in Advanced; removing a work profile or excluding a site can loosen the limit,
        // so they go through setWork too
        Group('What counts as work', [
          WordsRow(label: 'Work Chrome profiles', help: 'Their windows count as work', words: _words(d, 'worktime.profiles'),
              onChanged: (l) => d.setWork('worktime.profiles', l)),
          WordsRow(label: 'Sites that never count', help: 'Even in a work profile (WhatsApp)',
              words: _words(d, 'worktime.exclude'), onChanged: (l) => d.setWork('worktime.exclude', l)),
        ]),
        // study never loosens the limit (a Work page is never study), so a plain set
        Group('What counts as study', [
          WordsRow(label: 'Study Chrome profiles', help: 'Their windows count as study',
              words: _words(d, 'worktime.study_profiles'), onChanged: (l) => d.set('worktime.study_profiles', l)),
          WordsRow(label: 'Study words', help: 'A page titled with one counts as study, in any profile but Work',
              words: _words(d, 'worktime.study_words'), onChanged: (l) => d.set('worktime.study_words', l)),
        ]),
      ]);
}

// ---------- Speaking up ----------

/// What Jarvis brings up by itself (D183): the master switch, each kind, and when a break is suggested.
class SpeakingUpSection extends StatelessWidget {
  const SpeakingUpSection(this.d, {super.key});
  final SettingsData d;

  // the proactive kinds (proactive.kinds on the PC) and their names here
  static const kinds = [('greeting', 'Morning greeting'), ('welcome', 'Welcome back'), ('break', 'Breaks'),
    ('late', 'Late nights'), ('failing', 'Repeated failures'), ('system', 'Battery, disk, heat'),
    ('habit', 'Habits')];

  bool _kindOn(String kind) => (d['proactive.kinds'] as List? ?? const []).contains(kind);

  /// Switch one kind on or off: the whole list goes to the PC.
  void _setKind(String kind, bool on) {
    final list = _words(d, 'proactive.kinds')..remove(kind);
    if (on) list.add(kind);
    d.set('proactive.kinds', list);
  }

  @override
  Widget build(BuildContext context) {
    final on = _on(d['routines.proactive']);
    return Column(children: [
      Group('Speaking up', [
        SwitchRow(label: 'Speak up by itself', help: 'At most one thing every 15 minutes; "not now" quiets a kind '
            'for the day', value: on, onChanged: (v) => d.set('routines.proactive', v)),
      ]),
      // the kinds can't be changed while the master switch is off: they would do nothing
      Group('What Jarvis brings up', [
        for (final (kind, label) in kinds)
          SwitchRow(label: label, value: _kindOn(kind), onChanged: on ? (v) => _setKind(kind, v) : null),
      ]),
      Group('Breaks', [
        TextRow(label: 'Suggest a break after', help: 'Minutes at the PC without a pause', number: true, short: true,
            check: checkWhole(30, 240), value: '${d['proactive.break_minutes'] ?? 90}',
            onSave: (v) => d.set('proactive.break_minutes', int.parse(v))),
      ]),
    ]);
  }
}

// ---------- Routines ----------

/// Things at set times: the morning briefing, the evening wrap-up, and the study deadline reminder.
class RoutinesSection extends StatelessWidget {
  const RoutinesSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('Morning briefing', [
          TextRow(label: 'Briefing at', help: 'Blank: at your first time at the PC', check: checkTime, short: true,
              value: '${d['routines.briefing_at'] ?? ''}', onSave: (v) => d.set('routines.briefing_at', v)),
          SwitchRow(label: 'Read Gmail', value: _on(d['routines.briefing_mail']),
              onChanged: (v) => d.set('routines.briefing_mail', v)),
          SwitchRow(label: "Read today's Calendar", value: _on(d['routines.briefing_calendar']),
              onChanged: (v) => d.set('routines.briefing_calendar', v)),
        ]),
        Group('Evening wrap-up', [
          TextRow(label: 'Wrap-up at', help: 'Blank: only when you ask', check: checkTime, short: true,
              value: '${d['routines.wrapup_at'] ?? ''}', onSave: (v) => d.set('routines.wrapup_at', v)),
        ]),
        Group('Study deadlines', [
          TextRow(label: 'Reminder hour', help: '0-23, on the day before a deadline', number: true, short: true,
              check: checkWhole(0, 23), value: '${d['study.remind_hour'] ?? 18}',
              onSave: (v) => d.set('study.remind_hour', int.parse(v))),
        ]),
      ]);
}

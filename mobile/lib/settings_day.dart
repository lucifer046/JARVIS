/// The "Your day" Settings sections (D184): Work and study, Speaking up and Routines. Before, all three and the
/// hand gestures sat in one Routines screen; each is its own screen now, with only what belongs to it. Speaking up
/// has every v1.36 kind and setting (D198), the same as the web Settings → Day page.
///
/// Work-limit changes go through [SettingsData.setWork]: once today's work time is used up, the PC refuses a change
/// that loosens the limit (switching it off, more minutes, a profile off the work list, a site excluded) and the
/// fingerprint prompt opens (D183). Everything else is a plain [SettingsData.set].
library;

import 'package:material_ui/material_ui.dart';

import 'settings.dart';
import 'settings_pages.dart';
import 'state.dart';

bool _on(Object? v) => v == true;

/// A list setting as words for a [WordsRow] ("worktime.profiles" -> ["Work"]).
List<String> _words(SettingsData d, String key) => [for (final w in (d[key] as List?) ?? const []) '$w'];

/// 180 -> "3 h", 150 -> "2 h 30 min", 45 -> "45 min": the limit in the section list.
String hoursAndMinutes(int minutes) {
  final (h, m) = (minutes ~/ 60, minutes % 60);
  if (h == 0) return '$m min';
  return m == 0 ? '$h h' : '$h h $m min';
}

// ---------- Work limit ----------

/// The daily work limit and what counts as work (v1.35, D183). Study has its own section (D277).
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
      ]);
}

// ---------- Study ----------

/// Everything about study in one place (D277: it was spread over Work and study, Routines and Speaking up): the
/// daily goal and its push, what counts as study, and the reminder before a deadline.
class StudySection extends StatelessWidget {
  const StudySection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        // D200: the daily study goal; Jarvis pushes you while you are behind it (Speaking up → Study push)
        Group('Study goal', [
          TextRow(label: 'Minutes of study a day', help: '0 = no goal', number: true, short: true,
              check: checkWhole(0, 960), value: '${d['worktime.study_goal_minutes'] ?? 120}',
              onSave: (v) => d.set('worktime.study_goal_minutes', int.parse(v))),
          TextRow(label: 'Done by', help: 'HH:MM', check: checkTime, short: true,
              value: '${d['worktime.study_by'] ?? '22:00'}', onSave: (v) => d.set('worktime.study_by', v)),
          TextRow(label: 'Push me again every', help: 'Minutes, while you are behind', number: true, short: true,
              check: checkWhole(10, 120), value: '${d['worktime.study_push_minutes'] ?? 30}',
              onSave: (v) => d.set('worktime.study_push_minutes', int.parse(v))),
        ]),
        // study never loosens the limit (a Work page is never study), so a plain set
        Group('What counts as study', [
          WordsRow(label: 'Study Chrome profiles', help: 'Their windows count as study',
              words: _words(d, 'worktime.study_profiles'), onChanged: (l) => d.set('worktime.study_profiles', l)),
          WordsRow(label: 'Study words', help: 'A page titled with one, or a video playing from a channel named with one, counts as study (not Work)',
              words: _words(d, 'worktime.study_words'), onChanged: (l) => d.set('worktime.study_words', l)),
          WordsRow(label: 'Study sites', help: 'Every page of these sites counts as study, like chatgpt.com (not Work)',
              words: _words(d, 'worktime.study_sites'), onChanged: (l) => d.set('worktime.study_sites', l)),
          SwitchRow(label: 'Claude judges other windows', help: 'Any app, by its title (the title is sent to Claude); off = only the rules above',
              value: d['worktime.study_judge'] != false, onChanged: (v) => d.set('worktime.study_judge', v)),
        ]),
        Group('Study deadlines', [
          TextRow(label: 'Reminder hour', help: '0-23, on the day before a deadline', number: true, short: true,
              check: checkWhole(0, 23), value: '${d['study.remind_hour'] ?? 18}',
              onSave: (v) => d.set('study.remind_hour', int.parse(v))),
        ]),
      ]);
}

// ---------- Speaking up ----------

/// What Jarvis brings up by itself (D183, and v1.36's 20 parts, D198): the master switch, each kind in the plan's
/// groups, and the numbers and lists those kinds use.
class SpeakingUpSection extends StatelessWidget {
  const SpeakingUpSection(this.d, {super.key});
  final SettingsData d;

  // the proactive kinds (proactive.kinds on the PC) and their names here, grouped as in
  // docs/planning/proactive-jarvis.md §4; "screen" is off until you switch it on
  static const groups = [
    ('What Jarvis brings up', [('greeting', 'Morning greeting'), ('welcome', 'Welcome back'), ('break', 'Breaks'),
      ('late', 'Late nights'), ('failing', 'Repeated failures'), ('system', 'Battery, disk, heat'),
      ('habit', 'Habits')]),
    ('Watching for you', [('messages', 'Important messages'), ('agents', 'Coding agents'),
      ('jobs', 'Downloads and installs finished'), ('health', "Jarvis's own health"), ('security', 'Security watch')]),
    ('The day ahead', [('deadline', 'Deadlines coming up'), ('calendar', 'Lectures and meetings')]),
    ('Looking after you', [('sleep', 'Sleep estimate'), ('care', 'Meals and eyes'), ('review', 'Weekly review'),
      ('leaving', 'Before you leave'), ('presence', 'Leaving and arriving (phone)')]),
    ('Suggestions', [('routine', 'Morning setup and repeated commands'), ('screen', 'Errors on screen')]),
    ('Study', [('study', 'Push me when I am behind my study goal')]),
  ];

  /// How many kinds there are (the Settings list shows "12 of 22 kinds on").
  static final int kindCount = groups.fold(0, (n, group) => n + group.$2.length);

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
      for (final (title, kinds) in groups)
        Group(named(title), [  // v1.42: "What Jarvis brings up" under the assistant's own name
          for (final (kind, label) in kinds)
            SwitchRow(label: named(label), value: _kindOn(kind), onChanged: on ? (v) => _setKind(kind, v) : null),
        ]),
      Group('Breaks and focus', [
        _minutes('Suggest a break after', 'Minutes at the PC without a pause', 'proactive.break_minutes', 90, 30, 240),
        _minutes('Focus mode lasts', "Minutes, when you don't say", 'proactive.focus_minutes', 45, 5, 240),
        _minutes('Eye break every', 'Minutes at the PC; 0 = off', 'proactive.eyes_minutes', 0, 0, 120),
        WordsRow(label: 'Meal times', help: 'HH:MM, e.g. 13:00; none = learned from your breaks',
            words: _words(d, 'proactive.meal_hours'), onChanged: (l) => d.set('proactive.meal_hours', l)),
        _minutes('Mention my sleep under', 'Hours a night (the Monday estimate)', 'proactive.sleep_hours', 7, 3, 12),
      ]),
      Group('Messages', [
        WordsRow(label: 'Important people', help: 'As their notifications name them: said at once',
            words: _words(d, 'proactive.important_people'), onChanged: (l) => d.set('proactive.important_people', l)),
        WordsRow(label: 'Urgent words', help: 'A message with one is said at once, from anyone',
            words: _words(d, 'proactive.urgent_words'), onChanged: (l) => d.set('proactive.urgent_words', l)),
      ]),
      Group('Agents, downloads and holding', [
        _minutes('Agent waiting for you', 'Minutes before it is said (and sent here)', 'proactive.agent_wait_minutes',
            3, 1, 60),
        _minutes('Agent looks stuck after', 'Minutes with nothing new', 'proactive.agent_stuck_minutes', 15, 5, 120),
        _minutes('Downloads from', 'Megabytes: smaller ones are never said', 'proactive.download_mb', 50, 1, 100000),
        _minutes('Keep what was held for', 'Hours, during a call or while you are away', 'proactive.hold_max_hours',
            3, 1, 12),
      ]),
    ]);
  }

  /// One whole-number setting with its range (the PC checks the same range again).
  Widget _minutes(String label, String help, String key, int fallback, int low, int high) => TextRow(
      label: label, help: help, number: true, short: true, check: checkWhole(low, high),
      value: '${d[key] ?? fallback}', onSave: (v) => d.set(key, int.parse(v)));
}

// ---------- Routines ----------

/// The calendars' Chrome profiles in one line ("Work, Study"); none chosen = the default profile (v1.41). The phone
/// never learns the addresses, so it can't say whether a calendar is connected: the PC's Settings, Day can.
String _calendars(SettingsData d) {
  final names = [for (final p in (d['calendar.profiles'] as List?) ?? const []) if ('$p'.isNotEmpty) '$p'];
  return names.isEmpty ? 'the default profile' : names.join(', ');
}

/// The morning briefing, the calendar reminders (v1.41) and the evening wrap-up (D277: it was Routines, which also
/// held the study deadline reminder, now in Study).
class BriefingSection extends StatelessWidget {
  const BriefingSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('Morning briefing', [
          TextRow(label: 'Briefing at', help: 'HH:MM, or "first" for your first time at the PC',
              check: checkTimeOr('first'), short: true, value: '${d['routines.briefing_at'] ?? '09:00'}',
              onSave: (v) => d.set('routines.briefing_at', v.trim().toLowerCase() == 'first' ? 'first' : v)),
          // v1.41 (D273): whose mail, by Chrome profile; important mail only
          WordsRow(label: 'Read important mail from', help: 'Chrome profiles; empty = no mail',
              words: _words(d, 'routines.mail_profiles'), onChanged: (l) => d.set('routines.mail_profiles', l)),
          SwitchRow(label: "Say today's calendar", value: _on(d['routines.briefing_calendar']),
              onChanged: (v) => d.set('routines.briefing_calendar', v)),
        ]),
        // v1.41 (D273): the calendars' addresses are set on the PC (Settings → Day), never sent to the phone
        Group('Calendar reminders', [
          // which calendars are connected; their secret addresses are added on the PC, never sent to the phone
          ReadOnlyRow(label: 'Calendar profiles', value: _calendars(d),
              why: 'Added on the PC (Settings, Day), each with its Chrome profile and secret address'),
          TextRow(label: 'Remind me before', help: 'Minutes before an event, 1-60', number: true, short: true,
              check: checkWhole(1, 60), value: '${d['calendar.lead_minutes'] ?? 10}',
              onSave: (v) => d.set('calendar.lead_minutes', int.parse(v))),
          SwitchRow(label: 'Again when a meeting starts', help: "Only if you haven't joined it",
              value: d['calendar.at_start'] != false, onChanged: (v) => d.set('calendar.at_start', v)),
          SwitchRow(label: 'Mic and camera off when joining', value: d['calendar.join_muted'] != false,
              onChanged: (v) => d.set('calendar.join_muted', v)),
          WordsRow(label: 'Never remind me about', help: 'Event names', words: _words(d, 'calendar.muted'),
              onChanged: (l) => d.set('calendar.muted', l)),
        ]),
        Group('Evening wrap-up', [
          TextRow(label: 'Wrap-up at', help: 'HH:MM, or "off" for only when you ask', check: checkTimeOr('off'),
              short: true, value: '${d['routines.wrapup_at'] ?? '22:30'}',
              onSave: (v) => d.set('routines.wrapup_at', v.trim().toLowerCase() == 'off' ? 'off' : v)),
        ]),
      ]);
}

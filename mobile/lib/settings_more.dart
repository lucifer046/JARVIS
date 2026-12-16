/// The bigger Settings sections (v1.32 part 1, D175): WhatsApp and Advanced.
///
/// WhatsApp: watching your groups, each group's mode, the limits for replies sent by themselves, what was sent
/// today, and "check now". Modes, watching, limits and the rule for each person are the owner's alone, so each change asks for the
/// fingerprint (SettingsData.signed); the PC refuses them unsigned. Advanced: every other setting, drawn from the
/// PC's schema (kind, choices, range, help), grouped by section; a protected one is read-only.
library;

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'settings.dart';
import 'settings_pages.dart';
import 'theme.dart';
import 'icons.dart';
import 'state.dart';

// ---------- WhatsApp ----------

const _modes = [
  Choice('off', 'Off', AppIcons.block), Choice('read', 'Read', AppIcons.eye),
  Choice('draft', 'Drafts', AppIcons.edit), Choice('auto', 'Auto', AppIcons.sendPlane),
];

/// What the owner can say about one person (D314); "remove" takes them off the list.
const _personRules = [
  Choice('ask', 'Always ask me', AppIcons.block), Choice('draft', 'Draft, never send', AppIcons.edit),
  Choice('skip', 'Leave out of summaries', AppIcons.eye), Choice('remove', 'Remove from the list', AppIcons.block),
];

/// Watching, the groups' modes (under a heading per community), the limits, today's sends and "check now".
class WhatsAppSection extends StatelessWidget {
  const WhatsAppSection(this.d, {super.key});
  final SettingsData d;

  Map<String, dynamic> get _limits => (d.whatsapp['limits'] as Map<String, dynamic>?) ?? {};

  /// Save the limits with one field changed (the PC takes the whole set, as the web UI sends it).
  void _limit(String key, Object value) => d.signed('whatsapp_limits', {
        'limits': {..._limits, 'context_messages': d.whatsapp['context_messages'], key: value},
      }, 'Change the WhatsApp limits');

  /// The people with their rules (D314), as the PC keeps them: [{name, rule}].
  List<Map<String, dynamic>> get _people =>
      [for (final p in d.whatsapp['people'] as List? ?? []) p as Map<String, dynamic>];

  /// Save the whole list of people (the PC takes it whole, like the web UI sends it); signed, like the limits.
  void _savePeople(List<Map<String, dynamic>> people) =>
      d.signed('whatsapp_people', {'people': people}, 'Change the rules for people in WhatsApp');

  /// The groups by community, in the order the PC lists the communities, then those in none ("" = Other groups).
  Map<String, List<Map<String, dynamic>>> _byCommunity(List<Map<String, dynamic>> groups) {
    final by = <String, List<Map<String, dynamic>>>{
      for (final c in d.whatsapp['communities'] as List? ?? []) '$c': [],
    };
    for (final g in groups) {
      by.putIfAbsent('${g['community'] ?? ''}', () => []).add(g);
    }
    by.removeWhere((name, list) => list.isEmpty); // a community with no group yet has nothing to show
    if (by.containsKey('')) by[''] = by.remove('')!; // "Other groups" last
    return by;
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final periodic = (d.whatsapp['periodic'] as Map<String, dynamic>?) ?? {};
    final groups = [for (final g in d.whatsapp['groups'] as List? ?? []) g as Map<String, dynamic>];
    final minutes = (periodic['minutes'] as num?)?.toInt() ?? 5;
    if (d.whatsapp.isEmpty) {
      return Group('WhatsApp', [Text(named('WhatsApp settings are not reachable right now (is WhatsApp set up on the PC?).'),
          style: TextStyle(fontSize: 13, color: look.ink3))]);
    }
    return Column(children: [
      Group('Watch my groups', [
        SwitchRow(label: 'Check and reply by itself', help: 'Needs your fingerprint', value: periodic['enabled'] == true,
            onChanged: (v) => d.signed('whatsapp_periodic', {'enabled': v, 'minutes': minutes},
                v ? 'Watch my WhatsApp groups' : 'Stop watching my WhatsApp groups')),
        ChoiceRow<int>(label: 'How often', choices: const [Choice(5, '5 min', AppIcons.timer),
          Choice(15, '15 min', AppIcons.timer), Choice(30, '30 min', AppIcons.timer),
          Choice(60, '1 hour', AppIcons.timer)], value: minutes,
            onChanged: (v) => d.signed('whatsapp_periodic', {'enabled': periodic['enabled'] == true, 'minutes': v},
                'Check WhatsApp every $v minutes')),
        Row2(label: 'Check now', help: 'The digest of every group with news, spoken where replies play',
            control: PressButton(label: 'Check now', icon: AppIcons.refresh, onTap: () => d.run('whatsapp_check'))),
      ]),
      // D312: one heading per community, then "Other groups" (in no community); the same read-only modes as before
      for (final entry in _byCommunity(groups).entries)
        Group(entry.key.isEmpty ? 'Other groups' : entry.key, [
          for (final g in entry.value)
            Row2(label: '${g['name']}', help: g['announcements'] == true ? 'Never sends by itself' : '',
                control: Seg<String>(choices: _modes, value: '${g['mode'] ?? 'off'}',
                    onChanged: (m) => m == g['mode'] ? null
                        : d.signed('whatsapp_mode', {'group': g['name'], 'mode': m}, 'Set ${g['name']} to $m'))),
        ]),
      if (groups.isEmpty)
        Group('Groups', [Text(named('No groups yet: pick them on the PC (Settings, WhatsApp).'),
            style: TextStyle(fontSize: 13, color: look.ink3))]),
      Group('Limits for replies sent by themselves', [
        TextRow(label: 'Longest reply', help: 'Characters', number: true, short: true, check: checkWhole(20, 2000),
            value: '${_limits['max_chars'] ?? ''}', onSave: (v) => _limit('max_chars', int.parse(v))),
        TextRow(label: 'Replies an hour at most', number: true, short: true, check: checkWhole(1, 100),
            value: '${_limits['per_hour'] ?? ''}', onSave: (v) => _limit('per_hour', int.parse(v))),
        TextRow(label: 'Quiet from', help: 'Nothing is sent by itself from then', check: checkTime, short: true,
            value: '${_limits['quiet_from'] ?? ''}', onSave: (v) => _limit('quiet_from', v)),
        TextRow(label: 'Quiet until', check: checkTime, short: true,
            value: '${_limits['quiet_to'] ?? ''}', onSave: (v) => _limit('quiet_to', v)),
        SwitchRow(label: 'Read voice notes and pictures', help: 'Voice notes (played once) go to Groq, pictures and PDFs to Claude',
            value: d.whatsapp['read_media'] == true,
            onChanged: (v) => _limit('read_media', v)),
        WordsRow(label: 'Always ask me about these topics',
            words: [for (final t in _limits['always_ask_topics'] as List? ?? []) '$t'],
            onChanged: (topics) => _limit('always_ask_topics', topics)),
      ]),
      Group('A rule for each person', [
        for (final p in _people)
          DropdownRow<String>(label: '${p['name']}', choices: _personRules, value: '${p['rule']}',
              onChanged: (rule) => _savePeople(rule == 'remove'
                  ? [for (final q in _people) if (q['name'] != p['name']) q]
                  : [for (final q in _people) q['name'] == p['name'] ? {...q, 'rule': rule} : q])),
        if (_people.isEmpty) Text('Nobody yet.', style: TextStyle(fontSize: 13, color: look.ink3)),
        TextRow(label: 'Add a person', help: 'The name as WhatsApp shows it; starts as Always ask me', value: '',
            onSave: (v) => _people.any((p) => '${p['name']}'.toLowerCase() == v.trim().toLowerCase())
                ? null : _savePeople([..._people, {'name': v.trim(), 'rule': 'ask'}])),
      ]),
      Group('Sent today', [
        for (final s in d.sent)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 5),
            child: Text('${s['time']}  ${s['group']}: ${s['text']}${s['deleted'] == true ? ' (deleted)' : ''}',
                style: TextStyle(fontSize: 13, color: look.ink2)),
          ),
        if (d.sent.isEmpty) Text('Nothing sent today.', style: TextStyle(fontSize: 13, color: look.ink3)),
      ]),
    ]);
  }
}

// ---------- Advanced ----------

/// What is wrong with [text] for a number setting [row] (its kind and range), or null when it is fine.
String? checkNumber(Map<String, dynamic> row, String text) {
  final whole = row['kind'] == 'int';
  final n = whole ? int.tryParse(text) : double.tryParse(text);
  final min = row['min'] as num?, max = row['max'] as num?;
  if (n == null) return whole ? 'A whole number' : 'A number';
  if ((min != null && n < min) || (max != null && n > max)) return 'From $min to $max';
  return null;
}

/// Every setting from the PC's schema, grouped by section, each with the control its kind needs.
class AdvancedSection extends StatelessWidget {
  const AdvancedSection(this.d, {super.key});
  final SettingsData d;

  Widget _row(Map<String, dynamic> row) {
    final key = row['key'] as String, value = d[key] ?? row['default'];
    // F167: "idle_minutes" -> "Idle minutes", and no help line that only repeats the label ("speed / speed")
    final words = key.split('.').last.replaceAll('_', ' ');
    final label = '${words[0].toUpperCase()}${words.substring(1)}';
    final help = '${row['help'] ?? ''}'.toLowerCase() == words.toLowerCase() ? '' : '${row['help'] ?? ''}';
    if (row['protected'] == true) {  // F167: a switch reads On / Off, not "true"
      return ReadOnlyRow(label: label, value: value is bool ? (value ? 'On' : 'Off') : '$value');
    }
    switch (row['kind']) {
      case 'bool':
        return SwitchRow(label: label, help: help, value: value == true, onChanged: (v) => d.set(key, v));
      case 'choice':
        return ChoiceRow<Object>(label: label, help: help,
            choices: [for (final c in row['choices'] as List) Choice<Object>(c as Object, '$c', AppIcons.dot)],
            value: value as Object, onChanged: (v) => d.set(key, v));
      case 'int':
      case 'float':
        return TextRow(label: label, help: help, number: true, short: true, value: '$value',
            check: (t) => checkNumber(row, t),
            onSave: (t) => d.set(key, row['kind'] == 'int' ? int.parse(t) : double.parse(t)));
      case 'list':
        final words = value is List && value.every((v) => v is String);
        return words
            ? WordsRow(label: label, help: help, words: [for (final v in value) '$v'], onChanged: (l) => d.set(key, l))
            : ReadOnlyRow(label: label, value: '${(value as List?)?.length ?? 0} items', why: 'Edit it at the PC');
      default:
        return TextRow(label: label, help: help, value: '${value ?? ''}', onSave: (t) => d.set(key, t));
    }
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final bySection = <String, List<Map<String, dynamic>>>{};
    for (final row in d.schema) {
      bySection.putIfAbsent(row['section'] as String, () => []).add(row);
    }
    if (bySection.isEmpty) {
      return Group('Advanced', [Text(named('Not loaded: the PC is not reachable right now.'),
          style: TextStyle(fontSize: 13, color: look.ink3))]);
    }
    return Column(children: [
      for (final section in bySection.entries)
        Group('${section.key[0].toUpperCase()}${section.key.substring(1)}', [
          for (final row in section.value) _row(row),
        ]),
    ]);
  }
}

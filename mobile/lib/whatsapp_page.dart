/// The WhatsApp page (v1.46 part 13, D314): what the PC's WhatsApp assistant has for you, on the phone.
///
/// D339 (the owner, 12-21: "the navigation to the WhatsApp section is congested"): one long page became four
/// sections, one shown at a time and switched at the top. D342: one tap opens the page, at Waiting, from the
/// WhatsApp tile in Settings and the WhatsApp card on the PC tab (they had a button per section, a second step):
///   Waiting  the replies Jarvis has ready (Send, Skip) and the scheduled sends (Cancel);
///   Groups   watching, "check now", each group's mode and how much Jarvis takes part (D336), under its community;
///   Rules    the limits for replies sent by themselves, the always-ask topics and a rule for each person;
///   Sent     what went out today.
///
/// Waiting and Later are read plainly (`whatsapp_waiting`, `whatsapp_later`: they change nothing). Send, Skip and
/// Cancel, like every change here, are the owner's alone, so each asks for the fingerprint (SettingsData.signed)
/// and the PC refuses them unsigned. Send goes through the PC's safety gate like any send. A reply is named by its
/// place AND its words, so if the list moved on (a reply sent or skipped by voice) the PC refuses and says so.
library;

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'icons.dart';
import 'pc.dart';
import 'settings.dart';
import 'settings_pages.dart';
import 'theme.dart';
import 'state.dart';
import 'widgets.dart';

/// The page's sections (D339), in the order the switcher shows them.
enum WaSection { waiting, groups, rules, sent }

const _sections = [
  Choice(WaSection.waiting, 'Waiting', AppIcons.chat), Choice(WaSection.groups, 'Groups', AppIcons.people),
  Choice(WaSection.rules, 'Rules', AppIcons.tune), Choice(WaSection.sent, 'Sent', AppIcons.clock),
];

/// Open the WhatsApp page on top of the current screen (at Waiting).
void openWhatsAppPage(BuildContext context, SettingsData d, PcLink? link) {
  hideBubble(); // the last screen's note doesn't follow you
  Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => WhatsAppPage(data: d, link: link)));
}

/// WhatsApp in one line, for its Settings tile and the PC tab's card: "Watching · 4 groups · 3 waiting".
String whatsAppSummary(SettingsData d) {
  final groups = (d.whatsapp['groups'] as List?)?.length ?? 0;
  final watching = (d.whatsapp['periodic'] as Map?)?['enabled'] == true;
  return '${watching ? 'Watching' : 'Not watching'} · $groups ${groups == 1 ? 'group' : 'groups'}'
      '${d.waiting > 0 ? ' · ${d.waiting} waiting' : ''}';
}

/// The PC tab's WhatsApp card: the same row as its Settings tile, opening the page in one tap (D342). The data is
/// read once when the card first appears (Settings may not have been opened yet), so the line has its numbers.
class WhatsAppCard extends StatefulWidget {
  const WhatsAppCard(this.d, {super.key, this.link});
  final SettingsData d;
  final PcLink? link;

  @override
  State<WhatsAppCard> createState() => _WhatsAppCardState();
}

class _WhatsAppCardState extends State<WhatsAppCard> {
  @override
  void initState() {
    super.initState();
    if (!widget.d.loaded) widget.d.load();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
      listenable: widget.d,
      builder: (context, _) => SectionTile(icon: AppIcons.chat, title: 'WhatsApp',
          summary: widget.d.loaded ? whatsAppSummary(widget.d) : '…',
          onTap: () => openWhatsAppPage(context, widget.d, widget.link)));
}

/// The page: loads Settings' WhatsApp data (once) and shows the section chosen at the top, Waiting first.
class WhatsAppPage extends StatefulWidget {
  const WhatsAppPage({super.key, required this.data, this.link});
  final SettingsData data;
  final PcLink? link;

  @override
  State<WhatsAppPage> createState() => _WhatsAppPageState();
}

class _WhatsAppPageState extends State<WhatsAppPage> {
  WaSection _on = WaSection.waiting;

  @override
  void initState() {
    super.initState();
    if (!widget.data.loaded) widget.data.load();
  }

  @override
  Widget build(BuildContext context) => SettingsScreen(
        title: 'WhatsApp',
        data: widget.data,
        link: widget.link,
        child: ListenableBuilder(
            listenable: widget.data,
            builder: (context, _) => Column(children: [
                  Padding(padding: const EdgeInsets.only(bottom: 12),
                      child: Seg<WaSection>(choices: _sections, value: _on, onChanged: (s) => setState(() => _on = s))),
                  switch (_on) {
                    WaSection.waiting => WaitingAndLater(widget.data),
                    WaSection.groups => WhatsAppGroups(widget.data),
                    WaSection.rules => WhatsAppRules(widget.data),
                    WaSection.sent => WhatsAppSent(widget.data),
                  },
                ])),
      );
}

// ---------- Waiting and Later ----------

/// The two lists. They ask the PC when they appear and again after every change (no timer: the page is short-lived).
class WaitingAndLater extends StatefulWidget {
  const WaitingAndLater(this.d, {super.key});
  final SettingsData d;

  @override
  State<WaitingAndLater> createState() => _WaitingAndLaterState();
}

class _WaitingAndLaterState extends State<WaitingAndLater> {
  List<Map<String, dynamic>> _waiting = [], _later = [];
  bool _busy = false; // a change is running: its buttons wait (a second tap must not send twice)

  @override
  void initState() {
    super.initState();
    _load();
  }

  /// Read both lists (plain commands: they change nothing); one that fails shows as empty.
  Future<void> _load() async {
    Future<List<Map<String, dynamic>>> read(String command) async {
      try {
        return [for (final e in await widget.d.post(command) as List) e as Map<String, dynamic>];
      } catch (_) {
        return [];
      }
    }

    final waiting = await read('whatsapp_waiting'), later = await read('whatsapp_later');
    widget.d.setWaiting(waiting.length); // the count on the WhatsApp tile and the PC card follows the list
    if (!mounted) return;
    setState(() {
      _waiting = waiting;
      _later = later;
    });
  }

  /// One signed change, then the lists again (what changed, or why it was refused, is in the note bubble).
  Future<void> _change(String command, Map<String, dynamic> args, String title) async {
    if (_busy) return;
    setState(() => _busy = true);
    await widget.d.signed(command, args, title);
    await _load();
    if (mounted) setState(() => _busy = false);
  }

  /// A waiting reply is named by its place, its message and its words (the PC refuses a list that moved on).
  Map<String, dynamic> _draft(Map<String, dynamic> w) =>
      {'index': w['index'], 'message_id': w['message_id'], 'group': w['group'], 'reply': w['reply']};

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final quiet = TextStyle(fontSize: 13, color: look.ink3);
    return Column(children: [
      Group('Waiting', [
        for (final w in _waiting)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text(named('${w['group']}'), style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: look.ink)),
              Text(named('${w['sender'] == '' ? 'Someone' : w['sender']} asked: ${w['question']}'), style: quiet),
              Padding(padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Text('${w['reply']}', style: TextStyle(fontSize: 14, color: look.ink))),
              Row(children: [
                PressButton(label: 'Send', icon: AppIcons.sendPlane, own: true, height: 38, busy: _busy,
                    onTap: () => _change('whatsapp_send_draft', _draft(w), 'Send this reply to ${w['group']}')),
                const SizedBox(width: 10),
                PressButton(label: 'Skip', icon: AppIcons.close, height: 38, busy: _busy,
                    onTap: () => _change('whatsapp_skip_draft', _draft(w), 'Skip this reply to ${w['group']}')),
              ]),
            ]),
          ),
        if (_waiting.isEmpty) Text('No replies waiting.', style: quiet),
      ]),
      Group('Later', [
        for (final e in _later)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text(named('${e['group']}'), style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: look.ink)),
              Text('${e['when']}${e['state'] == 'missed' ? ' (missed: asks again when you are back)' : ''}', style: quiet),
              Padding(padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Text('${e['text']}', style: TextStyle(fontSize: 14, color: look.ink))),
              Row(children: [
                PressButton(label: 'Cancel', icon: AppIcons.close, height: 38, busy: _busy,
                    onTap: () => _change('whatsapp_cancel_later', {'id': e['id']}, 'Cancel the scheduled send to ${e['group']}')),
              ]),
            ]),
          ),
        if (_later.isEmpty) Text('Nothing scheduled.', style: quiet),
      ]),
    ]);
  }
}

// ---------- Groups ----------

const _modes = [
  Choice('off', 'Off', AppIcons.block), Choice('read', 'Read', AppIcons.eye),
  Choice('draft', 'Drafts', AppIcons.edit), Choice('auto', 'Auto', AppIcons.sendPlane),
];

// D336: how much Jarvis takes part in a group it may reply in (Drafts or Auto); the announcements group stays quiet
const _involve = [
  Choice('quiet', 'Quiet', AppIcons.volumeOff), Choice('normal', 'Normal', AppIcons.chat),
  Choice('active', 'Active', AppIcons.voice),
];

/// What shows instead of a section when the PC's WhatsApp settings can't be read.
Widget _unreachable(BuildContext context) => Group('WhatsApp', [Text(
    named('WhatsApp settings are not reachable right now (is WhatsApp set up on the PC?).'),
    style: TextStyle(fontSize: 13, color: Look.of(context).ink3))]);

/// Watching, "check now", and each group's mode and involvement under a heading per community.
class WhatsAppGroups extends StatelessWidget {
  const WhatsAppGroups(this.d, {super.key});
  final SettingsData d;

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

  /// One group: its mode, and how much Jarvis takes part when it may reply there (all signed: the owner's alone).
  List<Widget> _group(Map<String, dynamic> g) => [
        Row2(label: '${g['name']}', help: g['announcements'] == true ? 'Never sends by itself' : '',
            control: Seg<String>(choices: _modes, value: '${g['mode'] ?? 'off'}',
                onChanged: (m) => m == g['mode'] ? null
                    : d.signed('whatsapp_mode', {'group': g['name'], 'mode': m}, 'Set ${g['name']} to $m'))),
        if (g['announcements'] != true && (g['mode'] == 'draft' || g['mode'] == 'auto'))
          Row2(label: 'Takes part', help: 'Quiet: only what is for you. Active: general chat too',
              control: Seg<String>(choices: _involve, value: '${g['involve'] ?? 'normal'}',
                  onChanged: (v) => v == g['involve'] ? null
                      : d.signed('whatsapp_involve', {'group': g['name'], 'level': v},
                          '${g['name']}: take part ${v == 'normal' ? 'normally' : v == 'quiet' ? 'quietly' : 'actively'}'))),
      ];

  @override
  Widget build(BuildContext context) {
    if (d.whatsapp.isEmpty) return _unreachable(context);
    final periodic = (d.whatsapp['periodic'] as Map<String, dynamic>?) ?? {};
    final groups = [for (final g in d.whatsapp['groups'] as List? ?? []) g as Map<String, dynamic>];
    final minutes = (periodic['minutes'] as num?)?.toInt() ?? 5;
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
      // D312: one heading per community, then "Other groups" (in no community)
      for (final entry in _byCommunity(groups).entries)
        Group(entry.key.isEmpty ? 'Other groups' : entry.key, [for (final g in entry.value) ..._group(g)]),
      if (groups.isEmpty)
        Group('Groups', [Text(named('No groups yet: pick them on the PC (Settings, WhatsApp).'),
            style: TextStyle(fontSize: 13, color: Look.of(context).ink3))]),
    ]);
  }
}

// ---------- Rules ----------

const _personRules = [
  Choice('ask', 'Always ask me', AppIcons.block), Choice('draft', 'Draft, never send', AppIcons.edit),
  Choice('skip', 'Leave out of summaries', AppIcons.eye), Choice('remove', 'Remove from the list', AppIcons.block),
];

/// The limits for replies sent by themselves, the always-ask topics and a rule for each person.
class WhatsAppRules extends StatelessWidget {
  const WhatsAppRules(this.d, {super.key});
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

  @override
  Widget build(BuildContext context) {
    if (d.whatsapp.isEmpty) return _unreachable(context);
    final quiet = TextStyle(fontSize: 13, color: Look.of(context).ink3);
    return Column(children: [
      Group('Limits for replies sent by themselves', [
        TextRow(label: 'Longest reply', help: 'Characters', number: true, short: true, check: checkWhole(20, 2000),
            value: '${_limits['max_chars'] ?? ''}', onSave: (v) => _limit('max_chars', int.parse(v))),
        TextRow(label: 'Replies an hour at most', number: true, short: true, check: checkWhole(1, 200),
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
        if (_people.isEmpty) Text('Nobody yet.', style: quiet),
        TextRow(label: 'Add a person', help: 'The name as WhatsApp shows it; starts as Always ask me', value: '',
            onSave: (v) => _people.any((p) => '${p['name']}'.toLowerCase() == v.trim().toLowerCase())
                ? null : _savePeople([..._people, {'name': v.trim(), 'rule': 'ask'}])),
      ]),
    ]);
  }
}

// ---------- Sent ----------

/// What went out today (yours and Jarvis's), newest as the PC lists it.
class WhatsAppSent extends StatelessWidget {
  const WhatsAppSent(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Group('Sent today', [
      for (final s in d.sent)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 5),
          child: Text('${s['time']}  ${s['group']}: ${s['text']}${s['deleted'] == true ? ' (deleted)' : ''}',
              style: TextStyle(fontSize: 13, color: look.ink2)),
        ),
      if (d.sent.isEmpty) Text('Nothing sent today.', style: TextStyle(fontSize: 13, color: look.ink3)),
    ]);
  }
}

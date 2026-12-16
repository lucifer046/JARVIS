/// The phone's Settings (v1.32 part 1, D175): what the web UI's Settings page changes, from the phone.
///
/// [SettingsData] reads the PC's settings (and the schema, brains, names list, WhatsApp) and changes them: plain
/// settings with `set`, the ones the PC keeps for the owner alone (the safety level, WhatsApp's modes, watching and
/// limits) with a fingerprint-signed change (POST /api/signed). [SettingsPage] is the list of sections under four
/// headings (D184: Jarvis, Your day, Your PC, This phone); each section is in settings_pages.dart, settings_day.dart
/// or settings_more.dart and is built from the small rows at the end of this file.
/// A change made on the PC arrives as a `setting` event and shows at once. Nothing is worked out on the phone.
library;

import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'frame.dart';
import 'pc.dart';
import 'settings_day.dart';
import 'settings_more.dart';
import 'settings_pages.dart';
import 'signer.dart';
import 'state.dart';
import 'theme.dart';
import 'updates.dart';
import 'widgets.dart';
import 'icons.dart';

// ---------- the data ----------

/// POST one command to the PC (PcLink.post), and sign a message after the fingerprint (Signer.sign).
typedef PostFn = Future<dynamic> Function(String command, [Map<String, dynamic> args]);
typedef SignFn = Future<String> Function(List<int> message, String title);

/// Everything the Settings screens show, from the PC, and the two ways to change it.
class SettingsData extends ChangeNotifier {
  SettingsData(this.post, {SignFn? sign}) : sign = sign ?? Signer.sign;
  final PostFn post;
  final SignFn sign;

  Map<String, dynamic> values = {}; // "voice.name" -> "M1" (the PC's nested settings, flattened)
  List<Map<String, dynamic>> schema = []; // one row per setting (kind, choices, range, help, protected)
  List<String> voices = [];
  Map<String, dynamic> secrets = {}; // API key name -> set or not (never a value)
  List<Map<String, dynamic>> brains = []; // who can answer now: {label, ok, why}
  List<String> vocab = []; // names Jarvis must hear right
  Map<String, dynamic> whatsapp = {}; // community, groups and modes, watching, limits
  List<Map<String, dynamic>> sent = []; // WhatsApp messages sent today
  bool handsFree = false;
  bool loaded = false;
  // "Saved", or what went wrong ("Fingerprint cancelled: nothing was approved."): shown in the note bubble above
  // the bottom edge, which hides by itself (F173; it used to be plain text at the very bottom of the screen)
  final notice = ValueNotifier<Notice?>(null);

  /// One setting's value (null when the PC hasn't said).
  Object? operator [](String key) => values[key];

  /// Read everything from the PC. Each part on its own: one that fails (WhatsApp closed) leaves the rest.
  Future<void> load() async {
    await _part(() async {
      final all = await post('settings') as Map<String, dynamic>;
      values = flatten(all['settings'] as Map<String, dynamic>? ?? {});
      voices = [for (final v in all['voices'] as List? ?? []) '$v'];
      secrets = (all['secrets'] as Map<String, dynamic>?) ?? {};
    });
    await _part(() async => schema = [for (final r in await post('settings_schema') as List) r as Map<String, dynamic>]);
    await _part(() async => brains = [for (final b in await post('brains') as List) b as Map<String, dynamic>]);
    await _part(() async => vocab = [for (final n in await post('vocab') as List) '$n']);
    await _part(() async => handsFree = await post('handsfree') == 'on');
    await _part(() async => whatsapp = await post('whatsapp') as Map<String, dynamic>);
    await _part(() async => sent = [for (final s in await post('whatsapp_sent') as List) s as Map<String, dynamic>]);
    loaded = true;
    notifyListeners();
  }

  Future<void> _part(Future<void> Function() read) async {
    try {
      await read();
    } catch (_) {
      // that part shows as empty; the others still load
    }
  }

  /// Change one plain setting. The screen shows the PC's answer; on failure the old value stays.
  Future<void> set(String key, Object? value) => _change(() async {
        final answer = await post('set', {'key': key, 'value': value});
        values[key] = answer is Map && answer.containsKey(key) ? answer[key] : value;
      });

  /// A work-limit setting (v1.35, D183). Once today's work time is used up, the PC refuses a change that loosens
  /// the limit (switching it off, more minutes) unless it is signed: then the fingerprint prompt opens and the same
  /// change goes again, signed. A tightening change is a plain [set].
  Future<void> setWork(String key, Object? value) async {
    try {
      final answer = await post('set', {'key': key, 'value': value});
      values[key] = answer is Map && answer.containsKey(key) ? answer[key] : value;
      notice.value = Notice('Saved');
      notifyListeners();
    } catch (e) {
      if (!'$e'.contains('fingerprint')) {
        notice.value = Notice(e is StateError ? e.message : '$e', failed: true);
        notifyListeners();
        return;
      }
      await signed('worklimit', {'key': key, 'value': value}, "Loosen today's work limit");
    }
  }

  /// Run any other plain command (audition, vocab, handsfree, undo, whatsapp_check …) and keep its answer.
  Future<dynamic> run(String command, [Map<String, dynamic> args = const {}]) async {
    dynamic answer;
    await _change(() async => answer = await post(command, args), saved: '');
    return answer;
  }

  /// D175: a change only the owner may make. The fingerprint prompt shows [title]; the phone signs exactly
  /// {"command", "args"} and the PC runs it once. A cancelled fingerprint changes nothing.
  Future<bool> signed(String command, Map<String, dynamic> args, String title) => _change(() async {
        final payload = jsonEncode({'command': command, 'args': args});
        final nonce = newNonce(), at = nowSeconds();
        final signature = await sign(approvalMessage('signed', payload, nonce, at), title);
        final answer = await post('signed', {'payload': payload, 'nonce': nonce, 'at': at, 'signature': signature});
        if (command == 'level') values['safety.level'] = args['level'];
        if (command == 'worklimit') values['${args['key']}'] = args['value'];
        if (command.startsWith('whatsapp_') && answer is Map<String, dynamic>) whatsapp = {...whatsapp, ...answer};
        // the PC's own words for what happened ("Sent to Tech Wing.", "Cancelled.") instead of a bare "Saved"
        if (answer is Map && answer['message'] is String) _said = answer['message'] as String;
      });

  String? _said; // what the PC said about the change just made (signed() sets it)

  /// Run one change and say how it went in the note bubble; true when it worked.
  Future<bool> _change(Future<void> Function() work, {String saved = 'Saved'}) async {
    try {
      _said = null;
      await work();
      notice.value = Notice(_said ?? saved);
      notifyListeners();
      return true;
    } catch (e) {
      // your own back press at the fingerprint is not an error: no red light for it
      final cancelled = e is SignerError && e.cancelled;
      notice.value = Notice(e is SignerError ? e.message : e is StateError ? e.message : '$e',
          failed: !cancelled, plain: cancelled);
    }
    notifyListeners();
    return false;
  }

  /// A PC event: a setting changed there (or by voice) shows here at once.
  void onEvent(Map<String, dynamic> e) {
    if (e['event'] != 'setting' || e['key'] is! String) return;
    values[e['key'] as String] = e['value'];
    notifyListeners();
  }
}

/// {"voice": {"name": "M1"}} -> {"voice.name": "M1"} (only one level deep, as config.DEFAULTS is).
Map<String, dynamic> flatten(Map<String, dynamic> nested) => {
      for (final section in nested.entries)
        if (section.value is Map)
          for (final item in (section.value as Map).entries) '${section.key}.${item.key}': item.value
        else
          section.key: section.value,
    };

/// "M1" -> "Male 1" (the voice slots: F1-F5 female, M1-M5 male).
String voiceName(String v) => '${v.startsWith('F') ? 'Female' : 'Male'} ${v.substring(1)}';

String _cap(Object? v) => v == null || '$v'.isEmpty ? '' : '${'$v'[0].toUpperCase()}${'$v'.substring(1)}';

// ---------- the list of sections ----------

/// One section of Settings: its icon, name, a one-line summary from the data, and the screen it opens.
class Section {
  const Section(this.icon, this.title, this.summary, this.body);
  final IconData icon;
  final String title;
  final String Function(SettingsData d) summary;
  final Widget Function(SettingsData d) body;
}

/// The sections under their headings (D184; regrouped in D277). One rule decides where a setting goes: a section holds
/// only what you would look for under its name, and each group inside it is one question ("what counts as work?").
/// D277 fixed what had drifted: your name and gender were in Voice, hand gestures in Hands-free, the phone's look and
/// where replies play in This phone, study in three sections, and Your PC held three unrelated things.
List<(String, List<Section>)> sections(PcLink? link, Future<void> Function()? onForget,
        {ValueListenable<String>? sayOn, void Function(String)? onSayOn}) => [
      ('You', [
        Section(AppIcons.face, 'Profile',
            (d) => '${'${d['user.name'] ?? ''}'.isEmpty ? 'Your name' : d['user.name']} · '
                '${d['user.gender'] == 'female' ? "ma'am" : 'sir'} · calls itself ${d['assistant.name'] ?? 'Jarvis'}',
            (d) => ProfileSection(d)),
        Section(AppIcons.pet, 'Look',
            (d) => '${_cap(looks.pin == 'system' ? 'like the phone' : looks.pin)} · '
                '${d['companion.enabled'] == false ? 'character hidden' : '${_cap(d['companion.character'])} on the desktop'}',
            (d) => LookSection(d)),
      ]),
      ('Talking', [
        Section(AppIcons.voice, 'Voice',
            (d) => '${d['voice.name'] is String ? voiceName(d['voice.name'] as String) : '-'} · '
                '${((d['voice.speed'] as num?) ?? 1).toStringAsFixed(2)}×${d['voice.enabled'] == false ? ' · text only' : ''}',
            (d) => VoiceSection(d, sayOn: sayOn, onSayOn: onSayOn)),
        Section(AppIcons.ear, 'Listening', (d) => '${d.handsFree ? 'Hands-free' : 'Talk button'} · ${_cap(d['stt.primary'])} first · '
            '${d.vocab.length} ${d.vocab.length == 1 ? 'name' : 'names'}', (d) => ListeningSection(d)),
        Section(AppIcons.brain, 'Brain',
            (d) => d['brain.enabled'] == false ? 'Model brains off' : 'Claude ${_cap(d['brain.model'])}'
                '${d['memory.enabled'] == false ? ' · no memory' : ''}',
            (d) => BrainSection(d)),
      ]),
      ('Your day', [
        Section(AppIcons.work, 'Work limit',
            (d) => d['worktime.enabled'] == true
                ? '${hoursAndMinutes((d['worktime.limit_minutes'] as num?)?.toInt() ?? 180)} of work a day'
                : 'No work limit',
            (d) => WorkSection(d)),
        Section(AppIcons.notes, 'Study', (d) {
          final goal = (d['worktime.study_goal_minutes'] as num?)?.toInt() ?? 120;
          return goal > 0 ? '${hoursAndMinutes(goal)} a day by ${d['worktime.study_by'] ?? '22:00'}' : 'No study goal';
        }, (d) => StudySection(d)),
        Section(AppIcons.calendar, 'Briefing and calendar',
            (d) => '${RegExp(r'^\d\d:\d\d$').hasMatch('${d['routines.briefing_at'] ?? ''}')
                ? 'Briefing ${d['routines.briefing_at']}' : 'Briefing at your first time at the PC'}'
                ' · reminders ${d['calendar.lead_minutes'] ?? 10} min before',
            (d) => BriefingSection(d)),
        Section(AppIcons.announce, 'Speaking up', (d) {
          if (d['routines.proactive'] != true) return 'Only when asked';
          final n = (d['proactive.kinds'] as List?)?.length ?? 0;
          return '$n of ${SpeakingUpSection.kindCount} kinds on';
        }, (d) => SpeakingUpSection(d)),
      ]),
      ('Connected', [
        Section(AppIcons.chat, 'WhatsApp', (d) {
          final groups = (d.whatsapp['groups'] as List?)?.length ?? 0;
          final watching = (d.whatsapp['periodic'] as Map?)?['enabled'] == true;
          return '${watching ? 'Watching' : 'Not watching'} · $groups ${groups == 1 ? 'group' : 'groups'}';
        }, (d) => WhatsAppLink(d, link: link)),
        Section(AppIcons.hand, 'Hand gestures',
            (d) => d['gesture.enabled'] == true ? 'On · camera ${d['gesture.camera_index'] ?? 0}' : 'Off',
            (d) => HandGesturesSection(d)),
        Section(AppIcons.devices, 'PC and phone', (d) => link?.info.lan ?? 'Paired',
            (d) => PhoneSection(link: link, onForget: onForget)),
      ]),
      ('Safety', [
        Section(AppIcons.shield, 'Safety and privacy',
            (d) => '${_cap(d['safety.level'])} · screen pictures: ${d['privacy.screen_to_cloud'] ?? 'ask'}',
            (d) => SafetySection(d)),
      ]),
      // this app itself: its updates from GitHub (D279, a section of their own) and every setting
      ('App', [
        Section(AppIcons.download, 'Updates', (d) => updatesSummary(), (d) => const UpdatesSection()),
        Section(AppIcons.tune, 'Advanced', (d) => 'Every setting · ${d.schema.length}', (d) => AdvancedSection(d)),
      ]),
    ];

/// The Settings screen: the sections as a list; tapping one opens it. Reads everything from the PC on open.
class SettingsPage extends StatefulWidget {
  const SettingsPage({super.key, required this.data, this.link, this.onForget, this.sayOn, this.onSayOn});
  final SettingsData data;
  final PcLink? link;
  final Future<void> Function()? onForget;
  final ValueListenable<String>? sayOn; // where replies play (D207: moved here from the dock)
  final void Function(String)? onSayOn;

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  @override
  void initState() {
    super.initState();
    widget.data.load();
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final list = sections(widget.link, widget.onForget, sayOn: widget.sayOn, onSayOn: widget.onSayOn);
    return SettingsScreen(
      title: 'Settings',
      data: widget.data,
      link: widget.link,
      child: ListenableBuilder(
        listenable: widget.data,
        builder: (context, _) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (final (heading, items) in list) ...[
            // a small heading over each set of sections, like the group titles inside them
            Padding(
              padding: const EdgeInsets.fromLTRB(6, 10, 6, 8),
              child: Text(heading.toUpperCase(), style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600,
                  letterSpacing: 0.6, color: look.ink3)),
            ),
            for (final s in items) Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTap: () {
                  hideBubble(); // F167: the last screen's note doesn't follow you
                  Navigator.of(context).push(MaterialPageRoute<void>(
                      builder: (_) => SettingsScreen(title: s.title, data: widget.data, link: widget.link,
                          child: ListenableBuilder(
                          listenable: widget.data, builder: (context, _) => s.body(widget.data)))));
                },
                child: Surface(
                  kind: Kind.card,
                  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                  child: Row(children: [
                    Icon(s.icon, size: 22, color: look.ink2),
                    const SizedBox(width: 14),
                    Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(named(s.title), style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: look.ink)),
                      const SizedBox(height: 2),
                      Text(widget.data.loaded ? named(s.summary(widget.data)) : '…', overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 13, color: look.ink3)),
                    ])),
                    Icon(AppIcons.right, color: look.ink3),
                  ]),
                ),
              ),
            ),
          ],
        ]),
      ),
    );
  }
}

/// A Settings screen's frame: the page background, a back knob and the title, and the content. Its notes ("Saved",
/// "Fingerprint cancelled …") show in the note bubble (F173).
class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key, required this.title, required this.data, required this.child, this.link});
  final String title;
  final SettingsData data;
  final Widget child;
  final PcLink? link; // for the offline banner (D179); null in tests without a PC

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  @override
  void initState() {
    super.initState();
    widget.data.notice.addListener(_show);
  }

  @override
  void dispose() {
    widget.data.notice.removeListener(_show);
    super.dispose();
  }

  /// A new note: the bubble, lit for how it went (only the screen on top shows it).
  void _show() {
    final n = widget.data.notice.value;
    if (n == null || !mounted || !(ModalRoute.of(context)?.isCurrent ?? true)) return;
    showBubble(context, n.text, tone: n.plain ? Tone.plain : n.failed ? Tone.failed : Tone.done);
  }

  @override
  Widget build(BuildContext context) {
    final (title, child) = (widget.title, widget.child);
    final look = Look.of(context);
    return Scaffold(
      backgroundColor: look.pageB,
      body: SafeArea(
        child: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(10, 10, 16, 6),
            child: Row(children: [
              IconButton(tooltip: 'Back', onPressed: () => Navigator.of(context).maybePop(),
                  icon: Icon(AppIcons.arrowLeft, color: look.ink)),
              const SizedBox(width: 4),
              Expanded(child: Text(title, style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700,
                  letterSpacing: -0.4, color: look.ink))),
            ]),
          ),
          if (widget.link case final link?)
            Padding(padding: const EdgeInsets.symmetric(horizontal: 14), child: OfflineBanner(link: link)),
          Expanded(child: ListView(padding: const EdgeInsets.fromLTRB(14, 4, 14, 24), children: [child])),
        ]),
      ),
    );
  }
}

// ---------- the rows every section is made of ----------

/// A card with a title and its rows.
class Group extends StatelessWidget {
  const Group(this.title, this.children, {super.key});
  final String title;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Surface(
        kind: Kind.card,
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(named(title), style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: look.ink)),
          const SizedBox(height: 8),
          ...children,
        ]),
      ),
    );
  }
}

/// A label and its help line over a control (or beside it when [inline]).
class Row2 extends StatelessWidget {
  const Row2({super.key, required this.label, this.help = '', required this.control, this.inline = false,
      this.error = false});
  final String label, help;
  final Widget control;
  final bool inline;
  final bool error; // the help line says what is wrong with a typed value (red)

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final words = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      // named(): "PC" reads "Mac" when Jarvis runs on a Mac, and Jarvis's own name follows a rename
      Text(named(label), style: TextStyle(fontSize: 14, fontWeight: FontWeight.w500, color: look.ink)),
      if (help.isNotEmpty) Text(named(help), style: TextStyle(fontSize: 12, color: error ? look.red : look.ink3)),
    ]);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: inline
          ? Row(children: [Expanded(child: words), const SizedBox(width: 10), control])
          : Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [words, const SizedBox(height: 8), control]),
    );
  }
}

/// An on/off setting.
class SwitchRow extends StatelessWidget {
  const SwitchRow({super.key, required this.label, this.help = '', required this.value, required this.onChanged});
  final String label, help;
  final bool value;
  final void Function(bool)? onChanged; // null = read-only

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Row2(label: label, help: help, inline: true, control: Switch(
        value: value, onChanged: onChanged, activeTrackColor: look.strongA, activeThumbColor: look.strongInk));
  }
}

/// A choice: the segmented switch for up to three short options; for more, pills in even rows (D189: every pill of
/// the row the same size, as many columns as the longest word allows).
class ChoiceRow<T> extends StatelessWidget {
  const ChoiceRow({super.key, required this.label, this.help = '', required this.choices, required this.value,
      required this.onChanged});
  final String label, help;
  final List<Choice<T>> choices;
  final T value;
  final void Function(T) onChanged;

  @override
  Widget build(BuildContext context) {
    final short = choices.length <= 3 && choices.every((c) => c.label.length <= 9);
    return Row2(label: label, help: help, control: short
        ? Seg<T>(choices: choices, value: value, onChanged: onChanged)
        : LayoutBuilder(builder: (context, box) => evenGrid([
            for (final c in choices)
              ChoicePill(label: c.label, chosen: c.value == value, onTap: () => onChanged(c.value)),
          ], fitColumns([for (final c in choices) c.label], box.maxWidth))));
  }
}

/// One choice from a list, as a dropdown: a field like a text box showing the chosen option, which opens a menu of
/// the options right under it (the chosen one ticked). For a choice whose options are long words, where a row of
/// buttons would wrap (Gender's "Female (ma'am)"). The menu is the app's popup surface, so it follows the look.
class DropdownRow<T> extends StatelessWidget {
  const DropdownRow({super.key, required this.label, this.help = '', required this.choices, required this.value,
      required this.onChanged});
  final String label, help;
  final List<Choice<T>> choices;
  final T value;
  final void Function(T) onChanged;

  /// Open the menu under the field (showMenu moves it up when there is no room below) and set what is picked.
  /// [context] is the field's own, so the menu is measured from the field and as wide as it.
  Future<void> _open(BuildContext context) async {
    final look = Look.of(context);
    final field = context.findRenderObject() as RenderBox?;
    if (field == null) return;
    final overlay = Overlay.of(context).context.findRenderObject() as RenderBox;
    final topLeft = field.localToGlobal(Offset(0, field.size.height + 6), ancestor: overlay);
    final picked = await showMenu<T>(
      context: context,
      position: RelativeRect.fromLTRB(topLeft.dx, topLeft.dy, overlay.size.width - topLeft.dx - field.size.width,
          overlay.size.height - topLeft.dy),
      constraints: BoxConstraints.tightFor(width: field.size.width),
      color: look.sheetA,
      surfaceTintColor: Colors.transparent,
      elevation: 8,
      shadowColor: look.shade.withValues(alpha: 0.35),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18), side: BorderSide(color: look.line)),
      items: [
        for (final c in choices)
          PopupMenuItem<T>(
            value: c.value,
            height: 46,
            child: Row(children: [
              Expanded(child: Text(c.label, style: TextStyle(fontSize: 15, color: c.value == value ? look.accent : look.ink,
                  fontWeight: c.value == value ? FontWeight.w600 : FontWeight.w400))),
              if (c.value == value) Icon(AppIcons.check, size: 18, color: look.accent),
            ]),
          ),
      ],
    );
    if (picked != null && picked != value) onChanged(picked);
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final shown = choices.where((c) => c.value == value).map((c) => c.label).firstOrNull ?? 'Choose';
    return Row2(label: label, help: help, control: Builder(builder: (field) => Semantics(
      button: true,
      label: '$label: $shown',
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: () => _open(field),
        child: Surface(
          kind: Kind.well,
          radius: 14,
          height: 44,
          padding: const EdgeInsets.symmetric(horizontal: 14),
          child: Row(children: [
            Expanded(child: Text(shown, style: TextStyle(fontSize: 15, color: look.ink), overflow: TextOverflow.ellipsis)),
            Icon(AppIcons.chevronDown, size: 20, color: look.ink2),
          ]),
        ),
      ),
    )));
  }
}

/// A text or number setting: typed, then saved with the tick. [check] says what is wrong with a value, or null.
class TextRow extends StatefulWidget {
  const TextRow({super.key, required this.label, this.help = '', required this.value, required this.onSave,
      this.number = false, this.check, this.short = false});
  final String label, help, value;
  final void Function(String) onSave;
  final bool number;
  final String? Function(String)? check;
  final bool short; // F167: a number or a time sits on the label's line in a small field (not a full-width box)

  @override
  State<TextRow> createState() => _TextRowState();
}

class _TextRowState extends State<TextRow> {
  late final _text = TextEditingController(text: widget.value);
  String? _wrong;

  @override
  void didUpdateWidget(TextRow old) {
    super.didUpdateWidget(old);
    if (old.value != widget.value) _text.text = widget.value; // changed on the PC
  }

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _save() {
    final wrong = widget.check?.call(_text.text.trim());
    setState(() => _wrong = wrong);
    if (wrong == null) widget.onSave(_text.text.trim());
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final field = Surface(
      kind: Kind.well,
      radius: 14,
      height: 40,
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Center(child: TextField(
        controller: _text,
        textAlign: widget.short ? TextAlign.center : TextAlign.start,
        keyboardType: widget.number ? const TextInputType.numberWithOptions(decimal: true) : TextInputType.text,
        onSubmitted: (_) => _save(),
        style: TextStyle(fontSize: 14, color: _wrong == null ? look.ink : look.red),
        decoration: InputDecoration(border: InputBorder.none, isDense: true, contentPadding: EdgeInsets.zero,
            hintText: widget.short && !widget.number ? 'HH:MM' : null, hintStyle: TextStyle(color: look.ink3)),
      )),
    );
    final tick = IconButton(tooltip: 'Save ${widget.label}', onPressed: _save, visualDensity: VisualDensity.compact,
        icon: Icon(AppIcons.check, color: look.ink2));
    final help = _wrong ?? widget.help;
    if (widget.short) {
      return Row2(label: widget.label, help: help, inline: true, error: _wrong != null,
          control: Row(mainAxisSize: MainAxisSize.min, children: [SizedBox(width: 88, child: field), tick]));
    }
    return Row2(label: widget.label, help: help, error: _wrong != null,
        control: Row(children: [Expanded(child: field), tick]));
  }
}

/// A list of words (names, topics, people): each with ✕, and a field to add one. [onChanged] gets the whole list.
class WordsRow extends StatefulWidget {
  const WordsRow({super.key, required this.label, this.help = '', required this.words, required this.onChanged});
  final String label, help;
  final List<String> words;
  final void Function(List<String>) onChanged;

  @override
  State<WordsRow> createState() => _WordsRowState();
}

class _WordsRowState extends State<WordsRow> {
  final _text = TextEditingController();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _add() {
    final word = _text.text.trim();
    _text.clear();
    if (word.isEmpty || widget.words.any((w) => w.toLowerCase() == word.toLowerCase())) return;
    widget.onChanged([...widget.words, word]);
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Row2(label: widget.label, help: widget.help, control: Column(crossAxisAlignment: CrossAxisAlignment.start,
        children: [
      if (widget.words.isNotEmpty) ...[ // F167: no empty gap above the field when the list is empty
        Wrap(spacing: 6, runSpacing: 6, children: [
          for (final w in widget.words)
            InputChip(label: Text(w), onDeleted: () => widget.onChanged([...widget.words]..remove(w)),
                deleteButtonTooltipMessage: 'Remove $w', backgroundColor: look.cream3,
                labelStyle: TextStyle(fontSize: 13, color: look.ink)),
        ]),
        const SizedBox(height: 6),
      ],
      Row(children: [
        Expanded(child: Surface(kind: Kind.well, radius: 14, padding: const EdgeInsets.symmetric(horizontal: 12),
            child: TextField(controller: _text, onSubmitted: (_) => _add(), style: TextStyle(fontSize: 14, color: look.ink),
                decoration: InputDecoration(border: InputBorder.none, isDense: true, hintText: 'Add …',
                    hintStyle: TextStyle(color: look.ink3))))),
        IconButton(tooltip: 'Add to ${widget.label}', onPressed: _add, icon: Icon(AppIcons.plus, color: look.ink)),
      ]),
    ]));
  }
}

/// A setting only the PC changes: its value and why it can't be changed here.
class ReadOnlyRow extends StatelessWidget {
  const ReadOnlyRow({super.key, required this.label, required this.value, this.why = 'Change it at the PC'});
  final String label, value, why;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Row2(label: label, help: why, inline: true,
        control: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 150),
            child: Text(named(value), overflow: TextOverflow.ellipsis, textAlign: TextAlign.end,
                style: monoStyle(look, size: 12, colour: look.ink2))));
  }
}

/// The [Choice] list for plain string options ("low" -> "Low").
List<Choice<String>> wordChoices(List<String> values, [IconData icon = AppIcons.dot]) =>
    [for (final v in values) Choice(v, _cap(v), icon)];

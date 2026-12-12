/// The Settings sections that are plain settings (v1.32 part 1, D175; regrouped in D184, and again in D277 so each
/// setting sits where you would look for it): Profile, Look, Voice, Listening, Brain, Hand gestures, Safety and
/// privacy, and PC and phone. Each is a column of rows from
/// settings.dart; every change goes to the PC at once (SettingsData.set), and the safety level needs the fingerprint
/// (SettingsData.signed). The "Your day" sections are in settings_day.dart; WhatsApp and Advanced in
/// settings_more.dart.
library;

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'pc.dart';
import 'settings.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';
import 'icons.dart';

bool _on(Object? v) => v == true;

/// "08:00", "" or a wrong time: null when it is a time (or blank), else what is wrong.
String? checkTime(String v) =>
    v.isEmpty || RegExp(r'^([01]\d|2[0-3]):[0-5]\d$').hasMatch(v) ? null : 'Write the time as HH:MM, e.g. 08:00';

/// D201: a time, or one [word] that means "no fixed time" ("first" for the briefing, "off" for the wrap-up).
String? Function(String) checkTimeOr(String word) =>
    (v) => v.trim().toLowerCase() == word ? null : (checkTime(v) == null ? null : 'HH:MM, e.g. 09:00, or "$word"');

/// A whole number from [min] to [max]: null when it is one, else what is wrong.
String? Function(String) checkWhole(int min, int max) => (v) {
      final n = int.tryParse(v);
      return n != null && n >= min && n <= max ? null : 'A whole number from $min to $max';
    };

// ---------- Voice ----------

/// The ten voices (▶ plays a sample on the PC; Male / Female), how fast, the quality (D227), and out
/// loud or text only.
/// F167: the voices are two equal columns, Female and Male, one tile per voice (they wrapped into ragged rows).
class VoiceSection extends StatelessWidget {
  const VoiceSection(this.d, {super.key, this.sayOn, this.onSayOn});
  final SettingsData d;
  final ValueListenable<String>? sayOn; // where replies play: phone | pc | both (kept per connection by home.dart)
  final void Function(String)? onSayOn;

  /// One column of voices: its heading, then a tile per voice.
  Widget _column(BuildContext context, String heading, List<String> voices) {
    final look = Look.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Padding(padding: const EdgeInsets.only(left: 4, bottom: 8),
          child: Text(heading, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: look.ink3))),
      for (final v in voices) Padding(padding: const EdgeInsets.only(bottom: 8), child: _tile(look, v)),
    ]);
  }

  Widget _tile(Look look, String v) {
    final on = v == d['voice.name'];
    final ink = on ? look.strongInk : look.ink;
    return GestureDetector(
      onTap: () => d.set('voice.name', v),
      child: Surface(
        kind: on ? Kind.strong : Kind.btn,
        radius: 16,
        height: 52,
        padding: const EdgeInsets.only(left: 14, right: 4),
        child: Row(children: [
          if (on) ...[Icon(AppIcons.check, size: 16, color: ink), const SizedBox(width: 6)],
          Expanded(child: Text(voiceName(v), overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink))),
          IconButton(tooltip: 'Hear ${voiceName(v)}', visualDensity: VisualDensity.compact,
              onPressed: () => d.run('audition', {'voice': v}),
              icon: Icon(AppIcons.playCircle, size: 24, color: on ? look.strongInk : look.ink2)),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final speed = (d['voice.speed'] as num?)?.toDouble() ?? 1.0;
    final female = [for (final v in d.voices) if (v.startsWith('F')) v];
    final male = [for (final v in d.voices) if (!v.startsWith('F')) v];
    return Column(children: [
      Group('Voice', [
        Text(named('Tap a voice to use it; the play button plays a sample on the PC.'),
            style: TextStyle(fontSize: 12, color: look.ink3)),
        const SizedBox(height: 12),
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(child: _column(context, 'FEMALE', female)),
          const SizedBox(width: 10),
          Expanded(child: _column(context, 'MALE', male)),
        ]),
      ]),
      Group('How it sounds', [
        // F167: the value on the label's line and a plain track (the 12 tick dots looked like noise)
        Row2(label: 'Speed', inline: true, control: Text('${speed.toStringAsFixed(2)}×',
            style: monoStyle(look, size: 14, colour: look.ink))),
        SliderTheme(
          data: SliderTheme.of(context).copyWith(tickMarkShape: SliderTickMarkShape.noTickMark,
              activeTrackColor: look.strongA, thumbColor: look.strongA, overlayColor: look.strongA.withValues(alpha: 0.12)),
          child: Slider(value: speed.clamp(0.8, 1.4), min: 0.8, max: 1.4, divisions: 12, onChanged: (_) {},
              onChangeEnd: (v) => d.set('voice.speed', double.parse(v.toStringAsFixed(2)))),
        ),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text('Slower', style: TextStyle(fontSize: 12, color: look.ink3)),
          Text('Faster', style: TextStyle(fontSize: 12, color: look.ink3)),
        ]),
        const SizedBox(height: 6),
        // D237: Quality is Supertonic's; a weak PC's Phonon voice has no such setting, so the row is left out
        if (d['voice.engine'] != 'phonon')
          ChoiceRow<int>(label: 'Quality', help: 'Best sounds clearer and answers a little later', choices: const [
            Choice(2, 'Fast', AppIcons.bolt), Choice(4, 'Balanced', AppIcons.speed), Choice(8, 'Best', AppIcons.hourglass)],
              value: (d['voice.steps'] as num?)?.toInt() ?? 8, onChanged: (v) => d.set('voice.steps', v)),
        SwitchRow(label: 'Speak replies out loud', help: 'Off: text only',
            value: d['voice.enabled'] != false, onChanged: (v) => d.set('voice.enabled', v)),
      ]),
      // D277: where replies play is about how it sounds, so it sits with the voice (it was in This phone; D207 made
      // it a setting when it left the dock)
      if (sayOn != null && onSayOn != null)
        Group('Replies', [
          ValueListenableBuilder<String>(valueListenable: sayOn!, builder: (context, where, _) => ChoiceRow<String>(
              label: 'Where replies play',
              choices: const [Choice('phone', 'This phone', AppIcons.phone), Choice('pc', 'PC', AppIcons.pc),
                Choice('both', 'Both', AppIcons.devices)],
              value: where, onChanged: onSayOn!)),
        ]),
    ]);
  }
}

// ---------- Profile ----------

/// You: your name, how it addresses you, and what you call it (D277: they were the first group of Voice).
class ProfileSection extends StatelessWidget {
  const ProfileSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        // the names, as on the PC's You page: yours and how it addresses you (v1.39), and what you call it (v1.42,
        // D274: it answers to that name and to Jarvis, and says the new name everywhere)
        Group('Names', [
          TextRow(label: 'Your name', help: 'How it greets you; blank = your login name',
              value: '${d['user.name'] ?? ''}', onSave: (v) => d.set('user.name', v.trim())),
          DropdownRow<String>(label: 'Gender', help: "It calls you sir or ma'am",
              choices: const [Choice('', 'Not set', AppIcons.dot), Choice('male', 'Male (sir)', AppIcons.face),
                Choice('female', "Female (ma'am)", AppIcons.face)],
              value: '${d['user.gender'] ?? ''}', onChanged: (v) => d.set('user.gender', v)),
          TextRow(label: 'Its name', help: 'What you call it ("hi Friday"); blank = Jarvis',
              value: '${d['assistant.name'] ?? 'Jarvis'}', onSave: (v) => d.set('assistant.name', v.trim().isEmpty ? 'Jarvis' : v.trim())),
        ]),
      ]);
}

// ---------- Listening ----------

/// How it listens: the talk key or hands-free, which engine's words win, and the names it must hear right (D277: the
/// hands-free switch was in Hands-free, beside the camera gestures).
class ListeningSection extends StatelessWidget {
  const ListeningSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('Listening', [
          SwitchRow(label: 'Hands-free', help: 'Paused for now (D176): use the talk button or Super+Z', value: d.handsFree,
              onChanged: (v) async {
                await d.run('handsfree', {'on': v});
                d.handsFree = await d.post('handsfree') == 'on';
              }),
        ]),
        Group('Speech', [
          ChoiceRow<String>(label: 'Whose words win', help: 'Groq hears Hindi and Hinglish too',
              choices: const [Choice('groq', 'Groq', AppIcons.language), Choice('cloud', 'Cloud', AppIcons.cloud)],
              value: '${d['stt.primary'] ?? 'groq'}', onChanged: (v) => d.set('stt.primary', v)),
        ]),
        Group(named('Names Jarvis must hear right'), [
          WordsRow(label: 'Names', help: named('People, groups and words Jarvis keeps mishearing'), words: d.vocab,
              onChanged: (names) async {
                final saved = await d.run('vocab', {'names': names});
                if (saved is List) d.vocab = [for (final n in saved) '$n'];
              }),
        ]),
      ]);
}

// ---------- Hand gestures ----------

/// Moving and clicking with your hand in front of the camera (D184: out of Routines; D277: a section of its own, out
/// of Hands-free, since it isn't listening).
class HandGesturesSection extends StatelessWidget {
  const HandGesturesSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('Hand gestures', [
          SwitchRow(label: 'Hand gestures', help: 'Move and click with your hand in front of the camera',
              value: _on(d['gesture.enabled']), onChanged: (v) => d.set('gesture.enabled', v)),
          TextRow(label: 'Camera', help: '0 = the first camera', number: true, short: true, check: checkWhole(0, 9),
              value: '${d['gesture.camera_index'] ?? 0}', onSave: (v) => d.set('gesture.camera_index', int.parse(v))),
        ]),
      ]);
}

// ---------- Brain ----------

/// Claude: on or off, model, effort, manner and Sonnet; who answers questions (D226); memory; and who can answer now. Screen pictures are in
/// Safety and privacy (D184).
class BrainSection extends StatelessWidget {
  const BrainSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Column(children: [
      Group('Claude', [
        SwitchRow(label: 'Model brains', help: 'Off: instant rules only', value: d['brain.enabled'] != false,
            onChanged: (v) => d.set('brain.enabled', v)),
        ChoiceRow<String>(label: 'Model', choices: const [Choice('haiku', 'Haiku', AppIcons.bolt),
          Choice('sonnet', 'Sonnet', AppIcons.brain)],
            value: '${d['brain.model'] ?? 'haiku'}', onChanged: (v) => d.set('brain.model', v)),
        ChoiceRow<String>(label: 'Effort', help: 'How long Claude thinks', choices: const [
          Choice('low', 'Quick', AppIcons.speed), Choice('medium', 'Medium', AppIcons.hourglass),
          Choice('high', 'Thorough', AppIcons.hourglass)],
            value: '${d['brain.effort'] ?? 'low'}', onChanged: (v) => d.set('brain.effort', v)),
        ChoiceRow<String>(label: 'Manner', choices: [Choice('jarvis', assistantName.value, AppIcons.face),
          Choice('plain', 'Plain', AppIcons.notes)],
            value: '${d['brain.persona'] ?? 'jarvis'}', onChanged: (v) => d.set('brain.persona', v)),
        SwitchRow(label: 'Sonnet for other work', help: 'The screen agent and research reports (off: Haiku)',
            value: d['brain.sonnet'] != false, onChanged: (v) => d.set('brain.sonnet', v)),
      ]),
      Group('Questions', [
        ChoiceRow<String>(label: 'Answered by', help: 'Assignments, quizzes, concepts, the question on your screen',
            choices: const [Choice('haiku', 'Haiku', AppIcons.bolt), Choice('sonnet', 'Sonnet', AppIcons.brain)],
            value: '${d['brain.question_model'] ?? 'sonnet'}', onChanged: (v) => d.set('brain.question_model', v)),
        ChoiceRow<String>(label: 'Effort', help: 'More thinks longer and answers later', choices: const [
          Choice('low', 'Low', AppIcons.speed), Choice('medium', 'Medium', AppIcons.hourglass),
          Choice('high', 'High', AppIcons.hourglass)],
            value: '${d['brain.question_effort'] ?? 'medium'}',
            onChanged: (v) => d.set('brain.question_effort', v)),
      ]),
      Group('Memory', [
        SwitchRow(label: 'Memory', help: 'Remembered facts go with each request',
            value: d['memory.enabled'] != false, onChanged: (v) => d.set('memory.enabled', v)),
      ]),
      Group('Who can answer now', [
        for (final b in d.brains)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Row(children: [
              InfoChip(b['ok'] == true ? 'ready' : 'not now', led: b['ok'] == true),
              const SizedBox(width: 10),
              Expanded(child: Text(
                  '${b['label']}${b['ok'] == true || '${b['why'] ?? ''}'.isEmpty ? '' : ': ${b['why']}'}',
                  style: TextStyle(fontSize: 13, color: look.ink2))),
            ]),
          ),
        if (d.brains.isEmpty) Text('Not known right now.', style: TextStyle(fontSize: 13, color: look.ink3)),
      ]),
    ]);
  }
}

// ---------- Safety ----------

/// The safety level (changed only with the fingerprint, D175), what may see your screen, and undo.
class SafetySection extends StatelessWidget {
  const SafetySection(this.d, {super.key});
  final SettingsData d;

  static const _what = {
    'ask': 'Every change asks first.',
    'task': 'Ordinary changes just happen; closing apps, sleep and shut down ask.',
    'free': 'Nothing asks: said first, then done. From the phone: your fingerprint. '
        'Deleting or moving files and spending money still ask.',
  };

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final level = '${d['safety.level'] ?? 'task'}';
    return Column(children: [
      Group('Safety level', [
        ChoiceRow<String>(label: 'Level', help: 'Changing it needs your fingerprint',
            choices: const [Choice('ask', 'Ask', AppIcons.question),
              Choice('task', 'Task', AppIcons.done), Choice('free', 'Free', AppIcons.bolt)],
            value: level,
            onChanged: (v) => v == level ? null : d.signed('level', {'level': v}, 'Set the safety level to ${v[0].toUpperCase()}${v.substring(1)}')),
        Text(_what[level] ?? '', style: TextStyle(fontSize: 13, height: 1.4, color: look.ink2)),
        const SizedBox(height: 8),
      ]),
      // D184: moved here from Brain: both are about who sees your screen
      Group('Pictures of your screen', [
        ChoiceRow<String>(label: 'To Claude', choices: const [Choice('ask', 'Ask', AppIcons.question),
          Choice('always', 'Always', AppIcons.check), Choice('never', 'Never', AppIcons.block)],
            value: '${d['privacy.screen_to_cloud'] ?? 'ask'}', onChanged: (v) => d.set('privacy.screen_to_cloud', v)),
        ChoiceRow<String>(label: 'Screen agent', help: 'Ask after each start, or never ask',
            choices: const [Choice('ask', 'Ask', AppIcons.question), Choice('allow', "Don't ask", AppIcons.check)],
            value: '${d['privacy.screen_agent'] ?? 'ask'}', onChanged: (v) => d.set('privacy.screen_agent', v)),
      ]),
      Group('Undo', [
        Row2(label: 'Undo the last action', help: 'Puts back what can be put back (a moved window, a setting …)',
            control: PressButton(label: 'Undo', icon: AppIcons.undo, onTap: () => d.run('undo'))),
      ]),
    ]);
  }
}

// ---------- Look ----------

/// How things look: this phone's light or dark (kept on the phone, not the PC), the character on the PC's desktop
/// and how it shows (D277: the light or dark choice was in This phone, the character in Your PC).
class LookSection extends StatelessWidget {
  const LookSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('This phone', [
          ListenableBuilder(listenable: looks, builder: (context, _) => ChoiceRow<String>(label: 'Light or dark',
              choices: const [Choice('system', 'Phone', AppIcons.followPhone),
                Choice('light', 'Light', AppIcons.sun), Choice('dark', 'Dark', AppIcons.moon)],
              value: looks.pin, onChanged: looks.setPin)),
        ]),
        Group('Desktop character', [
          ChoiceRow<String>(label: 'Character', help: "The phone's colours follow it", choices: [
            for (final c in characters) Choice(c, '${c[0].toUpperCase()}${c.substring(1)}', AppIcons.pet)],
              value: '${d['companion.character'] ?? 'jarvis'}', onChanged: (v) => d.set('companion.character', v)),
          ChoiceRow<String>(label: 'Size', choices: const [Choice('small', 'Small', AppIcons.sizeSmall),
            Choice('medium', 'Medium', AppIcons.sizeMedium), Choice('large', 'Large', AppIcons.sizeLarge)],
              value: '${d['companion.size'] ?? 'medium'}', onChanged: (v) => d.set('companion.size', v)),
        ]),
        Group('How it shows', [
          SwitchRow(label: 'Show it', value: d['companion.enabled'] != false,
              onChanged: (v) => d.set('companion.enabled', v)),
          SwitchRow(label: 'Speech bubble', value: d['companion.bubble'] != false,
              onChanged: (v) => d.set('companion.bubble', v)),
          SwitchRow(label: 'Calm', help: 'Fewer, slower animations', value: _on(d['companion.calm']),
              onChanged: (v) => d.set('companion.calm', v)),
          SwitchRow(label: 'Visible in screen shares', value: _on(d['companion.show_in_shares']),
              onChanged: (v) => d.set('companion.show_in_shares', v)),
        ]),
      ]);
}

// ---------- PC and phone ----------

/// The link between this phone and the PC: the PC's addresses, what only the PC can change, and forgetting it (D277:
/// the phone's look moved to Look, where replies play to Voice).
class PhoneSection extends StatelessWidget {
  const PhoneSection({super.key, this.link, this.onForget});
  final PcLink? link;
  final Future<void> Function()? onForget;

  @override
  Widget build(BuildContext context) {
    final info = link?.info;
    return Column(children: [
      Group('The PC', [
        ReadOnlyRow(label: 'Wi-Fi address', value: info?.lan ?? '-', why: 'Found when you paired'),
        ReadOnlyRow(label: 'Tailscale', value: info?.tailscale ?? 'none', why: 'Reaches the PC away from home'),
        ReadOnlyRow(label: 'Link', value: link?.state.name ?? '-', why: 'Reconnects by itself'),
      ]),
      Group('Only at the PC', [
        const ReadOnlyRow(label: 'API keys', value: 'hidden', why: 'Set them on the PC (Settings, You & keys)'),
        ReadOnlyRow(label: 'Phone access', value: 'PC only', why: named('Who may reach Jarvis is changed at the PC')),
      ]),
      if (onForget != null)
        PressButton(label: 'Forget this PC', icon: AppIcons.unlink, onTap: () async {
          // D185: the one place left to forget the PC (the menu that also had it is gone), so it asks first
          if (!await _sure(context)) return;
          if (!context.mounted) return;
          Navigator.of(context).popUntil((route) => route.isFirst);
          await onForget!();
        }),
    ]);
  }
}

/// "Forget this PC?": true only on Forget (pairing again is needed afterwards).
Future<bool> _sure(BuildContext context) async {
  final look = Look.of(context);
  return await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          backgroundColor: look.cardA,
          title: Text('Forget this PC?', style: TextStyle(color: look.ink)),
          content: Text('This phone will need to be paired again.', style: TextStyle(color: look.ink2)),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: Text('Keep', style: TextStyle(color: look.ink))),
            TextButton(onPressed: () => Navigator.pop(c, true), child: Text('Forget', style: TextStyle(color: look.red))),
          ],
        ),
      ) ??
      false;
}

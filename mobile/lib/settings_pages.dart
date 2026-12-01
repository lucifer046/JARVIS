/// The Settings sections that are plain settings (v1.32 part 1, D175; regrouped in D184): Voice, Hearing,
/// Hands-free, Brain, Safety and privacy, Desktop character and This phone. Each is a column of rows from
/// settings.dart; every change goes to the PC at once (SettingsData.set), and the safety level needs the fingerprint
/// (SettingsData.signed). The "Your day" sections are in settings_day.dart; WhatsApp and Advanced in
/// settings_more.dart.
library;

import 'package:material_ui/material_ui.dart';

import 'android.dart';
import 'controls.dart';
import 'pc.dart';
import 'settings.dart';
import 'theme.dart';
import 'widgets.dart';

bool _on(Object? v) => v == true;

/// "08:00", "" or a wrong time: null when it is a time (or blank), else what is wrong.
String? checkTime(String v) =>
    v.isEmpty || RegExp(r'^([01]\d|2[0-3]):[0-5]\d$').hasMatch(v) ? null : 'Write the time as HH:MM, e.g. 08:00';

/// A whole number from [min] to [max]: null when it is one, else what is wrong.
String? Function(String) checkWhole(int min, int max) => (v) {
      final n = int.tryParse(v);
      return n != null && n >= min && n <= max ? null : 'A whole number from $min to $max';
    };

// ---------- Voice ----------

/// The ten voices (▶ plays a sample on the PC; each tile shows its Phonon name, D178), how fast, and out loud or
/// text only.
/// F167: the voices are two equal columns, Female and Male, one tile per voice (they wrapped into ragged rows).
class VoiceSection extends StatelessWidget {
  const VoiceSection(this.d, {super.key});
  final SettingsData d;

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
          if (on) ...[Icon(Icons.check_rounded, size: 16, color: ink), const SizedBox(width: 6)],
          Expanded(child: Text(d.voiceNames[v] ?? voiceName(v), overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink))),
          IconButton(tooltip: 'Hear ${voiceName(v)}', visualDensity: VisualDensity.compact,
              onPressed: () => d.run('audition', {'voice': v}),
              icon: Icon(Icons.play_circle_outline_rounded, size: 24, color: on ? look.strongInk : look.ink2)),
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
        Text('Tap a voice to use it; the play button plays a sample on the PC.',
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
          // D178: Phonon's speed reaches 1.25x (beyond that it gets slower again)
          child: Slider(value: speed.clamp(0.8, 1.25), min: 0.8, max: 1.25, divisions: 9, onChanged: (_) {},
              onChangeEnd: (v) => d.set('voice.speed', double.parse(v.toStringAsFixed(2)))),
        ),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text('Slower', style: TextStyle(fontSize: 12, color: look.ink3)),
          Text('Faster', style: TextStyle(fontSize: 12, color: look.ink3)),
        ]),
        const SizedBox(height: 6),
        SwitchRow(label: 'Speak replies out loud', help: 'Off: text only',
            value: d['voice.enabled'] != false, onChanged: (v) => d.set('voice.enabled', v)),
      ]),
    ]);
  }
}

// ---------- Hearing ----------

/// How Jarvis turns your speech into words: which engine wins, and the names it must hear right.
class HearingSection extends StatelessWidget {
  const HearingSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('Speech', [
          ChoiceRow<String>(label: 'Whose words win', help: 'Groq hears Hindi and Hinglish too',
              choices: const [Choice('groq', 'Groq', Icons.translate_outlined), Choice('cloud', 'Cloud', Icons.cloud_outlined)],
              value: '${d['stt.primary'] ?? 'groq'}', onChanged: (v) => d.set('stt.primary', v)),
        ]),
        Group('Names Jarvis must hear right', [
          WordsRow(label: 'Names', help: 'People, groups and words Jarvis keeps mishearing', words: d.vocab,
              onChanged: (names) async {
                final saved = await d.run('vocab', {'names': names});
                if (saved is List) d.vocab = [for (final n in saved) '$n'];
              }),
        ]),
      ]);
}

// ---------- Hands-free ----------

/// Ways to give Jarvis a command without the keyboard: listening for "Jarvis" and hand gestures with the camera.
/// D184: the gestures were in Routines, where nothing else was about controlling the PC.
class HandsFreeSection extends StatelessWidget {
  const HandsFreeSection(this.d, {super.key});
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
        Group('Hand gestures', [
          SwitchRow(label: 'Hand gestures', help: 'Move and click with your hand in front of the camera',
              value: _on(d['gesture.enabled']), onChanged: (v) => d.set('gesture.enabled', v)),
          TextRow(label: 'Camera', help: '0 = the first camera', number: true, short: true, check: checkWhole(0, 9),
              value: '${d['gesture.camera_index'] ?? 0}', onSave: (v) => d.set('gesture.camera_index', int.parse(v))),
        ]),
      ]);
}

// ---------- Brain ----------

/// Claude: on or off, model, effort, manner and Sonnet; memory; and who can answer now. Screen pictures are in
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
        ChoiceRow<String>(label: 'Model', choices: const [Choice('haiku', 'Haiku', Icons.flash_on_outlined),
          Choice('sonnet', 'Sonnet', Icons.auto_awesome_outlined)],
            value: '${d['brain.model'] ?? 'haiku'}', onChanged: (v) => d.set('brain.model', v)),
        ChoiceRow<String>(label: 'Effort', help: 'How long Claude thinks', choices: const [
          Choice('low', 'Quick', Icons.speed_outlined), Choice('medium', 'Medium', Icons.timelapse_outlined),
          Choice('high', 'Thorough', Icons.hourglass_bottom_outlined)],
            value: '${d['brain.effort'] ?? 'low'}', onChanged: (v) => d.set('brain.effort', v)),
        ChoiceRow<String>(label: 'Manner', choices: const [Choice('jarvis', 'Jarvis', Icons.face_outlined),
          Choice('plain', 'Plain', Icons.notes_outlined)],
            value: '${d['brain.persona'] ?? 'jarvis'}', onChanged: (v) => d.set('brain.persona', v)),
        SwitchRow(label: 'Sonnet for hard requests', help: 'Off: Haiku does everything',
            value: d['brain.sonnet'] != false, onChanged: (v) => d.set('brain.sonnet', v)),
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
            choices: const [Choice('ask', 'Ask', Icons.help_outline_rounded),
              Choice('task', 'Task', Icons.task_alt_rounded), Choice('free', 'Free', Icons.bolt_outlined)],
            value: level,
            onChanged: (v) => v == level ? null : d.signed('level', {'level': v}, 'Set the safety level to ${v[0].toUpperCase()}${v.substring(1)}')),
        Text(_what[level] ?? '', style: TextStyle(fontSize: 13, height: 1.4, color: look.ink2)),
        const SizedBox(height: 8),
      ]),
      // D184: moved here from Brain: both are about who sees your screen
      Group('Pictures of your screen', [
        ChoiceRow<String>(label: 'To Claude', choices: const [Choice('ask', 'Ask', Icons.help_outline_rounded),
          Choice('always', 'Always', Icons.check_rounded), Choice('never', 'Never', Icons.block_outlined)],
            value: '${d['privacy.screen_to_cloud'] ?? 'ask'}', onChanged: (v) => d.set('privacy.screen_to_cloud', v)),
        ChoiceRow<String>(label: 'Screen agent', help: 'Ask after each start, or never ask',
            choices: const [Choice('ask', 'Ask', Icons.help_outline_rounded), Choice('allow', "Don't ask", Icons.check_rounded)],
            value: '${d['privacy.screen_agent'] ?? 'ask'}', onChanged: (v) => d.set('privacy.screen_agent', v)),
      ]),
      Group('Undo', [
        Row2(label: 'Undo the last action', help: 'Puts back what can be put back (a moved window, a setting …)',
            control: PressButton(label: 'Undo', icon: Icons.undo_rounded, onTap: () => d.run('undo'))),
      ]),
    ]);
  }
}

// ---------- Desktop character ----------

/// The character on the PC's desktop and how it shows. The phone's own light or dark look is in This phone (D184).
class CharacterSection extends StatelessWidget {
  const CharacterSection(this.d, {super.key});
  final SettingsData d;

  @override
  Widget build(BuildContext context) => Column(children: [
        Group('Character', [
          ChoiceRow<String>(label: 'Character', help: "The phone's colours follow it", choices: [
            for (final c in characters) Choice(c, '${c[0].toUpperCase()}${c.substring(1)}', Icons.pets_outlined)],
              value: '${d['companion.character'] ?? 'jarvis'}', onChanged: (v) => d.set('companion.character', v)),
          ChoiceRow<String>(label: 'Size', choices: const [Choice('small', 'Small', Icons.photo_size_select_small),
            Choice('medium', 'Medium', Icons.crop_square_rounded), Choice('large', 'Large', Icons.photo_size_select_large)],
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

// ---------- This phone ----------

/// This phone's light or dark look, the PC's clipboard here, the PC it is paired with, and forgetting it. API keys
/// and phone access are PC-only.
class PhoneSection extends StatelessWidget {
  const PhoneSection({super.key, this.link, this.onForget, this.data});
  final PcLink? link;
  final Future<void> Function()? onForget;
  final SettingsData? data; // for the clipboard switch's signed change (D180)

  @override
  Widget build(BuildContext context) {
    final info = link?.info;
    return Column(children: [
      // the phone's own look (kept on the phone, not the PC): moved here from Look (D184)
      Group('Look', [
        ListenableBuilder(listenable: looks, builder: (context, _) => ChoiceRow<String>(label: 'Light or dark',
            choices: const [Choice('system', 'Phone', Icons.brightness_auto_outlined),
              Choice('light', 'Light', Icons.light_mode_outlined), Choice('dark', 'Dark', Icons.dark_mode_outlined)],
            value: looks.pin, onChanged: looks.setPin)),
      ]),
      if (data != null && info != null) Group('Clipboard', [ClipboardSyncRow(data!, info: info)]),
      Group('The PC', [
        ReadOnlyRow(label: 'Wi-Fi address', value: info?.lan ?? '-', why: 'Found when you paired'),
        ReadOnlyRow(label: 'Tailscale', value: info?.tailscale ?? 'none', why: 'Reaches the PC away from home'),
        ReadOnlyRow(label: 'Link', value: link?.state.name ?? '-', why: 'Reconnects by itself'),
      ]),
      Group('Only at the PC', const [
        ReadOnlyRow(label: 'API keys', value: 'hidden', why: 'Set them on the PC (Settings, You & keys)'),
        ReadOnlyRow(label: 'Phone access', value: 'PC only', why: 'Who may reach Jarvis is changed at the PC'),
      ]),
      if (onForget != null)
        PressButton(label: 'Forget this PC', icon: Icons.link_off_rounded, onTap: () async {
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

// ---------- the PC's clipboard on this phone (D180) ----------

/// "Copy from my PC automatically": everything you copy on the PC lands on this phone's clipboard, even with the
/// app closed (a small background service with a quiet notification). On needs the fingerprint, because every copy
/// goes there (copies from password managers and private windows are skipped); off doesn't.
class ClipboardSyncRow extends StatefulWidget {
  const ClipboardSyncRow(this.d, {super.key, required this.info});
  final SettingsData d;
  final PcInfo info;

  @override
  State<ClipboardSyncRow> createState() => _ClipboardSyncRowState();
}

class _ClipboardSyncRowState extends State<ClipboardSyncRow> {
  bool _on = false, _busy = false;

  @override
  void initState() {
    super.initState();
    clipboardSyncOn().then((on) {
      if (mounted) setState(() => _on = on);
    });
  }

  /// On: the fingerprint, the PC's yes, then the service. Off: tell the PC, stop the service.
  Future<void> _switch(bool on) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      if (on) {
        if (await widget.d.signed('clipboard_sync', {'on': true}, 'Copy everything from your PC to this phone')) {
          await clipboardSyncStart(syncDetails(widget.info));
          _on = true;
        }
      } else {
        await widget.d.run('clipboard_sync', {'on': false});
        await clipboardSyncStop(); // stopped on the phone even if the PC could not be told
        _on = false;
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => SwitchRow(
        label: 'Copy from my PC automatically',
        help: 'What you copy on the PC lands here, even with the app closed (a quiet notification shows it runs). '
            'Passwords and private windows are skipped. On a Xiaomi, also allow Jarvis Autostart and set its '
            'battery saver to "No restrictions" (Settings → Apps → Jarvis).',
        value: _on,
        onChanged: _busy ? null : _switch,
      );
}

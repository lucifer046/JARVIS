/// Home's remote and its keypad (D207; the quick buttons of v1.32, D179, D185, D187, D188, D190).
///
///   Remote(buttons: link.quickButtons, onAsk: (text) => link.post('ask', {'text': text}), online: online,
///       fetchState: () => link.post('quick_state'), onDo: (kind, args) => …,     // sound, mic, music (D190)
///       noLockUntil: jarvis.noLockUntil, onNoLock: (on) => …)                     // No-lock, in the keypad (D188)
///
/// Five round keys, each with a short name under it: Play/pause, Mute and Mute mic (the app's own switches: each
/// shows what a tap will do and is lit while the thing is playing or muted, asked from the PC every 15 s while Home
/// is shown and right after a tap), then the first of the PC's buttons (`phone.quick_buttons`, in its order), then
/// More. More opens the keypad: every PC button grouped under Media, PC and Ask by its words, and No-lock (lit
/// while on, with when it ends). A PC button runs its words exactly as if typed; the result comes back in the note
/// bubble. Offline every key is off (nothing is queued for later, D179).
library;

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'pc_page.dart' show Polling;
import 'theme.dart';
import 'widgets.dart';
import 'icons.dart';
import 'state.dart';

// ---------- quick buttons ----------

/// An icon for a button from its words ("volume up" -> a speaker); a small dot when none fits.
IconData quickIcon(String words) {
  final w = words.toLowerCase();
  for (final (key, icon) in const [
    ('volume up', AppIcons.volume), ('volume down', AppIcons.volumeDown), ('mute', AppIcons.volumeOff),
    ('pause', AppIcons.pause), ('play', AppIcons.play), ('next', AppIcons.next), ('lock', AppIcons.lock),
    ('screenshot', AppIcons.screenshot), ('standby', AppIcons.sleep), ('messag', AppIcons.chat),
    ('due', AppIcons.calendar), ('running', AppIcons.cpu),
  ]) {
    if (w.contains(key)) return icon;
  }
  return AppIcons.dot;
}

/// Which keypad group a PC button belongs to, by its words: Media, PC or Ask.
String keypadGroup(Map<String, dynamic> button) {
  final w = '${button['text']} ${button['label']}'.toLowerCase();
  if (RegExp(r'play|pause|song|next|previous|volume|music|mute').hasMatch(w)) return 'Media';
  if (RegExp(r'lock|standby|sleep|screenshot|running|workspace|shut|restart').hasMatch(w)) return 'PC';
  return 'Ask';
}

/// Home's remote (D207): five round keys and the keypad behind More.
class Remote extends StatefulWidget {
  const Remote({super.key, required this.buttons, required this.onAsk, required this.fetchState, required this.onDo,
      required this.online, this.noLockUntil = 0, this.onNoLock});
  final List<Map<String, dynamic>> buttons; // the PC's list, in its order
  final Future<void> Function(String text) onAsk;
  final Future<dynamic> Function() fetchState; // `quick_state`: speaker_muted, mic_muted, playing
  final Future<void> Function(String kind, Map<String, dynamic> args) onDo; // a toggle's gate action
  final bool online;
  final double noLockUntil; // when the PC's No-lock mode ends (epoch seconds; 0 or past = off)
  final Future<void> Function(bool on)? onNoLock; // null: no No-lock key in the keypad

  @override
  State<Remote> createState() => _RemoteState();
}

class _RemoteState extends State<Remote> with WidgetsBindingObserver, Polling {
  @override
  Duration get every => const Duration(seconds: 15); // a mute key pressed at the PC shows here soon after
  Map<String, dynamic> _state = const {}; // the PC's last answer; a missing or null value shows the plain look

  /// Ask the PC how the sound, the mic and the music are; a failure keeps what is shown.
  @override
  Future<void> poll() async {
    if (!widget.online) return;
    try {
      final found = await widget.fetchState();
      if (mounted && found is Map) setState(() => _state = Map<String, dynamic>.from(found));
    } catch (_) {
      // offline: the banner says so; the keys keep their last look
    }
  }

  /// A toggle key was tapped: show the new state at once, run the action, then show what the PC really did.
  Future<void> _flip(String key, String kind, Map<String, dynamic> args) async {
    setState(() => _state = {..._state, key: _state[key] != true});
    try {
      await widget.onDo(kind, args);
    } finally {
      await poll();
    }
  }

  /// One of the app's own switches: [key]'s state on = playing or muted (then lit); the name says what a tap does.
  Widget _toggle(String key, {required String toOff, required String toOn, required IconData offIcon,
      required IconData onIcon, required String kind, required Map<String, dynamic> Function(bool on) args}) {
    final on = _state[key] == true;
    return _RoundKey(label: on ? toOff : toOn, icon: on ? onIcon : offIcon, lit: on,
        onTap: widget.online ? () => _flip(key, kind, args(on)) : null);
  }

  /// The No-lock key (D188): lit while on, with the time it turns itself off.
  Widget _noLock(VoidCallback close) {
    // the PC's clock and the phone's agree closely enough to tell "still on" from "over" here
    final until = DateTime.fromMillisecondsSinceEpoch((widget.noLockUntil * 1000).round());
    final on = until.isAfter(DateTime.now());
    final clock = '${until.hour.toString().padLeft(2, '0')}:${until.minute.toString().padLeft(2, '0')}';
    return PressButton(stacked: true, strong: on, label: on ? 'No-lock till $clock' : 'No-lock', icon: AppIcons.noLock,
        onTap: widget.online ? () {
          close();
          widget.onNoLock!(!on);
        } : null);
  }

  /// The keypad: every PC button under Media, PC and Ask (No-lock with the PC ones); a tap closes it and runs it.
  Future<void> _keypad(BuildContext context) => showModalBottomSheet<void>(
        context: context,
        backgroundColor: Colors.transparent,
        isScrollControlled: true,
        builder: (sheet) {
          final look = Look.of(sheet);
          void close() => Navigator.pop(sheet);
          final groups = <String, List<Widget>>{'Media': [], 'PC': [], 'Ask': []};
          for (final b in widget.buttons) {
            groups[keypadGroup(b)]!.add(PressButton(stacked: true, label: '${b['label']}',
                icon: quickIcon('${b['text']} ${b['label']}'), onTap: widget.online ? () {
                  close();
                  widget.onAsk('${b['text']}');
                } : null));
          }
          if (widget.onNoLock != null) groups['PC']!.insert(0, _noLock(close));
          return SafeArea(child: Padding(
            padding: const EdgeInsets.all(10),
            // F250: the side margin is inside the scrolling part, so the keys' shadows are not cut at its edges
            child: Surface(kind: Kind.popup, padding: const EdgeInsets.fromLTRB(0, 16, 0, 18), child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(padding: const EdgeInsets.symmetric(horizontal: 16), child: Text('Quick buttons',
                    style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: look.ink))),
                Flexible(child: SingleChildScrollView(padding: const EdgeInsets.fromLTRB(16, 0, 16, 6),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  for (final MapEntry(key: name, value: tiles) in groups.entries)
                    if (tiles.isNotEmpty) ...[
                      Padding(padding: const EdgeInsets.fromLTRB(4, 16, 4, 8), child: Text(named(name),
                          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: look.ink2))),
                      evenGrid(tiles, 3),
                    ],
                ]))),
              ],
            )),
          ));
        },
      );

  @override
  Widget build(BuildContext context) {
    final first = widget.buttons.isEmpty ? null : widget.buttons.first;
    // More only when the keypad holds something the remote doesn't show
    final more = widget.buttons.length > 1 || widget.onNoLock != null && widget.buttons.isNotEmpty;
    // each key takes an equal share of the row, so five fit any phone width (a fixed width cut "Lock the PC")
    return Row(children: [
      _toggle('playing', toOff: 'Pause', toOn: 'Play', offIcon: AppIcons.play, onIcon: AppIcons.pause,
          kind: 'media.control', args: (playing) => {'op': playing ? 'pause' : 'play'}),
      _toggle('speaker_muted', toOff: 'Unmute', toOn: 'Mute', offIcon: AppIcons.volume, onIcon: AppIcons.volumeOff,
          kind: 'volume.mute', args: (muted) => {'on': !muted}),
      _toggle('mic_muted', toOff: 'Unmute mic', toOn: 'Mute mic', offIcon: AppIcons.mic, onIcon: AppIcons.micOff,
          kind: 'mic.mute', args: (muted) => {'on': !muted}),
      if (first != null)
        _RoundKey(label: '${first['label']}', icon: quickIcon('${first['text']} ${first['label']}'),
            onTap: widget.online ? () => widget.onAsk('${first['text']}') : null),
      if (more) _RoundKey(label: 'More', icon: AppIcons.more, onTap: () => _keypad(context)),
    ]);
  }
}

/// One key of the remote: a round raised key with its icon, its name under it; lit (the strong look) while on.
class _RoundKey extends StatelessWidget {
  const _RoundKey({required this.label, required this.icon, required this.onTap, this.lit = false});
  final String label;
  final IconData icon;
  final VoidCallback? onTap; // null = off (offline)
  final bool lit;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Expanded(child: Semantics(
      button: true,
      enabled: onTap != null,
      label: label,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: onTap,
        // only as tall as the key and its name (F249: a full-height column left the keys mid-card)
        child: ExcludeSemantics(child: Opacity(opacity: onTap == null ? 0.45 : 1, child: Column(
            mainAxisSize: MainAxisSize.min, children: [
          Surface(kind: lit ? Kind.strong : Kind.btn, width: 52, height: 52,
              child: Center(child: Icon(icon, size: 21, color: lit ? look.strongInk : look.ink))),
          const SizedBox(height: 6),
          // a long name ("Lock the PC") shrinks a little to fit its share instead of being cut
          Padding(padding: const EdgeInsets.symmetric(horizontal: 2), child: FittedBox(fit: BoxFit.scaleDown,
              child: Text(label, maxLines: 1, textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: look.ink2)))),
        ]))),
      ),
    ));
  }
}

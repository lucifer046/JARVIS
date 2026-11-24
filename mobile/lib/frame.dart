/// The frame around the pages (v1.33, D168): the web UI's top bar, readout line and dock, laid out for a phone.
///
/// TopBar: your initial (opens the menu), Jarvis's state with a small reactor, how the phone reaches the PC, the
/// bell. Readout: the link and the last reply's speed. Dock: on Home one wide talk bar (with Stop while Jarvis is
/// busy), on Chat the "Ask Jarvis anything…" pill and the round talk knob; the talk control's ring of lights fills
/// with your voice. PageBackground: the page behind everything. The menu under your initial: light or dark, the
/// PC's addresses, "Forget this PC". home.dart puts them together.
library;

import 'dart:math';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'orb.dart';
import 'pc.dart';
import 'state.dart';
import 'theme.dart';
import 'controls.dart';
import 'widgets.dart';

/// The page behind everything: the web's soft glow at the top over a light-to-dark wash.
class PageBackground extends StatelessWidget {
  const PageBackground({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    // in its own layer, so nothing drawn on top ever asks to paint it again
    return CustomPaint(painter: _BackgroundPainter(look.pageA, look.pageB, look.pageGlow), child: child);
  }
}

/// The page in one draw (F152: each full-screen layer costs this phone's GPU about 1 ms a frame): a top-to-bottom
/// wash that starts in the web's glow colour, so the soft light at the top needs no layer of its own.
class _BackgroundPainter extends CustomPainter {
  _BackgroundPainter(this.top, this.bottom, this.glow);
  final Color top, bottom, glow;

  @override
  void paint(Canvas canvas, Size size) {
    final all = Offset.zero & size;
    canvas.drawRect(all, Paint()..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter,
        colors: [glow, top, bottom], stops: const [0, 0.32, 1]).createShader(all));
  }

  @override
  bool shouldRepaint(_BackgroundPainter old) => old.top != top || old.bottom != bottom || old.glow != glow;
}

/// A light round knob on a dark bar (your initial, the bell): 40 px to see, 48 px to touch (Android's minimum).
class _Knob extends StatelessWidget {
  const _Knob({required this.child, required this.label, required this.onTap});
  final Widget child;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Semantics(
        button: true,
        label: label,
        child: GestureDetector(
          onTap: onTap,
          behavior: HitTestBehavior.opaque,
          child: SizedBox(width: 48, height: 48, child: Center(
              child: Surface(kind: Kind.knob, width: 40, height: 40, child: Center(child: child)))),
        ),
      );
}

/// The dark bar at the top: your initial (opens the menu), Jarvis's state with a small reactor, the bell.
class TopBar extends StatelessWidget {
  const TopBar({super.key, required this.state, required this.initial, required this.via, required this.waiting,
      required this.onMenu, required this.onBell, this.onSettings});
  final String state, initial, via;
  final bool waiting; // a question waits: the bell gets its red dot
  final VoidCallback onMenu, onBell;
  final VoidCallback? onSettings; // v1.32 (D175): the gear opens Settings

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.choc,
      height: 58,
      padding: const EdgeInsets.symmetric(horizontal: 5), // the knobs' 4 px of touch margin make it 9 to the eye
      child: Row(children: [
        _Knob(label: 'Menu', onTap: onMenu, child: Text(initial.isEmpty ? 'J' : initial.characters.first.toUpperCase(),
            style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: look.knobInk))),
        const SizedBox(width: 6),
        Orb(state: state, size: 28),
        const SizedBox(width: 9),
        Expanded(child: Text(stateWords(state), overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: look.onChoc))),
        // how the phone reaches the PC: said here only (F153: it was also a chip and in the readout)
        Text(via, style: monoStyle(look, colour: look.onChoc2)),
        const SizedBox(width: 6),
        if (onSettings != null) ...[
          _Knob(label: 'Settings', onTap: onSettings!, child: Icon(Icons.settings_outlined, size: 20, color: look.knobInk)),
          const SizedBox(width: 6),
        ],
        _Knob(label: waiting ? 'A question is waiting' : 'Questions', onTap: onBell, child: Stack(
          clipBehavior: Clip.none,
          children: [
            Icon(Icons.notifications_none_rounded, size: 20, color: look.knobInk),
            if (waiting) Positioned(right: -1, top: -1, child: Container(width: 9, height: 9,
                decoration: BoxDecoration(shape: BoxShape.circle, color: look.red,
                    border: Border.all(color: look.knobA, width: 2)))),
          ],
        )),
      ]),
    );
  }
}

/// The small monospace line under the sheet: the link's light and the last reply's speed (the address and the
/// safety level are shown elsewhere, once).
class Readout extends StatelessWidget {
  const Readout({super.key, required this.link, required this.jarvis});
  final PcLink link;
  final JarvisState jarvis;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final seen = link.lastSeen;
    final style = monoStyle(look, size: 11);
    final ms = jarvis.firstWordsMs;
    final (led, words) = switch (link.state) {
      LinkState.online => (const Led(), 'link ok'),
      LinkState.connecting => (Led(colour: look.amber), 'connecting…'),
      _ => (const Led(off: true), seen == null ? 'no link' : 'no link · last seen ${TimeOfDay.fromDateTime(seen).format(context)}'),
    };
    return SizedBox(
      height: 16,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12),
        child: Row(children: [
          led,
          const SizedBox(width: 7),
          Text(words, style: style),
          const Spacer(),
          if (ms != null && link.state == LinkState.online)
            Text('first words ${(ms / 1000).toStringAsFixed(1)} s', style: style),
        ]),
      ),
    );
  }
}

/// The dock: the "Ask Jarvis anything…" pill (with a small reactor and send / stop) and the talk knob.
/// Only the parts that change redraw (F151): the small reactor and the Send/Stop button follow [status] and the
/// typed text; the text box itself never rebuilds while you type; the knob's ring repaints from [micLevel] alone.
class Dock extends StatelessWidget {
  const Dock({super.key, required this.page, required this.status, required this.online, required this.talking,
      required this.text, required this.micLevel, required this.onSend, required this.onStop,
      required this.onTalkDown, required this.onTalkUp});
  final ValueListenable<String> page; // the open page: Home gets the wide talk bar, Chat the text bar and knob
  final ValueListenable<String> status; // Jarvis's state
  final ValueListenable<bool> talking; // the mic is open
  final bool online;
  final TextEditingController text;
  final ValueListenable<double> micLevel;
  final VoidCallback onSend, onStop, onTalkDown, onTalkUp;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: Listenable.merge([talking, page]),
        // the two layouts cross-fade when the page changes (a short fade, nothing slides or resizes)
        builder: (context, _) => AnimatedSwitcher(
          duration: motion(context, fast),
          child: page.value == 'chat'
              ? KeyedSubtree(key: const ValueKey('chat'), child: _build(context, talking.value))
              : KeyedSubtree(key: const ValueKey('home'), child: _home(context, talking.value)),
        ),
      );

  /// Home: the whole dock is the talk bar, so it is easy to hit without looking (hold to talk, or tap to start and
  /// tap again to send). While Jarvis is busy a round Stop slides in at its left.
  Widget _home(BuildContext context, bool talking) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.choc,
      height: 66,
      padding: const EdgeInsets.all(6),
      child: Row(children: [
        ValueListenableBuilder<String>(
          valueListenable: status,
          builder: (context, s, _) {
            final busy = online && const {'thinking', 'working', 'speaking'}.contains(s);
            return AnimatedSize(
              duration: motion(context, mid),
              curve: slide,
              child: busy
                  ? Padding(padding: const EdgeInsets.only(right: 8), child: Semantics(
                      button: true,
                      label: 'Stop',
                      child: GestureDetector(
                        onTap: onStop,
                        behavior: HitTestBehavior.opaque,
                        child: SizedBox(width: 54, height: 54, child: Center(child: Surface(kind: Kind.knob,
                            width: 46, height: 46, child: Center(child: Icon(Icons.stop_rounded, size: 22,
                                color: look.red))))),
                      ),
                    ))
                  : const SizedBox(height: 54),
            );
          },
        ),
        Expanded(child: _TalkControl(talking: talking, online: online, micLevel: micLevel, onDown: onTalkDown,
            onUp: onTalkUp, wide: true)),
      ]),
    );
  }

  /// The pill is 52 px high with round ends of the same radius; the arrow's 40 px circle sits centred in the right
  /// end, 6 px from the edge all round (F153: the pill used to take the arrow's own height, so they touched).
  Widget _build(BuildContext context, bool talking) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.choc,
      height: 66,
      padding: const EdgeInsets.all(6),
      child: Row(children: [
        Expanded(child: Surface(
          kind: Kind.well,
          fill: look.well,
          height: 52,
          radius: 26,
          padding: const EdgeInsets.only(left: 13),
          child: Row(children: [
            ValueListenableBuilder<String>(valueListenable: status,
                builder: (context, s, _) => Orb(state: online ? s : 'off', size: 26)),
            const SizedBox(width: 10),
            Expanded(child: TextField(
              controller: text,
              enabled: online && !talking,
              textInputAction: TextInputAction.send,
              onSubmitted: (_) => onSend(),
              style: TextStyle(color: look.onChoc, fontSize: 15),
              decoration: InputDecoration.collapsed(
                hintText: talking ? 'Listening… let go to send' : 'Ask Jarvis anything…',
                hintStyle: TextStyle(color: look.onChoc2, fontSize: 15),
              ),
            )),
            ListenableBuilder(
              listenable: Listenable.merge([status, text]),
              builder: (context, _) {
                // Stop while Jarvis is busy and nothing is typed, else Send
                final stop = const {'thinking', 'working', 'speaking'}.contains(status.value) && text.text.trim().isEmpty;
                return Semantics(
                  button: true,
                  label: stop ? 'Stop' : 'Send',
                  child: GestureDetector(
                    onTap: online ? (stop ? onStop : onSend) : null,
                    behavior: HitTestBehavior.opaque,
                    // the whole 52 px round end is the touch area; the circle is centred in it
                    child: SizedBox(width: 52, height: 52, child: Center(child: Container(
                      width: 40, height: 40,
                      decoration: BoxDecoration(shape: BoxShape.circle, color: Colors.white.withValues(alpha: 0.08)),
                      child: Icon(stop ? Icons.stop_rounded : Icons.arrow_forward_rounded, size: 20,
                          color: online ? look.onChoc : look.onChoc2.withValues(alpha: 0.5)),
                    ))),
                  ),
                );
              },
            ),
          ]),
        )),
        const SizedBox(width: 8),
        _TalkControl(talking: talking, online: online, micLevel: micLevel, onDown: onTalkDown, onUp: onTalkUp),
      ]),
    );
  }
}

/// The talk control: a machined cap in a ring of lights that fills with your voice; it sinks while the mic is
/// open. Round (54 px, the Chat dock) or [wide] (the whole Home dock, with its words on it): the same parts, the
/// ring simply follows the cap's shape. Raw pointer events, so the mic opens on the press itself (no gesture delay
/// clipping the first word).
class _TalkControl extends StatelessWidget {
  const _TalkControl({required this.talking, required this.online, required this.micLevel, required this.onDown,
      required this.onUp, this.wide = false});
  final bool talking, online, wide;
  final ValueListenable<double> micLevel;
  final VoidCallback onDown, onUp;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final ink = !online ? look.knobInk.withValues(alpha: 0.4) : talking ? look.green : look.knobInk;
    final icon = Icon(talking ? Icons.mic_rounded : Icons.mic_none_rounded, size: 22, color: ink);
    return Listener(
      onPointerDown: (_) => onDown(),
      onPointerUp: (_) => onUp(),
      behavior: HitTestBehavior.opaque,
      child: Semantics(
        button: true,
        enabled: online,
        label: talking ? 'Stop talking and send' : 'Hold to talk',
        child: Container(
          width: wide ? double.infinity : 54,
          height: 54,
          decoration: BoxDecoration(borderRadius: BorderRadius.circular(27), boxShadow: [
            if (talking) BoxShadow(color: look.mint.withValues(alpha: 0.5), blurRadius: 16, spreadRadius: -2),
          ]),
          child: CustomPaint(
            // repaints by itself as your loudness changes (20 times a second), nothing around it rebuilds
            painter: _RingPainter(micLevel, talking, look.mint),
            child: Padding(
              padding: const EdgeInsets.all(4),
              child: AnimatedScale(
                scale: talking ? (wide ? 0.98 : 0.93) : 1, // pressed in
                duration: motion(context, fast),
                curve: ease,
                child: Surface(kind: Kind.knob, padding: EdgeInsets.symmetric(horizontal: wide ? 16 : 0),
                    child: Center(child: !wide ? icon : Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    icon,
                    const SizedBox(width: 10),
                    // shortens with "…" when Stop takes room beside the bar, never overflows
                    Flexible(child: Text(
                        !online ? 'Not connected' : talking ? 'Listening… let go or tap to send' : 'Hold or tap to talk',
                        maxLines: 1, overflow: TextOverflow.ellipsis,
                        style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: ink))),
                  ],
                ))),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The ring of lights round the talk control: lights along its rounded outline, lit from the top middle clockwise
/// up to your loudness (0..1) in mint while talking, the rest faint. 24 round a knob, more along the wide bar.
/// Each light is a small rounded rectangle at a spot worked out once per size (F152: drawn as cut-out pieces of the
/// outline, Impeller had to cut ~70 outlines into triangles 20 times a second).
class _RingPainter extends CustomPainter {
  _RingPainter(this.level, this.talking, this.on) : super(repaint: level);
  final ValueListenable<double> level;
  final bool talking;
  final Color on;

  static final _spots = <Size, List<ui.Tangent>>{};

  /// Where each light sits on this size's outline (its middle, and the outline's direction there).
  static List<ui.Tangent> _lights(Size size) => _spots.putIfAbsent(size, () {
        if (_spots.length > 8) _spots.clear();
        final track = RRect.fromRectAndRadius(Offset.zero & size, Radius.circular(size.height / 2)).deflate(2);
        final outline = (Path()..addRRect(track)).computeMetrics().first;
        final n = max(24, (outline.length / 7).round()); // a light about every 7 px
        final step = outline.length / n;
        // Path.addRRect starts on the top edge just after the top-left corner: shift so light 0 is the top middle
        final start = size.width / 2 - track.tlRadiusX - 2 + step / 2;
        return [for (var i = 0; i < n; i++) outline.getTangentForOffset((start + i * step) % outline.length)!];
      });

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRRect(RRect.fromRectAndRadius(Offset.zero & size, Radius.circular(size.height / 2)),
        Paint()..color = Colors.black.withValues(alpha: 0.35));
    final lights = _lights(size);
    final step = (lights[1].position - lights[0].position).distance; // the spacing of the lights
    final lit = ((talking ? max(level.value, 0.04) : 0.0) * lights.length).round(); // a sliver as soon as the mic opens
    final dim = Paint()..color = Colors.white.withValues(alpha: 0.1);
    final bright = Paint()..color = on;
    final light = RRect.fromRectAndRadius(
        Rect.fromCenter(center: Offset.zero, width: step * 0.75, height: 4), const Radius.circular(1.5));
    for (var i = 0; i < lights.length; i++) {
      final spot = lights[i];
      canvas.save();
      canvas.translate(spot.position.dx, spot.position.dy);
      canvas.rotate(-spot.angle); // along the outline
      canvas.drawRRect(light, i < lit ? bright : dim);
      canvas.restore();
    }
  }

  @override
  bool shouldRepaint(_RingPainter old) => old.talking != talking || old.on != on || old.level != level;
}

// ---------- the menu ----------

/// The menu under your initial: light or dark, which PC this is, and "Forget this PC".
Future<void> showMenuSheet(BuildContext context, PcLink link, Future<void> Function() onForget,
        {VoidCallback? onSettings}) =>
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.transparent,
      barrierColor: Colors.black.withValues(alpha: 0.45),
      builder: (sheet) => _MenuSheet(link: link, onForget: onForget, onSettings: onSettings),
    );

class _MenuSheet extends StatelessWidget {
  const _MenuSheet({required this.link, required this.onForget, this.onSettings});
  final PcLink link;
  final Future<void> Function() onForget;
  final VoidCallback? onSettings; // v1.32 (D175): "Settings" in the menu too

  Future<void> _forget(BuildContext context) async {
    final look = Look.of(context);
    final sure = await showDialog<bool>(context: context, builder: (c) => AlertDialog(
      backgroundColor: look.cardA,
      title: Text('Forget this PC?', style: TextStyle(color: look.ink)),
      content: Text('This phone will need to be paired again.', style: TextStyle(color: look.ink2)),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: Text('Keep', style: TextStyle(color: look.ink))),
        TextButton(onPressed: () => Navigator.pop(c, true), child: Text('Forget', style: TextStyle(color: look.red))),
      ],
    ));
    if (sure != true || !context.mounted) return;
    Navigator.pop(context);
    await onForget();
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final info = link.info;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(10, 0, 10, 10),
        child: Surface(
          kind: Kind.sheet,
          dots: true,
          padding: const EdgeInsets.fromLTRB(20, 10, 20, 20),
          child: ListenableBuilder(
            listenable: looks,
            builder: (context, _) => Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // the handle: says "pull me down to close"
                Center(child: Container(width: 40, height: 4, margin: const EdgeInsets.only(bottom: 14),
                    decoration: BoxDecoration(color: look.ink3.withValues(alpha: 0.5), borderRadius: BorderRadius.circular(2)))),
                Row(children: [
                  Orb(state: link.state == LinkState.online ? 'idle' : 'off', size: 36),
                  const SizedBox(width: 12),
                  Expanded(child: Text('This phone', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: look.ink))),
                ]),
                const SizedBox(height: 14),
                Surface(kind: Kind.well, padding: const EdgeInsets.all(12), child: Text(
                  'PC   ${info.lan ?? '-'} (Wi-Fi)\n     ${info.tailscale ?? 'no Tailscale'}\nport ${info.port}\n'
                  'cert ${info.fingerprint.length > 23 ? '${info.fingerprint.substring(0, 23)}…' : info.fingerprint}',
                  style: monoStyle(look, size: 11.5, colour: look.ink2))),
                const SizedBox(height: 16),
                Text('Look', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w500, color: look.ink2)),
                const SizedBox(height: 8),
                Seg<String>(
                  choices: const [
                    Choice('system', 'Phone', Icons.brightness_auto_outlined),
                    Choice('light', 'Light', Icons.light_mode_outlined),
                    Choice('dark', 'Dark', Icons.dark_mode_outlined),
                  ],
                  value: looks.pin,
                  onChanged: looks.setPin,
                ),
                const SizedBox(height: 6),
                Text('Colours follow the character on your PC '
                    '(${looks.character[0].toUpperCase()}${looks.character.substring(1)}).',
                    style: TextStyle(fontSize: 12, color: look.ink3)),
                const SizedBox(height: 18),
                if (onSettings != null) ...[
                  PressButton(label: 'Settings', icon: Icons.settings_outlined, strong: true, onTap: () {
                    Navigator.pop(context);
                    onSettings!();
                  }),
                  const SizedBox(height: 10),
                ],
                PressButton(label: 'Forget this PC', icon: Icons.link_off_rounded, onTap: () => _forget(context)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The frame around the pages (v1.33, D168; one dock everywhere since D185): the web UI's top bar and dock, laid
/// out for a phone.
///
/// TopBar: Jarvis's state with a small reactor, how the phone reaches the PC, Settings and the bell. Dock, the same
/// on every tab: where the reply plays (phone / PC / both), the "Ask Jarvis anything…" pill (Send, or Stop while
/// Jarvis is busy) and the round talk knob, whose ring of lights fills with your voice. PageBackground: the page
/// behind everything. OfflineBanner: "PC unreachable" on every page. home.dart puts them together.
/// D185 removed the menu under your initial (its parts were all in Settings → This phone too, and Files is a tab)
/// and the readout line under the sheet (the link is in the top bar; a reply's speed is on Home's last reply).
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

/// A light round knob on a dark bar (Settings, the bell, where replies play): 40 px to see, 48 px to touch
/// (Android's minimum).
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

/// The dark bar at the top: Jarvis's state with a small reactor (said here once, for every page), how the phone
/// reaches the PC, Settings and the bell.
class TopBar extends StatelessWidget {
  const TopBar({super.key, required this.state, required this.via, required this.waiting, required this.onBell,
      this.onSettings, this.unseen = 0});
  final String state, via;
  final bool waiting; // a question waits: the bell gets its red dot
  final int unseen; // D179: inbox items you haven't seen: a count on the bell
  final VoidCallback onBell;
  final VoidCallback? onSettings; // v1.32 (D175): the gear opens Settings

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.choc,
      height: 58,
      padding: const EdgeInsets.fromLTRB(14, 0, 5, 0), // the knobs' 4 px of touch margin make it 9 to the eye
      child: Row(children: [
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
        _Knob(label: waiting ? 'A question is waiting' : unseen > 0 ? '$unseen new in the inbox' : 'Inbox',
            onTap: onBell, child: Stack(
          clipBehavior: Clip.none,
          children: [
            Icon(Icons.notifications_none_rounded, size: 20, color: look.knobInk),
            if (waiting) Positioned(right: -1, top: -1, child: Container(width: 9, height: 9,
                decoration: BoxDecoration(shape: BoxShape.circle, color: look.red,
                    border: Border.all(color: look.knobA, width: 2)))),
            // the count of new inbox items, a small coral pill at the bell's top left (the red dot is top right)
            if (unseen > 0) Positioned(left: -9, top: -7, child: Container(
                constraints: const BoxConstraints(minWidth: 17),
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                decoration: BoxDecoration(color: look.coral, borderRadius: BorderRadius.circular(9),
                    border: Border.all(color: look.knobA, width: 1.5)),
                child: Text(unseen > 9 ? '9+' : '$unseen', textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: Colors.white, height: 1.2)))),
          ],
        )),
      ]),
    );
  }
}

/// "PC unreachable" across the top of every page (D179): since when, Try again, and the Tailscale hint away from
/// home; "Connecting…" the same way, lighter. It takes no room while the PC answers, and slides open and shut
/// (at once with reduced motion). Nothing is queued meanwhile: a command said offline is never run later.
class OfflineBanner extends StatelessWidget {
  const OfflineBanner({super.key, required this.link});
  final PcLink link;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: link,
        builder: (context, _) {
          final look = Look.of(context);
          final seen = link.lastSeen;
          final words = switch (link.state) {
            LinkState.online => '',
            LinkState.connecting => 'Connecting to the PC…',
            LinkState.removed => 'This phone was removed on the PC. Forget this PC and pair again.',
            LinkState.offline => 'PC unreachable'
                '${seen == null ? '' : ' since ${TimeOfDay.fromDateTime(seen).format(context)}'}. '
                'Nothing is kept for later.'
                '${link.info.tailscale == null ? '' : ' Away from home? Turn on Tailscale on this phone.'}',
          };
          return AnimatedSize(
            duration: motion(context, mid),
            curve: slide,
            alignment: Alignment.topCenter,
            child: words.isEmpty
                ? const SizedBox(width: double.infinity)
                : Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Container(
                      padding: const EdgeInsets.fromLTRB(14, 10, 10, 10),
                      decoration: BoxDecoration(color: look.amberSoft, borderRadius: BorderRadius.circular(18),
                          border: Border.all(color: look.amber.withValues(alpha: 0.35))),
                      child: Row(children: [
                        Led(colour: look.amber, off: link.state == LinkState.offline, blink: false),
                        const SizedBox(width: 10),
                        Expanded(child: Text(words, style: TextStyle(fontSize: 12.5, height: 1.35,
                            color: look.amberInk))),
                        if (link.state == LinkState.offline) ...[
                          const SizedBox(width: 8),
                          PressButton(label: 'Try again', onTap: link.connect),
                        ],
                      ]),
                    ),
                  ),
          );
        },
      );
}

/// The dock, the same on every tab (D185): where the reply plays, the "Ask Jarvis anything…" pill (with a small
/// reactor and Send / Stop) and the talk knob. Only the parts that change redraw (F151): the small reactor and the
/// Send/Stop button follow [status] and the typed text; the text box itself never rebuilds while you type; the
/// knob's ring repaints from [micLevel] alone.
class Dock extends StatelessWidget {
  const Dock({super.key, required this.status, required this.online, required this.talking, required this.text,
      required this.micLevel, required this.sayOn, required this.onSayOn, required this.onSend, required this.onStop,
      required this.onTalkDown, required this.onTalkUp});
  final ValueListenable<String> status; // Jarvis's state
  final ValueListenable<bool> talking; // the mic is open
  final ValueListenable<String> sayOn; // where the reply plays: phone | pc | both
  final void Function(String) onSayOn;
  final bool online;
  final TextEditingController text;
  final ValueListenable<double> micLevel;
  final VoidCallback onSend, onStop, onTalkDown, onTalkUp;

  // phone -> PC -> both -> phone: a tap moves on one (it was a three-way switch pinned under Home)
  static const _next = {'phone': 'pc', 'pc': 'both', 'both': 'phone'};
  static const _icons = {'phone': Icons.smartphone_rounded, 'pc': Icons.computer_rounded, 'both': Icons.devices_rounded};
  static const _words = {'phone': 'on this phone', 'pc': 'on the PC', 'both': 'on the phone and the PC'};

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<bool>(
        valueListenable: talking,
        builder: (context, talking, _) => _build(context, talking),
      );

  /// The pill is 52 px high with round ends of the same radius; the arrow's 40 px circle sits centred in the right
  /// end, 6 px from the edge all round (F153: the pill used to take the arrow's own height, so they touched).
  Widget _build(BuildContext context, bool talking) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.choc,
      height: 66,
      padding: const EdgeInsets.all(6),
      child: Row(children: [
        // where the reply plays: the icon says which; a tap changes it and the note bubble says to what
        ValueListenableBuilder<String>(
          valueListenable: sayOn,
          builder: (context, where, _) => _Knob(
            label: 'Replies play ${_words[where]}. Tap to change',
            onTap: () {
              final next = _next[where] ?? 'phone';
              onSayOn(next);
              showBubble(context, 'Replies play ${_words[next]}', tone: Tone.plain);
            },
            child: Icon(_icons[where] ?? Icons.smartphone_rounded, size: 20, color: look.knobInk),
          ),
        ),
        const SizedBox(width: 2),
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
/// open. 54 px round, at the right end of the dock on every tab. Raw pointer events, so the mic opens on the press
/// itself (no gesture delay clipping the first word).
class _TalkControl extends StatelessWidget {
  const _TalkControl({required this.talking, required this.online, required this.micLevel, required this.onDown,
      required this.onUp});
  final bool talking, online;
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
        child: ExcludeSemantics(child: Container( // the label above is what TalkBack says (no second reading)
          width: 54,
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
                scale: talking ? 0.93 : 1, // pressed in
                duration: motion(context, fast),
                curve: ease,
                child: Surface(kind: Kind.knob, child: Center(child: icon)),
              ),
            ),
          ),
        )),
      ),
    );
  }
}

/// The ring of lights round the talk control: lights along its rounded outline, lit from the top middle clockwise
/// up to your loudness (0..1) in mint while talking, the rest faint. 24 round the knob.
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

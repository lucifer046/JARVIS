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
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'orb.dart';
import 'pc.dart';
import 'state.dart';
import 'theme.dart';
import 'controls.dart';
import 'widgets.dart';
import 'icons.dart';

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
  const _Knob({required this.child, required this.label, required this.onTap, this.onLongPress});
  final Widget child;
  final String label;
  final VoidCallback onTap;
  final VoidCallback? onLongPress; // the theme switch: follow the phone again (D207)

  @override
  Widget build(BuildContext context) => Semantics(
        button: true,
        label: label,
        child: GestureDetector(
          onTap: onTap,
          onLongPress: onLongPress,
          behavior: HitTestBehavior.opaque,
          child: SizedBox(width: 48, height: 48, child: Center(
              child: Surface(kind: Kind.knob, width: 40, height: 40, child: Center(child: child)))),
        ),
      );
}

/// The dark bar at the top: Jarvis's state with a small reactor (said here once, for every page) and a status
/// light, then three knobs: the light/dark switch (D207), Settings and the bell. No connection words: the offline
/// banner under the bar says what is wrong when the PC can't be reached (D207 took "Wi-Fi"/"Tailscale" out).
class TopBar extends StatelessWidget {
  const TopBar({super.key, required this.state, required this.waiting, required this.onBell, this.onSettings,
      this.unseen = 0, required this.dark, required this.onTheme, required this.onThemeHold});
  final String state;
  final bool waiting; // a question waits: the bell gets its red dot
  final int unseen; // D179: inbox items you haven't seen: a count on the bell
  final VoidCallback onBell;
  final VoidCallback? onSettings; // v1.32 (D175): the gear opens Settings
  final bool dark; // the look shown now: a moon offers dark, a sun offers light
  final VoidCallback onTheme, onThemeHold; // flip light / dark; a long press follows the phone again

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
        // the state word and its status light take all the room left, so the knobs sit at the right end (two
        // flexible parts here split the spare room and left a gap after the bell: live test 11-30)
        Expanded(child: Row(children: [
          Flexible(child: Text(stateWords(state), overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: look.onChoc))),
          const SizedBox(width: 7),
          // the status light: green while the PC answers, dim when it doesn't
          Container(width: 6, height: 6, decoration: BoxDecoration(shape: BoxShape.circle,
              color: state == 'off' ? look.ledOff : look.green,
              boxShadow: state == 'off' ? null : [BoxShadow(color: look.green.withValues(alpha: 0.7), blurRadius: 6)])),
        ])),
        _Knob(label: dark ? 'Switch to light' : 'Switch to dark', onTap: onTheme, onLongPress: onThemeHold,
            child: Icon(dark ? AppIcons.sun : AppIcons.moon, size: 19, color: look.knobInk)),
        const SizedBox(width: 6),
        if (onSettings != null) ...[
          _Knob(label: 'Settings', onTap: onSettings!, child: Icon(AppIcons.settings, size: 20, color: look.knobInk)),
          const SizedBox(width: 6),
        ],
        _Knob(label: waiting ? 'A question is waiting' : unseen > 0 ? '$unseen new in the inbox' : 'Inbox',
            onTap: onBell, child: Stack(
          clipBehavior: Clip.none,
          children: [
            Icon(AppIcons.bell, size: 20, color: look.knobInk),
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
                        Expanded(child: Text(named(words), style: TextStyle(fontSize: 12.5, height: 1.35,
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

/// The dock (D207, "Dock A"): one dark bar at the bottom with Home and Chat, the talk knob raised over its middle,
/// then PC and Files. It replaced D185's two bars (the ask pill and the tab bar): typing lives on the Chat page and
/// where replies play is in Settings → This phone. The open tab's icon glows in the reactor colour with a short
/// light under it; the light follows a swipe between pages frame by frame ([position]), the rest redraws only when
/// the page settles ([page]). The knob keeps D185's behaviour (press and hold to talk, a tap for a tapped turn).
class Dock extends StatelessWidget {
  const Dock({super.key, required this.page, required this.position, required this.onGo, required this.status,
      required this.online, required this.talking, required this.micLevel, required this.onTalkDown,
      required this.onTalkUp});
  final ValueListenable<String> page; // the open page: home | chat | pc | files
  final ValueListenable<double> position; // the pages' scroll position (0 = Home … 3 = Files)
  final void Function(String) onGo; // a tab tapped, the open one too (Chat then opens the keyboard)
  final ValueListenable<String> status; // Jarvis's state
  final bool online;
  final ValueListenable<bool> talking; // the mic is open
  final ValueListenable<double> micLevel;
  final VoidCallback onTalkDown, onTalkUp;

  static const _tabs = [('home', 'Home', AppIcons.home), ('chat', 'Chat', AppIcons.chat),
    ('pc', 'PC', AppIcons.pc), ('files', 'Files', AppIcons.folder)];
  static const _gap = 78.0; // the room in the middle of the bar for the knob

  /// The middle of tab [i] on a bar [width] wide (two tabs, the knob's gap, two tabs).
  static double _centre(int i, double width) {
    final tab = (width - _gap) / 4;
    return i < 2 ? tab * (i + 0.5) : tab * (i + 0.5) + _gap;
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return SizedBox(
      height: 92, // the bar is 70 high; the knob rises 22 above it
      child: Stack(clipBehavior: Clip.none, alignment: Alignment.bottomCenter, children: [
        Surface(
          kind: Kind.choc,
          height: 70,
          child: LayoutBuilder(builder: (context, box) => Stack(children: [
            // the open tab's light: follows the swipe exactly (it alone repaints while the pages slide)
            ValueListenableBuilder<double>(
              valueListenable: position,
              builder: (context, p, light) {
                final at = p.clamp(0.0, 3.0), low = at.floor(), high = at.ceil();
                final x = _centre(low, box.maxWidth) + (_centre(high, box.maxWidth) - _centre(low, box.maxWidth)) * (at - low);
                return Positioned(left: x - 9, bottom: 7, child: light!);
              },
              child: Container(key: const ValueKey('tab-light'), width: 18, height: 3, decoration: BoxDecoration(
                  color: look.reactor, borderRadius: BorderRadius.circular(2),
                  boxShadow: [BoxShadow(color: look.reactorGlow, blurRadius: 6)])),
            ),
            ValueListenableBuilder<String>(
              valueListenable: page,
              builder: (context, open, _) => Row(children: [
                for (final (i, (name, label, icon)) in _tabs.indexed) ...[
                  if (i == 2) const SizedBox(width: _gap),
                  Expanded(child: _Tab(label: label, icon: icon, open: open == name, onTap: () => onGo(name))),
                ],
              ]),
            ),
          ])),
        ),
        Positioned(top: 0, child: ValueListenableBuilder<bool>(
          valueListenable: talking,
          builder: (context, talking, _) => _TalkControl(talking: talking, online: online, micLevel: micLevel,
              onDown: onTalkDown, onUp: onTalkUp),
        )),
      ]),
    );
  }
}

/// One tab of the dock: its icon over its name; the open one's icon in the reactor colour with a soft glow.
class _Tab extends StatelessWidget {
  const _Tab({required this.label, required this.icon, required this.open, required this.onTap});
  final String label;
  final IconData icon;
  final bool open;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Semantics(
      button: true,
      selected: open,
      label: label,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: () {
          HapticFeedback.selectionClick();
          onTap();
        },
        // the label above is what TalkBack says; the drawn words would be read twice (live test 11-25)
        child: ExcludeSemantics(child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
          Icon(icon, size: 22, color: open ? look.reactor : look.onChoc2,
              shadows: open ? [Shadow(color: look.reactorGlow, blurRadius: 10)] : null),
          const SizedBox(height: 4),
          Text(named(label), maxLines: 1, overflow: TextOverflow.fade, softWrap: false,
              style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: open ? look.onChoc : look.onChoc2)),
          const SizedBox(height: 6), // room for the light under the open tab
        ])),
      ),
    );
  }
}

/// The talk control: a machined cap in a ring of lights that fills with your voice; it sinks while the mic is
/// open. 62 px round with a dark collar and a thin reactor-coloured ring (D207), raised over the dock's middle.
/// Raw pointer events, so the mic opens on the press itself (no gesture delay clipping the first word); offline it
/// does nothing (nothing is ever queued for later, D179).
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
    final icon = Icon(AppIcons.mic, size: 24, color: ink);
    return Listener(
      onPointerDown: online ? (_) => onDown() : null,
      onPointerUp: online ? (_) => onUp() : null,
      behavior: HitTestBehavior.opaque,
      child: Semantics(
        button: true,
        enabled: online,
        label: talking ? 'Stop talking and send' : 'Hold to talk',
        child: ExcludeSemantics(child: Container( // the label above is what TalkBack says (no second reading)
          width: 72,
          height: 72,
          padding: const EdgeInsets.all(5),
          // the dark collar that sets the knob into the bar, with a thin reactor-coloured ring round it
          decoration: BoxDecoration(shape: BoxShape.circle, color: look.barB,
              border: Border.all(color: look.reactor.withValues(alpha: 0.38), width: 1.5), boxShadow: [
            BoxShadow(color: look.shadow(0.30, 0.55), blurRadius: 12, offset: const Offset(0, 6)),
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

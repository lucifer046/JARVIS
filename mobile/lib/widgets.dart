/// The web UI's building blocks for the phone (v1.33, D168): physical surfaces, lights, chips and the rise-in
/// motion. The controls (buttons, the segmented control, the tab bar) are in controls.dart.
///
/// The web's surfaces (theme.css) are lit from above: a thin light edge along the top, a soft tinted shadow below,
/// and wells that are sunk in. Flutter has no inset shadow, so [Surface] paints them itself ([_EdgePainter]).
///   Surface(kind: Kind.card, child: …)     a card; Kind.choc a dark bar; Kind.knob a light round button …
///   Brackets(child: card)                   the amber corner brackets of a page's panels
/// Made light for a mid-range phone (F151, F152): one short shadow per surface, no clipping or blur when painting,
/// the sheet's fill and dots as one repeated tile.
library;

import 'dart:async';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'theme.dart';
import 'state.dart';

// ---------- surfaces ----------

/// The web's surface classes: .sheet, .card, .btn, .choc (bars), .strong (the one emphasised control), .knob, .inset;
/// popup is a sheet that slides up over the dimmed page (the inbox, the keypad): the sheet's look without its shadow.
/// F252, measured on the owner's phone: over the dimmed page the shadow hardly shows, but it covered most of the
/// screen, and with the inbox open every frame was late; without it (and F250's rounded clip) 19 % were.
enum Kind { sheet, popup, card, btn, choc, strong, knob, well }

/// A rounded surface of one [Kind]: its gradient, the outer shadow and the lit edge, as in theme.css.
///
/// F152, measured on the phone (Mali-G57 MC2, full redraw): the lit edges as clipped bands cost 4.6 ms a frame
/// and two shadows per surface 3.6 ms. Now each surface draws: its fill, ONE shadow, and ONE thin gradient outline
/// for the edges (light along the top, dark along the bottom), with no clipping; a well adds one gradient fill for
/// its sunk-in top. The sheet's colour and dots are one repeated tile, one draw.
class Surface extends StatelessWidget {
  const Surface({super.key, required this.kind, this.child, this.radius, this.padding, this.width, this.height,
      this.dots = false, this.fill});
  final Kind kind;
  final Color? fill; // a flat colour instead of the kind's gradient (the dark well of the ask pill)
  final Widget? child;
  final double? radius; // default: the kind's own (sheet 30, card 22, the rest round)
  final EdgeInsetsGeometry? padding;
  final double? width, height;
  final bool dots; // the faint dot grid of the sheet (the sheet's fill is then the dot tile itself)

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final r = radius ?? switch (kind) {
      Kind.sheet || Kind.popup => rSheet, Kind.card => rCard, Kind.well => 16.0, _ => 999.0 };
    final (top, bottom) = switch (kind) {
      Kind.sheet || Kind.popup => (look.sheetA, look.sheetB),
      Kind.card => (look.cardA, look.cardB),
      Kind.btn => (look.btnA, look.btnB),
      Kind.choc => (look.barA, look.barB),
      Kind.strong => (look.strongA, look.strongB),
      Kind.knob => (look.knobA, look.knobB),
      Kind.well => (look.cream3, look.cream3),
    };
    final (lit, dark) = _edges(look);
    final shadows = _outer(look);
    final box = Container(
      width: width,
      height: height,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(r),
        // with dots, the tile below paints the fill (its colour is the middle of the sheet's two)
        gradient: dots ? null : LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter,
            colors: [fill ?? top, fill ?? bottom]),
      ),
      child: CustomPaint(
        painter: dots ? _DotsPainter(Color.lerp(top, bottom, 0.5)!, look.dot, r,
            MediaQuery.devicePixelRatioOf(context)) : null,
        foregroundPainter: _EdgePainter(lit, dark, r,
            sunk: kind == Kind.well ? look.shadow(0.16, 0.7) : null, depth: look.dark ? 8 : 7),
        child: Padding(padding: padding ?? EdgeInsets.zero, child: child),
      ),
    );
    if (shadows.isEmpty) return box;
    return CustomPaint(painter: _ShadowPainter(shadows.first, r, MediaQuery.devicePixelRatioOf(context)), child: box);
  }

  /// The one shadow underneath: theme.css's --shadow-card, --shadow-choc, --shadow-knob, --shadow-sheet as a single
  /// short shadow each (a soft shadow is costly per pixel on a phone's GPU, F151/F152).
  List<BoxShadow> _outer(Look look) => switch (kind) {
        Kind.card || Kind.btn => [
            BoxShadow(offset: const Offset(0, 4), blurRadius: 10, spreadRadius: -3, color: look.shadow(0.32, 0.7)),
          ],
        Kind.choc || Kind.strong => [
            BoxShadow(offset: const Offset(0, 6), blurRadius: 14, spreadRadius: -6, color: look.shadow(0.55, 0.8)),
          ],
        Kind.knob => [
            BoxShadow(offset: const Offset(0, 2), blurRadius: 5, color: Colors.black.withValues(alpha: look.dark ? 0.45 : 0.28)),
          ],
        Kind.sheet => [
            BoxShadow(offset: const Offset(0, 8), blurRadius: 18, spreadRadius: -10, color: look.shadow(0.38, 0.8)),
          ],
        Kind.popup || Kind.well => const [],
      };

  /// The lit top edge and the darker bottom edge (the `inset` 1 px parts of the same CSS shadows); null = none.
  (Color?, Color?) _edges(Look look) => switch (kind) {
        Kind.card || Kind.btn => (look.creamEdge, look.dark ? null : look.shade.withValues(alpha: 0.06)),
        Kind.sheet || Kind.popup => (look.creamEdge, null),
        Kind.choc || Kind.strong => (look.edgeGlow, Colors.black.withValues(alpha: look.dark ? 0.6 : 0.45)),
        Kind.knob => (Colors.white.withValues(alpha: look.dark ? 0.8 : 0.7), null),
        Kind.well => (null, look.creamEdge),
      };
}

/// A surface's soft shadow, drawn only where it can be seen (F252). The same shadow a BoxShadow draws, but:
/// - made once as a small picture (a corner, a 2 px straight piece, the blur around it) and kept;
/// - drawn as its four corners and four edges, stretched along the sides, and never its middle: the surface is
///   opaque and covers it. A BoxShadow filled the whole surface's area again on every frame; measured on the
///   owner's phone, the shadows were the largest single cost (about 5 ms a frame of the 8.3 a 120 Hz screen allows).
/// The picture is made in the shadow's own colour, so drawing it is a plain copy (a colour filter cost a pass of
/// its own on the phone); a light/dark crossfade makes a few new ones while it runs.
class _ShadowPainter extends CustomPainter {
  _ShadowPainter(this.shadow, this.radius, this.dpr);
  final BoxShadow shadow;
  final double radius, dpr;

  static final _pictures = <(double, double, double, double, int), ui.Image>{};

  /// The shadow of a rounded rectangle with corner [r] and a 2 px straight middle, with [pad] around it for the
  /// blur, in [colour], [dpr] pixels per point. Made once per shape and colour (a few dozen at most).
  static ui.Image _picture(double r, double sigma, double pad, double dpr, Color colour) {
    if (_pictures.length > 64) _pictures.clear();
    return _pictures.putIfAbsent((r, sigma, pad, dpr, colour.toARGB32()), () {
      final recorder = ui.PictureRecorder();
      Canvas(recorder)
        ..scale(dpr)
        ..drawRRect(RRect.fromRectAndRadius(Rect.fromLTWH(pad, pad, 2 * r + 2, 2 * r + 2), Radius.circular(r)),
            Paint()..color = colour..maskFilter = MaskFilter.blur(BlurStyle.normal, sigma));
      final px = ((2 * (r + pad) + 2) * dpr).ceil();
      return recorder.endRecording().toImageSync(px, px);
    });
  }

  @override
  void paint(Canvas canvas, Size size) {
    // 1. the shape BoxShadow blurs: the surface grown by the spread and moved by the offset
    final shape = (Offset.zero & size).inflate(shadow.spreadRadius).shift(shadow.offset);
    if (shape.width <= 2 || shape.height <= 2) return;
    final r = (radius.clamp(0, size.shortestSide / 2) + shadow.spreadRadius)
        .clamp(0, shape.shortestSide / 2 - 1).roundToDouble();
    final sigma = shadow.blurSigma, pad = (sigma * 3).ceilToDouble();
    final picture = _picture(r, sigma, pad, dpr, shadow.color);
    // 2. three columns and three rows, in the picture (pixels) and on the screen (points)
    final corner = r + pad, e = corner * dpr, s = picture.width.toDouble();
    final out = shape.inflate(pad);
    final xs = [out.left, out.left + corner, out.right - corner, out.right];
    final ys = [out.top, out.top + corner, out.bottom - corner, out.bottom];
    final sx = [0.0, e, s - e, s];
    final paint = Paint()..filterQuality = FilterQuality.low;
    // 3. every piece but the middle one (under the surface, never seen)
    for (var row = 0; row < 3; row++) {
      for (var col = 0; col < 3; col++) {
        if (row == 1 && col == 1) continue;
        canvas.drawImageRect(picture, Rect.fromLTRB(sx[col], sx[row], sx[col + 1], sx[row + 1]),
            Rect.fromLTRB(xs[col], ys[row], xs[col + 1], ys[row + 1]), paint);
      }
    }
  }

  @override
  bool shouldRepaint(_ShadowPainter old) => old.shadow != shadow || old.radius != radius || old.dpr != dpr;
}

/// The surface's edges in one stroke: a 1 px outline whose gradient is the lit colour at the top, fading out by
/// the corners, and the dark colour at the bottom; for a well, first a short fade from its top edge inwards (its
/// sunk-in shadow). No clipping, no blur: one or two plain draws (F152).
class _EdgePainter extends CustomPainter {
  _EdgePainter(this.lit, this.dark, this.radius, {this.sunk, this.depth = 7});
  final Color? lit, dark, sunk;
  final double radius, depth;

  @override
  void paint(Canvas canvas, Size size) {
    final shape = RRect.fromRectAndRadius(Offset.zero & size, Radius.circular(radius));
    final h = size.height;
    if (sunk != null) {
      // the well's sunk-in top: its own shape, filled with a fade from the shade to nothing, depth px deep
      canvas.drawRRect(shape, Paint()
        ..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter,
            colors: [sunk!, sunk!.withValues(alpha: 0)], stops: [0, (depth / h).clamp(0.0, 1.0)])
            .createShader(Offset.zero & size));
    }
    if (lit == null && dark == null) return;
    // the edge band: strong right at the edge, gone a few px in (round ends: the light follows the curve a little)
    final band = (6 / h).clamp(0.0, 0.5);
    final clear = const Color(0x00000000);
    canvas.drawRRect(shape.deflate(0.5), Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1
      ..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter,
          colors: [lit ?? clear, (lit ?? clear).withValues(alpha: 0), (dark ?? clear).withValues(alpha: 0), dark ?? clear],
          stops: [0, band, 1 - band, 1]).createShader(Offset.zero & size));
  }

  @override
  bool shouldRepaint(_EdgePainter old) =>
      old.lit != lit || old.dark != dark || old.sunk != sunk || old.radius != radius || old.depth != depth;
}

/// The sheet's fill and its faint dot grid, like the screen of an instrument (22 px apart), in one draw: one 22 px
/// tile (the sheet's colour with one dot) made once and repeated by the GPU.
class _DotsPainter extends CustomPainter {
  _DotsPainter(this.fill, this.dot, this.radius, this.dpr);
  final Color fill, dot;
  final double radius, dpr;

  static final _tiles = <(int, int, double), ui.Image>{};

  static ui.Image _tile(Color fill, Color dot, double dpr) {
    if (_tiles.length > 8) _tiles.clear(); // a few looks at most; never grows
    return _tiles.putIfAbsent((fill.toARGB32(), dot.toARGB32(), dpr), () {
      final px = (22 * dpr).round();
      final recorder = ui.PictureRecorder();
      Canvas(recorder)
        ..drawRect(Rect.fromLTWH(0, 0, px.toDouble(), px.toDouble()), Paint()..color = fill)
        ..drawCircle(Offset(px / 2, px / 2), 1.2 * dpr, Paint()..color = dot);
      return recorder.endRecording().toImageSync(px, px);
    });
  }

  @override
  void paint(Canvas canvas, Size size) {
    final scale = Float64List(16)..[0] = 1 / dpr..[5] = 1 / dpr..[10] = 1..[15] = 1;
    canvas.drawRRect(RRect.fromRectAndRadius(Offset.zero & size, Radius.circular(radius)), Paint()
      ..shader = ImageShader(_tile(fill, dot, dpr), TileMode.repeated, TileMode.repeated, scale));
  }

  @override
  bool shouldRepaint(_DotsPainter old) => old.fill != fill || old.dot != dot || old.dpr != dpr;
}

/// The small amber corner brackets on a page's panels (top left and bottom right), like a framed display.
class Brackets extends StatelessWidget {
  const Brackets({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) =>
      CustomPaint(foregroundPainter: _BracketPainter(Look.of(context).led.withValues(alpha: 0.55)), child: child);
}

class _BracketPainter extends CustomPainter {
  _BracketPainter(this.colour);
  final Color colour;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = colour
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5;
    // 10 px arms, 9 px in from the corner, a 4 px rounded bend
    canvas.drawPath(Path()..moveTo(9, 19)..lineTo(9, 13)..arcToPoint(const Offset(13, 9), radius: const Radius.circular(4))
        ..lineTo(19, 9), paint);
    final w = size.width, h = size.height;
    canvas.drawPath(Path()..moveTo(w - 9, h - 19)..lineTo(w - 9, h - 13)
        ..arcToPoint(Offset(w - 13, h - 9), radius: const Radius.circular(4))..lineTo(w - 19, h - 9), paint);
  }

  @override
  bool shouldRepaint(_BracketPainter old) => old.colour != colour;
}

// ---------- lights, chips, text ----------

/// A status light: a small lit dot. [blink] for something waiting (a question); [colour] null = the amber LED.
class Led extends StatefulWidget {
  const Led({super.key, this.colour, this.glow, this.off = false, this.blink = false, this.size = 7});
  final Color? colour, glow;
  final bool off, blink;
  final double size;

  @override
  State<Led> createState() => _LedState();
}

class _LedState extends State<Led> {
  Timer? _blink;
  bool _dim = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _follow();
  }

  @override
  void didUpdateWidget(Led old) {
    super.didUpdateWidget(old);
    _follow();
  }

  /// Blink only when asked, when animations are allowed and while shown: a timer flips the light every 550 ms
  /// (F152: a fading animation would ask for a frame on every screen refresh for as long as a question waits).
  void _follow() {
    final on = widget.blink && !MediaQuery.disableAnimationsOf(context) && TickerMode.valuesOf(context).enabled;
    if (on && _blink == null) {
      _blink = Timer.periodic(const Duration(milliseconds: 550), (_) => setState(() => _dim = !_dim));
    } else if (!on && _blink != null) {
      _blink!.cancel();
      _blink = null;
      _dim = false;
    }
  }

  @override
  void dispose() {
    _blink?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final colour = widget.off ? look.ledOff : widget.colour ?? look.led;
    final glow = widget.off ? Colors.transparent : widget.glow ?? widget.colour ?? look.ledGlow;
    final dot = Container(
      width: widget.size,
      height: widget.size,
      decoration: BoxDecoration(shape: BoxShape.circle, color: colour, boxShadow: [BoxShadow(color: glow, blurRadius: 6)]),
    );
    if (!widget.blink) return dot;
    // a blinking light repaints only itself, never the card it sits on
    return RepaintBoundary(child: Opacity(opacity: _dim ? 0.3 : 1, child: dot));
  }
}

/// A small sunk-in chip with an optional light: "● Wi-Fi", "Haiku", "level task".
class InfoChip extends StatelessWidget {
  const InfoChip(this.text, {super.key, this.led = false});
  final String text;
  final bool led;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Surface(
      kind: Kind.well,
      radius: 999,
      height: 26,
      padding: const EdgeInsets.symmetric(horizontal: 10),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        if (led) ...[const Led(), const SizedBox(width: 6)],
        Text(text, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: look.ink2, height: 1)),
      ]),
    );
  }
}

/// Small monospace text, the web's readouts ("21:32", "app.open · 340 ms").
TextStyle monoStyle(Look look, {double size = 11, Color? colour}) =>
    TextStyle(fontFamily: mono, fontSize: size, color: colour ?? look.ink3, letterSpacing: 0.2, height: 1.3);

// ---------- motion ----------

/// Rises in when it first appears: a short fade and lift, [index] steps of 40 ms (theme.css .rise). Used only when
/// the app opens, never on a page switch (F151).
class Rise extends StatefulWidget {
  const Rise({super.key, required this.child, this.index = 0});
  final Widget child;
  final int index;

  @override
  State<Rise> createState() => _RiseState();
}

class _RiseState extends State<Rise> with SingleTickerProviderStateMixin {
  late final _in = AnimationController(vsync: this, duration: slow);
  late final _t = CurvedAnimation(parent: _in, curve: ease);
  Timer? _wait;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_in.isAnimating || _in.isCompleted || _wait != null) return;
    if (MediaQuery.disableAnimationsOf(context)) {
      _in.value = 1; // no motion: just there
    } else {
      _wait = Timer(Duration(milliseconds: 40 * widget.index), _in.forward);
    }
  }

  @override
  void dispose() {
    _wait?.cancel();
    _t.dispose();
    _in.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => FadeTransition(
        opacity: _t,
        child: SlideTransition(position: Tween(begin: const Offset(0, 0.04), end: Offset.zero).animate(_t),
            child: widget.child),
      );
}

// ---------- the note bubble (F172) ----------

/// How a note bubble is lit: done = a green light, failed = a red one, plain = no light (e.g. "Okay, I won't.").
enum Tone { done, failed, plain }

OverlayEntry? _bubble; // the note showing now; a newer note replaces it

/// Show [text] in a small bubble above the dock that fades away by itself (F172: the notes used to be plain text
/// that stayed on Home). A newer note replaces the one showing; a tap hides it sooner. Works on any page,
/// including the picture viewer, because it sits on the app's top overlay.
void showBubble(BuildContext context, String text, {Tone tone = Tone.plain}) {
  text = named(text); // "PC" reads "Mac" on a Mac, and Jarvis's renamed name
  final overlay = Overlay.maybeOf(context, rootOverlay: true);
  if (overlay == null || text.trim().isEmpty) return;
  hideBubble();
  // a long note stays longer: 2.5 s, plus about a third of a second per word, at most 6 s
  final stay = Duration(milliseconds: (2500 + text.split(' ').length * 80).clamp(2500, 6000));
  late final OverlayEntry entry;
  entry = OverlayEntry(builder: (_) => _NoteBubble(text: text, tone: tone, stay: stay, onGone: () {
    if (_bubble == entry) hideBubble();
  }));
  _bubble = entry;
  overlay.insert(entry);
}

/// Take the note bubble away now (if one is showing). Removed even before it was first drawn: two notes in the
/// same frame (an action's result and the clipboard's note) used to show both, on top of each other (live test).
void hideBubble() {
  final shown = _bubble;
  _bubble = null;
  shown?.remove(); // only ever set after insert(), and cleared before removal, so it is removed exactly once
}

/// The bubble itself: a dark rounded pill with a light for its [tone]; rises in, waits [stay], fades out.
class _NoteBubble extends StatefulWidget {
  const _NoteBubble({required this.text, required this.tone, required this.stay, required this.onGone});
  final String text;
  final Tone tone;
  final Duration stay;
  final VoidCallback onGone;

  @override
  State<_NoteBubble> createState() => _NoteBubbleState();
}

class _NoteBubbleState extends State<_NoteBubble> with SingleTickerProviderStateMixin {
  late final AnimationController _shown = AnimationController(vsync: this);
  Timer? _wait;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_wait != null) return; // started once only
    // reduced motion (prefers-reduced-motion on the phone): it simply appears and disappears
    _shown.duration = motion(context, mid);
    _shown.forward();
    _wait = Timer(widget.stay, _leave);
  }

  /// Fade out, then tell the host it is gone.
  void _leave() {
    _wait?.cancel();
    if (mounted) _shown.reverse().whenComplete(widget.onGone);
  }

  @override
  void dispose() {
    _wait?.cancel();
    _shown.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final media = MediaQuery.of(context);
    return Positioned(
      left: 24,
      right: 24,
      // above the dock and the tab bar, never over them (as the old "Copied" note, F153)
      bottom: media.padding.bottom + 150,
      child: FadeTransition(
          opacity: _shown,
          child: SlideTransition(
            position: Tween(begin: const Offset(0, 0.3), end: Offset.zero)
                .animate(CurvedAnimation(parent: _shown, curve: slide)),
            child: Center(child: GestureDetector(
              onTap: _leave,
              child: Semantics(
                liveRegion: true, // TalkBack reads the note when it appears
                child: ConstrainedBox(
                  constraints: BoxConstraints(maxWidth: media.size.width * 0.86),
                  // the app's dark bar surface (lit top edge, one soft shadow), so the note looks like a part of
                  // the device, not a printed line (F173)
                  child: Surface(
                    kind: Kind.choc,
                    radius: 20,
                    padding: const EdgeInsets.fromLTRB(8, 8, 16, 8),
                    // the theme's text style as the base: the bubble sits on the top overlay, outside every page,
                    // where a bare TextStyle fell back to the phone's own font (live test 11-25)
                    child: DefaultTextStyle(
                      style: Theme.of(context).textTheme.bodyMedium!.copyWith(fontSize: 13.5, height: 1.35,
                          color: look.onChoc, decoration: TextDecoration.none, fontWeight: FontWeight.w500),
                      child: Row(mainAxisSize: MainAxisSize.min, children: [
                        _Lamp(widget.tone),
                        const SizedBox(width: 10),
                        Flexible(child: Text(widget.text, maxLines: 4, overflow: TextOverflow.ellipsis)),
                      ]),
                    ),
                  ),
                ),
              ),
            )),
          ),
        ),
    );
  }
}

/// The bubble's lamp: a small round recess sunk into the bar with a light in it, green (done), red (failed) or
/// unlit (plain), like the LEDs on the rest of the app.
class _Lamp extends StatelessWidget {
  const _Lamp(this.tone);
  final Tone tone;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final colour = switch (tone) { Tone.done => look.green, Tone.failed => look.red, Tone.plain => null };
    return Container(
      width: 26,
      height: 26,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        // sunk in: darker at the top, lighter at the bottom (light comes from above, as everywhere)
        gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter,
            colors: [look.wellDark, look.barB]),
        border: Border.all(color: look.onChoc.withValues(alpha: 0.12)), // a thin rim catching the light
      ),
      child: colour == null ? Led(off: true, size: 8)
          : Led(colour: colour, glow: colour.withValues(alpha: 0.55), size: 8),
    );
  }
}

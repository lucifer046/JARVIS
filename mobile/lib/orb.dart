/// The arc reactor (v1.33, D168): Jarvis's face, a port of the web UI's ui/web/src/components/Orb.vue (D120).
///
/// From the outside in: a machined housing with 8 bolts, a slowly turning tick ring, 10 copper coils each with a
/// light strip, a segmented light ring turning the other way, and a glowing core with a bright heart.
///   idle: the character's reactor colour; the coils glow in a slow wave, the rings turn gently, the core breathes
///   listening: mint; the coils light up one by one with your loudness, a ripple runs outward
///   thinking / working: blue; the rings spin fast, a light runs round the coils, a scanner arc sweeps
///   speaking: the core swells with Jarvis's voice
///   confirm: coral blink; error: red blink; off: dark and still
/// Drawn in a 100 x 100 box (the SVG's numbers), scaled to [Orb.size]. Below 40 px only the housing, light ring
/// and core are drawn, and it moves only while Jarvis is busy. (The web's "bloom" glow lies wholly behind the
/// metal housing, so it never shows; it is not drawn here.)
///
/// Light on a mid-range phone (F151): the parts that never move (housing, bolts, coils, seat) are drawn once into
/// a picture and reused; the moving parts use paths made once and gradients, never a blur; idle motion runs at
/// 30 frames a second (it is slow anyway), fast motion at 60; the loudness is read straight from a ValueListenable,
/// so a loud voice repaints only the reactor. With "Remove animations" on, or when off, it holds still.
/// F152: the turning rings are pictures too: each is drawn once in white and then only turned and tinted each
/// frame. (Measured on the phone: drawn as ~80 dashed outlines they cost about 14 ms of GPU time per frame while
/// busy or swiping, because Impeller cuts every outline into triangles again on every frame.)
/// F152: the motion is driven by a timer, not a Ticker. A Ticker asks for a frame on every screen refresh (120 a
/// second here) even when it draws nothing new, and each such frame redraws the whole screen; a timer asks only
/// for the frames the reactor needs. It also stops when the app is in the background or its page is not shown
/// (TickerMode off).
library;

import 'dart:async';
import 'dart:math';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'state.dart';
import 'theme.dart';

class Orb extends StatefulWidget {
  const Orb({super.key, required this.state, this.level, this.size = 150});
  final String state; // idle | listening | thinking | working | speaking | confirm | error | off …
  final ValueListenable<double>? level; // 0..1: Jarvis's loudness while speaking, yours while listening
  final double size;

  @override
  State<Orb> createState() => _OrbState();
}

/// What changes from frame to frame: the clock and the smoothed loudness. The painter reads it on every repaint.
class _Motion extends ChangeNotifier {
  double t = 0; // seconds since the reactor appeared
  double level = 0; // loudness, smoothed

  void tick() => notifyListeners();
}

class _OrbState extends State<Orb> with WidgetsBindingObserver {
  final _motion = _Motion();
  final _clock = Stopwatch(); // the reactor's own time, paused while it is still
  Timer? _timer;
  Duration? _every; // the running timer's period
  bool _still = false;
  bool _shown = true; // TickerMode: false while its page is off screen

  bool get _small => widget.size < 40;
  bool get _fast => const {'listening', 'thinking', 'working'}.contains(widget.state);
  bool get _busy => _fast || widget.state == 'speaking';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.level?.addListener(_heard);
  }

  /// The app went to the background or came back: stop or restart the clock.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) => _follow();

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _follow();
  }

  @override
  void didUpdateWidget(Orb old) {
    super.didUpdateWidget(old);
    if (old.level != widget.level) {
      old.level?.removeListener(_heard);
      widget.level?.addListener(_heard);
    }
    _follow();
  }

  /// Run the clock when there is motion to show: never when off or with "Remove animations"; for the small ones in
  /// the bars only while Jarvis is busy (they are too small for the idle breathing to be worth the battery).
  void _follow() {
    if (!mounted) return;
    _still = MediaQuery.disableAnimationsOf(context);
    _shown = TickerMode.valuesOf(context).enabled;
    final awake = WidgetsBinding.instance.lifecycleState != AppLifecycleState.paused &&
        WidgetsBinding.instance.lifecycleState != AppLifecycleState.hidden;
    final moving = !_still && _shown && awake && widget.state != 'off' && (!_small || _busy);
    // 60 frames a second for fast motion, 30 for the slow idle breathing
    final every = Duration(milliseconds: _fast ? 16 : 33);
    if (moving && (_timer == null || _every != every)) {
      _timer?.cancel();
      _every = every;
      _clock.start();
      _timer = Timer.periodic(every, (_) => _frame());
    }
    if (!moving) {
      _timer?.cancel();
      _timer = null;
      _clock.stop();
    }
    _motion.tick(); // draw the new state at once
  }

  /// One step of the motion: the time moves on and the loudness glides toward the latest value (the PC sends it
  /// 20 times a second; this smooths the steps between). Repaints the reactor only.
  void _frame() {
    _motion.t = _clock.elapsedMicroseconds / 1e6;
    _motion.level += ((widget.level?.value ?? 0) - _motion.level) * 0.45;
    _motion.tick();
  }

  /// The loudness changed while no clock runs (still): show it anyway.
  void _heard() {
    if (_timer != null) return;
    _motion.level = widget.level?.value ?? 0;
    _motion.tick();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    widget.level?.removeListener(_heard);
    _timer?.cancel();
    _motion.dispose();
    super.dispose();
  }

  /// The one colour every lit part uses, per state.
  Color _tone(Look look) => switch (widget.state) {
        'listening' => look.mint,
        'thinking' || 'working' => look.blue,
        'confirm' => look.coral,
        'error' => look.red,
        'off' => look.taupe,
        _ => look.reactor,
      };

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final dpr = MediaQuery.devicePixelRatioOf(context);
    final base = _base(look, widget.size, dpr, _small);
    final rings = {
      for (final which in _small ? const ['ring'] : const ['ticks', 'ring', 'scan'])
        which: _ringPicture(which, widget.size, dpr, _small),
    };
    // the colour fades between states (300 ms), like the web's transition
    return Semantics(
      label: named('Jarvis is ${widget.state}'),
      child: RepaintBoundary(
        child: TweenAnimationBuilder<Color?>(
          tween: ColorTween(end: _tone(look)),
          duration: motion(context, const Duration(milliseconds: 300)),
          builder: (context, tone, _) => CustomPaint(
            size: Size.square(widget.size),
            // off: no clock runs, so it is drawn fully powered up (still), only dark
            painter: _ReactorPainter(base, rings, tone ?? look.reactor, widget.state, _motion, _small,
                _still || widget.state == 'off'),
          ),
        ),
      ),
    );
  }
}

// ---------- the still parts, drawn once ----------

final _bases = <String, ui.Image>{};

/// The housing, bolts, well, coils and seat as one picture for these colours and this size (made once, then reused
/// every frame). The theme snaps these colours mid-crossfade (theme.dart), so only a few are ever made.
ui.Image _base(Look look, double size, double dpr, bool small) {
  final colours = [look.metalA, look.metalB, look.copperA, look.copperB, look.wellDark].map((c) => c.toARGB32());
  final key = '${colours.join(',')}|$size|$dpr|$small';
  final known = _bases[key];
  if (known != null) return known;
  if (_bases.length > 24) _bases.clear(); // a handful of sizes and looks at most
  final px = (size * dpr).ceil();
  final recorder = ui.PictureRecorder();
  final canvas = Canvas(recorder)..scale(px / 100);
  const c = Offset(50, 50);
  // 1. housing with its drop shadow (a blur, but drawn only this once)
  canvas.drawCircle(c + const Offset(0, 2), 48.5,
      Paint()..color = Colors.black.withValues(alpha: 0.45)..maskFilter = const MaskFilter.blur(BlurStyle.normal, 1.5));
  canvas.drawCircle(c, 48.5, Paint()..shader = LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight,
      colors: [look.metalA, look.metalB, look.metalA]).createShader(const Rect.fromLTWH(0, 0, 100, 100)));
  // 2. the 8 bolts between the coils' directions, and the dark well
  if (!small) {
    for (var i = 0; i < 8; i++) {
      final a = (i * 45 + 22.5) * pi / 180;
      final at = c + Offset(cos(a), sin(a)) * 45.6;
      canvas.drawCircle(at, 1.5, Paint()..color = look.metalB);
      canvas.drawCircle(at, 1.5, _stroke(Colors.black.withValues(alpha: 0.45), 0.6));
    }
  }
  canvas.drawCircle(c, 43, Paint()..color = look.wellDark);
  canvas.drawCircle(c, 43, _stroke(Colors.black.withValues(alpha: 0.6), 1));
  // 3. the 10 copper coils, each with 4 windings (their light strips are drawn live)
  if (!small) {
    final copper = Paint()..shader = LinearGradient(colors: [look.copperB, look.copperA, look.copperB],
        stops: const [0, 0.45, 1]).createShader(const Rect.fromLTWH(44.5, 0, 11, 1));
    final wire = _stroke(const Color(0x8C281206), 0.6); // rgba(40, 18, 6, .55)
    for (var i = 0; i < 10; i++) {
      _turned(canvas, i * 36, () {
        final body = RRect.fromLTRBR(44.5, 11, 55.5, 24, const Radius.circular(2.2));
        canvas.drawRRect(body, copper);
        canvas.drawRRect(body, _stroke(Colors.black.withValues(alpha: 0.45), 0.5));
        for (var w = 1; w <= 4; w++) {
          canvas.drawLine(Offset(44.5, 11 + w * 2.6), Offset(55.5, 11 + w * 2.6), wire);
        }
      });
    }
  }
  // 4. the core's dark seat with its metal rim
  canvas.drawCircle(c, small ? 22 : 20, Paint()..color = look.wellDark);
  canvas.drawCircle(c, small ? 22 : 20, _stroke(look.metalA, 1.2));
  return _bases[key] = recorder.endRecording().toImageSync(px, px);
}

// ---------- the moving parts, every frame ----------

const _tau = 2 * pi;

/// A ring of dashes (CSS stroke-dasharray) as one path, made once per ring.
Path _dashPath(double r, double dash, double gap) {
  final count = (_tau * r / (dash + gap)).round();
  final step = _tau / count, sweep = step * dash / (dash + gap);
  final box = Rect.fromCircle(center: const Offset(50, 50), radius: r);
  final path = Path();
  for (var i = 0; i < count; i++) {
    path.addArc(box, i * step, sweep);
  }
  return path;
}

final _ticks = _dashPath(41, 0.5, 3.8); // the fine tick ring
final _ring = _dashPath(26, 6.2, 2.4); // the segmented light ring
final _ringSmall = _dashPath(30, 6.2, 2.4); // the same, for the small reactors

final _ringPics = <String, ui.Image>{};

/// One of the turning parts ('ticks', 'ring' with its halo, 'scan' the scanner arc) drawn once, in white, at this
/// size; the painter tints it with the state's colour and turns it. Its strengths (the halo's 0.25, the ring's 0.9 …)
/// are in the picture's alpha, so one picture serves every colour.
ui.Image _ringPicture(String which, double size, double dpr, bool small) {
  final key = '$which|$size|$dpr|$small';
  final known = _ringPics[key];
  if (known != null) return known;
  if (_ringPics.length > 36) _ringPics.clear(); // a handful of sizes at most
  final px = (size * dpr).ceil();
  final recorder = ui.PictureRecorder();
  final canvas = Canvas(recorder)..scale(px / 100);
  final white = Colors.white;
  switch (which) {
    case 'ticks':
      canvas.drawPath(_ticks, _stroke(white.withValues(alpha: 0.55), 1.4));
    case 'ring':
      final w = small ? 4.0 : 2.4;
      final ring = small ? _ringSmall : _ring;
      canvas.drawPath(ring, _stroke(white.withValues(alpha: 0.25), w * 2.2)); // the soft halo, not a blur
      canvas.drawPath(ring, _stroke(white.withValues(alpha: 0.9), w));
    case 'scan':
      canvas.drawArc(Rect.fromCircle(center: const Offset(50, 50), radius: 31.5), -pi / 2, 0.18 * _tau, false,
          _stroke(white.withValues(alpha: 0.95), 1.6)..strokeCap = StrokeCap.round);
  }
  return _ringPics[key] = recorder.endRecording().toImageSync(px, px);
}

final _strip = RRect.fromLTRBR(48.7, 12.2, 51.3, 22.8, const Radius.circular(1.3)); // one coil's light strip

/// A smooth 1 -> low -> 1 swing over one period (ease-in-out, like the CSS keyframes at 50 %).
double _swing(double t, double period, double low) => 1 - (1 - low) * (1 - cos(_tau * t / period)) / 2;

Paint _stroke(Color colour, double width) => Paint()
  ..style = PaintingStyle.stroke
  ..strokeWidth = width
  ..color = colour;

/// Run [draw] with the canvas turned by [degrees] round the reactor's centre.
void _turned(Canvas canvas, double degrees, VoidCallback draw) {
  canvas.save();
  canvas.translate(50, 50);
  canvas.rotate(degrees * pi / 180);
  canvas.translate(-50, -50);
  draw();
  canvas.restore();
}

class _ReactorPainter extends CustomPainter {
  _ReactorPainter(this.base, this.rings, this.tone, this.state, this.motion, this.small, this.still)
      : super(repaint: motion);
  final ui.Image base;
  final Map<String, ui.Image> rings; // the turning parts' pictures: ticks, ring, scan
  final Color tone;
  final String state;
  final _Motion motion;
  final bool small, still;

  bool get _busy => state == 'thinking' || state == 'working';
  bool get _alarm => state == 'confirm' || state == 'error';

  /// 0 -> 1 as a part powers up after [delay] s over [length] s (always 1 when still).
  double _boot(double t, double delay, double length) => still ? 1 : ease.transform(((t - delay) / length).clamp(0, 1));

  @override
  void paint(Canvas canvas, Size size) {
    final t = still ? 0.0 : motion.t;
    final level = motion.level.clamp(0.0, 1.0);
    const c = Offset(50, 50);
    canvas.scale(size.width / 100);

    // 1. the still parts, one picture
    canvas.drawImageRect(base, Rect.fromLTWH(0, 0, base.width.toDouble(), base.height.toDouble()),
        const Rect.fromLTWH(0, 0, 100, 100), Paint()..filterQuality = FilterQuality.medium);

    if (!small) {
      // 2. the tick ring, turning slowly (fast while thinking)
      _tinted(canvas, rings['ticks']!, t / (_busy ? 5 : 48) * 360);
      // 3. the coils' light strips
      _strips(canvas, t, level);
    }

    // 4. the segmented light ring with its soft halo, turning the other way
    _tinted(canvas, rings['ring']!, -t / (_busy ? 1.4 : 14) * 360);

    // 5. the scanner arc while thinking
    if (_busy && !small) _tinted(canvas, rings['scan']!, t * 360);

    // 6. the core: breathing, or swelling with the voice; the white heart with its glow
    final swell = state == 'speaking' ? 1 + level * 0.18 : 1.0;
    var scale = swell * (0.2 + 0.8 * _boot(t, 0, 0.7));
    if (!still && !_alarm && state != 'speaking' && state != 'off') scale *= _swing(t, 4, 0.9);
    var alpha = _boot(t, 0, 0.7);
    if (_alarm && !still) alpha *= _swing(t, 1.1, 0.3);
    if (state == 'off') alpha = 0.18;
    final coreR = (small ? 21 : 18) * scale;
    canvas.drawCircle(c, coreR, Paint()..shader = RadialGradient(stops: const [0, 0.38, 1], colors: [
      Colors.white.withValues(alpha: alpha), tone.withValues(alpha: alpha), tone.withValues(alpha: 0),
    ]).createShader(Rect.fromCircle(center: c, radius: coreR)));
    final heartR = 6.5 * swell;
    if (state != 'off') {
      canvas.drawCircle(c, heartR * 1.8, Paint()..shader = RadialGradient(colors: [tone.withValues(alpha: 0.8),
        tone.withValues(alpha: 0)]).createShader(Rect.fromCircle(center: c, radius: heartR * 1.8)));
    }
    canvas.drawCircle(c, heartR, Paint()..color = Colors.white.withValues(alpha: state == 'off' ? 0.18 : 0.92));

    // 7. listening: a ripple runs outward from the housing
    if (state == 'listening' && !still && !small) {
      final e = ease.transform((t % 1.6) / 1.6);
      canvas.drawCircle(c, 46 * (1 + 0.35 * e), _stroke(tone.withValues(alpha: 0.8 * (1 - e)), 1.2));
    }
  }

  /// Draw a white ring picture in the state's colour, turned by [degrees] round the centre: one image draw, which
  /// the GPU does almost for free (no outlines to cut into triangles).
  void _tinted(Canvas canvas, ui.Image picture, double degrees) => _turned(canvas, degrees, () => canvas.drawImageRect(
      picture, Rect.fromLTWH(0, 0, picture.width.toDouble(), picture.height.toDouble()),
      const Rect.fromLTWH(0, 0, 100, 100),
      Paint()
        ..colorFilter = ColorFilter.mode(tone, BlendMode.srcIn)
        ..filterQuality = FilterQuality.medium));

  /// The 10 light strips. Lit: all, or while listening as many as your loudness reaches. They glow in a wave
  /// (idle, speaking), a fast run (thinking) or a blink; they come on in turn when the reactor appears.
  void _strips(Canvas canvas, double t, double level) {
    final lit = state == 'listening' ? max(1, (level * 10).round()) : state == 'off' ? 0 : 10;
    for (var i = 0; i < 10; i++) {
      var on = i < lit ? 1.0 : 0.12;
      if (i < lit && !still) {
        if (state == 'idle' || state == 'speaking') on = _swing(t - i * 0.32, 3.2, 0.35);
        if (_busy) on = 1 - 0.65 * (1 - (2 * ((t - i * 0.1) % 1) - 1).abs()); // a linear run, 1 s round
        if (_alarm) on = _swing(t, 1.1, 0.3);
      }
      on *= _boot(t, i * 0.055, 0.52);
      _turned(canvas, i * 36, () {
        if (i < lit) canvas.drawRRect(_strip.inflate(0.9), Paint()..color = tone.withValues(alpha: on * 0.35));
        canvas.drawRRect(_strip, Paint()..color = tone.withValues(alpha: on));
      });
    }
  }

  @override
  bool shouldRepaint(_ReactorPainter old) => old.tone != tone || old.state != state || old.base != base ||
      old.rings != rings || old.still != still || old.small != small;
}

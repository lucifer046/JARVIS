/// The controls (v1.33, D168; split out of widgets.dart for F150/F151): the pill button that dips when pressed,
/// the segmented control and the tab bar, in the web UI's look; and the even grid every group of buttons sits in
/// (D189: buttons side by side always share one width and one height); and the row that opens a page (Settings'
/// sections and the PC tab's WhatsApp card, D342).
///
/// Their sliding light stops exactly on the option you pick (F150: an ease-out curve with no overshoot, never a
/// spring), and the tab bar's knob can follow a swipe between pages frame by frame.
library;

import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'icons.dart';
import 'theme.dart';
import 'widgets.dart';
import 'state.dart';

/// A pill button that dips when pressed: plain (Kind.btn) or the strong one of a group (Kind.strong).
/// Only its scale changes on a press (F151: the surface itself is never redrawn for it).
/// [stacked] makes it a rounded tile with the icon above a two-line label, for even grids (Home's quick buttons):
/// it then fills the width its parent gives it.
class PressButton extends StatefulWidget {
  const PressButton({super.key, required this.label, required this.onTap, this.icon, this.strong = false,
      this.height = 48, this.stacked = false, this.own = false, this.busy = false});
  final String label;
  final IconData? icon;
  final VoidCallback? onTap; // null = disabled
  // working on it (Check for updates while it checks): the icon turns and taps are ignored until it is done
  final bool busy;
  final bool strong;
  // D207: your own action (Yes, Send): a dark raised key in light looks, the look's strong colour in dark ones
  final bool own;
  final double height;
  final bool stacked;

  @override
  State<PressButton> createState() => _PressButtonState();
}

class _PressButtonState extends State<PressButton> {
  bool _down = false;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final darkKey = widget.own && !look.dark; // light looks draw your own action as a dark key
    final colour = darkKey ? look.onChoc : (widget.strong || widget.own) ? look.strongInk : look.ink;
    return Semantics(
      button: true,
      enabled: widget.onTap != null,
      label: widget.label,
      child: GestureDetector(
        onTapDown: (_) => setState(() => _down = true),
        onTapCancel: () => setState(() => _down = false),
        onTapUp: (_) => setState(() => _down = false),
        onTap: widget.onTap == null || widget.busy ? null : () {
          HapticFeedback.selectionClick();
          widget.onTap!();
        },
        // the label above is what TalkBack says; the words drawn inside would be read a second time (live test)
        child: ExcludeSemantics(child: AnimatedScale(
          scale: _down ? 0.96 : 1,
          duration: motion(context, fast),
          curve: ease,
          child: Opacity(
            opacity: widget.onTap == null ? 0.5 : widget.busy ? 0.75 : 1,
            child: widget.stacked ? _tile(colour) : Surface(
              kind: _kind(look),
              height: widget.height,
              padding: const EdgeInsets.symmetric(horizontal: 18),
              child: Row(mainAxisAlignment: MainAxisAlignment.center, mainAxisSize: MainAxisSize.min, children: [
                if (widget.icon != null) ...[
                  widget.busy ? Spinning(child: Icon(widget.icon, size: 20, color: colour))
                      : Icon(widget.icon, size: 20, color: colour),
                  const SizedBox(width: 8),
                ],
                Flexible(child: Text(named(widget.label), overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: colour))),
              ]),
            ),
          ),
        )),
      ),
    );
  }

  /// The surface: your own action dark (light looks) or strong (dark looks); a lit toggle strong; else a light key.
  Kind _kind(Look look) => widget.own ? (look.dark ? Kind.strong : Kind.choc) : widget.strong ? Kind.strong : Kind.btn;

  /// The [PressButton.stacked] look: a rounded tile, icon on top, the label under it in up to two lines
  /// (a pill is too narrow for "Who messaged me" when three share a row). F251: the icon and the label's first line
  /// sit at the same height in every tile, so a row with a two-line name ("What's running") stays level.
  Widget _tile(Color colour) => Surface(
        kind: _kind(Look.of(context)),
        radius: 20,
        height: 78,
        padding: EdgeInsets.fromLTRB(8, widget.icon != null ? 13 : 0, 8, 0),
        child: Column(mainAxisAlignment: widget.icon != null ? MainAxisAlignment.start : MainAxisAlignment.center,
            children: [
          if (widget.icon != null) ...[Icon(widget.icon, size: 22, color: colour), const SizedBox(height: 6)],
          Text(named(widget.label), maxLines: 2, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center,
              style: TextStyle(fontSize: 12.5, height: 1.15, fontWeight: FontWeight.w600, color: colour)),
        ]),
      );
}

/// Its child turning round, once a second, while it is shown (a busy button's icon). Still when the phone asks for
/// less motion.
class Spinning extends StatefulWidget {
  const Spinning({super.key, required this.child});
  final Widget child;

  @override
  State<Spinning> createState() => _SpinningState();
}

class _SpinningState extends State<Spinning> with SingleTickerProviderStateMixin {
  late final _turn = AnimationController(vsync: this, duration: const Duration(seconds: 1))..repeat();

  @override
  void dispose() {
    _turn.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MediaQuery.of(context).disableAnimations
      ? widget.child
      : RotationTransition(turns: _turn, child: widget.child);
}

// ---------- even rows of buttons (D187, D189) ----------

/// [tiles] in rows of [columns], every tile the same width (and, given the same height, the same size). A short
/// last row keeps that width (empty space on its right) instead of stretching its tiles.
Widget evenGrid(List<Widget> tiles, int columns, {double gap = 8}) => Column(mainAxisSize: MainAxisSize.min, children: [
      for (var i = 0; i < tiles.length; i += columns) ...[
        if (i > 0) SizedBox(height: gap),
        Row(children: [
          for (var j = i; j < i + columns; j++) ...[
            if (j > i) SizedBox(width: gap),
            Expanded(child: j < tiles.length ? tiles[j] : const SizedBox.shrink()),
          ],
        ]),
      ],
    ]);

/// How many equal columns fit [labels] in [width] (at most [most]), balanced so the rows are as even as they can
/// be: 5 choices are rows of 3 and 2, never 4 and 1. A label's width is guessed from its letters (13 px text is
/// about 7 px a letter, plus the pill's padding); a word that is still too long ends in "…".
int fitColumns(List<String> labels, double width, {int most = 4, double gap = 8}) {
  if (labels.isEmpty) return 1;
  final widest = labels.map((l) => l.length).reduce(max) * 7.0 + 20;
  final fit = ((width + gap) / (widest + gap)).floor().clamp(1, min(most, labels.length));
  final rows = (labels.length / fit).ceil();
  return (labels.length / rows).ceil();
}

/// One option among several that are not a [Seg] (more than three, or long words): a pill lit when chosen. Laid out
/// by [evenGrid], so every pill of a group has the same size (D189; before, each was as wide as its own word).
class ChoicePill extends StatelessWidget {
  const ChoicePill({super.key, required this.label, required this.chosen, required this.onTap});
  final String label;
  final bool chosen;
  final VoidCallback onTap;

  static const height = 40.0;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Semantics(
      button: true,
      selected: chosen,
      label: label,
      child: GestureDetector(
        onTap: () {
          HapticFeedback.selectionClick();
          onTap();
        },
        child: ExcludeSemantics(child: Surface(
          kind: chosen ? Kind.strong : Kind.btn,
          height: height,
          padding: const EdgeInsets.symmetric(horizontal: 10),
          child: Center(child: Text(named(label), maxLines: 1, overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: chosen ? look.strongInk : look.ink))),
        )),
      ),
    );
  }
}

/// One choice of a [Seg] or a [Tabs] bar.
class Choice<T> {
  const Choice(this.value, this.label, [this.icon]);
  final T value;
  final String label;
  final IconData? icon; // none: the label alone (the PC page's Today | Week, D207)
}

/// The segmented control: a sunk-in track with the chosen option on a light raised key (D207: it was lit in the
/// strong colour, a cyan pill); the key slides to the option you tap and stops exactly on it.
class Seg<T> extends StatelessWidget {
  const Seg({super.key, required this.choices, required this.value, required this.onChanged});
  final List<Choice<T>> choices;
  final T value;
  final void Function(T) onChanged;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return _Slider<T>(
      choices: choices, value: value, onChanged: onChanged, height: 44,
      track: (child) => Surface(kind: Kind.well, radius: 999, padding: const EdgeInsets.all(4), child: child),
      thumb: const Surface(kind: Kind.btn),
      on: look.ink, off: look.ink3,
    );
  }
}

/// What [Seg] is built on (D207 removed the tab bar that shared it): equal slots, a thumb under the chosen one, a tap picks.
/// The thumb slides with an ease-out curve that never passes its target (F150), or follows [position] exactly.
class _Slider<T> extends StatelessWidget {
  const _Slider({required this.choices, required this.value, required this.onChanged, required this.height,
      required this.track, required this.thumb, required this.on, required this.off, this.position});
  final List<Choice<T>> choices;
  final T value;
  final void Function(T) onChanged;
  final double height;
  final Widget Function(Widget child) track;
  final Widget thumb;
  final Color on, off;
  final ValueListenable<double>? position;

  @override
  Widget build(BuildContext context) {
    final index = choices.indexWhere((c) => c.value == value).clamp(0, choices.length - 1);
    return SizedBox(
      height: height,
      child: track(LayoutBuilder(builder: (context, box) {
        final w = box.maxWidth / choices.length;
        final last = (choices.length - 1).toDouble();
        return Stack(children: [
          if (position != null)
            // follows the swipe frame by frame (the pages animate a tap themselves, so this needs no animation)
            ValueListenableBuilder<double>(
              valueListenable: position!,
              builder: (context, p, child) => Positioned(left: w * p.clamp(0.0, last), top: 0, bottom: 0, width: w,
                  child: child!),
              child: RepaintBoundary(child: thumb),
            )
          else
            AnimatedPositioned(
              duration: motion(context, mid),
              curve: slide,
              left: w * index, top: 0, bottom: 0, width: w,
              child: RepaintBoundary(child: thumb),
            ),
          // fill the track, so each label sits in the middle of its slot
          Positioned.fill(child: Row(children: [
            for (final c in choices)
              Expanded(child: Semantics(
                button: true,
                selected: c.value == value,
                label: c.label,
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () {
                    if (c.value == value) return;
                    HapticFeedback.selectionClick();
                    onChanged(c.value);
                  },
                  // the label above is what TalkBack says; the drawn words would be read twice (live test 11-25)
                  child: ExcludeSemantics(child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                    if (c.icon != null) ...[
                      Icon(c.icon, size: 18, color: c.value == value ? on : off),
                      const SizedBox(width: 6),
                    ],
                    // F251 (owner, 11-30): four folders cut "Documents" to "Docume…"; a long name now shrinks a
                    // little to fit its slot instead (never below about 80 % of its size in a four-way switch)
                    Flexible(child: Padding(padding: const EdgeInsets.symmetric(horizontal: 3), child: FittedBox(
                        fit: BoxFit.scaleDown, child: Text(c.label, maxLines: 1, style: TextStyle(fontSize: 13,
                        fontWeight: FontWeight.w500, color: c.value == value ? on : off))))),
                  ])),
                ),
              )),
          ])),
        ]);
      })),
    );
  }
}

/// One row of the Settings list: an icon, the name, a one-line summary and a chevron; the whole row is the button.
/// The PC tab's WhatsApp card is the same row (D342), so the two look alike.
class SectionTile extends StatelessWidget {
  const SectionTile({super.key, required this.icon, required this.title, required this.summary, required this.onTap});
  final IconData icon;
  final String title, summary;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: onTap,
      child: Surface(
        kind: Kind.card,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Row(children: [
          Icon(icon, size: 22, color: look.ink2),
          const SizedBox(width: 14),
          Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(named(title), style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: look.ink)),
            const SizedBox(height: 2),
            Text(named(summary), overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 13, color: look.ink3)),
          ])),
          Icon(AppIcons.right, color: look.ink3),
        ]),
      ),
    );
  }
}

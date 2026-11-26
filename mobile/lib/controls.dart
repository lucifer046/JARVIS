/// The controls (v1.33, D168; split out of widgets.dart for F150/F151): the pill button that dips when pressed,
/// the segmented control and the tab bar, in the web UI's look.
///
/// Their sliding light stops exactly on the option you pick (F150: an ease-out curve with no overshoot, never a
/// spring), and the tab bar's knob can follow a swipe between pages frame by frame.
library;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'theme.dart';
import 'widgets.dart';

/// A pill button that dips when pressed: plain (Kind.btn) or the strong one of a group (Kind.strong).
/// Only its scale changes on a press (F151: the surface itself is never redrawn for it).
class PressButton extends StatefulWidget {
  const PressButton({super.key, required this.label, required this.onTap, this.icon, this.strong = false,
      this.height = 48});
  final String label;
  final IconData? icon;
  final VoidCallback? onTap; // null = disabled
  final bool strong;
  final double height;

  @override
  State<PressButton> createState() => _PressButtonState();
}

class _PressButtonState extends State<PressButton> {
  bool _down = false;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final colour = widget.strong ? look.strongInk : look.ink;
    return Semantics(
      button: true,
      enabled: widget.onTap != null,
      label: widget.label,
      child: GestureDetector(
        onTapDown: (_) => setState(() => _down = true),
        onTapCancel: () => setState(() => _down = false),
        onTapUp: (_) => setState(() => _down = false),
        onTap: widget.onTap == null ? null : () {
          HapticFeedback.selectionClick();
          widget.onTap!();
        },
        // the label above is what TalkBack says; the words drawn inside would be read a second time (live test)
        child: ExcludeSemantics(child: AnimatedScale(
          scale: _down ? 0.96 : 1,
          duration: motion(context, fast),
          curve: ease,
          child: Opacity(
            opacity: widget.onTap == null ? 0.5 : 1,
            child: Surface(
              kind: widget.strong ? Kind.strong : Kind.btn,
              height: widget.height,
              padding: const EdgeInsets.symmetric(horizontal: 18),
              child: Row(mainAxisAlignment: MainAxisAlignment.center, mainAxisSize: MainAxisSize.min, children: [
                if (widget.icon != null) ...[Icon(widget.icon, size: 20, color: colour), const SizedBox(width: 8)],
                Flexible(child: Text(widget.label, overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: colour))),
              ]),
            ),
          ),
        )),
      ),
    );
  }
}

/// One choice of a [Seg] or a [Tabs] bar.
class Choice<T> {
  const Choice(this.value, this.label, this.icon);
  final T value;
  final String label;
  final IconData icon;
}

/// The web's segmented control: a sunk-in track with the chosen option lit in the strong colour; the light slides
/// to the option you tap and stops exactly on it.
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
      thumb: const Surface(kind: Kind.strong),
      on: look.strongInk, off: look.ink2,
    );
  }
}

/// The dark tab bar at the bottom with a light knob under the open page. With [position] (the pages' scroll
/// position, 0.0 = first page, 1.0 = second) the knob follows your finger while you swipe between pages.
class Tabs<T> extends StatelessWidget {
  const Tabs({super.key, required this.choices, required this.value, required this.onChanged, this.position});
  final List<Choice<T>> choices;
  final T value;
  final void Function(T) onChanged;
  final ValueListenable<double>? position;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return _Slider<T>(
      choices: choices, value: value, onChanged: onChanged, height: 54, position: position,
      track: (child) => Surface(kind: Kind.choc, radius: 999, padding: const EdgeInsets.all(6), child: child),
      thumb: const Surface(kind: Kind.knob),
      on: look.knobInk, off: look.onChoc2,
    );
  }
}

/// What [Seg] and [Tabs] share: equal slots, a thumb under the chosen one, a tap picks.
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
                    Icon(c.icon, size: 18, color: c.value == value ? on : off),
                    const SizedBox(width: 6),
                    Flexible(child: Text(c.label, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 13,
                        fontWeight: FontWeight.w500, color: c.value == value ? on : off))),
                  ])),
                ),
              )),
          ])),
        ]);
      })),
    );
  }
}

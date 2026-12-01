/// Home's quick buttons (v1.32, D179; one row and a "More" sheet since D185) and the clipboard both ways.
///
///   QuickButtons(buttons: link.quickButtons, onAsk: (text) => link.post('ask', {'text': text}))
///   clipboardActions(context, post: link.post, deviceId: id)   // the PC tab's two clipboard buttons
///   takeClipboard(context, text)                               // the PC sent its clipboard
///
/// The quick buttons are the PC's list (`phone.quick_buttons`, changed in the web UI, in its order): the first few
/// on Home, all of them in the "More" sheet. A tap runs the button's words exactly as if typed, and the result
/// comes back in the note bubble. The PC's status and the coding agents moved to the PC tab (pc_page.dart, D185).
library;

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'theme.dart';
import 'widgets.dart';

// ---------- quick buttons ----------

/// A button the app itself adds (the clipboard buttons on the PC tab, part C).
class QuickExtra {
  QuickExtra(this.label, this.icon, this.onTap);
  final String label;
  final IconData icon;
  final Future<void> Function() onTap;
}

/// An icon for a button from its words ("volume up" -> a speaker); a small dot when none fits.
IconData quickIcon(String words) {
  final w = words.toLowerCase();
  for (final (key, icon) in const [
    ('volume up', Icons.volume_up_rounded), ('volume down', Icons.volume_down_rounded),
    ('mute', Icons.volume_off_rounded), ('pause', Icons.pause_rounded), ('play', Icons.play_arrow_rounded),
    ('next', Icons.skip_next_rounded), ('lock', Icons.lock_rounded), ('screenshot', Icons.screenshot_monitor_rounded),
    ('standby', Icons.bedtime_rounded), ('messag', Icons.chat_bubble_outline_rounded), ('due', Icons.event_rounded),
    ('running', Icons.memory_rounded),
  ]) {
    if (w.contains(key)) return icon;
  }
  return Icons.circle_outlined;
}

/// The one-tap buttons on Home (D185): the first [shown] of the PC's list in one block, then "More" when there are
/// others, which opens all of them in a sheet. Before, a dozen buttons were two rows scrolling sideways, with the
/// clipboard buttons tacked on the end; those are on the PC tab now.
class QuickButtons extends StatelessWidget {
  const QuickButtons({super.key, required this.buttons, required this.onAsk, this.shown = 4});
  final List<Map<String, dynamic>> buttons;
  final Future<void> Function(String text) onAsk;
  final int shown;

  /// One of the PC's buttons; [then] runs after the tap (closing the sheet).
  Widget _button(Map<String, dynamic> b, {VoidCallback? then}) => PressButton(
      label: '${b['label']}', icon: quickIcon('${b['text']} ${b['label']}'),
      onTap: () {
        then?.call();
        onAsk('${b['text']}');
      });

  /// Every button in a sheet from the bottom; a tap closes it and runs the button.
  Future<void> _more(BuildContext context) => showModalBottomSheet<void>(
        context: context,
        backgroundColor: Colors.transparent,
        isScrollControlled: true,
        builder: (sheet) => SafeArea(child: Padding(
          padding: const EdgeInsets.all(10),
          child: Surface(kind: Kind.sheet, padding: const EdgeInsets.fromLTRB(16, 16, 16, 18), child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Quick buttons', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: Look.of(sheet).ink)),
              const SizedBox(height: 4),
              Text('They are set on the PC (phone.quick_buttons in the settings file).',
                  style: TextStyle(fontSize: 12.5, color: Look.of(sheet).ink3)),
              const SizedBox(height: 14),
              Flexible(child: SingleChildScrollView(child: Wrap(spacing: 8, runSpacing: 10, children: [
                for (final b in buttons) _button(b, then: () => Navigator.pop(sheet)),
              ]))),
            ],
          )),
        )),
      );

  @override
  Widget build(BuildContext context) {
    if (buttons.isEmpty) return const SizedBox.shrink();
    final first = buttons.take(shown).toList();
    return Wrap(spacing: 8, runSpacing: 10, children: [
      for (final b in first) _button(b),
      if (buttons.length > shown)
        PressButton(label: 'More', icon: Icons.more_horiz_rounded, onTap: () => _more(context)),
    ]);
  }
}

// ---------- the clipboard both ways (part C, D179) ----------

/// The two clipboard buttons (on the PC tab since D185): "Send clipboard to PC" (the phone's text onto the
/// PC's clipboard, the gate's clipboard.copy) and "Get PC clipboard" (clipboard.to_phone for this phone: the PC asks
/// first, so a question card follows; the text then arrives as a "clipboard" message, see [takeClipboard]).
List<QuickExtra> clipboardActions(BuildContext context,
    {required Future<dynamic> Function(String command, Map<String, dynamic> args) post, required String deviceId}) {
  /// Say how it went in the note bubble (a failure in red).
  Future<void> run(Future<String?> Function() work) async {
    try {
      final said = await work();
      if (said != null && context.mounted) showBubble(context, said, tone: Tone.done);
    } catch (error) {
      if (context.mounted) showBubble(context, error is StateError ? error.message : '$error', tone: Tone.failed);
    }
  }

  return [
    QuickExtra('Send clipboard to PC', Icons.content_paste_go_rounded, () => run(() async {
      final text = (await Clipboard.getData(Clipboard.kTextPlain))?.text ?? '';
      if (text.isEmpty) {
        if (context.mounted) showBubble(context, "Your phone's clipboard is empty");
        return null;
      }
      if (text.length > clipboardMax) throw StateError('That text is too long to send (over 100,000 characters).');
      await post('do', {'kind': 'clipboard.copy', 'args': {'text': text}});
      return 'Copied to your PC (${text.length} characters)';
    })),
    QuickExtra('Get PC clipboard', Icons.content_paste_rounded, () => run(() async {
      await post('do', {'kind': 'clipboard.to_phone', 'args': {'device': deviceId}});
      return null; // the question card, then the text itself, say the rest
    })),
  ];
}

const clipboardMax = 100000; // characters, each way (the PC refuses more too)

/// The PC sent its clipboard (a "clipboard" message): onto the phone's clipboard, with a note.
Future<void> takeClipboard(BuildContext context, String text) async {
  await Clipboard.setData(ClipboardData(text: text));
  if (context.mounted) showBubble(context, 'Copied from your PC', tone: Tone.done);
}

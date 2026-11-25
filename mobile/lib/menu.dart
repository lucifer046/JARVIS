/// The menu under your initial (v1.33, D168; split out of frame.dart in v1.32): this phone and the PC's addresses,
/// light or dark, and the ways out: Files on your PC (D179), Settings (D175), "Forget this PC".
///
///   showMenuSheet(context, link, onForget, onSettings: openSettings, onFiles: openFiles);
library;

import 'package:material_ui/material_ui.dart';

import 'controls.dart';
import 'orb.dart';
import 'pc.dart';
import 'theme.dart';
import 'widgets.dart';

// ---------- the menu ----------

/// The menu under your initial: light or dark, which PC this is, and "Forget this PC".
Future<void> showMenuSheet(BuildContext context, PcLink link, Future<void> Function() onForget,
        {VoidCallback? onSettings, VoidCallback? onFiles}) =>
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.transparent,
      barrierColor: Colors.black.withValues(alpha: 0.45),
      builder: (sheet) => _MenuSheet(link: link, onForget: onForget, onSettings: onSettings, onFiles: onFiles),
    );

class _MenuSheet extends StatelessWidget {
  const _MenuSheet({required this.link, required this.onForget, this.onSettings, this.onFiles});
  final PcLink link;
  final Future<void> Function() onForget;
  final VoidCallback? onSettings; // v1.32 (D175): "Settings" in the menu too
  final VoidCallback? onFiles; // v1.32 (D179): the Files screen opens from here (Home and Chat stay the only tabs)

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
                if (onFiles != null) ...[
                  PressButton(label: 'Files on your PC', icon: Icons.folder_open_rounded, onTap: () {
                    Navigator.pop(context);
                    onFiles!();
                  }),
                  const SizedBox(height: 10),
                ],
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

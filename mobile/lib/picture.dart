/// A screenshot the PC sent to this phone (v1.32, D177): its bubble in the Chat and the full-screen viewer.
///
///   PictureBubble(picture)      // in the Chat, on Jarvis's side; tap opens the viewer
///   PictureViewer(picture)      // pinch to zoom, Save (Pictures/Jarvis) and Share
///
/// The picture lives only in the app's memory (state.dart keeps the last 10). Save writes it to the phone's gallery
/// in a "Jarvis" album (`gal`); Share opens Android's share sheet (`share_plus`). Nothing is saved on the PC.
library;

import 'package:flutter/services.dart';
import 'package:gal/gal.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import 'controls.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

/// Hooks the tests replace, so no real gallery or share sheet is needed.
Future<void> Function(Uint8List bytes, String name) saveToGallery =
    (bytes, name) => Gal.putImageBytes(bytes, album: 'Jarvis', name: name);
Future<void> Function(Uint8List bytes, String name) shareImage = (bytes, name) => SharePlus.instance.share(
    ShareParams(files: [XFile.fromData(bytes, mimeType: 'image/jpeg', name: '$name.jpg')]));

/// "HH:MM" from seconds since 1970.
String _clock(double seconds) {
  final t = DateTime.fromMillisecondsSinceEpoch((seconds * 1000).round());
  return '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
}

/// A file name for the gallery: "jarvis-workspace-2-1530".
String _name(Picture p) =>
    'jarvis-${p.caption.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'), '-')}-${_clock(p.at).replaceAll(':', '')}';

/// The picture in the Chat, on Jarvis's side: the image, its caption and the time. Tap to open it.
class PictureBubble extends StatelessWidget {
  const PictureBubble(this.picture, {super.key});
  final Picture picture;

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Align(
      alignment: Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * 0.78),
        child: GestureDetector(
          onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => PictureViewer(picture))),
          child: Surface(
            kind: Kind.card,
            radius: 20,
            padding: const EdgeInsets.fromLTRB(8, 8, 8, 8),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(14),
                // cacheWidth: decode at about the bubble's size, not the full 1080 px (F151: keep drawing light)
                child: Image.memory(picture.jpeg, gaplessPlayback: true, cacheWidth: 720,
                    semanticLabel: 'Screenshot of ${picture.caption}'),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(6, 6, 6, 2),
                child: Row(children: [
                  Icon(Icons.image_outlined, size: 13, color: look.ink3),
                  const SizedBox(width: 5),
                  Expanded(child: Text(picture.caption, style: TextStyle(fontSize: 13.5, color: look.ink),
                      overflow: TextOverflow.ellipsis)),
                  Text(_clock(picture.at), style: monoStyle(look, size: 10.5, colour: look.ink3)),
                ]),
              ),
            ]),
          ),
        ),
      ),
    );
  }
}

/// The picture full screen on a dark page: pinch to zoom, Save and Share at the bottom.
class PictureViewer extends StatelessWidget {
  const PictureViewer(this.picture, {super.key});
  final Picture picture;

  /// Run Save or Share and say how it went in the note bubble (none after a share: the sheet itself showed it).
  Future<void> _do(BuildContext context, Future<void> Function(Uint8List, String) job, String done) async {
    try {
      await job(picture.jpeg, _name(picture));
      HapticFeedback.lightImpact();
      if (done.isNotEmpty && context.mounted) showBubble(context, done, tone: Tone.done);
    } catch (error) {
      if (context.mounted) showBubble(context, 'That didn\'t work: $error', tone: Tone.failed);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black, // a picture reads best on black, in light and dark looks alike
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: Text(picture.caption),
        leading: IconButton(tooltip: 'Back', icon: const Icon(Icons.arrow_back_rounded),
            onPressed: () => Navigator.of(context).maybePop()),
      ),
      body: Column(children: [
        Expanded(child: InteractiveViewer(
          maxScale: 6, // small text on a 1080 px screenshot needs a close look
          child: Center(child: Image.memory(picture.jpeg, gaplessPlayback: true)),
        )),
        SafeArea(top: false, child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 14),
          child: Row(children: [
            Expanded(child: PressButton(label: 'Save', icon: Icons.download_rounded,
                onTap: () => _do(context, saveToGallery, 'Saved to Pictures/Jarvis'))),
            const SizedBox(width: 12),
            Expanded(child: PressButton(label: 'Share', icon: Icons.share_rounded, strong: true,
                onTap: () => _do(context, shareImage, ''))),
          ]),
        )),
      ]),
    );
  }
}

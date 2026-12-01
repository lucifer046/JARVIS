/// The phone's ears and voice (v1.31, D163): the mic as 16 kHz PCM for the PC, the PC's reply as 24 kHz PCM.
///
///   await mic.start((pcm) => link.sendBytes([0x4d, ...pcm]));   // only while you hold the talk button
///   player.play(pcm);  player.stop();                          // reply audio from the PC; stop = barge-in
///
/// Plain PCM both ways (no codec on either side): 32 kB/s up and 48 kB/s down, fine on mobile data.
/// The mic is open only between start() and stop(); Android shows its own mic indicator meanwhile.
/// During a call Android gives the mic to the call and this app only silence (F220): micBusy() asks first.
library;

import 'dart:async';

import 'package:flutter/services.dart';
import 'package:record/record.dart';

const micRate = 16000; // what the PC's Listener expects (16 kHz mono 16-bit, like its own mic)
const replyRate = 24000; // what the PC sends (jarvis/audio/network.py PHONE_RATE)

/// How the mic records: 16 kHz mono PCM with the phone's own clean-up, as on a call.
///
/// manageBluetooth false (F171): the plugin's default switched a Bluetooth headset into its call mode (SCO) while
/// you held Talk, and Android mutes the headset's music channel then, which is where the reply plays: the reply was
/// silent until the headset was disconnected. Now the phone's own mic listens and the headset stays on music, so
/// the reply plays in the headset like any app's sound.
const micConfig = RecordConfig(
    encoder: AudioEncoder.pcm16bits, sampleRate: micRate, numChannels: 1, echoCancel: true, noiseSuppress: true,
    androidConfig: AndroidRecordConfig(manageBluetooth: false));

/// The microphone, streamed as raw 16-bit PCM.
class Mic {
  final _recorder = AudioRecorder();
  StreamSubscription<Uint8List>? _stream;

  /// True when the app may use the mic (asks Android the first time).
  Future<bool> allowed() => _recorder.hasPermission();

  /// Open the mic; each chunk of PCM goes to onPcm (the PC re-cuts it into 50 ms pieces).
  Future<void> start(void Function(Uint8List pcm) onPcm) async {
    final pcm = await _recorder.startStream(micConfig);
    _stream = pcm.listen(onPcm);
  }

  /// Close the mic now.
  Future<void> stop() async {
    await _stream?.cancel();
    _stream = null;
    if (await _recorder.isRecording()) await _recorder.stop();
  }
}

/// Plays the PC's reply audio as it arrives, through Android's AudioTrack (MainActivity.kt); stop() drops the queue.
class Player {
  static const _channel = MethodChannel('jarvis/audio');

  /// Prepare the audio output (once).
  Future<void> start() => _channel.invokeMethod('start', {'rate': replyRate});

  /// Queue one piece of reply audio (24 kHz mono 16-bit little-endian). Playback starts with the first piece.
  Future<void> play(Uint8List pcm) async {
    if (pcm.length < 2) return;
    await _channel.invokeMethod('play', {'pcm': pcm.sublist(0, pcm.length & ~1)}); // whole 16-bit samples only
  }

  /// Silence now (barge-in, Stop, or the PC's "S" when it stops speaking).
  Future<void> stop() => _channel.invokeMethod('stop');

  /// Release the audio output (the screen closes).
  Future<void> close() => _channel.invokeMethod('close');
}

/// F220: is the phone's mic taken by a call (Meet, WhatsApp, a phone call)? Android then gives this app only
/// silence, with no error. False when Android can't say (the check must never block talking).
Future<bool> micBusy() async {
  try {
    return await const MethodChannel('jarvis/audio').invokeMethod<bool>('micBusy') ?? false;
  } on PlatformException {
    return false;
  } on MissingPluginException {
    return false;
  }
}

/// F220: the words said when a call has the mic.
const micBusyWords = 'A call is using your mic, so I can\'t hear you. Type here instead.';

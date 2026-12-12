/// What the phone shows, from the PC's events (v1.31; split out of home.dart in v1.33, D168).
///
/// JarvisState follows the same events the web UI gets (snapshot, state, heard, caption, confirm, turn_done …),
/// plus "picture" (a screenshot you asked for, sent to this phone only: D177), and holds only what the screens show. Nothing is worked out on the phone.
/// F151: what changes often has its own small notifier, so it redraws only what shows it: [JarvisState.level]
/// (Jarvis's loudness, 20 times a second while it speaks) only the reactor, [JarvisState.status] (the state word)
/// only the bars. Everything else notifies the page through the JarvisState itself.
library;

import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';

// ---------- the state, from the PC's events ----------

/// One question waiting for a yes or no.
class Question {
  Question(this.token, this.question);
  final String token, question;
}

/// A short note for the bubble above the dock (F172): what an action did. A new object each time, so the same
/// words twice still show twice.
class Notice {
  Notice(this.text, {this.failed = false, this.plain = false});
  final String text;
  final bool failed; // it went wrong: a red light
  final bool plain; // neither done nor wrong (you said no): no light
}

/// A screenshot the PC sent because you asked for one (v1.32, D177). Kept in memory only: gone when the app closes.
class Picture {
  Picture(this.jpeg, this.caption, this.at);
  final Uint8List jpeg;
  final String caption; // "Workspace 2", "Chrome", "Your screen"
  final double at; // seconds since 1970, from the PC
}

/// What the screen shows, kept up to date from the PC's events.
/// What the assistant is called (assistant.name, v1.42, D274): "Jarvis" until you rename it. One value for the
/// whole app, set from the PC's snapshot and its setting events.
final assistantName = ValueNotifier<String>('Jarvis');

/// What the paired computer is called in the words shown: "Mac" when Jarvis runs on a Mac, "PC" otherwise. Set from
/// the PC's snapshot (its `system`), so every screen names the computer you really have.
final computerName = ValueNotifier<String>('PC');

/// "Jarvis" in a sentence said as the assistant's own name ("Friday"), and "PC" as the computer's ("Mac" on a Mac).
/// Never the app's own name ("the Jarvis app"), a folder (Pictures/Jarvis) or a command, which keep the word.
String named(String text) {
  final name = assistantName.value, computer = computerName.value;
  if (computer != 'PC') text = text.replaceAll(RegExp(r'\bPC\b'), computer);
  if (name == 'Jarvis') return text;
  return text.replaceAllMapped(RegExp(r'(^|[^\w./~-])Jarvis(?![\w/]| app\b|\.\w)'), (m) => '${m[1]}$name');
}

class JarvisState extends ChangeNotifier {
  String state = 'off'; // idle | listening | thinking | working | speaking | confirm …
  int rev = -1; // the PC numbers each state change; older ones are ignored
  String heard = ''; // your words (partial while you talk, then what was heard)
  bool spoken = false; // the words in [heard] were said, not typed
  String reply = ''; // Jarvis's reply as it is spoken, clause by clause
  final notice = ValueNotifier<Notice?>(null); // the last action's result, for the note bubble (F172)
  // an inbox item the PC sent live (D179): home.dart adds it to the bell, or shows it when the app is in front
  final inboxIn = ValueNotifier<Map<String, dynamic>?>(null);
  final level = ValueNotifier<double>(0); // loudness of Jarvis's voice (only the reactor listens)
  final status = ValueNotifier<String>('off'); // the same as [state], for the top bar and the dock
  String userName = ''; // for "Good evening, …"
  String safety = ''; // the safety level ("task")
  String character = 'jarvis'; // the PC's desktop character: the app's colours follow it
  String brain = ''; // which brain answered the last turn, in words ("Claude", "Fast rule" …)
  double noLockUntil = 0; // D188: when the PC's No-lock mode ends (epoch seconds); 0 = off
  double? firstWordsMs; // the last turn's time to first spoken words
  final List<Question> questions = [];
  final List<Map<String, dynamic>> turns = []; // finished turns, oldest first (the Chat page)
  final List<Picture> pictures = []; // screenshots sent to this phone, oldest first (the Chat page; at most 10)

  /// Apply one event from the PC.
  void handle(Map<String, dynamic> e) {
    switch (e['event']) {
      case 'snapshot':
        rev = (e['rev'] as int?) ?? -1;
        state = status.value = (e['state'] as String?) ?? 'idle';
        userName = (e['user_name'] as String?) ?? '';
        assistantName.value = (e['assistant_name'] as String?) ?? 'Jarvis';
        computerName.value = e['system'] == 'macos' ? 'Mac' : 'PC'; // the words follow the computer it runs on
        safety = (e['safety_level'] as String?) ?? '';
        character = ((e['companion'] as Map?)?['character'] as String?) ?? 'jarvis';
        noLockUntil = ((e['no_lock'] as num?) ?? 0).toDouble();
        questions
          ..clear()
          ..addAll([for (final q in (e['questions'] as List? ?? [])) Question(q['token'], q['question'])]);
      case 'state':
        final r = (e['rev'] as int?) ?? 0;
        if (r <= rev) return; // older than what we show
        rev = r;
        state = status.value = e['state'] as String;
        if (state == 'listening') heard = '';
        if (state == 'idle') level.value = 0;
      case 'setting':
        if (e['key'] == 'companion.character') character = '${e['value']}'; // the character theme follows (D123)
        if (e['key'] == 'safety.level') safety = '${e['value']}';
        if (e['key'] == 'assistant.name') assistantName.value = '${e['value'] ?? 'Jarvis'}'; // renamed (v1.42)
        if (e['key'] == 'no_lock') noLockUntil = ((e['value'] as num?) ?? 0).toDouble(); // turned on or off
      case 'partial':
        heard = e['text'] as String? ?? '';
        spoken = true;
      case 'heard':
        heard = e['text'] as String? ?? '';
        spoken = true;
        reply = '';
      case 'turn':
        // every request, said or typed; a said one came as "heard" just before with the same words
        final text = e['text'] as String? ?? '';
        spoken = spoken && text == heard;
        heard = text;
        reply = '';
      case 'caption':
        if (e['who'] != 'jarvis') return;
        final part = (e['part'] as int?) ?? 0;
        reply = part > 0 ? '$reply ${e['text']}' : e['text'] as String;
      case 'level':
        level.value = ((e['value'] as num?) ?? 0).toDouble();
        return; // the reactor listens to it directly: nothing else redraws
      case 'action':
        // "Opened Chrome", "Okay, I won't.", an error …: shown in the note bubble, which hides by itself (F172).
        // A question ("asked") has its own card, so it gets no bubble.
        final message = e['message'] as String? ?? '';
        final status = e['status'] as String? ?? '';
        if (message.isNotEmpty && status != 'asked') {
          notice.value = Notice(message, failed: (status == 'failed' || status == 'denied') && message != "Okay, I won't.",
              plain: message == "Okay, I won't.");
        }
        return; // nothing else on the page changes
      case 'turn_done':
        _addTurn(e);
      case 'confirm':
        questions.add(Question(e['token'] as String, e['question'] as String));
      case 'confirm_done':
        questions.removeWhere((q) => q.token == e['token']);
      case 'inbox':
        if (e['item'] is Map) inboxIn.value = Map<String, dynamic>.from(e['item'] as Map); // a new map: always heard
        return;
      case 'picture':
        // only this phone gets it (the PC sends it on this link alone); 10 kept, so memory stays small
        pictures.add(Picture(base64Decode(e['jpeg'] as String), e['caption'] as String? ?? 'Screenshot',
            ((e['at'] as num?) ?? 0).toDouble()));
        if (pictures.length > 10) pictures.removeAt(0);
      default:
        return;
    }
    notifyListeners();
  }

  /// You typed and sent [text]: show it at once (the PC's "turn" event follows with the same words).
  void typed(String text) {
    heard = text;
    spoken = false;
    reply = '';
    notifyListeners();
  }

  /// The PC's recent turns (the `history` command), shown on the Chat page; replaces what was there.
  void setTurns(List<dynamic> list) {
    turns.clear();
    for (final t in list) {
      if (t is Map) _addTurn(Map<String, dynamic>.from(t));
    }
    notifyListeners();
  }

  void _addTurn(Map<String, dynamic> t) {
    turns.add(t);
    if (turns.length > 200) turns.removeAt(0); // the web keeps 200 too
    // the turn's tier is its brain ("engine" is the speech engine that heard it, not the brain: F153)
    brain = brainName(t['tier'] as String?) ?? brain;
    firstWordsMs = ((t['ms'] as Map?)?['first_words'] as num?)?.toDouble() ?? firstWordsMs;
  }
}

/// The words for each state, under the reactor and in the top bar.
String stateWords(String state) => const {
      'idle': 'Ready', 'listening': 'Listening', 'thinking': 'Thinking', 'working': 'Working',
      'speaking': 'Speaking', 'confirm': 'Waiting for you', 'starting': 'Starting', 'error': 'Problem',
      'off': 'Not connected', 'stopping': 'Stopping',
    }[state] ?? state;

/// How loud 16-bit mono PCM is, 0..1 (the talk knob's light ring and the reactor's coils while you talk).
double loudness(Uint8List pcm) {
  final samples = ByteData.sublistView(pcm);
  final n = pcm.length ~/ 2;
  if (n == 0) return 0;
  var sum = 0.0;
  for (var i = 0; i < n; i++) {
    final s = samples.getInt16(i * 2, Endian.little) / 32768;
    sum += s * s;
  }
  // x4: normal speech sits around 0.05-0.2 RMS; this makes it fill most of the ring
  return min(1, sqrt(sum / n) * 4);
}

/// A brain tier in words for the Home chip; null for tiers that are not a brain answering ("echo", none).
String? brainName(String? tier) => switch (tier) {
      null || '' || 'echo' || 'placeholder' => null,
      'claude' => 'Claude',
      'sonnet' => 'Sonnet',
      'coding' => 'Coding desk',
      'talk' => 'Talk mode',
      'rule' || 'learned' => 'Fast rule',
      'control' => 'Control',
      'classifier' => 'Local model',
      'whatsapp' => 'WhatsApp',
      'agent' => 'Agent',
      'action' => 'Action',
      _ => tier[0].toUpperCase() + tier.substring(1),
    };

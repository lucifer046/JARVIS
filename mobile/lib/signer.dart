/// The fingerprint signer (v1.31, D163): signs a "yes" with the approval key kept in the Android Keystore.
///
///   await Signer.importKey(hex);                    // once, right after pairing; the app then forgets the key
///   final sig = await Signer.sign(message, 'Approve: Shut down?');   // shows the fingerprint prompt
///
/// The key is imported into the Android Keystore as an HMAC-SHA256 key that can only be used right after a
/// strong biometric check (android/…/MainActivity.kt). So the PC can tell the owner's finger was used: a copied
/// token or a modified app can't produce the signature. Adding a new fingerprint to the phone voids the key on
/// purpose (Android does that): the app then says so, and the phone is paired again.
library;

import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:flutter/services.dart';

const _channel = MethodChannel('jarvis/signer');

/// Why a signature could not be made (shown on the question card).
class SignerError implements Exception {
  SignerError(this.message, {this.cancelled = false});
  final String message;
  final bool cancelled; // you pressed back or Cancel at the prompt: your choice, not a fault (F173: no red light)
  @override
  String toString() => message;
}

class Signer {
  /// Keep the approval key in the Keystore (fingerprint-locked). The plain copy is not kept anywhere.
  static Future<void> importKey(String hex) => _channel.invokeMethod('importKey', {'key': hex});

  /// True when the Keystore still holds a usable key (false after a new fingerprint was added).
  static Future<bool> hasKey() async => (await _channel.invokeMethod<bool>('hasKey')) ?? false;

  /// Forget the key ("forget this PC").
  static Future<void> deleteKey() => _channel.invokeMethod('deleteKey');

  /// The phone's name for the pairing ("Google Pixel 8").
  static Future<String> model() async => (await _channel.invokeMethod<String>('model')) ?? 'Android phone';

  /// Ask for the fingerprint, then HMAC-SHA256 `message` with the Keystore key. Returns the hex signature.
  static Future<String> sign(List<int> message, String title) async {
    try {
      final signature = await _channel.invokeMethod<String>('sign', {'message': Uint8List.fromList(message),
          'title': title});
      if (signature == null) throw SignerError('No signature.');
      return signature;
    } on PlatformException catch (error) {
      throw SignerError(cancelled: error.code == 'cancelled', switch (error.code) {
        'cancelled' => 'Fingerprint cancelled: nothing was approved.',
        'key_gone' => 'A new fingerprint was added to this phone, so the approval key was removed. Pair again.',
        'no_biometric' => 'Set up a fingerprint in Android settings first.',
        _ => error.message ?? 'The fingerprint check failed.',
      });
    }
  }
}

// ---------- what gets signed (must match jarvis/ipc/devices.py approval_message) ----------

/// "token\nsha256(question)\nnonce\nat" as bytes: the exact question, so a yes can't be moved to another one.
List<int> approvalMessage(String token, String question, String nonce, int at) =>
    utf8.encode('$token\n${sha256.convert(utf8.encode(question)).toString()}\n$nonce\n$at');

/// A fresh random nonce (the PC accepts each one once).
String newNonce() {
  final random = Random.secure();
  return List.generate(16, (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0')).join();
}

/// Seconds since 1970 (the PC accepts a signature for 2 minutes around its own clock).
int nowSeconds() => DateTime.now().millisecondsSinceEpoch ~/ 1000;

// The Jarvis app's Android side (v1.31, D163, D166): the fingerprint signer behind lib/signer.dart, and the reply
// player behind lib/voice.dart.
//
// The approval key from pairing is imported into the Android Keystore as an HMAC-SHA256 key that can sign only
// right after a strong biometric check (a fresh fingerprint for every single use), and that Android voids when a
// new fingerprint is enrolled. The plain key is wiped from memory after the import. A "yes" is signed through
// BiometricPrompt with the key's Mac as the CryptoObject, so the signature itself proves the finger was used.
// The player streams the PC's 24 kHz 16-bit PCM into one AudioTrack (speech attributes); stop() drops what is
// queued at once (barge-in). It replaces a PCM plugin that no longer built (D166).
// FlutterFragmentActivity (not FlutterActivity): BiometricPrompt needs a FragmentActivity.
package local.jarvis.jarvis_phone

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Build
import android.security.keystore.KeyPermanentlyInvalidatedException
import android.security.keystore.KeyProperties
import android.security.keystore.KeyProtection
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.security.KeyStore
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger
import javax.crypto.Mac
import javax.crypto.SecretKey
import javax.crypto.spec.SecretKeySpec

private const val ALIAS = "jarvis-approval"

class MainActivity : FlutterFragmentActivity() {
    private var track: AudioTrack? = null
    private val writer: ExecutorService = Executors.newSingleThreadExecutor() // AudioTrack.write blocks: off the UI
    private val generation = AtomicInteger() // bumped by stop(): writes queued before it are dropped

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "jarvis/audio").setMethodCallHandler { call, result ->
            when (call.method) {
                "start" -> { startPlayer(call.argument<Int>("rate") ?: 24000); result.success(null) }
                "play" -> { play(call.argument<ByteArray>("pcm")!!); result.success(null) }
                "stop" -> { stopPlayer(); result.success(null) }
                "close" -> { closePlayer(); result.success(null) }
                else -> result.notImplemented()
            }
        }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "jarvis/signer").setMethodCallHandler { call, result ->
            try {
                when (call.method) {
                    "importKey" -> { importKey(call.argument<String>("key")!!); result.success(null) }
                    "hasKey" -> result.success(usableMac() != null)
                    "deleteKey" -> { keyStore().deleteEntry(ALIAS); result.success(null) }
                    "model" -> result.success("${Build.MANUFACTURER.replaceFirstChar { it.uppercase() }} ${Build.MODEL}")
                    "sign" -> sign(call.argument<ByteArray>("message")!!, call.argument<String>("title") ?: "", result)
                    else -> result.notImplemented()
                }
            } catch (error: Exception) {
                result.error("failed", error.message, null)
            }
        }
    }

    // ---------- the reply player ----------

    /** One streaming AudioTrack for the PC's reply (mono 16-bit at `rate`), playing as soon as audio arrives. */
    private fun startPlayer(rate: Int) {
        if (track != null) return
        val minimum = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        track = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(AudioTrack.MODE_STREAM)
            .setBufferSizeInBytes(maxOf(minimum, rate)) // ~0.5 s of room: smooth over a jittery network
            .build()
            .also { it.play() }
    }

    /** Queue one piece of audio (written in order on the writer thread). */
    private fun play(pcm: ByteArray) {
        val mine = generation.get()
        writer.execute { if (mine == generation.get()) track?.write(pcm, 0, pcm.size) }
    }

    /** Silence now: queued writes are skipped and what the track still holds is thrown away. */
    private fun stopPlayer() {
        generation.incrementAndGet()
        track?.run { pause(); flush(); play() }
    }

    private fun closePlayer() {
        generation.incrementAndGet()
        track?.release()
        track = null
    }

    override fun onDestroy() {
        closePlayer()
        writer.shutdownNow()
        super.onDestroy()
    }

    // ---------- the fingerprint signer ----------

    private fun keyStore(): KeyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    /** Put the approval key into the Keystore: sign only, a fresh strong biometric for each use. */
    private fun importKey(hex: String) {
        val bytes = ByteArray(hex.length / 2) { hex.substring(it * 2, it * 2 + 2).toInt(16).toByte() }
        try {
            val protection = KeyProtection.Builder(KeyProperties.PURPOSE_SIGN)
                .setUserAuthenticationRequired(true)
                .setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG) // 0 = every single use
                .setInvalidatedByBiometricEnrollment(true) // a new fingerprint voids it (pair again)
                .build()
            keyStore().setEntry(ALIAS, KeyStore.SecretKeyEntry(SecretKeySpec(bytes, "HmacSHA256")), protection)
        } finally {
            bytes.fill(0) // the plain key leaves memory; only the Keystore has it now
        }
    }

    /** A Mac ready for the prompt, or null when there is no key or Android voided it. */
    private fun usableMac(): Mac? {
        val key = keyStore().getKey(ALIAS, null) as? SecretKey ?: return null
        return try {
            Mac.getInstance("HmacSHA256").apply { init(key) }
        } catch (gone: KeyPermanentlyInvalidatedException) {
            null
        }
    }

    /** Show the fingerprint prompt; on success sign `message` and return the hex signature. */
    private fun sign(message: ByteArray, title: String, result: MethodChannel.Result) {
        if (BiometricManager.from(this).canAuthenticate(BIOMETRIC_STRONG) != BiometricManager.BIOMETRIC_SUCCESS) {
            return result.error("no_biometric", "No fingerprint is set up on this phone.", null)
        }
        val mac = usableMac() ?: return result.error("key_gone", "The approval key is gone; pair again.", null)
        var answered = false // the result may be sent once only
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(auth: BiometricPrompt.AuthenticationResult) {
                    if (answered) return
                    answered = true
                    val signed = auth.cryptoObject?.mac?.doFinal(message)
                    if (signed == null) result.error("failed", "No signature.", null)
                    else result.success(signed.joinToString("") { "%02x".format(it) })
                }

                override fun onAuthenticationError(code: Int, text: CharSequence) {
                    if (answered) return
                    answered = true
                    val cancelled = code == BiometricPrompt.ERROR_USER_CANCELED ||
                        code == BiometricPrompt.ERROR_NEGATIVE_BUTTON || code == BiometricPrompt.ERROR_CANCELED
                    result.error(if (cancelled) "cancelled" else "failed", text.toString(), null)
                }
                // onAuthenticationFailed (a finger that isn't yours): the prompt stays open and asks again
            })
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle("Approve on your PC")
            .setSubtitle(title.take(120))
            .setNegativeButtonText("Cancel")
            .setAllowedAuthenticators(BIOMETRIC_STRONG)
            .build()
        prompt.authenticate(info, BiometricPrompt.CryptoObject(mac))
    }
}

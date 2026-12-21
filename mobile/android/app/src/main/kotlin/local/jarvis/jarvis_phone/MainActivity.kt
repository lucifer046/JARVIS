// The Jarvis app's Android side (v1.31, D163, D166): the fingerprint signer behind lib/signer.dart, and the reply
// player behind lib/voice.dart.
//
// The approval key from pairing is imported into the Android Keystore as an HMAC-SHA256 key that can sign only
// right after a strong biometric check (a fresh fingerprint for every single use), and that Android voids when a
// new fingerprint is enrolled. The plain key is wiped from memory after the import. A "yes" is signed through
// BiometricPrompt with the key's Mac as the CryptoObject, so the signature itself proves the finger was used.
// The player streams the PC's 24 kHz 16-bit PCM into one AudioTrack (media, speech); stop() drops what is
// queued at once (barge-in). It replaces a PCM plugin that no longer built (D166). Media, not "assistant" (F171):
// media always follows the phone's current output, so a Bluetooth headset plays it like music, and the phone's
// speaker after the headset goes.
// micBusy (F220): Android gives the mic to a call (a phone call, Meet, a WhatsApp call) and sends any other app
// silence with no error, so the app asks first, and again once it records, and says so instead of sending silence.
// The "jarvis/android" channel (v1.32, D179) is the rest of the Android-only work, done here instead of with
// plugins: save a downloaded file into Download/Jarvis (MediaStore, no permission on Android 10+), open or share
// it, let you pick a phone file to send to the PC (copied into the app's cache first), and hand over what another
// app shared with Jarvis (Share to Jarvis), once.
// FlutterFragmentActivity (not FlutterActivity): BiometricPrompt needs a FragmentActivity.
package local.jarvis.jarvis_phone

import android.content.ActivityNotFoundException
import android.content.ContentValues
import android.content.pm.PackageManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.provider.OpenableColumns
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.IntentCompat
import java.io.File
import android.media.AudioAttributes
import android.media.AudioManager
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
    private val files: ExecutorService = Executors.newSingleThreadExecutor() // file copies: never on the UI thread
    private val main = Handler(Looper.getMainLooper()) // a channel's result must be sent on the main thread
    private var picking: MethodChannel.Result? = null // the Dart call waiting for the file picker
    // registered when the activity is made (Android requires it before the activity starts)
    private val picker = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> picked(uri) }
    private var shared: Intent? = null // a share from another app, until Flutter takes it (once)
    private var sharedId = "" // its number, so Flutter never shows the same share twice
    private var talk = false // opened from the widget or the tile: Flutter starts listening (taken once)

    // ---------- Share to Jarvis (v1.32, D179) ----------

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // a restored activity (Android brought the app back) gets its old launch intent again: already handled
        if (savedInstanceState == null) keepShare(intent)
        forgetClipboardSync()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        keepShare(intent)
    }

    /** Keep a share until Flutter asks for it (takeShared), and the widget's or tile's "talk" (takeTalk). */
    private fun keepShare(intent: Intent?) {
        if (intent?.getBooleanExtra("talk", false) == true) talk = true
        if (intent?.action != Intent.ACTION_SEND && intent?.action != Intent.ACTION_SEND_MULTIPLE) return
        shared = Intent(intent)
        sharedId = "${System.currentTimeMillis()}"
    }

    /** Hand the kept share to Flutter once: {id, text, files: [{path, name, size}]} (files copied into the cache,
     *  off the UI thread: the permission to read them lasts while this activity lives). null when there is none. */
    private fun takeShared(result: MethodChannel.Result) {
        val share = shared ?: return result.success(null)
        shared = null
        val id = sharedId
        files.execute {
            try {
                val uris = if (share.action == Intent.ACTION_SEND_MULTIPLE)
                    IntentCompat.getParcelableArrayListExtra(share, Intent.EXTRA_STREAM, Uri::class.java) ?: arrayListOf()
                else listOfNotNull(IntentCompat.getParcelableExtra(share, Intent.EXTRA_STREAM, Uri::class.java))
                val found = uris.map { copyToCache(it) }
                val text = share.getStringExtra(Intent.EXTRA_TEXT)
                main.post { result.success(mapOf("id" to id, "text" to text, "files" to found)) }
            } catch (error: Exception) {
                main.post { result.error("failed", error.message, null) }
            }
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "jarvis/audio").setMethodCallHandler { call, result ->
            when (call.method) {
                "start" -> { startPlayer(call.argument<Int>("rate") ?: 24000); result.success(null) }
                "play" -> { play(call.argument<ByteArray>("pcm")!!); result.success(null) }
                "stop" -> { stopPlayer(); result.success(null) }
                "close" -> { closePlayer(); result.success(null) }
                "micBusy" -> result.success(micBusy())
                else -> result.notImplemented()
            }
        }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "jarvis/android").setMethodCallHandler { call, result ->
            when (call.method) {
                "saveToDownloads" -> saveToDownloads(call.argument<String>("path")!!, call.argument<String>("name")!!,
                    call.argument<String>("mime") ?: "application/octet-stream", result)
                "openFile" -> view(Intent.ACTION_VIEW, call.argument<String>("uri")!!, call.argument<String>("mime"), result)
                "shareFile" -> view(Intent.ACTION_SEND, call.argument<String>("uri")!!, call.argument<String>("mime"), result)
                "pickFile" -> pick(result)
                "installApk" -> installApk(call.argument<String>("uri")!!, result)
                "sameSigner" -> result.success(sameSigner(call.argument<String>("path")!!))
                "openUrl" -> openUrl(call.argument<String>("url")!!, result)
                "takeShared" -> takeShared(result)
                "takeTalk" -> { result.success(talk); talk = false }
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
    /// F220: is the mic taken by a call? True while the phone is in a call mode (a phone call, or a VoIP app such as
    /// Meet or WhatsApp in communication mode), or when Android is silencing this app's own recording. Android
    /// lists only this app's recordings here, so any silenced one is ours.
    private fun micBusy(): Boolean {
        val audio = getSystemService(AudioManager::class.java) ?: return false
        val callModes = setOf(AudioManager.MODE_IN_CALL, AudioManager.MODE_IN_COMMUNICATION,
            AudioManager.MODE_CALL_SCREENING)
        return audio.mode in callModes || audio.activeRecordingConfigurations.any { it.isClientSilenced }
    }

    private fun startPlayer(rate: Int) {
        if (track != null) return
        val minimum = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        track = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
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

    /** D192: the clipboard service (D180) is gone; wipe what it left on this phone: its saved addresses and
     *  encrypted token, its Keystore key and its notification channel. Each is a no-op once done. */
    private fun forgetClipboardSync() {
        try {
            deleteSharedPreferences("clipboard_sync")
            keyStore().deleteEntry("jarvis-clipboard-sync")
            getSystemService(android.app.NotificationManager::class.java)?.deleteNotificationChannel("clipboard_sync")
        } catch (_: Exception) {
            // nothing there, or the Keystore is busy: it is tried again at the next start
        }
    }

    // ---------- files (v1.32, D179) ----------

    /** Copy a finished download from the app's cache into Download/Jarvis; answers its content URI. The entry stays
     *  "pending" (invisible to other apps) until the copy is complete, so a broken copy never shows as a file. */
    private fun saveToDownloads(path: String, name: String, mime: String, result: MethodChannel.Result) {
        files.execute {
            try {
                val values = ContentValues().apply {
                    put(MediaStore.Downloads.DISPLAY_NAME, name)
                    put(MediaStore.Downloads.MIME_TYPE, mime)
                    put(MediaStore.Downloads.RELATIVE_PATH, "Download/Jarvis")
                    put(MediaStore.Downloads.IS_PENDING, 1)
                }
                val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                    ?: throw IllegalStateException("Android refused to make the file")
                contentResolver.openOutputStream(uri)!!.use { out -> File(path).inputStream().use { it.copyTo(out) } }
                contentResolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
                File(path).delete() // the cache copy is no longer needed
                main.post { result.success(uri.toString()) }
            } catch (error: Exception) {
                main.post { result.error("failed", error.message, null) }
            }
        }
    }

    /** Open (ACTION_VIEW) or share (ACTION_SEND) a saved file with whichever app the owner picks. */
    private fun view(action: String, uri: String, mime: String?, result: MethodChannel.Result) {
        val type = mime ?: contentResolver.getType(Uri.parse(uri)) ?: "*/*"
        val intent = Intent(action).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        if (action == Intent.ACTION_SEND) intent.setType(type).putExtra(Intent.EXTRA_STREAM, Uri.parse(uri))
        else intent.setDataAndType(Uri.parse(uri), type)
        try {
            startActivity(if (action == Intent.ACTION_SEND) Intent.createChooser(intent, null) else intent)
            result.success(null)
        } catch (none: ActivityNotFoundException) {
            result.error("no_app", "No app on this phone opens this kind of file.", null)
        }
    }

    // ---------- the app's own updates (v1.42, D279) ----------

    /** Hand a downloaded APK to Android's installer, which asks "Install this update?" itself. The first time,
     *  Android must be told that Jarvis may install apps: its "Install unknown apps" screen opens for Jarvis and the
     *  answer is "permission" (allow it, come back, tap Update again). */
    private fun installApk(uri: String, result: MethodChannel.Result) {
        if (!packageManager.canRequestPackageInstalls()) {
            startActivity(Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:$packageName")))
            return result.success("permission")
        }
        val intent = Intent(Intent.ACTION_VIEW)
            .setDataAndType(Uri.parse(uri), "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            startActivity(intent)
            result.success("opened")
        } catch (none: ActivityNotFoundException) {
            result.error("no_installer", "Android's installer didn't open.", null)
        }
    }

    /** F516: is the APK at `path` signed with this app's own key? Android updates an app only with an APK signed by
     *  the same key; 0.1.47 was signed by a new one and its install failed with "conflicts with an existing package".
     *  True when it can't be told (Android's installer then decides, as before). */
    private fun sameSigner(path: String): Boolean {
        return try {
            val flags = PackageManager.GET_SIGNING_CERTIFICATES
            val apk = packageManager.getPackageArchiveInfo(path, flags)?.signingInfo?.apkContentsSigners ?: return true
            val mine = packageManager.getPackageInfo(packageName, flags).signingInfo?.apkContentsSigners ?: return true
            apk.toSet() == mine.toSet()
        } catch (error: Exception) {
            true
        }
    }

    /** Open an https address in the browser (the update's fallback: GitHub's download page). */
    private fun openUrl(url: String, result: MethodChannel.Result) {
        if (!url.startsWith("https://")) return result.error("not_https", "Only https addresses are opened.", null)
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            result.success(null)
        } catch (none: ActivityNotFoundException) {
            result.error("no_browser", "No browser on this phone opens it.", null)
        }
    }

    /** Android's file picker; the answer comes in picked(). One pick at a time. */
    private fun pick(result: MethodChannel.Result) {
        if (picking != null) return result.error("busy", "The file picker is already open.", null)
        picking = result
        picker.launch(arrayOf("*/*"))
    }

    /** The picked file, copied into the cache (the PC upload reads a plain file): {path, name, size}; null if none. */
    private fun picked(uri: Uri?) {
        val result = picking ?: return
        picking = null
        if (uri == null) return result.success(null)
        files.execute {
            try {
                main.post { result.success(copyToCache(uri)) }
            } catch (error: Exception) {
                main.post { result.error("failed", error.message, null) }
            }
        }
    }

    /** Copy a content URI into a folder of its own under cacheDir/picked/, under its own name: {path, name, size}.
     *  Its own folder: two shared files with the same name must not overwrite each other. Flutter deletes the folder
     *  once the file is sent. Also used for shares. */
    private fun copyToCache(uri: Uri): Map<String, Any> {
        val name = contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
            if (it.moveToFirst()) it.getString(0) else null
        } ?: "file"
        val folder = File(File(cacheDir, "picked"), "${System.nanoTime()}").apply { mkdirs() }
        val target = File(folder, File(name).name) // only the last part: a name can't climb out of the folder
        contentResolver.openInputStream(uri)!!.use { input -> target.outputStream().use { input.copyTo(it) } }
        return mapOf("path" to target.path, "name" to target.name, "size" to target.length())
    }

    override fun onDestroy() {
        closePlayer()
        writer.shutdownNow()
        files.shutdown()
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

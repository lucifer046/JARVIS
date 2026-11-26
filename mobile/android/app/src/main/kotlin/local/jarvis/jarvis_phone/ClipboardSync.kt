// The PC's clipboard on this phone, automatically (v1.32, D180; docs/planning/clipboard-sync.md).
//
// A small foreground service, all Kotlin, so it runs with the app closed or swiped away and needs no Flutter: it
// holds one HTTPS request open to the PC (GET /api/clipboard/next, a long-poll of up to 50 s) and puts each new copy
// on the phone's clipboard. The PC's certificate is pinned by its fingerprint from the pairing, exactly like the app;
// the device token is kept in this app's private storage, encrypted with an Android Keystore key. It tries the
// address that worked last, then Wi-Fi, then Tailscale, and waits longer after each failure (5 s up to 1 min). A
// phone removed on the PC (401) or a switch turned off (403) stops it. A permanent, quiet notification says it runs
// (Android requires one); BootReceiver starts it again after the phone restarts.
// Started and stopped by the Settings switch through MainActivity's "jarvis/android" channel.
package local.jarvis.jarvis_phone

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.net.URL
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

// ---------- what the service needs to reach the PC, kept encrypted ----------

/** The PC's addresses, port, certificate fingerprint and this phone's token, in private prefs, the token-bearing
 *  JSON encrypted with an AES key that never leaves the Keystore. */
object SyncStore {
    private const val PREFS = "clipboard_sync"
    private const val KEY = "jarvis-clipboard-sync"

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(KEY, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .build())
        return generator.generateKey()
    }

    /** Switch on with these details (the JSON from Flutter: lan, tailscale, port, fingerprint, token, last). */
    fun save(context: Context, details: JSONObject) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val sealed = cipher.iv + cipher.doFinal(details.toString().toByteArray())
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString("sealed", Base64.encodeToString(sealed, Base64.NO_WRAP)).putBoolean("on", true).apply()
    }

    /** The saved details, or null (off, or unreadable). */
    fun load(context: Context): JSONObject? {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val sealed = prefs.getString("sealed", null) ?: return null
        if (!prefs.getBoolean("on", false)) return null
        return try {
            val bytes = Base64.decode(sealed, Base64.NO_WRAP)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes, 0, 12))
            JSONObject(String(cipher.doFinal(bytes, 12, bytes.size - 12)))
        } catch (error: Exception) {
            null
        }
    }

    fun isOn(context: Context): Boolean =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("on", false)

    /** Switch off and forget the details (the token copy too). */
    fun off(context: Context) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().clear().apply()
    }

    /** Remember the address that answered, so it is tried first next time. */
    fun rememberLast(context: Context, host: String) {
        val details = load(context) ?: return
        if (details.optString("last") != host) save(context, details.put("last", host))
    }
}

// ---------- the service ----------

class ClipboardSyncService : Service() {
    @Volatile private var running = false
    private var worker: Thread? = null

    companion object {
        private const val CHANNEL = "clipboard_sync"
        private const val NOTE_ID = 7

        /** Start it (the Settings switch, or after a restart). */
        fun start(context: Context) =
            ContextCompat.startForegroundService(context, Intent(context, ClipboardSyncService::class.java))

        fun stop(context: Context) = context.stopService(Intent(context, ClipboardSyncService::class.java))
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTE_ID, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTE_ID, notification())
        }
        if (worker == null) {
            running = true
            worker = Thread({ loop() }, "jarvis-clipboard").apply { isDaemon = true; start() }
        }
        return START_STICKY // Android starts it again if it had to stop it
    }

    override fun onDestroy() {
        running = false
        worker?.interrupt()
        worker = null
        super.onDestroy()
    }

    /** The quiet, permanent "Jarvis · Copying from your PC"; a tap opens the app. */
    private fun notification(): Notification {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Clipboard from your PC",
            NotificationManager.IMPORTANCE_MIN).apply { description = "Shown while Jarvis copies from your PC" })
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_launcher_monochrome)
            .setContentTitle("Jarvis")
            .setContentText("Copying from your PC")
            .setContentIntent(open)
            .setOngoing(true)
            .build()
    }

    /** Ask, put a new copy on the clipboard, ask again; wait longer after failures; stop when the PC says so. */
    private fun loop() {
        var after = -1 // first: only learn the PC's current number (never paste an old copy after a restart)
        var boot = ""
        var wait = 5_000L
        while (running) {
            val details = SyncStore.load(this) ?: return stopSelf()
            val hosts = listOf(details.optString("last"), details.optString("lan"), details.optString("tailscale"))
                .filter { it.isNotEmpty() && it != "null" }.distinct()
            var answered = false
            for (host in hosts) {
                if (!running) return
                val (status, body) = try {
                    ask(host, details, after, boot)
                } catch (error: Exception) {
                    continue // unreachable or cut: the next address
                }
                if (status == 401 || status == 403) { // removed on the PC, or the switch is off there
                    SyncStore.off(this)
                    return stopSelf()
                }
                if (status != 200) continue
                val result = JSONObject(body).getJSONObject("result")
                if (!result.isNull("text")) setClipboard(result.getString("text"))
                after = result.getInt("seq")
                boot = result.getString("boot")
                SyncStore.rememberLast(this, host)
                answered = true
                wait = 5_000L
                break
            }
            if (!answered) {
                try {
                    Thread.sleep(wait)
                } catch (stopped: InterruptedException) {
                    return
                }
                wait = minOf(wait * 2, 60_000L)
            }
        }
    }

    /** One long-poll: (HTTP status, body). Pinned TLS, the device token, up to 70 s to answer (the PC waits 50). */
    private fun ask(host: String, details: JSONObject, after: Int, boot: String): Pair<Int, String> {
        val url = URL("https://$host:${details.getInt("port")}/api/clipboard/next?after=$after&boot=$boot")
        val connection = url.openConnection() as HttpsURLConnection
        connection.sslSocketFactory = pinned(details.getString("fingerprint")).socketFactory
        connection.hostnameVerifier = javax.net.ssl.HostnameVerifier { _, _ -> true } // pinned below: an IP address
        connection.setRequestProperty("Authorization", "Bearer ${details.getString("token")}")
        connection.connectTimeout = 5_000
        connection.readTimeout = 70_000
        try {
            val status = connection.responseCode
            val stream = if (status < 400) connection.inputStream else connection.errorStream
            return status to (stream?.bufferedReader()?.readText() ?: "")
        } finally {
            connection.disconnect()
        }
    }

    /** TLS that trusts exactly one certificate: the PC's, by its SHA-256 fingerprint from the pairing QR. */
    private fun pinned(fingerprint: String): SSLContext {
        val wanted = fingerprint.uppercase()
        val trust = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
                throw CertificateException("not a server")

            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                val leaf = chain?.firstOrNull() ?: throw CertificateException("no certificate")
                val digest = MessageDigest.getInstance("SHA-256").digest(leaf.encoded)
                val got = digest.joinToString(":") { "%02X".format(it) }
                if (got != wanted) throw CertificateException("not the paired PC")
            }

            override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
        }
        return SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
    }

    /** Put the text on the phone's clipboard (on the main thread; Android shows its own short note). */
    private fun setClipboard(text: String) {
        Handler(Looper.getMainLooper()).post {
            getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("From your PC", text))
        }
    }
}

// ---------- after a restart ----------

/** The phone restarted (or the app was updated): start the service again if the switch is on. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val wanted = intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED
        if (wanted && SyncStore.isOn(context)) ClipboardSyncService.start(context)
    }
}

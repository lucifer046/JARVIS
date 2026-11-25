// The quick-settings tile (v1.32, D179): "Jarvis · Talk" in the swipe-down panel. A tap closes the panel and opens
// Jarvis already listening, exactly like the home-screen widget (JarvisWidget.talkIntent).
package local.jarvis.jarvis_phone

import android.annotation.SuppressLint
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService

class TalkTile : TileService() {
    /** The panel is open: show the tile as a plain button (never "on": nothing is running). */
    override fun onStartListening() {
        qsTile?.apply {
            state = Tile.STATE_INACTIVE
            subtitle = "Talk"
            updateTile()
        }
    }

    /** Tapped: close the panel and open Jarvis listening. */
    @SuppressLint("StartActivityAndCollapseDeprecated")
    override fun onClick() {
        val open = JarvisWidget.talkIntent(this)
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(open)
        } else {
            @Suppress("DEPRECATION") // before Android 14 the Intent form is the only one
            startActivityAndCollapse(android.content.Intent(this, MainActivity::class.java)
                .putExtra("talk", true)
                .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }
}

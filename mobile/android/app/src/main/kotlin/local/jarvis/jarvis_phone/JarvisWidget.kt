// The home-screen widget (v1.32, D179): a dark "Talk to Jarvis" pill. One tap opens Jarvis already listening
// (MainActivity gets the "talk" extra; the app starts the mic as soon as the PC answers). A widget can't run
// Flutter, so it is a fixed picture: res/layout/widget_talk.xml, sized 2x1 by res/xml/widget_talk_info.xml.
package local.jarvis.jarvis_phone

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews

class JarvisWidget : AppWidgetProvider() {
    /** Draw every Jarvis widget on the home screen with its tap action. */
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        val views = RemoteViews(context.packageName, R.layout.widget_talk)
        views.setOnClickPendingIntent(R.id.widget_talk, talkIntent(context))
        for (id in ids) manager.updateAppWidget(id, views)
    }

    companion object {
        /** Open Jarvis with "talk": the same for the widget and the tile. Immutable (Android 12+ requires it). */
        fun talkIntent(context: Context): PendingIntent {
            val open = Intent(context, MainActivity::class.java)
                .putExtra("talk", true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            return PendingIntent.getActivity(context, 1, open,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }
    }
}

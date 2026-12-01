package com.streaminc.tablet

import android.app.Activity
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.WindowCompat
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.ui.PlayerView
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.SavedSub
import com.streaminc.tv.data.SubtitleOption
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Full-screen player (landscape) with the standard touch controls: tap to show them, seek bar, ±10 s.
 * Resumes where you stopped, saves progress, and uses the subtitle chosen last time for this title (kept on the
 * bridge, so it isn't downloaded again). CC opens the list of subtitles.
 */
@OptIn(UnstableApi::class)
@Composable
fun PlayerScreen(app: PhoneState, target: PlayTarget) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var subtitle by remember { mutableStateOf<SavedSub?>(null) }
    var menu by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf<String?>(null) }

    val player = remember {
        app.music.pause()
        val ds = OkHttpDataSource.Factory(Api.http).setDefaultRequestProperties(mapOf("X-Api-Key" to app.api.apiKey))
        val renderers = streamincRenderers(context, false)
        // Like the TV: up to 3 minutes ahead, so a slow or briefly dropped connection doesn't stop the movie.
        val load = androidx.media3.exoplayer.DefaultLoadControl.Builder().setBufferDurationsMs(30_000, 180_000, 2_500, 5_000).build()
        ExoPlayer.Builder(context, renderers).setMediaSourceFactory(DefaultMediaSourceFactory(ds)).setLoadControl(load)
            .setSeekBackIncrementMs(10_000).setSeekForwardIncrementMs(10_000).build().apply {
                // Start in the preferred audio language (e.g. the Russian dub), when the file has it.
                app.prefs.effectiveAudio().takeIf { it.isNotBlank() }?.let { lang ->
                    trackSelectionParameters = trackSelectionParameters.buildUpon().setPreferredAudioLanguage(lang).build()
                }
            }
    }

    fun item(sub: SavedSub?): MediaItem {
        val b = MediaItem.Builder().setUri(app.api.streamUrl(app.api.streamPath(target)))
        if (sub != null && !sub.off && sub.id.isNotBlank()) {
            b.setSubtitleConfigurations(listOf(MediaItem.SubtitleConfiguration.Builder(
                Uri.parse(app.api.baseUrl + "/api/subtitles/file/${sub.id}" + (if (sub.offset != 0) "?offset=${sub.offset}" else "")))
                .setMimeType(MimeTypes.APPLICATION_SUBRIP).setLanguage(sub.lang)
                .setSelectionFlags(C.SELECTION_FLAG_DEFAULT).setLabel(sub.langName).build()))
        }
        return b.build()
    }

    /** Load (or reload with another subtitle) and continue at [positionMs]. */
    fun start(sub: SavedSub?, positionMs: Long) {
        subtitle = sub
        player.setMediaItem(item(sub), positionMs)
        player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, sub?.off == true).build()
        player.prepare()
        player.playWhenReady = true
    }

    fun save() {
        if (player.duration > 0) {
            app.prefs.saveProgress(target, player.currentPosition, player.duration)
            app.progressVersion++
        }
    }

    // Full screen while playing (turns with the phone); back to normal afterwards.
    FullScreenPlayer()
    DisposableEffect(Unit) {
        onDispose {
            save()
            if (target.burn && player.duration > 0) {     // Watch & burn: the bridge burns it if you watched it
                val dur = player.duration
                val pos = if (player.playbackState == androidx.media3.common.Player.STATE_ENDED) dur else player.currentPosition
                kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.IO).launch { runCatching { app.api.burnFinished(target, pos, dur) } }
            }
            player.release()
        }
    }

    LaunchedEffect(target) {
        val resume = app.prefs.progressList().firstOrNull { it.target.kind == target.kind && it.target.id == target.id && !it.upNext }
        val saved = runCatching { app.api.subtitleSaved(target.kind, target.id).saved }.getOrNull()
        start(saved, resume?.positionMs?.takeIf { it < (resume.durationMs - 30_000) } ?: 0L)
        var lastPos = 0L
        var retries = 0
        /** The stream stopped early (connection dropped, server closed it): continue from the same spot. */
        fun recover(why: String) {
            val pos = maxOf(player.currentPosition, lastPos)
            launch { app.api.reportPlayback("Tablet", target, pos, player.duration.coerceAtLeast(0), why) }
            if (retries >= 5) { note = "Playback stopped: $why"; return }
            retries++
            note = "Connection interrupted, continuing…"
            // After two failures, try without the subtitle too (a broken subtitle file must not stop the movie).
            start(if (retries >= 3) null else subtitle, pos)
        }
        player.addListener(object : Player.Listener {
            override fun onPlaybackStateChanged(state: Int) {
                if (state != Player.STATE_ENDED) return
                val dur = player.duration
                val pos = maxOf(player.currentPosition, lastPos)
                // Only a real ending counts as "finished" (not a stream that stopped after a minute).
                if (dur > 0 && pos < dur - 120_000 && pos < dur * 0.9) { recover("the stream ended early"); return }
                app.prefs.saveProgress(target, if (dur > 0) dur else pos, if (dur > 0) dur else pos)
                app.progressVersion++
                app.nav.popBackStack()
            }
            override fun onPlayerError(error: androidx.media3.common.PlaybackException) {
                recover(error.errorCodeName + (error.cause?.message?.let { ": $it" } ?: ""))
            }
            override fun onIsPlayingChanged(isPlaying: Boolean) { if (isPlaying) retries = 0 }
        })
        launch { while (true) { delay(1_000); if (player.playbackState == Player.STATE_READY) lastPos = player.currentPosition } }
        while (true) { delay(10_000); if (player.isPlaying) save() }
    }
    LaunchedEffect(note) { if (note != null) { delay(4_000); note = null } }
    BackHandler { if (menu) menu = false else { save(); app.nav.popBackStack() } }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView(factory = { ctx ->
            PlayerView(ctx).apply {
                this.player = player
                useController = true
                setShowSubtitleButton(false)
                keepScreenOn = true
            }
        }, modifier = Modifier.fillMaxSize())
        Text("CC", color = Color.White, fontSize = 16.sp, modifier = Modifier.align(Alignment.TopEnd).padding(18.dp)
            .background(Color.Black.copy(alpha = 0.5f), RoundedCornerShape(8.dp)).clickable { menu = true }.padding(horizontal = 12.dp, vertical = 6.dp))
        note?.let {
            Text(it, color = Color.White, modifier = Modifier.align(Alignment.TopCenter).padding(18.dp)
                .background(Color.Black.copy(alpha = 0.6f), RoundedCornerShape(8.dp)).padding(10.dp))
        }
        if (menu) SubtitleMenu(app, target, subtitle, onClose = { menu = false }) { chosen ->
            menu = false
            scope.launch {
                try {
                    if (chosen == null) {
                        app.api.saveSubtitle(target.kind, target.id, SavedSub(off = true))
                        start(SavedSub(off = true), player.currentPosition)
                        note = "Subtitles off"
                    } else {
                        note = "Downloading ${chosen.langName} subtitles…"
                        app.api.subtitleText(chosen.id)   // the bridge downloads and keeps it
                        val s = SavedSub(chosen.id, chosen.lang, chosen.langName, chosen.provider, chosen.label)
                        app.api.saveSubtitle(target.kind, target.id, s)
                        start(s, player.currentPosition)
                        note = "Subtitles: ${chosen.langName} (${chosen.provider})"
                    }
                } catch (e: Exception) { note = "Couldn't get that subtitle: ${e.message}" }
            }
        }
    }
}

@Composable
private fun SubtitleMenu(app: PhoneState, target: PlayTarget, current: SavedSub?, onClose: () -> Unit, onPick: (SubtitleOption?) -> Unit) {
    val preferred = com.streaminc.tv.data.SubtitleOrder.preferred(app.prefs)
    val langs = preferred.joinToString(",")
    val load = rememberLoad(target) { app.api.subtitles(target.kind, target.id, langs) }
    Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.5f)).clickable(onClick = onClose)) {
        Column(Modifier.align(Alignment.CenterEnd).fillMaxHeight().width(340.dp).background(Navy950).padding(12.dp)) {
            Text("Subtitles", fontSize = 18.sp, color = TextHi, modifier = Modifier.padding(8.dp))
            Text((if (current?.off != false && current?.id.isNullOrBlank()) "✓ " else "") + "Off", color = TextHi,
                modifier = Modifier.fillMaxWidth().clickable { onPick(null) }.padding(10.dp))
            LoadView(load) { r ->
                if (r.subtitles.isEmpty()) Text(r.message ?: "No subtitles found.", color = Muted, modifier = Modifier.padding(10.dp))
                LazyColumn {
                    com.streaminc.tv.data.SubtitleOrder.grouped(r.subtitles, preferred).forEach { (name, subs) ->
                        item(key = "h-$name") {
                            Text("$name (${subs.size})", color = Accent, fontSize = 15.sp, modifier = Modifier.padding(start = 10.dp, top = 12.dp, bottom = 2.dp))
                        }
                        items(subs, key = { it.id }) { s ->
                            Column(Modifier.fillMaxWidth().clickable { onPick(s) }.padding(horizontal = 10.dp, vertical = 8.dp)) {
                                Text((if (s.id == current?.id) "✓ " else "") + s.provider, color = TextHi, fontSize = 14.sp)
                                Text(s.label, color = Muted, fontSize = 11.sp, maxLines = 2)
                            }
                        }
                    }
                }
            }
        }
    }
}

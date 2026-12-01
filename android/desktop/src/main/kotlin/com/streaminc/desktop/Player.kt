package com.streaminc.desktop

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.awt.SwingPanel
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.SavedSub
import com.streaminc.tv.data.SubtitleOption
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import uk.co.caprica.vlcj.factory.discovery.NativeDiscovery
import uk.co.caprica.vlcj.player.base.MediaPlayer
import uk.co.caprica.vlcj.player.base.MediaPlayerEventAdapter
import uk.co.caprica.vlcj.player.component.EmbeddedMediaPlayerComponent
import java.io.File

/** Running on Linux (Zorin OS, Ubuntu…) rather than Windows. */
val isLinux: Boolean = System.getProperty("os.name", "").lowercase().contains("linux")
/** How to get VLC on this system. */
val vlcHint: String get() = if (isLinux) "Install VLC: open a terminal and run  sudo apt install vlc" else "Install VLC (64-bit) from videolan.org."

/** VLC starts in the preferred audio language (e.g. the Russian dub) when the file has it. */
fun audioOption(app: DesktopState): Array<String> =
    app.prefs.effectiveAudio().takeIf { it.isNotBlank() }?.let { arrayOf(":audio-language=$it") } ?: emptyArray()

/** Is VLC (64-bit) installed? Asked once. */
val vlcFound: Boolean by lazy { runCatching { NativeDiscovery().discover() }.getOrDefault(false) }

fun formatTime(ms: Long): String {
    val s = (ms / 1000).coerceAtLeast(0)
    return if (s >= 3600) "%d:%02d:%02d".format(s / 3600, s / 60 % 60, s % 60) else "%d:%02d".format(s / 60, s % 60)
}

/**
 * The Windows player: VLC (libVLC) plays the file through this PC's private relay (see [StreamProxy]), so MKV,
 * HEVC, Dolby/DTS audio and subtitles all work. Resumes where you stopped, saves progress, uses the subtitle
 * chosen last time for this title (kept on the bridge), CC picks another. F / double-click: full screen.
 */
@Composable
fun PlayerScreen(app: DesktopState, target: PlayTarget) {
    if (!vlcFound) {
        Column(Modifier.fillMaxSize().padding(40.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
            Text("VLC media player is needed to play videos.", fontSize = 20.sp)
            Text("$vlcHint Then press Play again.", color = Muted)
            Spacer(Modifier.width(1.dp))
            Button(onClick = { app.back() }) { Text("Back") }
        }
        return
    }
    val scope = rememberCoroutineScope()
    val component = remember { app.music.pause(); EmbeddedMediaPlayerComponent() }
    val mp: MediaPlayer = component.mediaPlayer()
    var position by remember { mutableLongStateOf(0L) }
    var length by remember { mutableLongStateOf(0L) }
    var playing by remember { mutableStateOf(false) }
    var dragging by remember { mutableStateOf<Float?>(null) }
    var subtitle by remember { mutableStateOf<SavedSub?>(null) }
    var menu by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf<String?>(null) }
    var volume by remember { mutableFloatStateOf(100f) }
    var lastTime = 0L
    var restarts = 0
    var burnReported = false

    fun save() {
        val len = mp.status().length()
        if (len > 0) { app.prefs.saveProgress(target, mp.status().time(), len); app.progressVersion++ }
    }

    /** Show a subtitle: the bridge's copy, as a small local file VLC reads. */
    suspend fun showSubtitle(s: SavedSub?) {
        subtitle = s
        if (s == null || s.off || s.id.isBlank()) { mp.subpictures().setTrack(-1); return }
        val text = withContext(Dispatchers.IO) { app.api.subtitleText(s.id) }
        val f = File(System.getProperty("java.io.tmpdir"), "streaminc-${s.id}.srt").apply { writeText(text) }
        mp.subpictures().setSubTitleFile(f)
        if (s.offset != 0) mp.subpictures().setDelay(s.offset * 1000L)   // VLC: microseconds
    }

    DisposableEffect(Unit) {
        mp.events().addMediaPlayerEventListener(object : MediaPlayerEventAdapter() {
            override fun finished(mediaPlayer: MediaPlayer) {
                val len = mediaPlayer.status().length()
                val at = maxOf(mediaPlayer.status().time(), lastTime)
                // Stopped early (connection dropped / server closed): continue from the same spot, not "finished".
                if (len > 0 && at < len - 120_000 && at < len * 0.9 && restarts < 5) {
                    restarts++
                    note = "Connection interrupted, continuing…"
                    scope.launch { app.api.reportPlayback("Windows", target, at, len, "the stream ended early") }
                    mediaPlayer.submit { mediaPlayer.media().play(app.proxy.url(app.api.streamPath(target)),
                        ":start-time=${at / 1000.0}", ":network-caching=3000", *audioOption(app)) }
                    return
                }
                if (len > 0) app.prefs.saveProgress(target, len, len)
                if (target.burn && len > 0) { burnReported = true; scope.launch { runCatching { app.api.burnFinished(target, len, len) } } }   // watched: burned
                app.progressVersion++
                scope.launch { app.fullScreen = false; app.back() }
            }
            override fun error(mediaPlayer: MediaPlayer) { note = "VLC couldn't play this file." }
        })
        onDispose {
            save()
            val len = runCatching { mp.status().length() }.getOrDefault(0L)
            if (target.burn && !burnReported && len > 0) {     // Watch & burn: stopped halfway → kept 48 hours to resume
                val at = runCatching { mp.status().time() }.getOrDefault(0L)
                kotlinx.coroutines.CoroutineScope(Dispatchers.IO).launch { runCatching { app.api.burnFinished(target, at, len) } }
            }
            app.fullScreen = false
            runCatching { mp.controls().stop() }
            component.release()
        }
    }

    LaunchedEffect(target) {
        val resume = app.prefs.progressList().firstOrNull { it.target.kind == target.kind && it.target.id == target.id && !it.upNext }
        val start = resume?.positionMs?.takeIf { it < resume.durationMs - 30_000 } ?: 0L
        val url = app.proxy.url(app.api.streamPath(target))
        mp.media().play(url, ":start-time=${start / 1000.0}", ":network-caching=3000", *audioOption(app))
        val saved = runCatching { app.api.subtitleSaved(target.kind, target.id).saved }.getOrNull()
        delay(1500)  // subtitles once the video has started
        runCatching { showSubtitle(saved) }
        var tick = 0
        while (true) {
            position = mp.status().time(); length = mp.status().length(); playing = mp.status().isPlaying
            if (playing) lastTime = position
            if (++tick % 20 == 0 && playing) save()
            delay(500)
        }
    }
    LaunchedEffect(note) { if (note != null) { delay(4_000); note = null } }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        Column(Modifier.fillMaxSize()) {
            SwingPanel(factory = { component }, modifier = Modifier.weight(1f).fillMaxWidth())
            // Controls under the picture (VLC draws in its own native window; nothing can be drawn over it).
            Row(Modifier.fillMaxWidth().background(Navy950).padding(horizontal = 12.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { save(); app.fullScreen = false; app.back() }) { Text("‹ Back") }
                TextButton(onClick = { mp.controls().skipTime(-10_000) }) { Text("−10 s") }
                TextButton(onClick = { mp.controls().pause() }) { Text(if (playing) "❚❚" else "▶", fontSize = 18.sp) }
                TextButton(onClick = { mp.controls().skipTime(30_000) }) { Text("+30 s") }
                Text(formatTime(dragging?.let { (it * length).toLong() } ?: position), color = TextHi, fontSize = 13.sp)
                Slider(
                    value = dragging ?: if (length > 0) position.toFloat() / length else 0f,
                    onValueChange = { dragging = it },
                    onValueChangeFinished = { dragging?.let { mp.controls().setTime((it * length).toLong()) }; dragging = null },
                    modifier = Modifier.weight(1f).padding(horizontal = 10.dp),
                )
                Text(formatTime(length), color = TextHi, fontSize = 13.sp)
                TextButton(onClick = { menu = !menu }) { Text("CC") }
                Text("🔊", color = Muted)
                Slider(value = volume, onValueChange = { volume = it; mp.audio().setVolume(it.toInt()) }, valueRange = 0f..150f,
                    modifier = Modifier.width(100.dp))
                TextButton(onClick = { app.fullScreen = !app.fullScreen }) { Text(if (app.fullScreen) "Exit full screen" else "Full screen") }
            }
        }
        note?.let {
            Text(it, color = Color.White, modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 70.dp)
                .background(Navy950.copy(alpha = 0.9f)).padding(10.dp))
        }
        if (menu) SubtitleMenu(app, target, subtitle, Modifier.align(Alignment.BottomEnd).padding(bottom = 60.dp)) { chosen ->
            menu = false
            scope.launch {
                try {
                    if (chosen == null) {
                        app.api.saveSubtitle(target.kind, target.id, SavedSub(off = true))
                        showSubtitle(SavedSub(off = true)); note = "Subtitles off"
                    } else {
                        note = "Downloading ${chosen.langName} subtitles…"
                        val s = SavedSub(chosen.id, chosen.lang, chosen.langName, chosen.provider, chosen.label)
                        showSubtitle(s)   // the bridge downloads and keeps it
                        app.api.saveSubtitle(target.kind, target.id, s)
                        note = "Subtitles: ${chosen.langName} (${chosen.provider})"
                    }
                } catch (e: Exception) { note = "Couldn't get that subtitle: ${e.message}" }
            }
        }
    }
}

@Composable
private fun SubtitleMenu(app: DesktopState, target: PlayTarget, current: SavedSub?, modifier: Modifier, onPick: (SubtitleOption?) -> Unit) {
    val preferred = com.streaminc.tv.data.SubtitleOrder.preferred(app.prefs)
    val langs = preferred.joinToString(",")
    val load = rememberLoad(target) { app.api.subtitles(target.kind, target.id, langs) }
    Column(modifier.width(420.dp).fillMaxHeight(0.7f).background(Navy950).padding(10.dp)) {
        Text("Subtitles", fontSize = 18.sp, modifier = Modifier.padding(8.dp))
        Text((if (current == null || current.off) "✓ " else "") + "Off", modifier = Modifier.fillMaxWidth().clickable { onPick(null) }.padding(8.dp))
        LoadView(load) { r ->
            if (r.subtitles.isEmpty()) Text(r.message ?: "No subtitles found.", color = Muted, modifier = Modifier.padding(8.dp))
            LazyColumn {
                com.streaminc.tv.data.SubtitleOrder.grouped(r.subtitles, preferred).forEach { (name, subs) ->
                    item(key = "h-$name") {
                        Text("$name (${subs.size})", color = Accent, fontSize = 15.sp, modifier = Modifier.padding(start = 8.dp, top = 10.dp))
                    }
                    items(subs, key = { it.id }) { s ->
                        Column(Modifier.fillMaxWidth().clickable { onPick(s) }.padding(8.dp)) {
                            Text((if (s.id == current?.id) "✓ " else "") + s.provider, fontSize = 14.sp)
                            Text(s.label, color = Muted, fontSize = 11.sp, maxLines = 1)
                        }
                    }
                }
            }
        }
    }
}

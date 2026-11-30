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
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.awt.SwingPanel
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import com.streaminc.tv.data.LiveChannel
import com.streaminc.tv.data.LiveChannels
import kotlinx.coroutines.delay
import uk.co.caprica.vlcj.player.base.MediaPlayer
import uk.co.caprica.vlcj.player.base.MediaPlayerEventAdapter
import uk.co.caprica.vlcj.player.component.EmbeddedMediaPlayerComponent
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val hhmm = SimpleDateFormat("HH:mm", Locale.getDefault())
fun clock(sec: Long): String = hhmm.format(Date(sec * 1000))

@Composable
private fun ChannelLogo(app: DesktopState, ch: LiveChannel, size: Int) {
    Box(Modifier.size(size.dp).clip(RoundedCornerShape(6.dp)).background(Navy800), contentAlignment = Alignment.Center) {
        Text(ch.numberText, color = Muted, fontSize = 12.sp)
        AsyncImage(app.api.assetUrl(ch.logo), ch.name, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize().padding(3.dp))
    }
}

@Composable
private fun ChannelRow(app: DesktopState, ch: LiveChannel, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(24.dp, 8.dp), verticalAlignment = Alignment.CenterVertically) {
        ChannelLogo(app, ch, 56)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text("${ch.numberText}  ${ch.name}".trim(), fontWeight = FontWeight.SemiBold, maxLines = 1)
            ch.now?.let { n ->
                Text("${clock(n.start)}  ${n.title}", fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                LinearProgressIndicator(progress = { n.progress() }, modifier = Modifier.width(420.dp).padding(vertical = 3.dp).height(3.dp))
            }
            ch.next?.let { n -> Text("${clock(n.start)}  ${n.title}", color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
        }
    }
}

/** Live TV tab: channels with now / next; click to watch. */
@Composable
fun LiveTab(app: DesktopState) {
    var version by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { delay(60_000); version++ } }
    val load = rememberLoad(version) { app.api.liveChannels() }
    var last by remember { mutableStateOf<LiveChannels?>(null) }
    (load.first as? Load.Ok)?.value?.let { last = it }
    val data = last
    if (data == null) { LoadView(load) {}; return }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.padding(24.dp, 20.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Live TV", fontSize = 28.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            data.channels.firstOrNull { it.id == app.prefs.liveChannel }?.let { ch ->
                Button(onClick = { app.go(Route.Live(ch.id)) }) { Text("▶  Continue: ${ch.name}") }
            }
        }
        if (data.channels.isEmpty()) Text("No channels on Tvheadend.", color = Muted, modifier = Modifier.padding(24.dp))
        LazyColumn(Modifier.fillMaxSize()) {
            items(data.channels, key = { it.id }) { ch -> ChannelRow(app, ch) { app.go(Route.Live(ch.id)) } }
        }
    }
}

/** Watching a channel: VLC plays Tvheadend's stream through this PC's relay. ‹ CH ›, PageUp/PageDown, the channel
 *  list with the schedule; F / Full screen. */
@Composable
fun LivePlayerScreen(app: DesktopState, channelId: String) {
    if (!vlcFound) {
        Column(Modifier.fillMaxSize().padding(40.dp)) {
            Text("VLC media player is needed for Live TV.", fontSize = 20.sp)
            Text(vlcHint, color = Muted)
            Button(onClick = { app.back() }) { Text("Back") }
        }
        return
    }
    val load = rememberLoad { app.api.liveChannels() }
    val data = (load.first as? Load.Ok)?.value
    if (data == null) { LoadView(load) {}; return }
    val channels = data.channels
    if (channels.isEmpty()) { Text("No channels.", color = Muted, modifier = Modifier.padding(24.dp)); return }
    var index by remember { mutableIntStateOf(channels.indexOfFirst { it.id == channelId }.coerceAtLeast(0)) }
    val current = channels[index]
    var listOpen by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val component = remember { app.music.pause(); EmbeddedMediaPlayerComponent() }
    val mp = component.mediaPlayer()
    /** 0 fit, 1 zoom (crop to 16:9), 2 stretch to 16:9 (default for every channel; the button changes this channel). */
    var zoom by remember { mutableIntStateOf(app.prefs.liveZoom(channelId)) }
    fun applyPicture(mode: Int) = mp.submit {
        mp.video().setAspectRatio(if (mode == 2) "16:9" else null)
        mp.video().setCropGeometry(if (mode == 1) "16:9" else null)
    }

    DisposableEffect(Unit) {
        mp.events().addMediaPlayerEventListener(object : MediaPlayerEventAdapter() {
            override fun error(mediaPlayer: MediaPlayer) { error = "Tvheadend couldn't play this channel (no free tuner, or no access)." }
            override fun playing(mediaPlayer: MediaPlayer) { error = null; applyPicture(zoom) }
        })
        onDispose { app.fullScreen = false; runCatching { mp.controls().stop() }; component.release() }
    }
    fun tune(i: Int) { index = ((i % channels.size) + channels.size) % channels.size }
    LaunchedEffect(current.id) {
        error = null
        delay(300)
        zoom = app.prefs.liveZoom(current.id)
        mp.media().play(app.proxy.url("/live/stream/${current.id}"), ":network-caching=1500")
        if (app.prefs.liveChannel != current.id) { app.prefs.livePrevious = app.prefs.liveChannel; app.prefs.liveChannel = current.id }
    }

    Row(Modifier.fillMaxSize().background(Color.Black)) {
        Column(Modifier.weight(1f).fillMaxHeight()) {
            SwingPanel(factory = { component }, modifier = Modifier.weight(1f).fillMaxWidth())
            Row(Modifier.fillMaxWidth().background(Navy950).padding(horizontal = 12.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { app.fullScreen = false; app.back() }) { Text("‹ Back") }
                TextButton(onClick = { tune(index - 1) }) { Text("‹ CH") }
                ChannelLogo(app, current, 40)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text("${current.numberText}  ${current.name}", fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                    current.now?.let { n -> Text("${clock(n.start)}–${clock(n.stop)}  ${n.title}" + (current.next?.let { " · next ${clock(it.start)} ${it.title}" } ?: ""),
                        fontSize = 12.sp, color = Muted, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                    error?.let { Text(it, color = SoftRed, fontSize = 12.sp) }
                }
                TextButton(onClick = { tune(index + 1) }) { Text("CH ›") }
                TextButton(onClick = {
                    zoom = (zoom + 1) % 3
                    app.prefs.setLiveZoom(current.id, zoom)
                    applyPicture(zoom)
                }) { Text(listOf("▭ Fit", "▭ Zoom", "▭ 16:9")[zoom]) }
                TextButton(onClick = { listOpen = !listOpen }) { Text(if (listOpen) "Hide channels" else "Channels") }
                TextButton(onClick = { app.fullScreen = !app.fullScreen }) { Text(if (app.fullScreen) "Exit full screen" else "Full screen") }
            }
        }
        if (listOpen) {
            val sched = rememberLoad(current.id) { app.api.liveSchedule(current.id) }
            Column(Modifier.width(380.dp).fillMaxHeight().background(Navy950)) {
                LazyColumn(Modifier.weight(1f)) {
                    itemsIndexed(channels, key = { _, c -> c.id }) { i, c ->
                        Row(Modifier.fillMaxWidth().clickable { tune(i) }.background(if (i == index) Navy700 else Color.Transparent).padding(12.dp, 6.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Text(c.numberText, color = Muted, fontSize = 12.sp, modifier = Modifier.width(36.dp))
                            Column { Text(c.name, maxLines = 1, fontSize = 14.sp); c.now?.let { Text(it.title, color = Muted, fontSize = 11.sp, maxLines = 1) } }
                        }
                    }
                }
                Column(Modifier.weight(1f).padding(12.dp)) {
                    Text("Schedule · ${current.name}", fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                    when (val s = sched.first) {
                        is Load.Ok -> LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            items(s.value.events) { e ->
                                Column {
                                    Text("${clock(e.start)}  ${e.title}", fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    if (e.subtitle.isNotBlank()) Text(e.subtitle, color = Muted, fontSize = 11.sp, maxLines = 1)
                                }
                            }
                        }
                        is Load.Err -> Text(s.message, color = Muted, fontSize = 12.sp)
                        else -> Text("Loading…", color = Muted, fontSize = 12.sp)
                    }
                }
            }
        }
    }
}

package com.streaminc.tablet

import android.app.Activity
import androidx.annotation.OptIn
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.C
import androidx.media3.common.MimeTypes
import androidx.media3.common.TrackSelectionOverride
import androidx.media3.common.Tracks
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.ui.PlayerView
import coil.compose.AsyncImage
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.LiveChannel
import com.streaminc.tv.data.LiveChannels
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import androidx.media3.common.MediaItem as ExoItem

private val hhmm = SimpleDateFormat("HH:mm", Locale.getDefault())
fun clock(sec: Long): String = hhmm.format(Date(sec * 1000))

@Composable
private fun ChannelLogo(app: PhoneState, ch: LiveChannel, size: Int) {
    Box(Modifier.size(size.dp).clip(RoundedCornerShape(6.dp)).background(Navy800), contentAlignment = Alignment.Center) {
        Text(ch.numberText, color = Muted, fontSize = 12.sp)
        AsyncImage(app.api.assetUrl(ch.logo), ch.name, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize().padding(3.dp))
    }
}

/** Live TV tab: the channels with what's on now (and next); tap to watch. */
@Composable
fun LiveTab(app: PhoneState) {
    var version by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { delay(60_000); version++ } }   // now / next refresh
    val load = rememberLoad(version) { app.api.liveChannels() }
    var last by remember { mutableStateOf<LiveChannels?>(null) }
    (load.first as? Load.Ok)?.value?.let { last = it }
    val data = last
    if (data == null) { LoadView(load) {}; return }
    Column(Modifier.fillMaxSize()) {
        Text("Live TV", fontSize = 24.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(16.dp, 12.dp))
        if (data.channels.isEmpty()) Text("No channels on Tvheadend.", color = Muted, modifier = Modifier.padding(16.dp))
        LazyColumn(Modifier.fillMaxSize()) {
            items(data.channels, key = { it.id }) { ch ->
                Row(Modifier.fillMaxWidth().clickable { app.nav.navigate("live/${ch.id}") }.padding(16.dp, 8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    ChannelLogo(app, ch, 52)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text("${ch.numberText}  ${ch.name}".trim(), fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        ch.now?.let { n ->
                            Text("${clock(n.start)}  ${n.title}", fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            LinearProgressIndicator(progress = { n.progress() }, modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp).height(3.dp))
                        }
                        ch.next?.let { n -> Text("${clock(n.start)}  ${n.title}", color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                    }
                }
            }
        }
    }
}

/** Full-screen live channel: tap for the banner with ‹ CH › and the schedule; channels Android can't decode are
 *  switched to Tvheadend's transcoding profile (remembered per channel, like on the TV). */
@OptIn(UnstableApi::class)
@Composable
fun LivePlayerScreen(app: PhoneState, channelId: String) {
    val context = LocalContext.current
    val load = rememberLoad { app.api.liveChannels() }
    val data = (load.first as? Load.Ok)?.value
    if (data == null) { LoadView(load) {}; return }
    if (data.channels.isEmpty()) { Text("No channels.", color = Muted, modifier = Modifier.padding(24.dp)); return }
    val channels = data.channels
    var index by remember { mutableIntStateOf(channels.indexOfFirst { it.id == channelId }.coerceAtLeast(0)) }
    val current = channels[index]
    var banner by remember { mutableStateOf(true) }
    var bannerAt by remember { mutableStateOf(System.currentTimeMillis()) }
    var listOpen by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
    var transcode by remember { mutableStateOf(app.prefs.liveTranscode()) }
    var restart by remember { mutableIntStateOf(0) }
    /** 0 fit, 1 zoom, 2 stretch to 16:9 (default for every channel; the picture button changes this channel). */
    var zoom by remember { mutableIntStateOf(app.prefs.liveZoom(channelId)) }
    /** The channel's subtitle tracks (DVB subtitles, closed captions) and whether the CC menu is open. */
    var subTracks by remember { mutableStateOf<List<LiveSub>>(emptyList()) }
    var subsOpen by remember { mutableStateOf(false) }

    fun undecodable(): Boolean {
        val fb = data.fallbackProfile ?: return false
        val id = channels[index].id
        if (id in transcode) return false
        app.prefs.addLiveTranscode(id)
        transcode = transcode + id
        note = "Converted by Tvheadend (\"$fb\") so this phone can play it"
        restart++
        return true
    }

    val player = remember {
        app.music.pause()
        val ds = OkHttpDataSource.Factory(Api.http).setDefaultRequestProperties(mapOf("X-Api-Key" to app.api.apiKey))
        ExoPlayer.Builder(context, streamincRenderers(context, false))
            .setMediaSourceFactory(DefaultMediaSourceFactory(ds))
            .setLoadControl(DefaultLoadControl.Builder().setBufferDurationsMs(4_000, 20_000, 1_000, 2_000).build())
            .build().apply {
                playWhenReady = true
                trackSelectionParameters = liveSubsParams(trackSelectionParameters, app.prefs.liveSubs)
            }
    }
    DisposableEffect(player) {
        val listener = object : Player.Listener {
            override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {
                subTracks = liveSubsOf(tracks)
                if (tracks.containsType(androidx.media3.common.C.TRACK_TYPE_VIDEO) &&
                    !tracks.isTypeSupported(androidx.media3.common.C.TRACK_TYPE_VIDEO)) undecodable()
            }
            override fun onPlayerError(e: PlaybackException) {
                if (e.errorCode in listOf(PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED,
                        PlaybackException.ERROR_CODE_DECODER_INIT_FAILED, PlaybackException.ERROR_CODE_DECODING_FAILED,
                        PlaybackException.ERROR_CODE_DECODING_FORMAT_EXCEEDS_CAPABILITIES) && undecodable()) return
                error = when (e.errorCode) {
                    PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS -> "Tvheadend refused the channel (no free tuner, or no access)."
                    else -> e.message ?: "Playback error"
                }
            }
        }
        player.addListener(listener)
        onDispose {
            player.removeListener(listener)
            player.release()
        }
    }
    FullScreenPlayer()
    fun tune(i: Int) { index = ((i % channels.size) + channels.size) % channels.size; banner = true; bannerAt = System.currentTimeMillis() }

    LaunchedEffect(current.id, restart) {
        error = null
        zoom = app.prefs.liveZoom(current.id)
        delay(300)   // quick zapping doesn't grab a tuner for every channel
        val profile = if (current.id in transcode) data.fallbackProfile else null
        player.setMediaItem(ExoItem.Builder().setUri(app.api.liveStreamUrl(current.id, profile)).setMimeType(MimeTypes.VIDEO_MP2T).build())
        player.prepare()
        player.play()
        if (app.prefs.liveChannel != current.id) { app.prefs.livePrevious = app.prefs.liveChannel; app.prefs.liveChannel = current.id }
    }
    LaunchedEffect(banner, bannerAt) { if (banner && !listOpen) { delay(5_000); banner = false } }
    LaunchedEffect(note) { if (note != null) { delay(4_000); note = null } }
    // The channel list closes by itself after 15 s without a touch, with Back, a tap on the picture or ✕.
    var listTouched by remember { mutableStateOf(0L) }
    LaunchedEffect(listOpen, listTouched) { if (listOpen) { delay(15_000); listOpen = false } }
    androidx.activity.compose.BackHandler(enabled = listOpen) { listOpen = false }

    Box(Modifier.fillMaxSize().background(Color.Black).clickable {
        if (listOpen) listOpen = false else { banner = !banner; bannerAt = System.currentTimeMillis() }
    }) {
        AndroidView(factory = { PlayerView(it).apply { this.player = player; useController = false; keepScreenOn = true } },
            update = {
                it.resizeMode = when (zoom) {
                    1 -> androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_ZOOM
                    2 -> androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_FILL
                    else -> androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_FIT
                }
            },
            modifier = Modifier.fillMaxSize())
        error?.let { Text(it, color = SoftRed, modifier = Modifier.align(Alignment.Center).background(Navy950.copy(alpha = 0.9f)).padding(16.dp)) }
        note?.let { Text(it, color = TextHi, fontSize = 13.sp, modifier = Modifier.align(Alignment.TopCenter).padding(16.dp).background(Navy950.copy(alpha = 0.9f)).padding(10.dp)) }
        if (banner) Row(Modifier.align(Alignment.BottomCenter).fillMaxWidth().background(Navy950.copy(alpha = 0.88f)).padding(12.dp),
            verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { tune(index - 1) }) { Text("‹ CH", fontSize = 16.sp) }
            ChannelLogo(app, current, 48)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text("${current.numberText}  ${current.name}", fontWeight = FontWeight.SemiBold)
                current.now?.let { n ->
                    Text("${clock(n.start)}–${clock(n.stop)}  ${n.title}", fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    LinearProgressIndicator(progress = { n.progress() }, modifier = Modifier.fillMaxWidth().padding(top = 3.dp).height(3.dp))
                }
                current.next?.let { n -> Text("Next ${clock(n.start)}  ${n.title}", color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
            }
            TextButton(onClick = {
                zoom = (zoom + 1) % 3
                app.prefs.setLiveZoom(current.id, zoom)
                note = "Picture (this channel): " + listOf("Fit (whole picture)", "Zoom (fill, edges cut)", "Stretch to 16:9")[zoom]
                bannerAt = System.currentTimeMillis()
            }) { Text(listOf("▭ Fit", "▭ Zoom", "▭ 16:9")[zoom]) }
            Box {
                TextButton(onClick = { subsOpen = true; bannerAt = System.currentTimeMillis() }) {
                    Text(if (subTracks.any { it.selected }) "CC ✓" else "CC")
                }
                DropdownMenu(expanded = subsOpen, onDismissRequest = { subsOpen = false }) {
                    DropdownMenuItem(text = { Text((if (subTracks.none { it.selected }) "✓ " else "   ") + "Off") }, onClick = {
                        subsOpen = false
                        app.prefs.liveSubs = ""
                        player.trackSelectionParameters = liveSubsParams(player.trackSelectionParameters, "")
                        note = "Subtitles off"
                    })
                    if (subTracks.isEmpty()) DropdownMenuItem(enabled = false, onClick = {},
                        text = { Text("No subtitles on this channel now", color = Muted) })
                    subTracks.forEach { t ->
                        DropdownMenuItem(text = { Text((if (t.selected) "✓ " else "   ") + t.label) }, onClick = {
                            subsOpen = false
                            app.prefs.liveSubs = t.lang
                            player.trackSelectionParameters = liveSubsParams(player.trackSelectionParameters, t.lang).buildUpon()
                                .setOverrideForType(TrackSelectionOverride(t.group, t.index)).build()
                            note = "Subtitles: ${t.label}"
                        })
                    }
                }
            }
            TextButton(onClick = { listOpen = true; listTouched = System.currentTimeMillis(); bannerAt = System.currentTimeMillis() }) { Text("Channels") }
            TextButton(onClick = { tune(index + 1) }) { Text("CH ›", fontSize = 16.sp) }
        }
        if (listOpen) {
            val sched = rememberLoad(current.id) { app.api.liveSchedule(current.id) }
            Row(Modifier.align(Alignment.CenterEnd).fillMaxHeight().fillMaxWidth().widthIn(max = 560.dp).background(Navy950.copy(alpha = 0.95f))
                // Taps inside the list stay in the list (they don't reach the picture behind it).
                .pointerInput(Unit) { awaitPointerEventScope { while (true) { awaitPointerEvent(); listTouched = System.currentTimeMillis() } } }
                .clickable(interactionSource = null, indication = null) {}) {
                LazyColumn(Modifier.weight(1f).fillMaxHeight()) {
                    itemsIndexed(channels, key = { _, c -> c.id }) { i, c ->
                        Row(Modifier.fillMaxWidth().clickable { tune(i); listOpen = false; banner = true }.background(if (i == index) Navy700 else Color.Transparent).padding(10.dp, 6.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Text(c.numberText, color = Muted, fontSize = 12.sp, modifier = Modifier.width(34.dp))
                            Column { Text(c.name, maxLines = 1, fontSize = 14.sp); c.now?.let { Text(it.title, color = Muted, fontSize = 11.sp, maxLines = 1) } }
                        }
                    }
                }
                Column(Modifier.weight(1f).fillMaxHeight().padding(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Schedule · ${current.name}", fontWeight = FontWeight.SemiBold, fontSize = 14.sp, modifier = Modifier.weight(1f))
                        TextButton(onClick = { listOpen = false }) { Text("✕", fontSize = 18.sp) }
                    }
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

/** A subtitle track of the channel playing now. */
internal class LiveSub(val group: androidx.media3.common.TrackGroup, val index: Int, val lang: String, val label: String, val selected: Boolean)

internal fun liveSubsOf(tracks: Tracks): List<LiveSub> = tracks.groups.filter { it.type == C.TRACK_TYPE_TEXT }.flatMap { g ->
    (0 until g.length).filter { g.isTrackSupported(it) }.map { i ->
        val f = g.getTrackFormat(i)
        val lang = f.language?.takeIf { it.isNotBlank() && it != "und" } ?: "und"
        val name = if (lang == "und") "Subtitles" else java.util.Locale.forLanguageTag(lang).getDisplayLanguage(java.util.Locale.ENGLISH).ifBlank { lang }
        val kind = when (f.sampleMimeType) {
            MimeTypes.APPLICATION_DVBSUBS -> "DVB"
            MimeTypes.APPLICATION_CEA608, MimeTypes.APPLICATION_CEA708 -> "captions"
            else -> null
        }
        val extra = listOfNotNull(f.label?.takeIf { it.isNotBlank() && !it.equals(name, true) }, kind)
        LiveSub(g.mediaTrackGroup, i, lang, name + (if (extra.isNotEmpty()) " · " + extra.joinToString(" · ") else ""), g.isTrackSelected(i))
    }
}

/** Subtitles on in `lang` (kept across channels: the next channel's track in that language comes on by itself), or off. */
internal fun liveSubsParams(p: androidx.media3.common.TrackSelectionParameters, lang: String) = p.buildUpon()
    .clearOverridesOfType(C.TRACK_TYPE_TEXT)
    .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, lang.isEmpty())
    .setPreferredTextLanguage(lang.takeIf { it.isNotEmpty() && it != "und" })
    .setSelectUndeterminedTextLanguage(lang.isNotEmpty())
    .build()

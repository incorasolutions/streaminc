package com.streaminc.tv.ui

import android.view.KeyEvent
import android.view.View
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.session.MediaSession
import androidx.media3.ui.PlayerView
import androidx.tv.material3.ListItem
import androidx.tv.material3.ListItemDefaults
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.streaminc.tv.KeyBus
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.LiveChannel
import com.streaminc.tv.data.LiveEvent
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import androidx.media3.common.MediaItem as ExoItem

/**
 * Live TV from Tvheadend (through the bridge), behaving like a television:
 * CH+/CH− (and ▲/▼) zap, number keys tune a channel number, "last channel" goes back, OK opens the channel list
 * with the schedule, ◀/▶/Info show the info banner, Back closes the list or leaves.
 */
@Composable
fun LiveTvScreen(app: AppState, startChannel: String? = null) {
    val loaded = rememberLoad { app.api.liveChannels() }
    when (val s = loaded.state) {
        is Load.Loading -> CenterText("Loading channels…")
        is Load.Err -> ErrorView(s.message, loaded.reload)
        is Load.Ok -> if (!s.value.enabled || s.value.channels.isEmpty()) {
            CenterText("Live TV isn't set up yet. On the bridge setup page, fill in \"Live TV (Tvheadend)\".")
        } else LiveTv(app, s.value.channels, startChannel, s.value.fallbackProfile)
    }
}

/** How often now/next is refreshed (tests shorten it). */
internal var liveRefreshMs = 60_000L

private val hhmm = SimpleDateFormat("HH:mm", Locale.getDefault())
internal fun clock(sec: Long): String = hhmm.format(Date(sec * 1000))

/** Number keys 0-9 (top row and numeric keypad) → digit, else null. */
internal fun digitOf(keyCode: Int): Int? = when (keyCode) {
    in KeyEvent.KEYCODE_0..KeyEvent.KEYCODE_9 -> keyCode - KeyEvent.KEYCODE_0
    in KeyEvent.KEYCODE_NUMPAD_0..KeyEvent.KEYCODE_NUMPAD_9 -> keyCode - KeyEvent.KEYCODE_NUMPAD_0
    else -> null
}

/** The channel to tune for a typed number: exact number, else the closest higher one; null if none. */
internal fun channelForNumber(channels: List<LiveChannel>, typed: String): Int? {
    val n = typed.toDoubleOrNull() ?: return null
    val exact = channels.indexOfFirst { it.number == n }
    if (exact >= 0) return exact
    return channels.withIndex().filter { (it.value.number ?: -1.0) > n }.minByOrNull { it.value.number!! }?.index
}

@OptIn(UnstableApi::class)
@Composable
private fun LiveTv(app: AppState, initial: List<LiveChannel>, startChannel: String?, fallback: String?) {
    val context = LocalContext.current
    LaunchedEffect(Unit) { if (app.musicEnabled) app.music.pause() } // Live TV pauses the music
    var channels by remember { mutableStateOf(initial) }
    var index by remember {
        mutableIntStateOf(initial.indexOfFirst { it.id == (startChannel ?: app.prefs.liveChannel) }.coerceAtLeast(0))
    }
    val current = channels.getOrNull(index) ?: channels.first()
    var bannerUntil by remember { mutableLongStateOf(System.currentTimeMillis() + 5_000) }
    var typed by remember { mutableStateOf("") }
    var listOpen by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
    var playerView by remember { mutableStateOf<PlayerView?>(null) }
    var zoom by remember { mutableIntStateOf(0) }
    var transcode by remember { mutableStateOf(app.prefs.liveTranscode()) }
    var restart by remember { mutableIntStateOf(0) }

    /** This channel can't be decoded here: switch it to Tvheadend's transcoding profile (once, remembered). */
    fun undecodable(): Boolean {
        val id = channels.getOrNull(index)?.id ?: return false
        if (fallback == null || id in transcode) return false
        app.prefs.addLiveTranscode(id)
        transcode = transcode + id
        note = "This channel is converted by Tvheadend (\"$fallback\") so this TV can play it"
        restart++
        return true
    }

    val player = remember {
        val dataSource = OkHttpDataSource.Factory(Api.http).setDefaultRequestProperties(mapOf("X-Api-Key" to app.api.apiKey))
        val renderers = DefaultRenderersFactory(context)
            .setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON)
            .setEnableDecoderFallback(true)
        ExoPlayer.Builder(context, renderers)
            .setMediaSourceFactory(DefaultMediaSourceFactory(dataSource))
            // Live: start quickly, keep a modest buffer.
            .setLoadControl(DefaultLoadControl.Builder().setBufferDurationsMs(4_000, 20_000, 1_000, 2_000).build())
            .build().apply { playWhenReady = true }
    }
    DisposableEffect(player) {
        val session = MediaSession.Builder(context, player).setId("streaminc-live-${System.nanoTime()}").build()
        val listener = object : Player.Listener {
            override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {
                // Video the TV can't decode often plays as sound over a black picture, without any error.
                if (tracks.containsType(androidx.media3.common.C.TRACK_TYPE_VIDEO) &&
                    !tracks.isTypeSupported(androidx.media3.common.C.TRACK_TYPE_VIDEO)) undecodable()
            }
            override fun onPlayerError(e: PlaybackException) {
                if (e.errorCode in listOf(PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED,
                        PlaybackException.ERROR_CODE_DECODER_INIT_FAILED, PlaybackException.ERROR_CODE_DECODING_FAILED,
                        PlaybackException.ERROR_CODE_DECODING_FORMAT_EXCEEDS_CAPABILITIES) && undecodable()) return
                error = when (e.errorCode) {
                    PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED, PlaybackException.ERROR_CODE_DECODER_INIT_FAILED ->
                        "This TV can't decode this channel. On the bridge setup page, try a transcoding stream profile " +
                            "(e.g. webtv-h264-aac-mpegts)."
                    PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS -> "Tvheadend refused the channel (no free tuner, or no access)."
                    else -> e.message ?: "Playback error"
                }
            }
        }
        player.addListener(listener)
        onDispose { player.removeListener(listener); session.release(); player.release() }
    }

    fun tune(i: Int) {
        index = ((i % channels.size) + channels.size) % channels.size
        bannerUntil = System.currentTimeMillis() + 5_000
    }
    fun tuneId(id: String) = channels.indexOfFirst { it.id == id }.takeIf { it >= 0 }?.let { tune(it) }

    // Zapping: wait a moment before starting the stream, so quick CH+ presses don't each grab a Tvheadend tuner.
    LaunchedEffect(current.id, restart) {
        error = null
        zoom = app.prefs.liveZoom(current.id)
        delay(400)
        val profile = if (current.id in transcode) fallback else null
        player.setMediaItem(ExoItem.Builder().setUri(app.api.liveStreamUrl(current.id, profile)).setMimeType(MimeTypes.VIDEO_MP2T).build())
        player.prepare()
        player.play()
        if (app.prefs.liveChannel != current.id) {
            app.prefs.livePrevious = app.prefs.liveChannel
            app.prefs.liveChannel = current.id
        }
    }
    // Now / next refresh.
    LaunchedEffect(Unit) {
        while (true) {
            delay(liveRefreshMs)
            runCatching { app.api.liveChannels() }.getOrNull()?.channels?.takeIf { it.isNotEmpty() }?.let { fresh ->
                // The channel being watched *now* (not the one Live TV opened with: that sent you back to it).
                val id = channels.getOrNull(index)?.id ?: return@let
                channels = fresh
                fresh.indexOfFirst { it.id == id }.takeIf { it >= 0 }?.let { index = it }
            }
        }
    }
    // Typed channel number: tune after a short pause (or at once after 3 digits).
    LaunchedEffect(typed) {
        if (typed.isEmpty()) return@LaunchedEffect
        if (typed.length < 3) delay(1_500)
        val hit = channelForNumber(channels, typed)
        if (hit != null) tune(hit) else note = "No channel $typed"
        typed = ""
    }
    LaunchedEffect(note) { if (note != null) { delay(3_500); note = null } }

    DisposableEffect(Unit) {
        val keys: (KeyEvent) -> Boolean = handler@{ ev ->
            if (listOpen) return@handler false // the list handles its own keys (and Back)
            val down = ev.action == KeyEvent.ACTION_DOWN
            fun once(action: () -> Unit): Boolean { if (down && ev.repeatCount == 0) action(); return true }
            digitOf(ev.keyCode)?.let { d -> return@handler once { typed = (typed + d).takeLast(4) } }
            when (ev.keyCode) {
                KeyEvent.KEYCODE_CHANNEL_UP, KeyEvent.KEYCODE_DPAD_UP -> once { tune(index + 1) }
                KeyEvent.KEYCODE_CHANNEL_DOWN, KeyEvent.KEYCODE_DPAD_DOWN -> once { tune(index - 1) }
                KeyEvent.KEYCODE_LAST_CHANNEL -> once { tuneId(app.prefs.livePrevious) }
                KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER,
                KeyEvent.KEYCODE_GUIDE, KeyEvent.KEYCODE_TV_INPUT -> once { listOpen = true }
                KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_INFO ->
                    once { bannerUntil = System.currentTimeMillis() + 6_000 }
                KeyEvent.KEYCODE_MENU, KeyEvent.KEYCODE_TV_ZOOM_MODE, KeyEvent.KEYCODE_ZOOM_IN -> once {
                    val id = channels.getOrNull(index)?.id ?: return@once
                    zoom = (zoom + 1) % 3
                    app.prefs.setLiveZoom(id, zoom)
                    note = "Picture (this channel): " + listOf("Fit (whole picture)", "Zoom (fill the screen)", "Stretch to 16:9")[zoom]
                }
                KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_MEDIA_PAUSE, KeyEvent.KEYCODE_MEDIA_PLAY ->
                    once { if (player.isPlaying) player.pause() else player.play() }
                else -> false
            }
        }
        KeyBus.handler = keys
        onDispose { if (KeyBus.handler === keys) KeyBus.handler = null }
    }

    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) { while (true) { now = System.currentTimeMillis(); delay(500) } }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView(
            factory = { ctx -> PlayerView(ctx).apply { this.player = player; useController = false; keepScreenOn = true
                setShowBuffering(PlayerView.SHOW_BUFFERING_ALWAYS); playerView = this } },
            update = {
                it.visibility = if (error == null) View.VISIBLE else View.INVISIBLE
                it.resizeMode = when (zoom) {
                    1 -> androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_ZOOM
                    2 -> androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_FILL
                    else -> androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_FIT
                }
            },
            modifier = Modifier.fillMaxSize(),
        )
        if (!listOpen && (now < bannerUntil || error != null)) {
            ChannelBanner(app, current, Modifier.align(Alignment.BottomCenter), error)
        }
        if (typed.isNotEmpty() || note != null) {
            Box(Modifier.align(Alignment.TopEnd).padding(40.dp)
                .background(Navy950.copy(alpha = 0.85f), RoundedCornerShape(12.dp)).padding(horizontal = 22.dp, vertical = 10.dp)) {
                Text(if (typed.isNotEmpty()) typed else note!!, color = TextHi,
                    fontSize = if (typed.isNotEmpty()) 44.sp else 18.sp, fontWeight = FontWeight.Bold)
            }
        }
        if (listOpen) {
            ChannelGuide(app, channels, current.id, onTune = { id -> tuneId(id); listOpen = false },
                onClose = { listOpen = false; bannerUntil = System.currentTimeMillis() + 3_000 })
        }
    }
}

// ---------------------------------------------------------------- info banner

@Composable
internal fun ChannelBanner(app: AppState, ch: LiveChannel, modifier: Modifier = Modifier, error: String? = null) {
    Row(
        modifier.fillMaxWidth().padding(start = 48.dp, end = 48.dp, bottom = 36.dp)
            .background(Brush.verticalGradient(listOf(Navy900.copy(alpha = 0.92f), Navy950.copy(alpha = 0.96f))), RoundedCornerShape(16.dp))
            .padding(20.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(20.dp),
    ) {
        ChannelLogo(app, ch, 96)
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (ch.numberText.isNotEmpty()) Text(ch.numberText + "  ", color = Accent, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Text(ch.name, color = TextHi, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (error != null) {
                Spacer(Modifier.height(6.dp)); Text(error, color = SoftRed, fontSize = 14.sp)
            }
            ch.now?.let { e ->
                Spacer(Modifier.height(8.dp))
                Row {
                    Text("${clock(e.start)} – ${clock(e.stop)}   ", color = Muted, fontSize = 15.sp)
                    Text(e.title, color = TextHi, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Spacer(Modifier.height(6.dp))
                ProgressBar(e.progress(), Modifier.fillMaxWidth(0.6f))
                if (e.description.isNotBlank()) Text(e.description, color = TextBody, fontSize = 13.sp, maxLines = 2,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 6.dp).fillMaxWidth(0.85f))
            } ?: Text("No programme information", color = Muted, fontSize = 14.sp, modifier = Modifier.padding(top = 6.dp))
            ch.next?.let { e ->
                Text("Next  ${clock(e.start)}  ${e.title}", color = Muted, fontSize = 13.sp, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 6.dp))
            }
        }
        Column(horizontalAlignment = Alignment.End) {
            Text("CH+ / CH−  ·  0-9  ·  OK = channels", color = Muted, fontSize = 12.sp)
            Text("Menu = picture size", color = Muted, fontSize = 12.sp)
        }
    }
}

@Composable
private fun ChannelLogo(app: AppState, ch: LiveChannel, size: Int) {
    Box(Modifier.size(size.dp).background(Navy800, RoundedCornerShape(12.dp)).padding(8.dp), contentAlignment = Alignment.Center) {
        val url = app.api.liveLogoUrl(ch.logo)
        if (url != null) AsyncImage(url, ch.name, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize())
        else Text(ch.name.take(3), color = TextBody, fontSize = (size / 4).sp, fontWeight = FontWeight.Bold)
    }
}

// ---------------------------------------------------------------- channel list + schedule

@Composable
internal fun ChannelGuide(app: AppState, channels: List<LiveChannel>, currentId: String, onTune: (String) -> Unit, onClose: () -> Unit) {
    androidx.activity.compose.BackHandler(onBack = onClose)
    val startIdx = channels.indexOfFirst { it.id == currentId }.coerceAtLeast(0)
    var focused by remember { mutableStateOf(channels.getOrNull(startIdx)) }
    val listState = rememberLazyListState(initialFirstVisibleItemIndex = (startIdx - 3).coerceAtLeast(0))
    val first = remember { FocusRequester() }
    var schedule by remember { mutableStateOf<List<LiveEvent>?>(null) }
    LaunchedEffect(focused?.id) {
        schedule = null
        val id = focused?.id ?: return@LaunchedEffect
        delay(350) // don't load while scrolling fast
        schedule = runCatching { app.api.liveSchedule(id).events }.getOrDefault(emptyList())
    }
    Row(Modifier.fillMaxSize().background(Navy950.copy(alpha = 0.55f))) {
        Column(
            Modifier.width(560.dp).fillMaxHeight()
                .background(Brush.horizontalGradient(listOf(Navy950.copy(alpha = 0.98f), Navy900.copy(alpha = 0.94f))))
                .padding(top = 28.dp, start = 24.dp, end = 16.dp),
        ) {
            Text("Channels", color = TextHi, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 8.dp))
            Spacer(Modifier.height(10.dp))
            LazyColumn(state = listState, contentPadding = PaddingValues(bottom = 80.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                itemsIndexed(channels, key = { _, c -> c.id }) { i, ch ->
                    ListItem(
                        selected = ch.id == currentId,
                        onClick = { onTune(ch.id) },
                        modifier = (if (i == startIdx) Modifier.focusRequester(first) else Modifier)
                            .onFocusChanged { if (it.isFocused) focused = ch },
                        leadingContent = { ChannelLogo(app, ch, 44) },
                        headlineContent = {
                            Text((if (ch.numberText.isNotEmpty()) ch.numberText + "  " else "") + ch.name,
                                maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 15.sp)
                        },
                        supportingContent = {
                            ch.now?.let { e ->
                                Column {
                                    Text(e.title, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 12.sp)
                                    Spacer(Modifier.height(3.dp))
                                    ProgressBar(e.progress(), Modifier.fillMaxWidth(0.9f))
                                }
                            }
                        },
                        colors = ListItemDefaults.colors(
                            containerColor = Color.Transparent, contentColor = TextBody,
                            selectedContainerColor = Navy700.copy(alpha = 0.6f), selectedContentColor = TextHi,
                            focusedContainerColor = Accent, focusedContentColor = Navy950,
                        ),
                    )
                }
            }
        }
        // Schedule of the highlighted channel.
        Column(Modifier.weight(1f).fillMaxHeight().padding(start = 36.dp, top = 36.dp, end = 48.dp)) {
            val ch = focused
            if (ch != null) {
                Text(ch.name, color = TextHi, fontSize = 24.sp, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.height(14.dp))
                val events = schedule
                when {
                    events == null -> Text("Loading the programme…", color = Muted)
                    events.isEmpty() -> Text("No programme information for this channel.", color = Muted)
                    else -> events.take(12).forEachIndexed { i, e ->
                        Row(Modifier.padding(vertical = 5.dp)) {
                            Text(clock(e.start), color = if (i == 0) Accent else Muted, fontSize = 15.sp, modifier = Modifier.width(64.dp))
                            Column {
                                Text(e.title + (if (e.subtitle.isNotBlank()) " · ${e.subtitle}" else ""),
                                    color = if (i == 0) TextHi else TextBody, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                if (i == 0 && e.description.isNotBlank()) Text(e.description, color = Muted, fontSize = 12.sp,
                                    maxLines = 3, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
        }
    }
    InitialFocus(first)
}

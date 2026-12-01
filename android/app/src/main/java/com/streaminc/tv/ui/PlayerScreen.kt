package com.streaminc.tv.ui

import android.graphics.Color as AColor
import android.net.Uri
import android.view.KeyEvent
import android.view.View
import androidx.annotation.OptIn
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.focusable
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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.C
import androidx.media3.common.Format
import androidx.media3.common.ForwardingPlayer
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.TrackSelectionOverride
import androidx.media3.common.TrackSelectionParameters
import androidx.media3.common.Tracks
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.session.MediaSession
import androidx.media3.ui.CaptionStyleCompat
import androidx.media3.ui.PlayerView
import androidx.media3.ui.SubtitleView
import androidx.tv.material3.ListItem
import androidx.tv.material3.ListItemDefaults
import androidx.tv.material3.Text
import com.streaminc.tv.KeyBus
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs
import com.streaminc.tv.data.SubtitleOption
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.Locale
import androidx.media3.common.MediaItem as ExoItem

// ---------------------------------------------------------------- track helpers

private val COMMENTARY = Regex("comment|director|descri|narrat|audio ?desc|\\bAD\\b|kommentar|comentari", RegexOption.IGNORE_CASE)

/** Commentary / audio-description tracks must never be picked automatically. */
private fun isCommentary(f: Format): Boolean =
    (f.roleFlags and (C.ROLE_FLAG_COMMENTARY or C.ROLE_FLAG_DESCRIBES_VIDEO)) != 0 ||
        COMMENTARY.containsMatchIn(f.label ?: "")

private fun codecName(f: Format): String = when (f.sampleMimeType) {
    MimeTypes.AUDIO_AC3 -> "Dolby Digital"
    MimeTypes.AUDIO_E_AC3, MimeTypes.AUDIO_E_AC3_JOC -> "Dolby Digital+"
    MimeTypes.AUDIO_TRUEHD -> "TrueHD"
    MimeTypes.AUDIO_DTS -> "DTS"
    MimeTypes.AUDIO_DTS_HD -> "DTS-HD"
    MimeTypes.AUDIO_AAC -> "AAC"
    MimeTypes.AUDIO_OPUS -> "Opus"
    MimeTypes.AUDIO_FLAC -> "FLAC"
    MimeTypes.AUDIO_MPEG -> "MP3"
    else -> f.sampleMimeType?.substringAfter("/")?.uppercase() ?: ""
}

private fun channels(n: Int) = when (n) { 1 -> "Mono"; 2 -> "Stereo"; 6 -> "5.1"; 8 -> "7.1"; else -> if (n > 0) "$n ch" else "" }

private fun langName(code: String?): String =
    if (code.isNullOrBlank() || code == "und") "Unknown language"
    else Locale(code).getDisplayLanguage(Locale.getDefault()).replaceFirstChar { it.uppercase() }

internal data class TrackRef(val group: Tracks.Group, val index: Int) {
    val format: Format get() = group.getTrackFormat(index)
    val selected: Boolean get() = group.isTrackSelected(index)
}

private fun tracksOf(tracks: Tracks, type: Int): List<TrackRef> =
    tracks.groups.filter { it.type == type }.flatMap { g ->
        (0 until g.length).filter { g.isTrackSupported(it, true) }.map { TrackRef(g, it) }
    }

/** Best audio: not commentary → preferred language → flagged default → most channels. */
private fun bestAudio(all: List<TrackRef>, preferred: String): TrackRef? {
    val main = all.filterNot { isCommentary(it.format) }.ifEmpty { all }
    return main.sortedWith(
        compareByDescending<TrackRef> { preferred.isNotBlank() && it.format.language?.startsWith(preferred) == true }
            .thenByDescending { (it.format.selectionFlags and C.SELECTION_FLAG_DEFAULT) != 0 }
            .thenByDescending { it.format.channelCount }
    ).firstOrNull()
}

@OptIn(UnstableApi::class)
private fun applySubtitleStyle(view: SubtitleView?, prefs: Prefs) {
    view ?: return
    val fg = if (prefs.subColor == 1) AColor.rgb(255, 230, 90) else AColor.WHITE
    val style = when (prefs.subBackground) {
        0 -> CaptionStyleCompat(fg, AColor.TRANSPARENT, AColor.TRANSPARENT, CaptionStyleCompat.EDGE_TYPE_OUTLINE, AColor.BLACK, null)
        2 -> CaptionStyleCompat(fg, AColor.argb(170, 6, 12, 28), AColor.TRANSPARENT, CaptionStyleCompat.EDGE_TYPE_NONE, AColor.BLACK, null)
        else -> CaptionStyleCompat(fg, AColor.TRANSPARENT, AColor.TRANSPARENT, CaptionStyleCompat.EDGE_TYPE_DROP_SHADOW, AColor.BLACK, null)
    }
    view.setApplyEmbeddedStyles(false)
    view.setStyle(style)
    view.setFractionalTextSize(listOf(0.045f, 0.055f, 0.066f, 0.08f)[prefs.subSize.coerceIn(0, 3)])
    view.setBottomPaddingFraction(if (prefs.subRaised == 1) 0.16f else 0.06f)
}

// ---------------------------------------------------------------- screen

/**
 * Embedded player with Plex-style controls.
 *
 * Remote: Play/Pause/Stop/FF/Rew (IR, Bluetooth, HDMI-CEC via MediaSession).
 * Controls hidden: OK = pause/resume, ◀/▶ = −10 s/+30 s, ▲/▼ = show controls, Menu = subtitles.
 * Controls shown: navigate the seek bar (◀/▶ scrub, OK jump) and the buttons; Back hides them.
 */
@OptIn(UnstableApi::class)
@Composable
fun PlayerScreen(app: AppState, target: PlayTarget) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val prefs = app.prefs
    var error by remember { mutableStateOf<String?>(null) }
    var controls by remember { mutableStateOf(true) }
    var menu by remember { mutableStateOf<String?>(null) } // "subs" | "audio" | "style"
    var lastInput by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var note by remember { mutableStateOf<String?>(null) }
    var online by remember { mutableStateOf<SubtitleOption?>(null) }
    var subOffset by remember { mutableIntStateOf(0) }
    var cues by remember { mutableStateOf<List<com.streaminc.tv.data.Cue>?>(null) }
    /** This title already has a subtitle choice from last time: use it, don't search again. */
    var restored by remember { mutableStateOf(false) }
    var tracksVersion by remember { mutableIntStateOf(0) }
    var playerView by remember { mutableStateOf<PlayerView?>(null) }
    val playFocus = remember { FocusRequester() }
    val streamUrl = remember { app.api.streamUrl(app.api.streamPath(target)) }   // Watch & burn: its own stream
    LaunchedEffect(Unit) { if (app.musicEnabled) app.music.pause() } // a video pauses the music
    // Series remember their own audio & subtitle choices (pick Romanian subtitles once, every episode has them).
    val seriesId = target.parentTvdbId.takeIf { target.kind == "episode" }
    val audioLang = remember { seriesId?.let { prefs.seriesAudio(it) } ?: prefs.effectiveAudio() }
    val subChoice = remember { seriesId?.let { prefs.seriesSubs(it) } }
    val subLang = remember {
        when {
            subChoice == "off" -> ""
            subChoice != null -> subChoice.substringAfter(":")
            else -> prefs.subtitleLanguage
        }
    }
    val wantOnline = subChoice?.startsWith("online:") == true
    val autoOnline = wantOnline || (prefs.autoSubtitles && subChoice != "off")
    // Up next (series): the following episode, countdown at the end.
    var next by remember { mutableStateOf<com.streaminc.tv.data.NextEpisode?>(null) }
    var upNextVisible by remember { mutableStateOf(false) }
    var upNextDismissed by remember { mutableStateOf(false) }
    // Skip intro / credits: chapters in the file, or markers you set once per series.
    var segs by remember { mutableStateOf<com.streaminc.tv.data.Segments?>(null) }
    var introVisible by remember { mutableStateOf(false) }
    // What the skip button skips right now: the recap or the intro.
    var skipRange by remember { mutableStateOf<com.streaminc.tv.data.IntroRange?>(null) }
    var skipLabel by remember { mutableStateOf("Skip intro") }
    var markersOpen by remember { mutableStateOf(false) }
    // Fast seeking: where a held ◀/▶ or repeated ⏩/⏪ will land; jumped to once, when you let go / stop pressing.
    var seekTarget by remember { mutableStateOf<Long?>(null) }
    var seekFlash by remember { mutableLongStateOf(0L) }   // show the slim position bar until this time
    var ffStreak by remember { mutableIntStateOf(0) }
    var ffLastAt by remember { mutableLongStateOf(0L) }
    var ffDir by remember { mutableIntStateOf(0) }

    val player = remember {
        val dataSource = OkHttpDataSource.Factory(Api.http)
            .setDefaultRequestProperties(mapOf("X-Api-Key" to app.api.apiKey))
        val renderers = streamincRenderers(context, prefs.audioPassthrough)
        val loadControl = DefaultLoadControl.Builder().setBufferDurationsMs(30_000, 180_000, 2_500, 5_000).build()
        ExoPlayer.Builder(context, renderers)
            .setMediaSourceFactory(DefaultMediaSourceFactory(dataSource))
            .setLoadControl(loadControl)
            .setSeekBackIncrementMs(10_000)
            .setSeekForwardIncrementMs(30_000)
            .build().apply {
                trackSelectionParameters = TrackSelectionParameters.Builder(context)
                    .apply { if (audioLang.isNotBlank()) setPreferredAudioLanguage(audioLang) }
                    .apply { if (subLang.isNotBlank()) setPreferredTextLanguage(subLang) }
                    .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, subLang.isBlank() || wantOnline)
                    .build()
                setMediaItem(ExoItem.fromUri(streamUrl))
                prefs.progressFor(target)?.let { seekTo(it.positionMs) }
                playWhenReady = true
                prepare()
            }
    }

    fun touch() { lastInput = System.currentTimeMillis() }
    fun showControls() { controls = true; touch() }
    fun flash(text: String) { note = text }
    fun clampPos(ms: Long): Long {
        val d = player.duration
        return if (d != C.TIME_UNSET && d > 0) ms.coerceIn(0, d - 1_000) else ms.coerceAtLeast(0)
    }
    fun commitSeek() {
        seekTarget?.let { player.seekTo(it) }
        seekTarget = null
        seekFlash = System.currentTimeMillis() + 1_500
    }

    fun skipIntro() {
        skipRange?.let { player.seekTo(it.endMs); introVisible = false; flash(if (skipLabel == "Skip recap") "Recap skipped" else "Intro skipped") }
    }
    fun loadSegments() = scope.launch {
        runCatching { app.api.segments(target.kind, target.id, seriesId) }.getOrNull()?.let { segs = it }
    }

    /** Save where you are; when the episode is (almost) finished, suggest the next one in Continue watching. */
    fun saveNow(pos: Long = player.currentPosition) {
        val dur = player.duration
        if (dur == C.TIME_UNSET || dur <= 0) return
        prefs.saveProgress(target, pos, dur)
        if (pos >= dur * 0.92) next?.takeIf { it.aired }?.let { prefs.saveUpNext(it.target()) }
        app.watchVersion++
    }
    fun saveAndExit() {
        saveNow()
        app.nav.popBackStack()
    }
    /** Play the next episode now (or open its download screen if it isn't on disk yet). */
    fun goNext() {
        val n = next ?: return
        val dur = player.duration
        if (dur != C.TIME_UNSET && dur > 0) { prefs.saveProgress(target, dur, dur); app.watchVersion++ }
        val t = n.target()
        // Also remembered as "Up next", in case you stop before the next episode really starts.
        if (n.aired) prefs.saveUpNext(t)
        when {
            n.hasFile -> app.play(t, replaceCurrent = true)
            n.downloading -> app.openPrepare(t, replaceCurrent = true)
            else -> {
                scope.launch { runCatching { app.api.autoSearch("episode", n.id) } }
                app.openPrepare(t, replaceCurrent = true)
            }
        }
    }

    /** Online subtitles are downloaded as text and drawn by the app (no video reload, instant sync). */
    /**
     * Download an online subtitle and draw it. If the service refuses (e.g. its daily limit is reached),
     * automatically try up to 3 other subtitles in the same language, other services first.
     */
    fun loadOnline(opt: SubtitleOption, alternatives: List<SubtitleOption> = emptyList(), offset: Int = 0) {
        val candidates = listOf(opt) + alternatives
            .filter { it.lang == opt.lang && it.id != opt.id }
            .sortedWith(compareBy<SubtitleOption> { it.limited }.thenBy { it.provider == opt.provider })
            .take(3)
        flash("Downloading ${opt.langName} subtitles…")
        scope.launch {
            var lastError: String? = null
            for (c in candidates) {
                try {
                    val parsed = com.streaminc.tv.data.Srt.parse(app.api.subtitleText(c.id))
                    if (parsed.isEmpty()) { lastError = "That subtitle file was empty or unreadable."; continue }
                    cues = parsed
                    online = c
                    subOffset = if (c.id == opt.id) offset else 0
                    // Hide the file's own subtitles so two don't overlap.
                    player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
                        .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build()
                    flash(
                        if (c.id == opt.id) "Subtitles: ${c.langName} (${c.provider})"
                        else "First choice unavailable (${lastError ?: "refused"}). Using ${c.langName} from ${c.provider}."
                    )
                    return@launch
                } catch (e: Exception) {
                    lastError = e.message
                }
            }
            flash(lastError ?: "Couldn't download the subtitle.")
        }
    }

    // Subtitles are downloaded once per title: the choice (and the sync) is kept on the bridge, next to its copy
    // of the file, so stopping and playing again loads the same subtitle at once instead of searching again.
    LaunchedEffect(target) {
        val s = runCatching { app.api.subtitleSaved(target.kind, target.id).saved }.getOrNull() ?: return@LaunchedEffect
        restored = true
        when {
            s.off && s.label == "embedded" -> Unit   // the file's own subtitles: the player picks them as usual
            s.off -> player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
                .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build()
            else -> loadOnline(SubtitleOption(s.id, s.provider, s.lang, s.langName, s.label), offset = s.offset)
        }
    }
    // Remember the online subtitle in use and its sync (saved a moment after the last change).
    LaunchedEffect(online, subOffset) {
        val o = online ?: return@LaunchedEffect
        delay(1500)
        runCatching { app.api.saveSubtitle(target.kind, target.id,
            com.streaminc.tv.data.SavedSub(o.id, o.lang, o.langName, o.provider, o.label, subOffset)) }
    }

    // Media session: HDMI-CEC / Bluetooth remotes send play, pause, stop… here.
    DisposableEffect(player) {
        val sessionPlayer = object : ForwardingPlayer(player) { override fun stop() = saveAndExit() }
        val session = MediaSession.Builder(context, sessionPlayer)
            // Unique per player: Up next opens the next episode's player while this one is still closing, and two
            // sessions with the same id crash the app ("Session ID must be unique").
            .setId("streaminc-player-${target.kind}-${target.id}-${System.nanoTime()}").build()
        onDispose { session.release() }
    }

    // Remote keys (activity level, before Compose).
    DisposableEffect(player) {
        val keys: (KeyEvent) -> Boolean = handler@{ ev ->
            val down = ev.action == KeyEvent.ACTION_DOWN
            fun consume(action: () -> Unit): Boolean { if (down && ev.repeatCount == 0) action(); return true }
            when (ev.keyCode) {
                KeyEvent.KEYCODE_MEDIA_PLAY -> return@handler consume { player.play(); showControls() }
                KeyEvent.KEYCODE_MEDIA_PAUSE -> return@handler consume { player.pause(); showControls() }
                KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_HEADSETHOOK ->
                    return@handler consume { if (player.isPlaying) player.pause() else player.play(); showControls() }
                KeyEvent.KEYCODE_MEDIA_STOP -> return@handler consume { saveAndExit() }
                KeyEvent.KEYCODE_MEDIA_FAST_FORWARD, KeyEvent.KEYCODE_MEDIA_REWIND -> {
                    // Each quick press doubles the jump: 30 s, 1, 2, 4, 8 min (⏪: 10 s, 20 s, 40 s…). Held: keeps going.
                    if (!down) return@handler true
                    val dir = if (ev.keyCode == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD) 1 else -1
                    val now = System.currentTimeMillis()
                    if (ev.repeatCount == 0) {
                        ffStreak = if (dir == ffDir && now - ffLastAt < 1_500) (ffStreak + 1).coerceAtMost(4) else 0
                    } else if (ev.repeatCount % 3 != 0) return@handler true
                    ffDir = dir; ffLastAt = now
                    val base = if (dir > 0) 30_000L else 10_000L
                    val step = if (ev.repeatCount > 0) holdStep(ev.repeatCount) else base shl ffStreak
                    seekTarget = clampPos((seekTarget ?: player.currentPosition) + dir * step)
                    return@handler true
                }
                KeyEvent.KEYCODE_MEDIA_SKIP_FORWARD, KeyEvent.KEYCODE_MEDIA_NEXT ->
                    return@handler consume { player.seekForward(); showControls() }
                KeyEvent.KEYCODE_MEDIA_SKIP_BACKWARD, KeyEvent.KEYCODE_MEDIA_PREVIOUS ->
                    return@handler consume { player.seekBack(); showControls() }
                KeyEvent.KEYCODE_CAPTIONS, KeyEvent.KEYCODE_MENU ->
                    return@handler consume { menu = if (menu == null) "subs" else null; controls = false }
            }
            if (menu != null || error != null || upNextVisible || markersOpen) return@handler false // menus / dialogs use the keys
            if (introVisible && !controls && ev.keyCode in listOf(KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER)) {
                return@handler consume { skipIntro() }
            }
            if (controls) {
                touch()
                if (ev.keyCode == KeyEvent.KEYCODE_BACK) return@handler consume { controls = false }
                return@handler false // Compose handles focus inside the controls
            }
            when (ev.keyCode) {
                KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER ->
                    consume { if (player.isPlaying) player.pause() else player.play(); showControls() }
                KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT -> {
                    val dir = if (ev.keyCode == KeyEvent.KEYCODE_DPAD_RIGHT) 1 else -1
                    when {
                        !down -> if (seekTarget != null) commitSeek()           // let go: jump once
                        ev.repeatCount == 0 -> {                                   // tap: −10 s / +30 s right away
                            if (dir > 0) player.seekForward() else player.seekBack()
                            seekFlash = System.currentTimeMillis() + 1_500
                        }
                        ev.repeatCount % 2 == 0 ->                                 // held: speed up, preview only
                            seekTarget = clampPos((seekTarget ?: player.currentPosition) + dir * holdStep(ev.repeatCount))
                    }
                    true
                }
                KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN -> consume { showControls() }
                else -> false
            }
        }
        KeyBus.handler = keys
        // Only clear our own handler: the next episode's player may already have installed its own.
        onDispose { if (KeyBus.handler === keys) KeyBus.handler = null }
    }

    // Where playback really got to (the position can jump to the end when a stream stops early).
    var lastPos by remember { mutableLongStateOf(0L) }
    LaunchedEffect(player) {
        while (true) { delay(1_000); if (player.playbackState == Player.STATE_READY) lastPos = player.currentPosition }
    }

    DisposableEffect(player) {
        var autoAudioDone = false
        var autoSubsDone = false
        var retries = 0
        /** The stream stopped or dropped before the end: continue from the same spot (up to 5 times in a row). */
        fun recover(why: String): Boolean {
            val dur = player.duration.takeIf { it != C.TIME_UNSET } ?: 0L
            val pos = maxOf(player.currentPosition.takeIf { it < dur || dur == 0L } ?: 0L, lastPos)
            scope.launch { app.api.reportPlayback("TV", target, pos, dur, why) }
            if (retries >= 5) return false
            retries++
            flash("Connection interrupted, continuing…")
            player.seekTo(pos)
            player.prepare()
            player.play()
            return true
        }
        val listener = object : Player.Listener {
            override fun onIsPlayingChanged(isPlaying: Boolean) { if (isPlaying) retries = 0 }
            override fun onPlayerError(e: PlaybackException) {
                val network = e.errorCode in setOf(PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED,
                    PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT, PlaybackException.ERROR_CODE_IO_UNSPECIFIED,
                    PlaybackException.ERROR_CODE_PARSING_CONTAINER_MALFORMED)
                if (network && recover(e.errorCodeName + (e.cause?.message?.let { ": $it" } ?: ""))) return
                error = when (e.errorCode) {
                    PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED,
                    PlaybackException.ERROR_CODE_DECODER_INIT_FAILED ->
                        "This TV can't decode this video format. Try another stream (e.g. x264 instead of x265/HEVC)."
                    PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS ->
                        "The bridge refused the stream (${e.cause?.message}). The download may not have started yet."
                    PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED,
                    PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT -> "Lost connection to the bridge."
                    else -> e.message ?: "Playback error"
                }
            }

            override fun onPlaybackStateChanged(state: Int) {
                if (state == Player.STATE_ENDED) {
                    val dur = player.duration
                    // Only a real ending counts as "finished" (not a stream that stopped after a minute).
                    if (dur != C.TIME_UNSET && dur > 0 && lastPos < dur - 120_000 && lastPos < dur * 0.9 &&
                        recover("the stream ended early")) return
                    if (next?.aired == true && !upNextDismissed && prefs.autoplayNext) goNext()
                    else { saveNow(player.duration); app.nav.popBackStack() }
                }
            }

            override fun onTracksChanged(tracks: Tracks) {
                tracksVersion++
                if (tracks.isEmpty) return
                // 1) Audio: never start on a commentary track.
                if (!autoAudioDone) {
                    autoAudioDone = true
                    val audio = tracksOf(tracks, C.TRACK_TYPE_AUDIO)
                    val best = bestAudio(audio, audioLang)
                    if (best != null && audio.size > 1 && !best.selected) {
                        player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
                            .setOverrideForType(TrackSelectionOverride(best.group.mediaTrackGroup, best.index)).build()
                    }
                }
                // 2) Subtitles: if the file has none in your language, fetch the best online one.
                val lang = subLang
                if (autoSubsDone || restored || !autoOnline || lang.isBlank()) return
                autoSubsDone = true
                val hasEmbedded = tracksOf(tracks, C.TRACK_TYPE_TEXT).any { it.format.language?.startsWith(lang) == true }
                if (hasEmbedded && !wantOnline) return
                scope.launch {
                    val all = runCatching { app.api.subtitles(target.kind, target.id, lang).subtitles }.getOrNull()
                    all?.firstOrNull { it.lang == lang }?.let { loadOnline(it, all) }
                }
            }
        }
        player.addListener(listener)
        onDispose {
            if (player.duration != C.TIME_UNSET && player.playbackState != Player.STATE_ENDED) saveNow()
            if (target.burn && player.duration != C.TIME_UNSET) {     // Watch & burn: the bridge burns it if you watched it
                val dur = player.duration
                val pos = if (player.playbackState == Player.STATE_ENDED) dur else player.currentPosition
                kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.IO).launch { runCatching { app.api.burnFinished(target, pos, dur) } }
            }
            player.removeListener(listener)
            player.release()
        }
    }

    LaunchedEffect(player) {
        while (true) {
            delay(10_000)
            if (player.isPlaying && player.duration != C.TIME_UNSET) prefs.saveProgress(target, player.currentPosition, player.duration)
        }
    }
    // Series: learn the next episode now; after 2 minutes of watching, make sure it is downloading.
    LaunchedEffect(target) {
        if (target.kind != "episode") return@LaunchedEffect
        next = runCatching { app.api.nextEpisode(target.id).next }.getOrNull()
        if (!prefs.prefetchNext || next == null) return@LaunchedEffect
        // The player may only be touched on the main thread (explicit after a network call).
        while (kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Main.immediate) { player.currentPosition } < 120_000) delay(5000)
        runCatching { app.api.prefetchNext(target.id) }.getOrNull()?.next?.let { next = it }
    }
    // Chapters live at the start of the file; a file that is still downloading may need a second look.
    LaunchedEffect(target) {
        loadSegments().join()
        if (segs?.chapters.isNullOrEmpty()) { delay(45_000); loadSegments() }
    }
    // "Skip intro" while the intro plays (or skip it straight away if you chose that in Settings).
    LaunchedEffect(segs) {
        val ranges = listOfNotNull(segs?.recap?.let { it to "Skip recap" }, segs?.intro?.let { it to "Skip intro" })
        if (ranges.isEmpty()) return@LaunchedEffect
        val autoSkipped = mutableSetOf<Long>()
        // The button shows for 2 s when the intro/recap starts, then hides; it comes back while the controls are open.
        var shownFor: Long? = null
        var shownAt = 0L
        while (true) {
            val p = player.currentPosition
            val hit = ranges.firstOrNull { (r, _) -> p >= r.startMs && p < r.endMs - 1500 }
            if (hit != null) { skipRange = hit.first; skipLabel = hit.second }
            if (hit != null && shownFor != hit.first.startMs) { shownFor = hit.first.startMs; shownAt = System.currentTimeMillis() }
            if (hit == null) shownFor = null
            if (hit != null && prefs.autoSkipIntro && hit.first.startMs !in autoSkipped) {
                autoSkipped += hit.first.startMs; skipIntro()
            } else {
                introVisible = hit != null && !prefs.autoSkipIntro &&
                    (controls || System.currentTimeMillis() - shownAt < SKIP_BUTTON_MS)
            }
            delay(250)
        }
    }
    // Up next appears when the credits start (chapters / your marker), else 30 s before the end.
    LaunchedEffect(next) {
        if (next == null) return@LaunchedEffect
        while (true) {
            val d = player.duration
            val p = player.currentPosition
            val credits = if (d != C.TIME_UNSET) segs?.creditsAt(d)?.takeIf { it in 60_000 until d - 3_000 } else null
            val nearEnd = d != C.TIME_UNSET && d > 120_000 && (if (credits != null) p >= credits else d - p <= 30_000)
            if (nearEnd && !upNextDismissed && menu == null && error == null) { upNextVisible = true; controls = false }
            if (!nearEnd) { upNextVisible = false; upNextDismissed = false }
            delay(500)
        }
    }
    // ⏩/⏪ presses: jump once you stop pressing for a moment (a held ◀/▶ jumps on release instead).
    LaunchedEffect(seekTarget, ffLastAt) {
        if (seekTarget == null || ffDir == 0) return@LaunchedEffect
        delay(1_100)
        if (System.currentTimeMillis() - ffLastAt >= 1_000) { commitSeek(); ffDir = 0 }
    }
    // Auto-hide the controls after 5 s without input while playing.
    LaunchedEffect(controls, lastInput) {
        if (!controls) return@LaunchedEffect
        delay(5000)
        if (player.isPlaying && menu == null) controls = false
    }
    LaunchedEffect(note) { if (note != null) { delay(3000); note = null } }
    LaunchedEffect(controls, menu) {
        if (controls && menu == null) { delay(60); runCatching { playFocus.requestFocus() } }
    }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView(
            factory = { ctx ->
                PlayerView(ctx).apply {
                    this.player = player
                    useController = false
                    setShowBuffering(PlayerView.SHOW_BUFFERING_ALWAYS)
                    keepScreenOn = true
                    applySubtitleStyle(subtitleView, prefs)
                    playerView = this
                }
            },
            update = { it.visibility = if (error == null) View.VISIBLE else View.INVISIBLE },
            modifier = Modifier.fillMaxSize(),
        )

        cues?.let { list -> OnlineSubtitles(player, list, subOffset, prefs, lifted = controls) }

        AnimatedVisibility(controls && menu == null && error == null, enter = fadeIn(), exit = fadeOut()) {
            Controls(
                player = player, title = target.title, playFocus = playFocus,
                hasOnline = online != null,
                onMarkers = if (seriesId != null) ({ markersOpen = true; controls = false }) else null,
                onInput = { touch() },
                onMenu = { menu = it; controls = false },
            )
        }

        SeekPreview(player, seekTarget, seekFlash, visible = !controls && menu == null && error == null,
            modifier = Modifier.align(Alignment.BottomCenter))
        if (introVisible && !upNextVisible && menu == null && !markersOpen && error == null) {
            SkipIntroButton(Modifier.align(Alignment.BottomEnd), lifted = controls, label = skipLabel) { skipIntro() }
        }
        if (markersOpen) {
            val sid = seriesId
            MarkersPanel(
                player = player, segs = segs, modifier = Modifier.align(Alignment.CenterEnd),
                onSave = { values ->
                    if (sid != null) scope.launch {
                        try { app.api.putMarkers("series", sid, values); loadSegments(); flash("Saved for every episode of this series") }
                        catch (e: Exception) { flash("Couldn't save: ${e.message}") }
                    }
                },
                onRedetect = if (target.kind == "episode") ({
                    scope.launch {
                        try { app.api.redetect(target.id); flash("Analyzing this season on the bridge. Try again in a few minutes.") }
                        catch (e: Exception) { flash("Couldn't start: ${e.message}") }
                    }
                }) else null,
                onClose = { markersOpen = false; showControls() },
            )
        }

        val nx = next
        if (upNextVisible && nx != null && error == null) {
            UpNext(
                nx, autoplay = prefs.autoplayNext, modifier = Modifier.align(Alignment.BottomEnd),
                onPlay = { goNext() },
                onCancel = { upNextVisible = false; upNextDismissed = true },
            )
        }

        note?.let {
            Box(
                Modifier.align(Alignment.TopEnd).padding(32.dp)
                    .background(Navy900.copy(alpha = 0.9f), RoundedCornerShape(12.dp))
                    .padding(horizontal = 18.dp, vertical = 10.dp)
            ) { Text(it, color = TextHi, fontSize = 14.sp) }
        }

        AnimatedVisibility(
            menu != null, Modifier.align(Alignment.CenterEnd),
            enter = slideInHorizontally { it } + fadeIn(), exit = slideOutHorizontally { it } + fadeOut(),
        ) {
            PlayerMenu(
                app = app, target = target, player = player, tab = menu ?: "subs", tracksVersion = tracksVersion,
                online = online, offsetMs = subOffset,
                onTab = { menu = it },
                onOff = {
                    seriesId?.let { prefs.setSeriesSubs(it, "off") }
                    scope.launch { runCatching { app.api.saveSubtitle(target.kind, target.id, com.streaminc.tv.data.SavedSub(off = true)) } }
                    cues = null; online = null
                    player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
                        .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build()
                    flash("Subtitles off")
                },
                onEmbedded = { t ->
                    seriesId?.let { prefs.setSeriesSubs(it, "file:${t.format.language ?: ""}") }
                    scope.launch { runCatching { app.api.saveSubtitle(target.kind, target.id,
                        com.streaminc.tv.data.SavedSub(off = true, label = "embedded", lang = t.format.language ?: "")) } }
                    cues = null; online = null
                    player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
                        .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                        .setOverrideForType(TrackSelectionOverride(t.group.mediaTrackGroup, t.index)).build()
                    flash("Subtitles: ${t.format.label ?: langName(t.format.language)}")
                },
                onOnline = { opt, all ->
                    seriesId?.let { prefs.setSeriesSubs(it, "online:${opt.lang}") }
                    loadOnline(opt, all)
                },
                onOffset = { ms -> subOffset = ms; flash("Subtitle sync %+.2f s".format(ms / 1000f)) },
                onAudio = { t ->
                    seriesId?.let { id -> t.format.language?.let { prefs.setSeriesAudio(id, it) } }
                    player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
                        .setOverrideForType(TrackSelectionOverride(t.group.mediaTrackGroup, t.index)).build()
                    flash("Audio: ${langName(t.format.language)} ${codecName(t.format)} ${channels(t.format.channelCount)}")
                },
                onStyle = { applySubtitleStyle(playerView?.subtitleView, prefs) },
                onClose = { menu = null; showControls() },
            )
        }

        error?.let { msg ->
            val retry = remember { FocusRequester() }
            Column(Modifier.align(Alignment.Center).padding(48.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Text("Can't play this", fontSize = 26.sp, color = TextHi)
                Spacer(Modifier.height(8.dp))
                Text(msg, color = Muted)
                Spacer(Modifier.height(20.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    PrimaryButton(onClick = { error = null; player.prepare(); player.play() },
                        modifier = Modifier.focusRequester(retry)) { Text("Retry") }
                    SecondaryButton(onClick = { app.nav.popBackStack() }) { Text("Back") }
                }
            }
            InitialFocus(retry, msg)
        }
    }
}

// ---------------------------------------------------------------- online subtitles (drawn by the app)

@Composable
private fun OnlineSubtitles(player: ExoPlayer, cues: List<com.streaminc.tv.data.Cue>, offsetMs: Int, prefs: Prefs, lifted: Boolean) {
    var visible by remember(cues) { mutableStateOf(emptyList<com.streaminc.tv.data.Cue>()) }
    LaunchedEffect(cues, offsetMs) {
        while (true) {
            // +offset: subtitles appear later; the cue times are compared against (position - offset).
            visible = com.streaminc.tv.data.Srt.at(cues, player.currentPosition - offsetMs)
            delay(80)
        }
    }
    if (visible.isEmpty()) return
    val size = listOf(22, 27, 33, 40)[prefs.subSize.coerceIn(0, 3)].sp
    val fg = if (prefs.subColor == 1) Color(0xFFFFE65A) else Color.White
    val bottom = when {
        lifted -> 190.dp
        prefs.subRaised == 1 -> 110.dp
        else -> 40.dp
    }
    Box(Modifier.fillMaxSize().padding(start = 80.dp, end = 80.dp, bottom = bottom), contentAlignment = Alignment.BottomCenter) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            visible.forEach { c ->
                val shadow = androidx.compose.ui.graphics.Shadow(Color.Black, androidx.compose.ui.geometry.Offset(2f, 2f), 6f)
                val textStyle = androidx.compose.ui.text.TextStyle(
                    color = fg, fontSize = size, lineHeight = size * 1.2f, fontWeight = FontWeight.Medium,
                    fontStyle = if (c.italic) androidx.compose.ui.text.font.FontStyle.Italic else null,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                    shadow = if (prefs.subBackground == 2) null else shadow,
                )
                val boxed = if (prefs.subBackground == 2)
                    Modifier.background(Color(0xCC060C1C), RoundedCornerShape(6.dp)).padding(horizontal = 12.dp, vertical = 4.dp)
                else Modifier
                Box(boxed) {
                    if (prefs.subBackground == 0) {
                        // Outline: draw the text slightly offset in black around it.
                        for ((dx, dy) in listOf(-1.5f to 0f, 1.5f to 0f, 0f to -1.5f, 0f to 1.5f)) {
                            Text(c.text, style = textStyle.copy(color = Color.Black, shadow = null),
                                modifier = Modifier.offset(dx.dp, dy.dp))
                        }
                    }
                    Text(c.text, style = textStyle)
                }
            }
        }
    }
}

// ---------------------------------------------------------------- on-screen controls

@OptIn(UnstableApi::class)
@Composable
private fun Controls(
    player: ExoPlayer,
    title: String,
    playFocus: FocusRequester,
    hasOnline: Boolean,
    onMarkers: (() -> Unit)? = null,
    onInput: () -> Unit,
    onMenu: (String) -> Unit,
) {
    var pos by remember { mutableLongStateOf(player.currentPosition) }
    var dur by remember { mutableLongStateOf(player.duration) }
    var buf by remember { mutableLongStateOf(player.bufferedPosition) }
    var playing by remember { mutableStateOf(player.isPlaying) }
    var scrub by remember { mutableStateOf<Long?>(null) }
    var heldScrub by remember { mutableStateOf(false) }
    var barFocused by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        while (true) {
            pos = player.currentPosition; dur = player.duration; buf = player.bufferedPosition; playing = player.isPlaying
            delay(400)
        }
    }
    val total = if (dur > 0) dur else 1L
    val shown = scrub ?: pos

    Box(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxWidth().height(140.dp).background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.75f), Color.Transparent))))
        Text(title, color = TextHi, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, maxLines = 1,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(start = 48.dp, top = 32.dp, end = 48.dp))

        Column(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = 0.85f))))
                .padding(start = 48.dp, end = 48.dp, top = 60.dp, bottom = 32.dp)
        ) {
            // Seek bar: focus it (▲ from the buttons), ◀/▶ to scrub, OK to jump.
            Box(
                Modifier.fillMaxWidth().height(28.dp)
                    .onFocusChanged { barFocused = it.isFocused; if (!it.isFocused) scrub = null }
                    .onKeyEvent { e ->
                        val horizontal = e.key == Key.DirectionLeft || e.key == Key.DirectionRight
                        if (e.type == KeyEventType.KeyUp) {
                            // Held ◀/▶ on the bar: jump as soon as you let go (taps still wait for OK).
                            if (horizontal && heldScrub) { scrub?.let { player.seekTo(it) }; scrub = null; heldScrub = false; return@onKeyEvent true }
                            return@onKeyEvent false
                        }
                        if (e.type != KeyEventType.KeyDown) return@onKeyEvent false
                        onInput()
                        val repeat = e.nativeKeyEvent.repeatCount
                        if (horizontal && repeat > 0) heldScrub = true
                        val step = if (repeat == 0) 10_000L else holdStep(repeat)
                        when (e.key) {
                            Key.DirectionLeft -> { scrub = ((scrub ?: pos) - step).coerceAtLeast(0); true }
                            Key.DirectionRight -> { scrub = ((scrub ?: pos) + step).coerceAtMost(total); true }
                            Key.DirectionCenter, Key.Enter -> { scrub?.let { player.seekTo(it) }; scrub = null; true }
                            else -> false
                        }
                    }
                    .focusable(),
                contentAlignment = Alignment.CenterStart,
            ) {
                val h = if (barFocused) 8.dp else 5.dp
                Box(Modifier.fillMaxWidth().height(h).background(Color.White.copy(alpha = 0.18f), RoundedCornerShape(4.dp)))
                Box(Modifier.fillMaxWidth((buf.toFloat() / total).coerceIn(0f, 1f)).height(h)
                    .background(Color.White.copy(alpha = 0.32f), RoundedCornerShape(4.dp)))
                Box(Modifier.fillMaxWidth((shown.toFloat() / total).coerceIn(0f, 1f)).height(h)
                    .background(Accent, RoundedCornerShape(4.dp)))
                if (barFocused) {
                    Box(Modifier.fillMaxWidth((shown.toFloat() / total).coerceIn(0.005f, 1f)), contentAlignment = Alignment.CenterEnd) {
                        Box(Modifier.offset(x = 9.dp).size(18.dp).background(Color.White, RoundedCornerShape(50))
                            .border(3.dp, Accent, RoundedCornerShape(50)))
                    }
                }
            }
            Row(Modifier.fillMaxWidth().padding(top = 6.dp)) {
                Text(formatTime(shown) + if (scrub != null) "   ◀ ▶ then OK to jump" else "", color = TextHi, fontSize = 14.sp)
                Spacer(Modifier.weight(1f))
                Text("−" + formatTime((total - shown).coerceAtLeast(0)), color = Muted, fontSize = 14.sp)
            }
            Spacer(Modifier.height(14.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                ControlButton("⟲ 10") { onInput(); player.seekBack() }
                ControlButton(if (playing) "❚❚  Pause" else "▶  Play", Modifier.focusRequester(playFocus), primary = true) {
                    onInput(); if (player.isPlaying) player.pause() else player.play()
                }
                ControlButton("30 ⟳") { onInput(); player.seekForward() }
                Spacer(Modifier.weight(1f))
                onMarkers?.let { ControlButton("⏭  Intro & credits") { it() } }
                ControlButton("CC  Subtitles" + if (hasOnline) " •" else "") { onMenu("subs") }
                ControlButton("♪  Audio") { onMenu("audio") }
                ControlButton("Aa  Style") { onMenu("style") }
            }
        }
    }
}

@Composable
private fun ControlButton(text: String, modifier: Modifier = Modifier, primary: Boolean = false, onClick: () -> Unit) {
    if (primary) PrimaryButton(onClick = onClick, modifier = modifier) { Text(text) }
    else SecondaryButton(onClick = onClick, modifier = modifier) { Text(text) }
}

// ---------------------------------------------------------------- side menu: subtitles, audio, style

@OptIn(UnstableApi::class)
@Composable
internal fun PlayerMenu(
    app: AppState,
    target: PlayTarget,
    player: ExoPlayer,
    tab: String,
    tracksVersion: Int,
    online: SubtitleOption?,
    offsetMs: Int,
    onTab: (String) -> Unit,
    onOff: () -> Unit,
    onEmbedded: (TrackRef) -> Unit,
    onOnline: (SubtitleOption, List<SubtitleOption>) -> Unit,
    onOffset: (Int) -> Unit,
    onAudio: (TrackRef) -> Unit,
    onStyle: () -> Unit,
    onClose: () -> Unit,
) {
    androidx.activity.compose.BackHandler(onBack = onClose)
    val first = remember(tab) { FocusRequester() }
    Column(
        Modifier.fillMaxHeight().width(500.dp)
            .background(Brush.horizontalGradient(listOf(Navy900.copy(alpha = 0.94f), Navy950.copy(alpha = 0.98f))))
            .padding(start = 28.dp, end = 28.dp, top = 28.dp)
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("subs" to "Subtitles", "audio" to "Audio", "style" to "Style").forEach { (k, label) ->
                TabButton(selected = tab == k, onClick = { onTab(k) },
                    modifier = if (tab == k) Modifier.focusRequester(first) else Modifier) { Text(label) }
            }
        }
        Spacer(Modifier.height(14.dp))
        when (tab) {
            "audio" -> AudioTab(player, tracksVersion, onAudio)
            "style" -> StyleTab(app.prefs, onStyle)
            else -> SubtitlesTab(app, target, player, tracksVersion, online, offsetMs, onOff, onEmbedded, onOnline, onOffset)
        }
    }
    InitialFocus(first, tab)
}

@OptIn(UnstableApi::class)
@Composable
private fun SubtitlesTab(
    app: AppState, target: PlayTarget, player: ExoPlayer, tracksVersion: Int,
    online: SubtitleOption?, offsetMs: Int,
    onOff: () -> Unit, onEmbedded: (TrackRef) -> Unit, onOnline: (SubtitleOption, List<SubtitleOption>) -> Unit, onOffset: (Int) -> Unit,
) {
    val lang = app.prefs.subtitleLanguage
    val results = rememberLoad(target) {
        app.api.subtitles(target.kind, target.id, listOfNotNull(lang.ifBlank { null }, "en").joinToString(","))
    }
    val text = remember(tracksVersion) { tracksOf(player.currentTracks, C.TRACK_TYPE_TEXT) }
    val disabled = player.trackSelectionParameters.disabledTrackTypes.contains(C.TRACK_TYPE_TEXT)
    val embedded = text.filter { it.format.id?.startsWith("online-") != true }
    val onlineActive = online != null

    // Sync is instant: subtitles are drawn by the app.
    var pendingOffset by remember(online?.id) { mutableIntStateOf(offsetMs) }
    LaunchedEffect(pendingOffset) { if (pendingOffset != offsetMs) onOffset(pendingOffset) }

    LazyColumn(contentPadding = PaddingValues(bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        if (online != null && onlineActive) {
            item { MenuHeader("Sync") }
            item {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    SecondaryButton(onClick = { pendingOffset -= 250 }) { Text("− 0.25 s") }
                    Text("%+.2f s".format(pendingOffset / 1000f), color = TextHi, fontSize = 18.sp,
                        modifier = Modifier.width(90.dp), textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                    SecondaryButton(onClick = { pendingOffset += 250 }) { Text("+ 0.25 s") }
                    if (pendingOffset != 0) SecondaryButton(onClick = { pendingOffset = 0 }) { Text("Reset") }
                }
            }
            item { Text("Subtitles too early? press +. Too late? press −.", color = Muted, fontSize = 12.sp) }
        }
        item { MenuRow("Off", null, selected = disabled && online == null) { onOff() } }
        if (embedded.isNotEmpty()) {
            item { MenuHeader("In the video file") }
            items(embedded) { t ->
                MenuRow(t.format.label ?: langName(t.format.language),
                    listOfNotNull(langName(t.format.language).takeIf { t.format.label != null },
                        if ((t.format.selectionFlags and C.SELECTION_FLAG_FORCED) != 0) "Forced" else null).joinToString(" · ").ifBlank { null },
                    selected = online == null && !disabled && t.selected) { onEmbedded(t) }
            }
        }
        when (val s = results.state) {
            is Load.Loading -> item { MenuHeader("Online"); Text("Searching subtitle sites…", color = Muted) }
            is Load.Err -> item { MenuHeader("Online"); Text(s.message, color = SoftRed) }
            is Load.Ok -> {
                val list = s.value.subtitles
                if (list.isEmpty()) item { MenuHeader("Online"); Text(s.value.message ?: "No subtitles found.", color = Muted) }
                list.groupBy { it.langName }.forEach { (name, subs) ->
                    item { MenuHeader("$name · ${subs.size}") }
                    items(subs.take(12), key = { it.id }) { o ->
                        MenuRow(
                            o.label.ifBlank { o.provider },
                            o.provider + (if (o.limited) "  ·  daily limit reached" else "") +
                                (if (o.score >= 0.5) "  ·  ★ matches your file" else ""),
                            selected = onlineActive && o.id == online?.id,
                        ) { onOnline(o, list) }
                    }
                }
            }
        }
    }
}

@OptIn(UnstableApi::class)
@Composable
private fun AudioTab(player: ExoPlayer, tracksVersion: Int, onAudio: (TrackRef) -> Unit) {
    val audio = remember(tracksVersion) { tracksOf(player.currentTracks, C.TRACK_TYPE_AUDIO) }
    LazyColumn(contentPadding = PaddingValues(bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        if (audio.isEmpty()) item { Text("No audio tracks yet.", color = Muted) }
        items(audio) { t ->
            val f = t.format
            MenuRow(
                langName(f.language) + if (isCommentary(f)) "  ·  Commentary" else "",
                listOfNotNull(f.label?.takeIf { it.isNotBlank() }, codecName(f).ifBlank { null }, channels(f.channelCount).ifBlank { null })
                    .distinct().joinToString(" · "),
                selected = t.selected,
            ) { onAudio(t) }
        }
    }
}

@Composable
private fun StyleTab(prefs: Prefs, onStyle: () -> Unit) {
    var size by remember { mutableIntStateOf(prefs.subSize) }
    var bg by remember { mutableIntStateOf(prefs.subBackground) }
    var color by remember { mutableIntStateOf(prefs.subColor) }
    var raised by remember { mutableIntStateOf(prefs.subRaised) }
    @Composable
    fun Choice(title: String, options: List<String>, value: Int, set: (Int) -> Unit) {
        MenuHeader(title)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            options.forEachIndexed { i, o -> TabButton(selected = value == i, onClick = { set(i); onStyle() }) { Text(o) } }
        }
    }
    Column {
        Choice("Size", listOf("Small", "Medium", "Large", "Huge"), size) { size = it; prefs.subSize = it }
        Choice("Background", listOf("Outline", "Shadow", "Box"), bg) { bg = it; prefs.subBackground = it }
        Choice("Colour", listOf("White", "Yellow"), color) { color = it; prefs.subColor = it }
        Choice("Position", listOf("Bottom", "Raised"), raised) { raised = it; prefs.subRaised = it }
        Spacer(Modifier.height(16.dp))
        Text("Saved for all videos.", color = Muted, fontSize = 12.sp)
    }
}

@Composable
private fun MenuHeader(text: String) {
    Text(text.uppercase(), color = Accent, fontSize = 12.sp, letterSpacing = 1.5.sp,
        modifier = Modifier.padding(top = 14.dp, bottom = 6.dp, start = 4.dp))
}

@Composable
private fun MenuRow(title: String, subtitle: String?, selected: Boolean, onClick: () -> Unit) {
    ListItem(
        selected = selected,
        onClick = onClick,
        colors = listItemColors(),
        border = listItemBorder(),
        shape = ListItemDefaults.shape(ListShape),
        leadingContent = {
            Box(Modifier.size(20.dp), contentAlignment = Alignment.Center) {
                if (selected) Text("✓", color = Accent, fontWeight = FontWeight.Bold)
            }
        },
        headlineContent = { Text(title, maxLines = 1, overflow = TextOverflow.Ellipsis) },
        supportingContent = subtitle?.let { { Text(it, maxLines = 1, fontSize = 12.sp, overflow = TextOverflow.Ellipsis) } },
    )
}


// ---------------------------------------------------------------- up next

/** "Up next" card in the bottom right during the credits, with a 10-second countdown. */
@Composable
internal fun UpNext(
    next: com.streaminc.tv.data.NextEpisode,
    autoplay: Boolean,
    modifier: Modifier = Modifier,
    onPlay: () -> Unit,
    onCancel: () -> Unit,
) {
    val play = remember { FocusRequester() }
    val cancel = remember { FocusRequester() }
    var left by remember { mutableIntStateOf(10) }
    androidx.activity.compose.BackHandler(onBack = onCancel)
    LaunchedEffect(next.id) {
        if (!autoplay || !next.aired) return@LaunchedEffect
        while (left > 0) { delay(1000); left-- }
        onPlay()
    }
    Row(
        modifier.padding(end = 48.dp, bottom = 48.dp).width(560.dp)
            .background(Navy900.copy(alpha = 0.95f), RoundedCornerShape(16.dp)).padding(16.dp),
        horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.width(200.dp).height(112.dp).background(Navy800, RoundedCornerShape(10.dp))) {
            coil.compose.AsyncImage(next.still ?: next.fanart, null,
                contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                modifier = Modifier.fillMaxSize().background(Navy800, RoundedCornerShape(10.dp)))
        }
        Column(Modifier.weight(1f)) {
            Text("Up next", color = Accent, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            Text("S%02dE%02d · %s".format(next.seasonNumber, next.episodeNumber, next.title), color = TextHi,
                fontSize = 16.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(
                when {
                    !next.aired -> "Not aired yet${next.airDate?.let { " ($it)" } ?: ""}"
                    next.hasFile -> if (autoplay) "Playing in $left s" else "Ready"
                    next.downloading -> if (autoplay) "Downloading · opens in $left s" else "Downloading…"
                    else -> if (autoplay) "Not downloaded yet · fetching in $left s" else "Not downloaded yet"
                },
                color = Muted, fontSize = 12.sp,
            )
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                if (next.aired) PrimaryButton(onClick = onPlay, modifier = Modifier.focusRequester(play)) { Text("▶  Play now") }
                SecondaryButton(onClick = onCancel, modifier = Modifier.focusRequester(cancel)) { Text(if (next.aired) "Cancel" else "OK") }
            }
        }
    }
    InitialFocus(if (next.aired) play else cancel)
}


// ---------------------------------------------------------------- skip intro

/** How long "Skip intro" / "Skip recap" stays on screen when nobody presses it. */
internal const val SKIP_BUTTON_MS = 2_000L

@Composable
internal fun SkipIntroButton(modifier: Modifier, lifted: Boolean, label: String = "Skip intro", onSkip: () -> Unit) {
    // Not focusable on purpose: OK on the remote skips (handled with the other remote keys), arrows still seek.
    Row(
        modifier.padding(end = 48.dp, bottom = if (lifted) 190.dp else 56.dp)
            .background(Color.White.copy(alpha = 0.92f), RoundedCornerShape(10.dp))
            .padding(horizontal = 20.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text("⏭  $label", color = Navy950, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.width(12.dp))
        Box(Modifier.border(1.5.dp, Navy950.copy(alpha = 0.6f), RoundedCornerShape(5.dp)).padding(horizontal = 6.dp, vertical = 1.dp)) {
            Text("OK", color = Navy950.copy(alpha = 0.7f), fontSize = 12.sp, fontWeight = FontWeight.Bold)
        }
    }
}

/**
 * Set where the intro and the credits are, once, for the whole series: pause at the right moment, then press
 * "Intro starts here" / "Intro ends here" / "Credits start here". Stored on the bridge (all TVs share it).
 */
@Composable
internal fun MarkersPanel(
    player: Player,
    segs: com.streaminc.tv.data.Segments?,
    modifier: Modifier = Modifier,
    onSave: (Map<String, Long?>) -> Unit,
    onRedetect: (() -> Unit)? = null,
    onClose: () -> Unit,
) {
    androidx.activity.compose.BackHandler(onBack = onClose)
    val first = remember { FocusRequester() }
    var pos by remember { mutableLongStateOf(player.currentPosition) }
    LaunchedEffect(Unit) { while (true) { pos = player.currentPosition; delay(250) } }
    val dur = player.duration.takeIf { it != C.TIME_UNSET && it > 0 }
    val m = segs?.markers ?: com.streaminc.tv.data.Markers()
    val intro = segs?.intro
    Column(
        modifier.fillMaxHeight().width(500.dp)
            .onPreviewKeyEvent { e ->
                if (e.type != KeyEventType.KeyDown) return@onPreviewKeyEvent false
                when (e.key) {
                    Key.DirectionLeft -> { player.seekTo((player.currentPosition - 5_000).coerceAtLeast(0)); true }
                    Key.DirectionRight -> { player.seekTo(player.currentPosition + 5_000); true }
                    else -> false
                }
            }
            .background(Brush.horizontalGradient(listOf(Navy900.copy(alpha = 0.94f), Navy950.copy(alpha = 0.98f))))
            .padding(28.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text("Intro & credits", color = TextHi, fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
        Text(
            when (intro?.source) {
                "chapters" -> "Intro found in the file's chapters: ${formatTime(intro.startMs)} – ${formatTime(intro.endMs)}."
                "series" -> "Intro for this series: ${formatTime(intro.startMs)} – ${formatTime(intro.endMs)}."
                "auto" -> "Intro found automatically (same sound in other episodes): " +
                    "${formatTime(intro.startMs)} – ${formatTime(intro.endMs)}."
                else -> "No intro known yet. Pause where it starts and ends, and mark it below: it then applies to every episode."
            },
            color = Muted, fontSize = 13.sp,
        )
        Text(
            when {
                segs?.creditsSource == "chapters" -> "Credits from the file's chapters at ${formatTime(segs.creditsMs ?: 0)}."
                segs?.creditsSource == "auto" -> "Credits found automatically at ${formatTime(segs.creditsMs ?: 0)}."
                m.creditsBeforeEndMs != null -> "Credits: the last ${formatTime(m.creditsBeforeEndMs!!)} of each episode."
                else -> "Credits: not marked (Up next shows 30 s before the end)."
            },
            color = Muted, fontSize = 13.sp,
        )
        Spacer(Modifier.height(6.dp))
        Text("Now at ${formatTime(pos)}", color = Accent, fontSize = 14.sp)
        MenuRow("Intro starts here  (${formatTime(pos)})", Modifier.focusRequester(first)) {
            onSave(mapOf("introStartMs" to pos) + (m.introEndMs?.takeIf { it <= pos }?.let { mapOf("introEndMs" to null) } ?: emptyMap()))
        }
        MenuRow("Intro ends here  (${formatTime(pos)})") {
            onSave(mapOf("introEndMs" to pos) + (if ((m.introStartMs ?: 0) >= pos) mapOf("introStartMs" to 0L) else emptyMap()))
        }
        if (dur != null) MenuRow("Credits start here  (${formatTime(pos)})") { onSave(mapOf("creditsBeforeEndMs" to (dur - pos).coerceAtLeast(0))) }
        if (m.introStartMs != null || m.introEndMs != null) MenuRow("Forget the intro marker") { onSave(mapOf("introStartMs" to null, "introEndMs" to null)) }
        if (m.creditsBeforeEndMs != null) MenuRow("Forget the credits marker") { onSave(mapOf("creditsBeforeEndMs" to null)) }
        onRedetect?.let { MenuRow("Detect this season again (runs in the background)") { it() } }
        MenuRow("Close") { onClose() }
        Spacer(Modifier.height(6.dp))
        Text("◀ / ▶ move the video 5 s back / forward, so you can find the exact moment.", color = Muted, fontSize = 12.sp)
    }
    InitialFocus(first)
}

@Composable
private fun MenuRow(text: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    ListItem(
        selected = false, onClick = onClick, modifier = modifier,
        headlineContent = { Text(text, fontSize = 15.sp) },
        colors = ListItemDefaults.colors(
            containerColor = Color.Transparent, contentColor = TextBody,
            focusedContainerColor = Accent, focusedContentColor = Navy950,
        ),
    )
}


// ---------------------------------------------------------------- fast seeking preview

/** Holding ◀/▶ (or ⏩): bigger steps the longer you hold; key repeats arrive ~20 per second. */
internal fun holdStep(repeat: Int): Long = when {
    repeat < 15 -> 30_000L
    repeat < 40 -> 60_000L
    repeat < 80 -> 180_000L
    else -> 300_000L
}

/** Slim bar at the bottom while seeking with the controls hidden: "⏩ 1:23:45 / 1:58:02". */
@Composable
internal fun SeekPreview(player: Player, target: Long?, flashUntil: Long, visible: Boolean, modifier: Modifier = Modifier) {
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var pos by remember { mutableLongStateOf(player.currentPosition) }
    LaunchedEffect(target, flashUntil) {
        while (true) {
            now = System.currentTimeMillis(); pos = player.currentPosition
            if (target == null && now > flashUntil) break
            delay(100)
        }
    }
    if (!visible || (target == null && now > flashUntil)) return
    val dur = player.duration.takeIf { it != C.TIME_UNSET && it > 0 } ?: return
    val shown = target ?: pos
    val arrow = when {
        target == null -> ""
        target >= pos -> "⏩  "
        else -> "⏪  "
    }
    Column(
        modifier.padding(start = 64.dp, end = 64.dp, bottom = 36.dp).fillMaxWidth()
            .background(Navy950.copy(alpha = 0.78f), RoundedCornerShape(12.dp)).padding(horizontal = 18.dp, vertical = 12.dp),
    ) {
        Row(Modifier.fillMaxWidth()) {
            Text(arrow + formatTime(shown), color = TextHi, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.weight(1f))
            Text(formatTime(dur), color = Muted, fontSize = 14.sp)
        }
        Spacer(Modifier.height(8.dp))
        Box(Modifier.fillMaxWidth().height(6.dp).background(Color.White.copy(alpha = 0.18f), RoundedCornerShape(3.dp))) {
            Box(Modifier.fillMaxWidth((shown.toFloat() / dur).coerceIn(0f, 1f)).height(6.dp).background(Accent, RoundedCornerShape(3.dp)))
        }
        if (target != null) Text("Jumps when you stop", color = Muted, fontSize = 12.sp, modifier = Modifier.padding(top = 6.dp))
    }
}

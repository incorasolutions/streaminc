package com.streaminc.tablet

import android.content.Context
import android.content.Intent
import androidx.annotation.OptIn
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.MusicSong
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import androidx.media3.common.MediaItem as ExoItem

/**
 * The phone's music player (Music add-on): one queue that keeps playing while you browse, with the screen off and
 * from the lock screen / notification (through [MusicService]). Videos and Live TV pause it.
 */
@OptIn(UnstableApi::class)
class PhoneMusic(context: Context, private val api: Api) {
    private val context = context.applicationContext
    var queue by mutableStateOf<List<MusicSong>>(emptyList())
        private set
    var index by mutableIntStateOf(0)
        private set
    var playing by mutableStateOf(false)
        private set
    val current: MusicSong? get() = queue.getOrNull(index)

    internal var exo: ExoPlayer? = null
    internal var session: MediaSession? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    init { instance = this }

    private fun player(): ExoPlayer = exo ?: run {
        val ds = OkHttpDataSource.Factory(Api.http).setDefaultRequestProperties(mapOf("X-Api-Key" to api.apiKey))
        ExoPlayer.Builder(context, streamincRenderers(context, false))
            .setMediaSourceFactory(DefaultMediaSourceFactory(ds))
            .setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(), true)
            .setHandleAudioBecomingNoisy(true)   // headphones unplugged: pause
            .setWakeMode(C.WAKE_MODE_NETWORK)     // keep streaming with the screen off
            .build().also { p ->
                p.addListener(object : Player.Listener {
                    override fun onIsPlayingChanged(isPlaying: Boolean) { playing = isPlaying }
                    override fun onMediaItemTransition(item: ExoItem?, reason: Int) {
                        val previous = current
                        index = p.currentMediaItemIndex
                        if (reason == Player.MEDIA_ITEM_TRANSITION_REASON_AUTO && previous != null && previous.stream == null) {
                            scope.launch { runCatching { api.musicPlayed(previous.id) } }
                        }
                    }
                    override fun onPlaybackStateChanged(state: Int) {
                        if (state == Player.STATE_ENDED) current?.takeIf { it.stream == null }?.let { s -> scope.launch { runCatching { api.musicPlayed(s.id) } } }
                    }
                })
                session = MediaSession.Builder(context, p).setId("streaminc-tablet-music").build()
                exo = p
            }
    }

    private fun item(s: MusicSong): ExoItem = ExoItem.Builder()
        .setMediaId(s.id)
        .setUri(api.songUrl(s))
        .setMediaMetadata(MediaMetadata.Builder().setTitle(s.title).setArtist(s.artist).setAlbumTitle(s.album)
            .setArtworkUri(api.assetUrl(s.cover)?.let(android.net.Uri::parse)).build())
        .build()

    /** Play [songs] from [start]; [shuffle] mixes the order (the chosen song stays first). */
    fun play(songs: List<MusicSong>, start: Int = 0, shuffle: Boolean = false) {
        if (songs.isEmpty()) return
        val first = songs[start.coerceIn(0, songs.lastIndex)]
        val list = if (shuffle) listOf(first) + (songs - first).shuffled() else songs
        val at = if (shuffle) 0 else start.coerceIn(0, songs.lastIndex)
        queue = list
        index = at
        player().apply { setMediaItems(list.map(::item), at, 0); prepare(); play() }
        runCatching { context.startService(Intent(context, MusicService::class.java)) }
    }

    fun toggle() { exo?.let { if (it.isPlaying) it.pause() else it.play() } }
    fun pause() { exo?.pause() }
    fun next() { exo?.let { if (it.hasNextMediaItem()) it.seekToNextMediaItem() } }
    fun previous() { exo?.let { if (it.currentPosition > 4_000 || !it.hasPreviousMediaItem()) it.seekTo(0) else it.seekToPreviousMediaItem() } }
    fun seekTo(ms: Long) { exo?.seekTo(ms) }
    fun jumpTo(i: Int) { exo?.let { if (i in queue.indices) it.seekTo(i, 0) } }
    val position: Long get() = exo?.currentPosition ?: 0
    val duration: Long get() = exo?.duration?.takeIf { it > 0 } ?: ((current?.duration ?: 0) * 1000L)

    companion object {
        @Volatile internal var instance: PhoneMusic? = null
    }
}

/** Keeps music playing in the background and shows the media notification / lock-screen controls. */
@OptIn(UnstableApi::class)
class MusicService : MediaSessionService() {
    override fun onCreate() {
        super.onCreate()
        PhoneMusic.instance?.session?.let { addSession(it) }
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? = PhoneMusic.instance?.session

    override fun onTaskRemoved(rootIntent: Intent?) {
        // App swiped away: keep playing music that is playing, otherwise stop.
        val p = PhoneMusic.instance?.exo
        if (p == null || !p.playWhenReady || p.mediaItemCount == 0) stopSelf()
    }
}

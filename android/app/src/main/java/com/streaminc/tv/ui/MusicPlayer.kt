package com.streaminc.tv.ui

import android.content.Context
import androidx.annotation.OptIn
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.session.MediaSession
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.MusicSong
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import androidx.media3.common.MediaItem as ExoItem

/**
 * The app-wide music player (Music add-on): one queue that keeps playing while you browse the rest of the app.
 * Videos and Live TV pause it. Remote media keys (also HDMI-CEC) reach it through its media session.
 */
@OptIn(UnstableApi::class)
class MusicPlayer(private val context: Context, private val api: Api) {
    var queue by mutableStateOf<List<MusicSong>>(emptyList())
        private set
    var index by mutableIntStateOf(0)
        private set
    var playing by mutableStateOf(false)
        private set
    val current: MusicSong? get() = queue.getOrNull(index)

    private var exo: ExoPlayer? = null
    private var session: MediaSession? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val main = android.os.Handler(android.os.Looper.getMainLooper())

    /** The player may only be used on the main thread: callers can come from anywhere (e.g. after a network call). */
    private fun onMain(block: () -> Unit) {
        if (android.os.Looper.myLooper() == android.os.Looper.getMainLooper()) block() else main.post(block)
    }

    private fun player(): ExoPlayer = exo ?: run {
        val dataSource = OkHttpDataSource.Factory(Api.http).setDefaultRequestProperties(mapOf("X-Api-Key" to api.apiKey))
        ExoPlayer.Builder(context).setMediaSourceFactory(DefaultMediaSourceFactory(dataSource)).build().also { p ->
            p.addListener(object : Player.Listener {
                override fun onIsPlayingChanged(isPlaying: Boolean) { playing = isPlaying }
                override fun onMediaItemTransition(item: ExoItem?, reason: Int) {
                    val previous = current
                    index = p.currentMediaItemIndex
                    // A song that played to its end counts as a play on the music server ("Most played").
                    if (reason == Player.MEDIA_ITEM_TRANSITION_REASON_AUTO && previous != null && previous.stream == null) {
                        scope.launch { runCatching { api.musicPlayed(previous.id) } }
                    }
                }
                override fun onPlaybackStateChanged(state: Int) {
                    if (state == Player.STATE_ENDED) current?.takeIf { it.stream == null }?.let { s -> scope.launch { runCatching { api.musicPlayed(s.id) } } }
                }
            })
            session = MediaSession.Builder(context, p).setId("streaminc-music").build()
            exo = p
        }
    }

    private fun item(s: MusicSong): ExoItem = ExoItem.Builder()
        .setMediaId(s.id)
        .setUri(api.songUrl(s))
        .setMediaMetadata(MediaMetadata.Builder().setTitle(s.title).setArtist(s.artist).setAlbumTitle(s.album).build())
        .build()

    /** Play [songs] starting at [start]; [shuffle] mixes the order (the chosen song stays first). */
    fun play(songs: List<MusicSong>, start: Int = 0, shuffle: Boolean = false) {
        if (songs.isEmpty()) return
        val list = if (shuffle) {
            val first = songs[start.coerceIn(0, songs.lastIndex)]
            listOf(first) + (songs - first).shuffled()
        } else songs
        val at = if (shuffle) 0 else start.coerceIn(0, songs.lastIndex)
        queue = list
        index = at
        onMain {
            player().apply {
                setMediaItems(list.map(::item), at, 0)
                prepare()
                play()
            }
        }
    }

    fun toggle() = onMain { exo?.let { if (it.isPlaying) it.pause() else it.play() } }
    fun pause() = onMain { exo?.pause() }
    fun next() = onMain { exo?.let { if (it.hasNextMediaItem()) it.seekToNextMediaItem() } }
    fun previous() = onMain { exo?.let { if (it.currentPosition > 4_000 || !it.hasPreviousMediaItem()) it.seekTo(0) else it.seekToPreviousMediaItem() } }
    fun seekTo(ms: Long) = onMain { exo?.seekTo(ms) }
    fun jumpTo(i: Int) = onMain { exo?.let { if (i in queue.indices) it.seekTo(i, 0) } }
    private val onMainThread get() = android.os.Looper.myLooper() == android.os.Looper.getMainLooper()
    val position: Long get() = if (onMainThread) exo?.currentPosition ?: 0 else 0
    val duration: Long get() = (if (onMainThread) exo?.duration?.takeIf { it > 0 } else null) ?: ((current?.duration ?: 0) * 1000L)
}

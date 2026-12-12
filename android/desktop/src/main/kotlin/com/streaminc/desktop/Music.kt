package com.streaminc.desktop

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Lyrics
import com.streaminc.tv.data.MusicAlbum
import com.streaminc.tv.data.MusicSong
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import uk.co.caprica.vlcj.factory.MediaPlayerFactory
import uk.co.caprica.vlcj.player.base.MediaPlayer
import uk.co.caprica.vlcj.player.base.MediaPlayerEventAdapter

/**
 * The Windows music player (Music add-on): VLC without a picture, one queue that keeps playing while you browse.
 * Songs come through this PC's private relay (like videos), so the secure connection and the bridge key apply.
 */
class DesktopMusic(private val api: Api, private val url: (String) -> String) {
    var queue by mutableStateOf<List<MusicSong>>(emptyList())
        private set
    var index by mutableIntStateOf(0)
        private set
    var playing by mutableStateOf(false)
        private set
    val current: MusicSong? get() = queue.getOrNull(index)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val mp: MediaPlayer? by lazy {
        if (!vlcFound) null else runCatching {
            MediaPlayerFactory("--no-video").mediaPlayers().newMediaPlayer().also { p ->
                p.events().addMediaPlayerEventListener(object : MediaPlayerEventAdapter() {
                    override fun playing(mediaPlayer: MediaPlayer) { playing = true }
                    override fun paused(mediaPlayer: MediaPlayer) { playing = false }
                    override fun stopped(mediaPlayer: MediaPlayer) { playing = false }
                    override fun finished(mediaPlayer: MediaPlayer) {
                        playing = false
                        current?.takeIf { it.stream == null }?.let { s -> scope.launch { runCatching { api.musicPlayed(s.id) } } }
                        if (index < queue.lastIndex) mediaPlayer.submit { start(index + 1) }
                    }
                    override fun error(mediaPlayer: MediaPlayer) {
                        playing = false
                        if (index < queue.lastIndex) mediaPlayer.submit { start(index + 1) }   // skip a song that can't play
                    }
                })
            }
        }.getOrNull()
    }

    /** The relay address VLC plays for this song. */
    fun songUrl(s: MusicSong): String = s.stream?.takeIf { it.startsWith("http") } ?: url(s.stream ?: "/music/stream/${s.id}")

    private fun start(i: Int) {
        val p = mp ?: return
        if (i !in queue.indices) return
        index = i
        p.media().play(songUrl(queue[i]), ":network-caching=2000")
    }

    /** Play [songs] from [start]; [shuffle] mixes the order (the chosen song stays first). */
    fun play(songs: List<MusicSong>, start: Int = 0, shuffle: Boolean = false) {
        if (songs.isEmpty()) return
        val first = songs[start.coerceIn(0, songs.lastIndex)]
        queue = if (shuffle) listOf(first) + (songs - first).shuffled() else songs
        val at = if (shuffle) 0 else start.coerceIn(0, songs.lastIndex)
        index = at
        mp?.submit { start(at) } ?: run { index = at }
    }

    fun toggle() { mp?.let { p -> p.submit { if (p.status().isPlaying) p.controls().pause() else if (p.status().length() > 0) p.controls().play() else start(index) } } }
    fun pause() { mp?.let { p -> p.submit { if (p.status().isPlaying) p.controls().pause() } } }
    fun next() { mp?.submit { if (index < queue.lastIndex) start(index + 1) } }
    fun previous() { mp?.let { p -> p.submit { if (p.status().time() > 4_000 || index == 0) p.controls().setTime(0) else start(index - 1) } } }
    fun jumpTo(i: Int) { mp?.submit { start(i) } }
    fun seekTo(ms: Long) { mp?.submit { mp?.controls()?.setTime(ms) } }
    val position: Long get() = mp?.status()?.time()?.coerceAtLeast(0) ?: 0
    val duration: Long get() = mp?.status()?.length()?.takeIf { it > 0 } ?: ((current?.duration ?: 0) * 1000L)
    fun release() { runCatching { mp?.release() } }
}

private fun mmss(sec: Long) = "%d:%02d".format(sec / 60, sec % 60)

@Composable
fun Cover(app: DesktopState, cover: String?, modifier: Modifier, round: Boolean = false) {
    Box(modifier.clip(if (round) androidx.compose.foundation.shape.CircleShape else RoundedCornerShape(8.dp)).background(Navy800),
        contentAlignment = Alignment.Center) {
        Text("♪", color = Muted, fontSize = 22.sp)
        AsyncImage(app.api.assetUrl(cover), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
    }
}

@Composable
fun AlbumTile(app: DesktopState, cover: String?, title: String, subtitle: String, round: Boolean = false, onClick: () -> Unit) {
    Column(Modifier.width(160.dp).clickable(onClick = onClick)) {
        Cover(app, cover, Modifier.fillMaxWidth().aspectRatio(1f), round)
        Spacer(Modifier.height(4.dp))
        Text(title, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(subtitle, color = Muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun AlbumRow(app: DesktopState, title: String, albums: List<MusicAlbum>) {
    if (albums.isEmpty()) return
    Section(title) {
        LazyRow(contentPadding = PaddingValues(horizontal = 24.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            items(albums, key = { it.id }) { a ->
                AlbumTile(app, a.cover, a.name, listOfNotNull(a.artist.ifBlank { null }, a.year?.toString()).joinToString(" · ")) {
                    app.go(Route.MusicTracks(a.id, playlist = false))
                }
            }
        }
    }
}

@Composable
fun SongRow(app: DesktopState, s: MusicSong, number: String? = null, onClick: () -> Unit) {
    val now = app.music.current?.id == s.id
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 24.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (number != null) Text(number, color = Muted, fontSize = 13.sp, modifier = Modifier.width(32.dp))
        else { Cover(app, s.cover, Modifier.size(40.dp)); Spacer(Modifier.width(12.dp)) }
        Column(Modifier.weight(1f)) {
            Text((if (now) "▶ " else "") + s.title, color = if (now) Accent else TextHi, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(listOf(s.artist, s.album).filter { it.isNotBlank() }.joinToString(" · "), color = Muted, fontSize = 12.sp, maxLines = 1)
        }
        s.duration?.let { Text(mmss(it.toLong()), color = Muted, fontSize = 12.sp) }
    }
}

/** Music tab: search, playlists and album rows, Artists, Shuffle all. */
@Composable
fun MusicTab(app: DesktopState) {
    var q by remember { mutableStateOf("") }
    var query by remember { mutableStateOf("") }
    LaunchedEffect(q) { delay(450); query = q.trim() }
    val home = rememberLoad { app.api.musicHome() }
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    // aurral's Discover rows (only with the aurral API key): loaded in the background, the library rows don't wait.
    var disc by remember { mutableStateOf<com.streaminc.tv.data.MusicDiscover?>(null) }
    LaunchedEffect(app.features.musicRequests) {
        if (app.features.musicRequests) disc = runCatching { app.api.musicDiscover() }.getOrNull()
    }
    var note by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(note) { if (note != null) { delay(6_000); note = null } }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.padding(24.dp, 20.dp, 24.dp, 0.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Music", fontSize = 28.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            OutlinedTextField(q, { q = it }, placeholder = { Text("Songs, albums, artists") }, singleLine = true, modifier = Modifier.width(320.dp))
            Spacer(Modifier.width(10.dp))
            if (app.features.musicRequests) {
                OutlinedButton(onClick = { app.go(Route.MusicFind()) }) { Text("＋ Get new music") }
                Spacer(Modifier.width(10.dp))
            }
            OutlinedButton(onClick = { app.go(Route.MusicArtists) }) { Text("Artists") }
            Spacer(Modifier.width(10.dp))
            Button(onClick = { scope.launch { runCatching { app.api.musicRandom().songs }.getOrNull()?.let { app.music.play(it) } } }) { Text("Shuffle all") }
        }
        if (query.length >= 2) {
            val res = rememberLoad(query) { app.api.musicSearch(query) }
            LoadView(res) { r ->
                LazyColumn(Modifier.fillMaxSize()) {
                    // Not in your library? aurral can get it.
                    if (app.features.musicRequests) item {
                        OutlinedButton(onClick = { app.go(Route.MusicFind(query)) }, modifier = Modifier.padding(horizontal = 24.dp, vertical = 8.dp)) {
                            Text("＋ Get new music: \"$query\"")
                        }
                    }
                    if (r.artists.isNotEmpty()) item {
                        Section("Artists") {
                            LazyRow(contentPadding = PaddingValues(horizontal = 24.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                                items(r.artists, key = { it.id }) { a ->
                                    AlbumTile(app, a.cover, a.name, a.albumCount?.let { "$it albums" } ?: "") { app.go(Route.MusicArtist(a.id)) }
                                }
                            }
                        }
                    }
                    item { AlbumRow(app, "Albums", r.albums) }
                    if (r.songs.isNotEmpty()) item { Section("Songs") {} }
                    itemsIndexed(r.songs, key = { _, s -> "s-" + s.id }) { i, s -> SongRow(app, s) { app.music.play(r.songs, i) } }
                    if (r.artists.isEmpty() && r.albums.isEmpty() && r.songs.isEmpty())
                        item { Text("Nothing found for \"$query\".", color = Muted, modifier = Modifier.padding(24.dp)) }
                }
            }
        } else LoadView(home) { h ->
            val d = disc
            Box(Modifier.fillMaxSize()) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
                item { RequestedRow(app) }
                if (h.mixes.isNotEmpty()) item {
                    Section("Made for you") {
                        LazyRow(contentPadding = PaddingValues(horizontal = 24.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            items(h.mixes, key = { it.id }) { p ->
                                AlbumTile(app, p.cover, p.name, p.subtitle) { app.go(Route.MusicTracks(p.id, playlist = true)) }
                            }
                        }
                    }
                }
                if (d != null) item { DiscoverPlaylistRow(app, if (h.mixes.isEmpty()) "Made for you" else "More for you", d.madeForYou) }
                item { AlbumRow(app, "Recently added", h.newest) }
                if (d != null) {
                    item { DiscoverPlaylistRow(app, "Playlists", d.playlists) }
                    item { ReleaseRow(app, d.releases) { note = it } }
                    item { NewsRow(app, d.news) }
                    item { DiscoverArtistRow(app, "Recommended", d.recommended) }
                }
                item { AlbumRow(app, "Most played", h.frequent) }
                item { AlbumRow(app, "Recently played", h.recent) }
                if (d != null) {
                    item { DiscoverArtistRow(app, "Trending artists", d.trending) }
                    items(d.genres, key = { "g-" + it.title }) { g -> DiscoverArtistRow(app, g.title, g.artists) }
                }
                item { AlbumRow(app, "Random picks", h.random) }
                if (h.playlists.isNotEmpty()) item {
                    Section("Your playlists") {
                        LazyRow(contentPadding = PaddingValues(horizontal = 24.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            items(h.playlists, key = { it.id }) { p ->
                                AlbumTile(app, p.cover, p.name, p.songCount?.let { "$it songs" } ?: "") { app.go(Route.MusicTracks(p.id, playlist = true)) }
                            }
                        }
                    }
                }
            }
            NoteBar(note, Modifier.align(Alignment.BottomCenter))
            }
        }
    }
}

@Composable
fun MusicTracksScreen(app: DesktopState, id: String, playlist: Boolean) {
    val load = rememberLoad(id) { if (playlist) app.api.musicPlaylist(id) else app.api.musicAlbum(id) }
    LoadView(load) { t -> TracksPage(app, t, playlist) }
}

/** The songs of an album / playlist with Play and Shuffle; [info] and [extra] (e.g. Get playlist) under the buttons. */
@Composable
fun TracksPage(app: DesktopState, t: com.streaminc.tv.data.MusicTracks, playlist: Boolean, info: String? = null, extra: @Composable () -> Unit = {}) {
    Column(Modifier.fillMaxSize()) {
        TextButton(onClick = { app.back() }, modifier = Modifier.padding(8.dp)) { Text("‹ Back") }
        run {
            LazyColumn(Modifier.fillMaxSize()) {
                item {
                    Row(Modifier.padding(24.dp, 0.dp, 24.dp, 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Cover(app, t.cover, Modifier.size(180.dp))
                        Spacer(Modifier.width(20.dp))
                        Column {
                            Text(t.name, fontSize = 26.sp, fontWeight = FontWeight.Bold)
                            if (t.artist.isNotBlank()) Text(t.artist, color = Accent,
                                modifier = Modifier.clickable(enabled = t.artistId != null) { t.artistId?.let { app.go(Route.MusicArtist(it)) } })
                            Text(listOfNotNull(t.year?.toString(), "${t.songs.size} songs",
                                mmss(t.songs.sumOf { (it.duration ?: 0).toLong() })).joinToString(" · "), color = Muted, fontSize = 13.sp)
                            Spacer(Modifier.height(12.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                Button(onClick = { app.music.play(t.songs) }, enabled = t.songs.isNotEmpty()) { Text("▶  Play") }
                                OutlinedButton(onClick = { app.music.play(t.songs, t.songs.indices.random(), shuffle = true) },
                                    enabled = t.songs.isNotEmpty()) { Text("Shuffle") }
                                extra()
                            }
                            info?.let { Text(it, color = Muted, fontSize = 13.sp, modifier = Modifier.padding(top = 6.dp)) }
                        }
                    }
                }
                itemsIndexed(t.songs, key = { i, s -> "$i-${s.id}" }) { i, s ->
                    SongRow(app, s, number = if (playlist) null else (s.track ?: (i + 1)).toString()) { app.music.play(t.songs, i) }
                }
            }
        }
    }
}

@Composable
fun MusicArtistScreen(app: DesktopState, id: String) {
    val load = rememberLoad(id) { app.api.musicArtist(id) }
    Column(Modifier.fillMaxSize()) {
        TextButton(onClick = { app.back() }, modifier = Modifier.padding(8.dp)) { Text("‹ Back") }
        LoadView(load) { a ->
            Column {
                Text(a.name, fontSize = 28.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(horizontal = 24.dp))
                AlbumRow(app, "Albums", a.albums)
            }
        }
    }
}

@Composable
fun MusicArtistsScreen(app: DesktopState) {
    val load = rememberLoad { app.api.musicArtists() }
    Column(Modifier.fillMaxSize()) {
        TextButton(onClick = { app.back() }, modifier = Modifier.padding(8.dp)) { Text("‹ Back") }
        LoadView(load) { r ->
            LazyColumn(Modifier.fillMaxSize()) {
                item { Text("Artists", fontSize = 28.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(24.dp, 0.dp, 24.dp, 8.dp)) }
                items(r.artists, key = { it.id }) { a ->
                    Row(Modifier.fillMaxWidth().clickable { app.go(Route.MusicArtist(a.id)) }.padding(24.dp, 6.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Cover(app, a.cover, Modifier.size(40.dp))
                        Spacer(Modifier.width(12.dp))
                        Text(a.name, modifier = Modifier.weight(1f))
                        a.albumCount?.let { Text("$it albums", color = Muted, fontSize = 12.sp) }
                    }
                }
            }
        }
    }
}

/** Index of the synced lyric line being sung at [posMs] (-1: none / not synced). */
fun lyricIndex(lyrics: Lyrics, posMs: Long): Int =
    if (!lyrics.synced) -1 else lyrics.lines.indexOfLast { (it.start ?: Long.MAX_VALUE) <= posMs }

/** The bar at the bottom while music is queued: play/pause, next, seek; click the song for Now playing. */
@Composable
fun MiniPlayer(app: DesktopState) {
    val m = app.music
    val s = m.current ?: return
    var pos by remember { mutableLongStateOf(0L) }
    var dur by remember { mutableLongStateOf(0L) }
    LaunchedEffect(s.id) { while (true) { pos = m.position; dur = m.duration; delay(500) } }
    Row(Modifier.fillMaxWidth().background(Navy800).padding(12.dp, 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Row(Modifier.widthIn(max = 360.dp).clickable { app.go(Route.NowPlaying) }, verticalAlignment = Alignment.CenterVertically) {
            Cover(app, s.cover, Modifier.size(44.dp))
            Spacer(Modifier.width(10.dp))
            Column {
                Text(s.title, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 14.sp)
                Text(s.artist, color = Muted, maxLines = 1, fontSize = 12.sp)
            }
        }
        TextButton(onClick = { m.previous() }) { Text("⏮", fontSize = 18.sp) }
        TextButton(onClick = { m.toggle() }) { Text(if (m.playing) "❚❚" else "▶", fontSize = 18.sp) }
        TextButton(onClick = { m.next() }) { Text("⏭", fontSize = 18.sp) }
        Text(mmss(pos / 1000), color = Muted, fontSize = 12.sp)
        Slider(value = if (dur > 0) pos.toFloat() / dur else 0f, onValueChange = { m.seekTo((it * dur).toLong()) },
            modifier = Modifier.weight(1f).padding(horizontal = 8.dp))
        Text(mmss(dur / 1000), color = Muted, fontSize = 12.sp)
    }
}

@Composable
fun NowPlayingScreen(app: DesktopState) {
    val m = app.music
    val s = m.current
    var pos by remember { mutableLongStateOf(0L) }
    LaunchedEffect(Unit) { while (true) { pos = m.position; delay(300) } }
    Column(Modifier.fillMaxSize()) {
        TextButton(onClick = { app.back() }, modifier = Modifier.padding(8.dp)) { Text("‹ Back") }
        if (s == null) { Text("Nothing playing", color = Muted, modifier = Modifier.padding(24.dp)); return }
        val lyrics = rememberLoad(s.id) { runCatching { app.api.musicLyrics(s) }.getOrDefault(Lyrics()) }
        Row(Modifier.fillMaxSize().padding(24.dp)) {
            Column(Modifier.width(380.dp)) {
                Cover(app, s.cover, Modifier.fillMaxWidth().aspectRatio(1f))
                Spacer(Modifier.height(14.dp))
                Text(s.title, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Text(listOf(s.artist, s.album).filter { it.isNotBlank() }.joinToString(" · "), color = Muted)
                Spacer(Modifier.height(14.dp))
                Text("Up next", fontWeight = FontWeight.SemiBold)
                LazyColumn(Modifier.fillMaxHeight()) {
                    itemsIndexed(m.queue, key = { i, q -> "$i-${q.id}" }) { i, q ->
                        Text((if (i == m.index) "▶ " else "") + q.title + " · " + q.artist, color = if (i == m.index) Accent else TextHi,
                            fontSize = 13.sp, maxLines = 1, modifier = Modifier.fillMaxWidth().clickable { m.jumpTo(i) }.padding(vertical = 4.dp))
                    }
                }
            }
            Spacer(Modifier.width(32.dp))
            Box(Modifier.weight(1f).fillMaxHeight()) {
                val l = (lyrics.first as? Load.Ok)?.value
                when {
                    l == null -> Text("Loading lyrics…", color = Muted)
                    l.lines.isEmpty() -> Text("No lyrics for this song.", color = Muted)
                    else -> {
                        val at = lyricIndex(l, pos)
                        val st = rememberLazyListState()
                        LaunchedEffect(at) { if (at >= 0) st.animateScrollToItem((at - 4).coerceAtLeast(0)) }
                        LazyColumn(state = st) {
                            itemsIndexed(l.lines) { i, line ->
                                Text(line.text.ifBlank { "♪" }, fontSize = if (i == at) 24.sp else 19.sp,
                                    color = if (i == at) TextHi else if (l.synced) Muted else TextHi,
                                    fontWeight = if (i == at) FontWeight.Bold else FontWeight.Normal, modifier = Modifier.padding(vertical = 5.dp))
                            }
                        }
                    }
                }
            }
        }
    }
}

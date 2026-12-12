package com.streaminc.tablet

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
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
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
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.streaminc.tv.data.Lyrics
import com.streaminc.tv.data.MusicAlbum
import com.streaminc.tv.data.MusicSong
import com.streaminc.tv.data.MusicTracks
import kotlinx.coroutines.delay

private fun mmss(sec: Long) = "%d:%02d".format(sec / 60, sec % 60)

@Composable
fun Cover(app: PhoneState, cover: String?, modifier: Modifier, round: Boolean = false) {
    Box(modifier.clip(if (round) androidx.compose.foundation.shape.CircleShape else RoundedCornerShape(8.dp)).background(Navy800),
        contentAlignment = Alignment.Center) {
        Text("♪", color = Muted, fontSize = 22.sp)
        AsyncImage(app.api.assetUrl(cover), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
    }
}

@Composable
fun AlbumTile(app: PhoneState, cover: String?, title: String, subtitle: String, round: Boolean = false, onClick: () -> Unit) {
    Column(Modifier.width(170.dp).clickable(onClick = onClick)) {
        Cover(app, cover, Modifier.fillMaxWidth().aspectRatio(1f), round)
        Spacer(Modifier.height(4.dp))
        Text(title, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(subtitle, color = Muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun AlbumRow(app: PhoneState, title: String, albums: List<MusicAlbum>) {
    if (albums.isEmpty()) return
    Section(title) {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(albums, key = { it.id }) { a ->
                AlbumTile(app, a.cover, a.name, listOfNotNull(a.artist.ifBlank { null }, a.year?.toString()).joinToString(" · ")) {
                    app.nav.navigate("music-album/${a.id}")
                }
            }
        }
    }
}

@Composable
fun SongRow(app: PhoneState, s: MusicSong, number: String? = null, onClick: () -> Unit) {
    val now = app.music.current?.id == s.id
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (number != null) Text(number, color = Muted, fontSize = 13.sp, modifier = Modifier.width(28.dp))
        else { Cover(app, s.cover, Modifier.size(42.dp)); Spacer(Modifier.width(10.dp)) }
        Column(Modifier.weight(1f)) {
            Text((if (now) "▶ " else "") + s.title, color = if (now) Accent else TextHi, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(listOf(s.artist, s.album).filter { it.isNotBlank() }.joinToString(" · ") + if (s.preview) " · preview" else "",
                color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        s.duration?.let { Text(mmss(it.toLong()), color = Muted, fontSize = 12.sp) }
    }
}

/** Music tab: search your library, playlists and album rows, Artists. */
@Composable
fun MusicTab(app: PhoneState) {
    var q by rememberSaveable { mutableStateOf("") }
    var query by remember { mutableStateOf("") }
    LaunchedEffect(q) { delay(450); query = q.trim() }
    val home = rememberLoad { app.api.musicHome() }
    // aurral's Discover rows (only with the aurral API key): loaded in the background, the library rows don't wait.
    var disc by remember { mutableStateOf<com.streaminc.tv.data.MusicDiscover?>(null) }
    LaunchedEffect(app.features.musicRequests) {
        if (app.features.musicRequests) disc = runCatching { app.api.musicDiscover() }.getOrNull()
    }
    var note by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(note) { if (note != null) { delay(6_000); note = null } }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.padding(16.dp, 12.dp, 16.dp, 0.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Music", fontSize = 24.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
            if (app.features.musicRequests) {
                OutlinedButton(onClick = { app.nav.navigate("music-find/_") }) { Text("＋ Get") }
                Spacer(Modifier.width(8.dp))
            }
            OutlinedButton(onClick = { app.nav.navigate("music-artists") }) { Text("Artists") }
            Spacer(Modifier.width(8.dp))
            Button(onClick = { app.musicShuffleAll() }) { Text("Shuffle") }
        }
        OutlinedTextField(q, { q = it }, placeholder = { Text("Songs, albums, artists") }, singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(16.dp, 8.dp))
        if (query.length >= 2) {
            val res = rememberLoad(query) { app.api.musicSearch(query) }
            LoadView(res) { r ->
                LazyColumn(Modifier.fillMaxSize()) {
                    // Not in your library? aurral can get it.
                    if (app.features.musicRequests) item {
                        OutlinedButton(onClick = { app.nav.navigate("music-find/" + android.net.Uri.encode(query)) },
                            modifier = Modifier.padding(horizontal = 16.dp)) { Text("＋ Get new music: \"$query\"") }
                    }
                    if (r.artists.isNotEmpty()) item {
                        Section("Artists") {
                            LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                items(r.artists, key = { it.id }) { a ->
                                    AlbumTile(app, a.cover, a.name, a.albumCount?.let { "$it albums" } ?: "") { app.nav.navigate("music-artist/${a.id}") }
                                }
                            }
                        }
                    }
                    item { AlbumRow(app, "Albums", r.albums) }
                    if (r.songs.isNotEmpty()) item { Section("Songs") {} }
                    itemsIndexed(r.songs, key = { _, s -> "s-" + s.id }) { i, s -> SongRow(app, s) { app.music.play(r.songs, i) } }
                    if (r.artists.isEmpty() && r.albums.isEmpty() && r.songs.isEmpty())
                        item { Text("Nothing found for \"$query\".", color = Muted, modifier = Modifier.padding(16.dp)) }
                }
            }
        } else LoadView(home) { h ->
            val d = disc
            Box(Modifier.fillMaxSize()) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
                item { RequestedRow(app) }
                if (h.mixes.isNotEmpty()) item {
                    Section("Made for you") {
                        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(h.mixes, key = { it.id }) { p ->
                                AlbumTile(app, p.cover, p.name, p.subtitle) { app.nav.navigate("music-playlist/${p.id}") }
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
                        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(h.playlists, key = { it.id }) { p ->
                                AlbumTile(app, p.cover, p.name, p.songCount?.let { "$it songs" } ?: "") { app.nav.navigate("music-playlist/${p.id}") }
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

/** An album or a playlist: play, shuffle, the songs. */
@Composable
fun MusicTracksScreen(app: PhoneState, id: String, playlist: Boolean) {
    val load = rememberLoad(id) { if (playlist) app.api.musicPlaylist(id) else app.api.musicAlbum(id) }
    LoadView(load) { t: MusicTracks -> TracksPage(app, t, playlist) }
}

/** The songs of an album / playlist with Play and Shuffle; [info] and [extra] (e.g. Get playlist) under the buttons. */
@Composable
fun TracksPage(app: PhoneState, t: MusicTracks, playlist: Boolean, info: String? = null, extra: @Composable () -> Unit = {}) {
    run {
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding()) {
            item {
                Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Cover(app, t.cover, Modifier.size(120.dp))
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(t.name, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, maxLines = 3)
                        if (t.artist.isNotBlank()) Text(t.artist, color = Accent,
                            modifier = Modifier.clickable(enabled = t.artistId != null) { app.nav.navigate("music-artist/${t.artistId}") })
                        Text(listOfNotNull(t.year?.toString(), "${t.songs.size} songs",
                            mmss(t.songs.sumOf { (it.duration ?: 0).toLong() })).joinToString(" · "), color = Muted, fontSize = 12.sp)
                    }
                }
                Row(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Button(onClick = { app.music.play(t.songs) }, enabled = t.songs.isNotEmpty()) { Text("▶  Play") }
                    OutlinedButton(onClick = { app.music.play(t.songs, (t.songs.indices).random(), shuffle = true) },
                        enabled = t.songs.isNotEmpty()) { Text("Shuffle") }
                    extra()
                }
                info?.let { Text(it, color = Muted, fontSize = 13.sp, modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp)) }
                Spacer(Modifier.height(8.dp))
            }
            itemsIndexed(t.songs, key = { i, s -> "$i-${s.id}" }) { i, s ->
                SongRow(app, s, number = if (playlist) null else (s.track ?: (i + 1)).toString()) { app.music.play(t.songs, i) }
            }
        }
    }
}

@Composable
fun MusicArtistScreen(app: PhoneState, id: String) {
    val load = rememberLoad(id) { app.api.musicArtist(id) }
    LoadView(load) { a ->
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = PaddingValues(bottom = 16.dp)) {
            item {
                Text(a.name, fontSize = 24.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(16.dp, 16.dp, 16.dp, 0.dp))
                Text("${a.albums.size} albums", color = Muted, modifier = Modifier.padding(horizontal = 16.dp))
            }
            items(a.albums, key = { it.id }) { al ->
                Row(Modifier.fillMaxWidth().clickable { app.nav.navigate("music-album/${al.id}") }.padding(16.dp, 8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Cover(app, al.cover, Modifier.size(64.dp))
                    Spacer(Modifier.width(12.dp))
                    Column {
                        Text(al.name, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(listOfNotNull(al.year?.toString(), al.songCount?.let { "$it songs" }).joinToString(" · "), color = Muted, fontSize = 12.sp)
                    }
                }
            }
        }
    }
}

@Composable
fun MusicArtistsScreen(app: PhoneState) {
    val load = rememberLoad { app.api.musicArtists() }
    LoadView(load) { r ->
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding()) {
            item { Text("Artists", fontSize = 24.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(16.dp)) }
            items(r.artists, key = { it.id }) { a ->
                Row(Modifier.fillMaxWidth().clickable { app.nav.navigate("music-artist/${a.id}") }.padding(16.dp, 8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Cover(app, a.cover, Modifier.size(44.dp))
                    Spacer(Modifier.width(12.dp))
                    Text(a.name, modifier = Modifier.weight(1f))
                    a.albumCount?.let { Text("$it", color = Muted, fontSize = 12.sp) }
                }
            }
        }
    }
}

/** The bar above the tabs while music is queued: tap for Now playing. */
@Composable
fun MiniPlayer(app: PhoneState) {
    val m = app.music
    val s = m.current ?: return
    Row(Modifier.fillMaxWidth().background(Navy800).clickable { app.nav.navigate("music-now") }.padding(10.dp, 6.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Cover(app, s.cover, Modifier.size(40.dp))
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            Text(s.title, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 14.sp)
            Text(s.artist, color = Muted, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 12.sp)
        }
        TextButton(onClick = { m.toggle() }) { Text(if (m.playing) "❚❚" else "▶", fontSize = 18.sp) }
        TextButton(onClick = { m.next() }) { Text("⏭", fontSize = 18.sp) }
    }
}

/** Index of the synced lyric line being sung at [posMs] (-1: none / not synced). */
fun lyricIndex(lyrics: Lyrics, posMs: Long): Int =
    if (!lyrics.synced) -1 else lyrics.lines.indexOfLast { (it.start ?: Long.MAX_VALUE) <= posMs }

@Composable
fun NowPlayingScreen(app: PhoneState) {
    val m = app.music
    val s = m.current
    if (s == null) { Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text("Nothing playing", color = Muted) }; return }
    var pos by remember { mutableLongStateOf(0L) }
    var dur by remember { mutableLongStateOf(0L) }
    var drag by remember { mutableStateOf<Float?>(null) }
    var showLyrics by rememberSaveable { mutableStateOf(true) }
    var showQueue by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(Unit) { while (true) { pos = m.position; dur = m.duration; delay(300) } }
    val lyrics = rememberLoad(s.id) { runCatching { app.api.musicLyrics(s) }.getOrDefault(Lyrics()) }

    Row(Modifier.fillMaxSize().statusBarsPadding().padding(24.dp)) {
    Column(Modifier.weight(1f).fillMaxHeight(), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
            Cover(app, s.cover, Modifier.fillMaxHeight(0.95f).aspectRatio(1f))
        }
        NowPlayingControls(app, s, pos, dur, drag, { drag = it }, showLyrics, showQueue,
            onLyrics = { showLyrics = true; showQueue = false }, onQueue = { showQueue = true; showLyrics = false })
    }
    Spacer(Modifier.width(32.dp))
    Box(Modifier.weight(1f).fillMaxHeight(), contentAlignment = Alignment.TopStart) {
            when {
                showQueue -> {
                    val st = rememberLazyListState(initialFirstVisibleItemIndex = m.index.coerceAtLeast(0))
                    LazyColumn(Modifier.fillMaxSize(), state = st) {
                        itemsIndexed(m.queue, key = { i, q -> "$i-${q.id}" }) { i, q -> SongRow(app, q) { m.jumpTo(i) } }
                    }
                }
                showLyrics -> LyricsView((lyrics.first as? Load.Ok)?.value, pos)
                else -> LyricsView((lyrics.first as? Load.Ok)?.value, pos)
            }
    }
    }
}

@Composable
private fun NowPlayingControls(app: PhoneState, s: MusicSong, pos: Long, dur: Long, drag: Float?, setDrag: (Float?) -> Unit,
                               showLyrics: Boolean, showQueue: Boolean, onLyrics: () -> Unit, onQueue: () -> Unit) {
    val m = app.music
    Spacer(Modifier.height(16.dp))
    Text(s.title, fontSize = 24.sp, fontWeight = FontWeight.SemiBold, maxLines = 2)
    Text(listOf(s.artist, s.album).filter { it.isNotBlank() }.joinToString(" · "), color = Muted, maxLines = 1,
        modifier = Modifier.clickable(enabled = s.albumId != null) { app.nav.navigate("music-album/${s.albumId}") })
    Slider(value = drag ?: if (dur > 0) pos.toFloat() / dur else 0f, onValueChange = { setDrag(it) },
        onValueChangeFinished = { drag?.let { m.seekTo((it * dur).toLong()) }; setDrag(null) })
    Row(Modifier.fillMaxWidth()) {
        Text(mmss(((drag?.let { it * dur }?.toLong()) ?: pos) / 1000), color = Muted, fontSize = 12.sp, modifier = Modifier.weight(1f))
        Text(mmss(dur / 1000), color = Muted, fontSize = 12.sp)
    }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(22.dp)) {
        TextButton(onClick = { m.previous() }) { Text("⏮", fontSize = 30.sp) }
        Button(onClick = { m.toggle() }) { Text(if (m.playing) "❚❚" else "▶", fontSize = 28.sp) }
        TextButton(onClick = { m.next() }) { Text("⏭", fontSize = 30.sp) }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedButton(onClick = onLyrics, enabled = !showLyrics) { Text("Lyrics") }
        OutlinedButton(onClick = onQueue, enabled = !showQueue) { Text("Up next (${m.queue.size})") }
    }
}

@Composable
private fun LyricsView(lyrics: Lyrics?, posMs: Long) {
    if (lyrics == null) { Text("Loading lyrics…", color = Muted); return }
    if (lyrics.lines.isEmpty()) { Text("No lyrics for this song.", color = Muted); return }
    val at = lyricIndex(lyrics, posMs)
    val st = rememberLazyListState()
    LaunchedEffect(at) { if (at >= 0) st.animateScrollToItem((at - 3).coerceAtLeast(0)) }
    LazyColumn(Modifier.fillMaxSize(), state = st) {
        itemsIndexed(lyrics.lines) { i, l ->
            Text(l.text.ifBlank { "♪" }, fontSize = if (i == at) 20.sp else 17.sp,
                color = if (i == at) TextHi else if (lyrics.synced) Muted else TextHi,
                fontWeight = if (i == at) FontWeight.SemiBold else FontWeight.Normal, modifier = Modifier.padding(vertical = 5.dp))
        }
    }
}


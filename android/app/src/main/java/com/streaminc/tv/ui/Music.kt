package com.streaminc.tv.ui

import androidx.compose.foundation.background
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Card
import androidx.tv.material3.CardDefaults
import androidx.tv.material3.ListItem
import androidx.tv.material3.ListItemDefaults
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.streaminc.tv.data.Lyrics
import com.streaminc.tv.data.MusicAlbum
import com.streaminc.tv.data.MusicArtist
import com.streaminc.tv.data.MusicPlaylist
import com.streaminc.tv.data.MusicSong
import com.streaminc.tv.data.MusicTracks
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private fun duration(sec: Int?): String = sec?.let { "%d:%02d".format(it / 60, it % 60) } ?: ""

// ---------------------------------------------------------------- tiles

@Composable
private fun CoverTile(app: AppState, cover: String?, title: String, subtitle: String, modifier: Modifier = Modifier,
                      round: Boolean = false, onClick: () -> Unit) {
    Column(Modifier.width(160.dp)) {
        Card(
            onClick = onClick,
            modifier = modifier.size(160.dp),
            shape = CardDefaults.shape(RoundedCornerShape(if (round) 80.dp else 10.dp)),
            scale = CardDefaults.scale(focusedScale = 1.07f),
            colors = CardDefaults.colors(containerColor = Navy800),
        ) {
            Box(Modifier.fillMaxSize().background(Brush.linearGradient(listOf(Navy700, Navy800))), contentAlignment = Alignment.Center) {
                val url = app.api.assetUrl(cover)
                if (url != null) AsyncImage(url, title, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                else Text(title.take(1).uppercase(), color = TextBody, fontSize = 42.sp, fontWeight = FontWeight.Bold)
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(title, color = TextHi, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (subtitle.isNotBlank()) Text(subtitle, color = Muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun AlbumRow(app: AppState, title: String, albums: List<MusicAlbum>, first: Modifier = Modifier) {
    if (albums.isEmpty()) return
    Column {
        Text(title, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            itemsIndexed(albums, key = { _, a -> a.id }) { i, a ->
                CoverTile(app, a.cover, a.name, listOfNotNull(a.artist.ifBlank { null }, a.year?.toString()).joinToString(" · "),
                    if (i == 0) first else Modifier) { app.nav.navigate("music/album/${a.id}") }
            }
        }
    }
}

// ---------------------------------------------------------------- music home

@Composable
fun MusicScreen(app: AppState) {
    val loaded = rememberLoad { app.api.musicHome() }
    val scope = rememberCoroutineScope()
    // aurral's Discover rows (only with the aurral API key): loaded in the background, the library rows don't wait.
    var disc by remember { mutableStateOf<com.streaminc.tv.data.MusicDiscover?>(null) }
    LaunchedEffect(app.musicRequestsEnabled) {
        if (app.musicRequestsEnabled) disc = runCatching { app.api.musicDiscover() }.getOrNull()
    }
    var note by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(note) { if (note != null) { delay(6_000); note = null } }
    AppFrame(app, "music") {
        LoadView(loaded) { home ->
            if (!home.enabled) { CenterText("Music isn't set up. On the bridge setup page, fill in \"Music\"."); return@LoadView }
            val first = remember { FocusRequester() }
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 200.dp)) {
                item {
                    Column(Modifier.padding(start = 64.dp, top = 36.dp)) {
                        Text("Music", fontSize = 34.sp, fontWeight = FontWeight.Bold, color = TextHi)
                        Spacer(Modifier.height(14.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            PrimaryButton(onClick = {
                                scope.launch { runCatching { app.api.musicRandom().songs }.getOrNull()?.let { app.music.play(it) ; app.nav.navigate("music/now") } }
                            }, modifier = Modifier.focusRequester(first)) { Text("⇄  Shuffle all") }
                            SecondaryButton(onClick = { app.nav.navigate("music/search") }) { Text("⌕  Search") }
                            SecondaryButton(onClick = { app.nav.navigate("music/artists") }) { Text("Artists") }
                            if (app.musicRequestsEnabled) SecondaryButton(onClick = { app.nav.navigate("music/find") }) { Text("＋  Get new music") }
                            if (app.music.current != null) SecondaryButton(onClick = { app.nav.navigate("music/now") }) {
                                Text("♪  Now playing")
                            }
                        }
                    }
                }
                item { RequestedRow(app) }
                val d = disc
                if (home.mixes.isNotEmpty()) item {
                    Column {
                        Text("Made for you", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
                            items(home.mixes, key = { it.id }) { p: MusicPlaylist ->
                                CoverTile(app, p.cover, p.name, p.subtitle) { app.nav.navigate("music/playlist/${p.id}") }
                            }
                        }
                    }
                }
                if (d != null) item { DiscoverPlaylistRow(app, if (home.mixes.isEmpty()) "Made for you" else "More for you", d.madeForYou) }
                item { AlbumRow(app, "Recently added", home.newest) }
                if (d != null) {
                    item { DiscoverPlaylistRow(app, "Playlists", d.playlists) }
                    item { ReleaseRow(app, d.releases) { note = it } }
                    item { NewsRow(app, d.news) { note = it } }
                    item { DiscoverArtistRow(app, "Recommended", d.recommended) }
                }
                item { AlbumRow(app, "Most played", home.frequent) }
                item { AlbumRow(app, "Recently played", home.recent) }
                if (d != null) {
                    item { DiscoverArtistRow(app, "Trending artists", d.trending) }
                    items(d.genres, key = { it.title }) { g -> DiscoverArtistRow(app, g.title, g.artists) }
                }
                item { AlbumRow(app, "Random picks", home.random) }
                if (home.playlists.isNotEmpty()) item {
                    Column {
                        Text("Your playlists", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
                            items(home.playlists, key = { it.id }) { p: MusicPlaylist ->
                                CoverTile(app, p.cover, p.name, p.songCount?.let { "$it songs" } ?: "") { app.nav.navigate("music/playlist/${p.id}") }
                            }
                        }
                    }
                }
            }
            InitialFocus(first)
            Box(Modifier.fillMaxSize().padding(bottom = 40.dp), contentAlignment = Alignment.BottomStart) { NoteBar(note) }
        }
    }
}

// ---------------------------------------------------------------- aurral Discover rows

@Composable
private fun RowTitle(title: String) =
    Text(title, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))

@Composable
private fun DiscoverPlaylistRow(app: AppState, title: String, list: List<com.streaminc.tv.data.DiscoverPlaylistCard>) {
    if (list.isEmpty()) return
    Column {
        RowTitle(title)
        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            items(list, key = { it.id }) { p ->
                CoverTile(app, p.cover, p.name, p.subtitle) { app.nav.navigate("music/discover/" + android.net.Uri.encode(p.id)) }
            }
        }
    }
}

@Composable
private fun DiscoverArtistRow(app: AppState, title: String, list: List<com.streaminc.tv.data.DiscoverArtist>) {
    val artists = list.filter { it.id != null }
    if (artists.isEmpty()) return
    Column {
        RowTitle(title)
        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            items(artists, key = { it.id!! }) { a ->
                CoverTile(app, a.image, a.name, a.subtitle, round = true) { app.nav.navigate("music/catalog/${a.id}") }
            }
        }
    }
}

/** "2026-11-19" → "Released 19 Nov" / "Out 5 Dec" (upcoming). */
internal fun releaseLabel(date: String, today: String = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date())): String {
    if (date.length < 10) return ""
    val pretty = runCatching {
        val d = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).parse(date.take(10))!!
        java.text.SimpleDateFormat("d MMM", java.util.Locale.getDefault()).format(d)
    }.getOrDefault(date.take(10))
    return if (date.take(10) <= today) "Released $pretty" else "Out $pretty"
}

@Composable
private fun ReleaseRow(app: AppState, list: List<com.streaminc.tv.data.CatalogAlbum>, onNote: (String) -> Unit) {
    if (list.isEmpty()) return
    val scope = rememberCoroutineScope()
    var asked by remember { mutableStateOf(setOf<String>()) }
    Column {
        RowTitle("Recent & upcoming releases  ·  OK = get")
        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            items(list, key = { it.foreignAlbumId }) { a ->
                val sub = when {
                    a.inLibrary -> "✓ ${a.artist}"
                    a.foreignAlbumId in asked -> "… Requested"
                    else -> listOf(a.artist, releaseLabel(a.releaseDate)).filter { it.isNotBlank() }.joinToString(" · ")
                }
                CoverTile(app, a.cover, a.title, sub) {
                    if (a.inLibrary) { onNote("Already in your library: ${a.title}"); return@CoverTile }
                    if (a.releaseDate.take(10) > java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date())) {
                        // Not out yet: following the artist gets it on release day.
                        a.foreignArtistId?.let { app.nav.navigate("music/catalog/$it") }
                        return@CoverTile
                    }
                    scope.launch { onNote(getAlbum(app, a)); asked = asked + a.foreignAlbumId }
                }
            }
        }
    }
}

@Composable
private fun NewsRow(app: AppState, list: List<com.streaminc.tv.data.DiscoverNews>, onNote: (String) -> Unit) {
    if (list.isEmpty()) return
    Column {
        RowTitle("Artist news")
        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            itemsIndexed(list, key = { i, n -> "$i-${n.title}" }) { _, n ->
                Card(
                    onClick = { onNote(n.description.ifBlank { n.title }.take(280)) },
                    modifier = Modifier.width(380.dp).height(96.dp),
                    shape = CardDefaults.shape(RoundedCornerShape(12.dp)),
                    scale = CardDefaults.scale(focusedScale = 1.04f),
                    colors = CardDefaults.colors(containerColor = Navy800),
                ) {
                    Row(Modifier.fillMaxSize().padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(76.dp).background(Navy700, RoundedCornerShape(8.dp)), contentAlignment = Alignment.Center) {
                            val url = app.api.assetUrl(n.image)
                            if (url != null) AsyncImage(url, null, contentScale = ContentScale.Crop,
                                modifier = Modifier.fillMaxSize().clip(RoundedCornerShape(8.dp)))
                            else Text("♪", color = TextBody, fontSize = 26.sp)
                        }
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(n.title, color = TextHi, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Spacer(Modifier.height(4.dp))
                            Text(listOf(n.source, newsAge(n.publishedAt)).filter { it.isNotBlank() }.joinToString(" · "),
                                color = Muted, fontSize = 12.sp, maxLines = 1)
                        }
                    }
                }
            }
        }
    }
}

/** "2026-11-22T10:00:00Z" → "3 hours ago". */
internal fun newsAge(iso: String, now: Long = System.currentTimeMillis()): String {
    val t = runCatching {
        java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", java.util.Locale.US)
            .apply { timeZone = java.util.TimeZone.getTimeZone("UTC") }.parse(iso.take(19))!!.time
    }.getOrNull() ?: return ""
    val min = ((now - t) / 60_000).coerceAtLeast(0)
    return when {
        min < 60 -> "${min.coerceAtLeast(1)} min ago"
        min < 48 * 60 -> "${min / 60} hour${if (min / 60 == 1L) "" else "s"} ago"
        else -> "${min / 1440} days ago"
    }
}

// ---------------------------------------------------------------- aurral playlist (Made for you / Playlists)

@Composable
fun DiscoverPlaylistScreen(app: AppState, id: String) {
    val loaded = rememberLoad(id) { app.api.musicDiscoverPlaylist(id) }
    val scope = rememberCoroutineScope()
    var note by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(note) { if (note != null) { delay(6_000); note = null } }
    LoadView(loaded) { p ->
        var saved by remember { mutableStateOf(p.saved) }
        val missing = p.total - p.owned
        val info = when {
            p.total == 0 -> "Empty playlist"
            missing == 0 -> "All ${p.total} songs are in your library"
            p.owned == 0 -> "${p.total} songs · not downloaded yet (30 s previews)"
            else -> "${p.owned} of ${p.total} songs in your library · others: 30 s previews"
        }
        Box(Modifier.fillMaxSize()) {
            TracksPage(app, MusicTracks(p.id, p.name, p.curator, cover = p.cover, songs = p.songs), info = info) {
                if (missing > 0) {
                    if (saved) Text("✓ Downloading in aurral", color = Accent, fontSize = 14.sp)
                    else SecondaryButton(onClick = {
                        scope.launch {
                            note = try {
                                app.api.musicGetPlaylist(p.id); saved = true
                                "Getting ${p.name}: aurral downloads the $missing missing songs"
                            } catch (e: Exception) { "Couldn't get it: ${e.message}" }
                        }
                    }) { Text("↓  Get playlist") }
                }
            }
            Box(Modifier.align(Alignment.BottomStart).padding(bottom = 40.dp)) { NoteBar(note) }
        }
    }
}

// ---------------------------------------------------------------- album / playlist

@Composable
fun MusicTracksScreen(app: AppState, id: String, playlist: Boolean) {
    val loaded = rememberLoad(id) { if (playlist) app.api.musicPlaylist(id) else app.api.musicAlbum(id) }
    LoadView(loaded) { t -> TracksPage(app, t) }
}

@Composable
internal fun TracksPage(app: AppState, t: MusicTracks, info: String? = null, extra: @Composable () -> Unit = {}) {
    val first = remember { FocusRequester() }
    Row(Modifier.fillMaxSize().padding(start = 64.dp, top = 48.dp, end = 48.dp)) {
        // aurral playlists have a third button (Get playlist): a wider side column, same cover.
        Column(Modifier.width(if (info != null) 480.dp else 320.dp)) {
            Box(Modifier.size(300.dp).background(Navy800, RoundedCornerShape(14.dp)), contentAlignment = Alignment.Center) {
                val url = app.api.assetUrl(t.cover?.replace("size=300", "size=600"))
                if (url != null) AsyncImage(url, t.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                else Text("♪", fontSize = 80.sp, color = TextBody)
            }
            Spacer(Modifier.height(16.dp))
            Text(t.name, fontSize = 24.sp, fontWeight = FontWeight.Bold, color = TextHi, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (t.artist.isNotBlank()) Text(t.artist + (t.year?.let { " · $it" } ?: ""), color = Muted, fontSize = 15.sp)
            Text(info ?: "${t.songs.size} songs · ${duration(t.songs.sumOf { it.duration ?: 0 })}", color = Muted, fontSize = 13.sp)
            Spacer(Modifier.height(16.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                PrimaryButton(onClick = { app.music.play(t.songs); app.nav.navigate("music/now") }, modifier = Modifier.focusRequester(first)) { Text("▶  Play") }
                SecondaryButton(onClick = { app.music.play(t.songs, 0, shuffle = true); app.nav.navigate("music/now") }) { Text("⇄  Shuffle") }
                extra()
            }
            t.artistId?.let { aid ->
                Spacer(Modifier.height(10.dp))
                SecondaryButton(onClick = { app.nav.navigate("music/artist/$aid") }) { Text("More by ${t.artist}") }
            }
        }
        Spacer(Modifier.width(40.dp))
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(bottom = 160.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            itemsIndexed(t.songs, key = { i, s -> "$i-${s.id}" }) { i, s ->
                val now = app.music.current?.id == s.id
                ListItem(
                    selected = now,
                    onClick = { app.music.play(t.songs, i); app.nav.navigate("music/now") },
                    leadingContent = { Text(if (now) "♪" else (s.track ?: (i + 1)).toString(), fontSize = 14.sp, modifier = Modifier.width(28.dp)) },
                    headlineContent = { Text(s.title, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 15.sp) },
                    supportingContent = {
                        val line = listOfNotNull(s.artist.takeIf { it.isNotBlank() && it != t.artist }, "preview".takeIf { s.preview })
                        if (line.isNotEmpty()) Text(line.joinToString(" · "), fontSize = 12.sp, maxLines = 1)
                    },
                    trailingContent = { Text(duration(s.duration), fontSize = 13.sp) },
                    colors = ListItemDefaults.colors(containerColor = Color.Transparent, contentColor = TextBody,
                        selectedContainerColor = Navy700.copy(alpha = 0.6f), selectedContentColor = Accent,
                        focusedContainerColor = Accent, focusedContentColor = Navy950),
                )
            }
        }
    }
    InitialFocus(first)
}

// ---------------------------------------------------------------- artists

@Composable
fun MusicArtistsScreen(app: AppState) {
    val loaded = rememberLoad { app.api.musicArtists() }
    AppFrame(app, "music") {
        LoadView(loaded) { list ->
            val first = remember { FocusRequester() }
            Column(Modifier.fillMaxSize()) {
                Text("Artists", fontSize = 28.sp, fontWeight = FontWeight.Bold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 36.dp, bottom = 8.dp))
                LazyVerticalGrid(GridCells.Adaptive(170.dp), contentPadding = PaddingValues(start = 64.dp, end = 64.dp, top = 12.dp, bottom = 160.dp),
                    horizontalArrangement = Arrangement.spacedBy(16.dp), verticalArrangement = Arrangement.spacedBy(20.dp)) {
                    items(list.artists, key = { it.id }) { a: MusicArtist ->
                        CoverTile(app, a.cover, a.name, a.albumCount?.let { "$it albums" } ?: "",
                            if (a == list.artists.first()) Modifier.focusRequester(first) else Modifier, round = true) {
                            app.nav.navigate("music/artist/${a.id}")
                        }
                    }
                }
            }
            InitialFocus(first)
        }
    }
}

@Composable
fun MusicArtistScreen(app: AppState, id: String) {
    val loaded = rememberLoad(id) { app.api.musicArtist(id) }
    LoadView(loaded) { a ->
        val first = remember { FocusRequester() }
        Column(Modifier.fillMaxSize()) {
            Text(a.name, fontSize = 32.sp, fontWeight = FontWeight.Bold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 40.dp))
            Text("${a.albums.size} albums", color = Muted, modifier = Modifier.padding(start = 64.dp, bottom = 8.dp))
            LazyVerticalGrid(GridCells.Adaptive(170.dp), contentPadding = PaddingValues(start = 64.dp, end = 64.dp, top = 12.dp, bottom = 160.dp),
                horizontalArrangement = Arrangement.spacedBy(16.dp), verticalArrangement = Arrangement.spacedBy(20.dp)) {
                items(a.albums, key = { it.id }) { al ->
                    CoverTile(app, al.cover, al.name, al.year?.toString() ?: "",
                        if (al == a.albums.first()) Modifier.focusRequester(first) else Modifier) { app.nav.navigate("music/album/${al.id}") }
                }
            }
        }
        InitialFocus(first)
    }
}

// ---------------------------------------------------------------- search

@Composable
fun MusicSearchScreen(app: AppState) {
    var query by remember { mutableStateOf("") }
    var results by remember { mutableStateOf<com.streaminc.tv.data.MusicSearch?>(null) }
    val field = remember { FocusRequester() }
    LaunchedEffect(query) {
        if (query.trim().length < 2) { results = null; return@LaunchedEffect }
        delay(400)
        results = runCatching { app.api.musicSearch(query.trim()) }.getOrNull()
    }
    AppFrame(app, "music") {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 200.dp)) {
            item {
                androidx.compose.material3.OutlinedTextField(
                    value = query, onValueChange = { query = it }, singleLine = true,
                    placeholder = { androidx.compose.material3.Text("Artist, album or song…") },
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    keyboardActions = KeyboardActions(onSearch = {}),
                    colors = textFieldColors(),
                    modifier = Modifier.padding(start = 64.dp, top = 36.dp).fillMaxWidth(0.55f).focusRequester(field).dpadLeaves(),
                )
            }
            val r = results
            if (r != null) {
                if (r.artists.isNotEmpty()) item {
                    Column {
                        Text("Artists", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
                            items(r.artists, key = { it.id }) { a -> CoverTile(app, a.cover, a.name, "", round = true) { app.nav.navigate("music/artist/${a.id}") } }
                        }
                    }
                }
                item { AlbumRow(app, "Albums", r.albums) }
                if (r.songs.isNotEmpty()) {
                    item { Text("Songs", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp, bottom = 8.dp)) }
                    itemsIndexed(r.songs, key = { i, s -> "s$i-${s.id}" }) { i, s: MusicSong ->
                        ListItem(
                            selected = false, onClick = { app.music.play(r.songs, i); app.nav.navigate("music/now") },
                            modifier = Modifier.padding(horizontal = 56.dp),
                            headlineContent = { Text(s.title, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                            supportingContent = { Text(listOf(s.artist, s.album).filter { it.isNotBlank() }.joinToString(" · "), fontSize = 12.sp, maxLines = 1) },
                            trailingContent = { Text(duration(s.duration), fontSize = 13.sp) },
                            colors = ListItemDefaults.colors(containerColor = Color.Transparent, contentColor = TextBody,
                                focusedContainerColor = Accent, focusedContentColor = Navy950),
                        )
                    }
                }
                if (r.artists.isEmpty() && r.albums.isEmpty() && r.songs.isEmpty()) item {
                    Text("Nothing found.", color = Muted, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                }
            }
        }
    }
    InitialFocus(field)
}

// ---------------------------------------------------------------- now playing

/** The lyric line playing at [posMs] (synced lyrics), or -1. */
internal fun currentLine(lyrics: Lyrics, posMs: Long): Int =
    if (!lyrics.synced) -1 else lyrics.lines.indexOfLast { (it.start ?: Long.MAX_VALUE) <= posMs }

@Composable
fun NowPlayingScreen(app: AppState) {
    val m = app.music
    val song = m.current
    if (song == null) { CenterText("Nothing is playing. Pick an album or press Shuffle all in Music."); return }
    var pos by remember { mutableLongStateOf(0L) }
    var dur by remember { mutableLongStateOf(0L) }
    LaunchedEffect(Unit) { while (true) { pos = m.position; dur = m.duration; delay(250) } }
    var lyrics by remember { mutableStateOf<Lyrics?>(null) }
    LaunchedEffect(song.id) { lyrics = null; lyrics = runCatching { app.api.musicLyrics(song) }.getOrNull() }
    val playFocus = remember { FocusRequester() }
    Box(Modifier.fillMaxSize()) {
        app.api.assetUrl(song.cover?.replace("size=300", "size=600"))?.let {
            AsyncImage(it, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize(), alpha = 0.18f)
        }
        Box(Modifier.fillMaxSize().background(Brush.horizontalGradient(listOf(Navy950.copy(alpha = 0.92f), Navy950.copy(alpha = 0.7f)))))
        Row(Modifier.fillMaxSize().padding(start = 64.dp, end = 48.dp, top = 56.dp, bottom = 56.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.width(330.dp)) {
                Box(Modifier.size(330.dp).background(Navy800, RoundedCornerShape(16.dp)), contentAlignment = Alignment.Center) {
                    val url = app.api.assetUrl(song.cover?.replace("size=300", "size=600"))
                    if (url != null) AsyncImage(url, song.album, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                    else Text("♪", fontSize = 120.sp, color = TextBody)
                }
            }
            Spacer(Modifier.width(44.dp))
            Column(Modifier.weight(1f).fillMaxHeight(), verticalArrangement = Arrangement.Center) {
                Text(song.title, fontSize = 34.sp, fontWeight = FontWeight.Bold, color = TextHi, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(song.artist, fontSize = 20.sp, color = Accent, maxLines = 1)
                Text(song.album, fontSize = 15.sp, color = Muted, maxLines = 1)
                Spacer(Modifier.height(22.dp))
                ProgressBar(if (dur > 0) pos.toFloat() / dur else 0f, Modifier.fillMaxWidth(0.9f))
                Row(Modifier.fillMaxWidth(0.9f).padding(top = 6.dp)) {
                    Text(formatTime(pos), color = Muted, fontSize = 13.sp)
                    Spacer(Modifier.weight(1f))
                    Text(formatTime(dur), color = Muted, fontSize = 13.sp)
                }
                Spacer(Modifier.height(16.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    SecondaryButton(onClick = { m.previous() }) { Text("⏮") }
                    PrimaryButton(onClick = { m.toggle() }, modifier = Modifier.focusRequester(playFocus)) { Text(if (m.playing) "❚❚  Pause" else "▶  Play") }
                    SecondaryButton(onClick = { m.next() }) { Text("⏭") }
                    SecondaryButton(onClick = { m.seekTo((m.position - 15_000).coerceAtLeast(0)) }) { Text("−15") }
                    SecondaryButton(onClick = { m.seekTo(m.position + 30_000) }) { Text("+30") }
                }
                Text("Song ${m.index + 1} of ${m.queue.size}" + (m.queue.getOrNull(m.index + 1)?.let { "  ·  Next: ${it.title}" } ?: ""),
                    color = Muted, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(22.dp))
                LyricsView(lyrics, pos)
            }
        }
    }
    InitialFocus(playFocus)
}

@Composable
private fun LyricsView(lyrics: Lyrics?, pos: Long) {
    val l = lyrics ?: return
    if (l.lines.isEmpty()) return
    val cur = currentLine(l, pos)
    val window = if (l.synced) l.lines.indices.filter { it in (cur - 2)..(cur + 4) }.ifEmpty { (0 until minOf(6, l.lines.size)).toList() }
    else (0 until minOf(8, l.lines.size)).toList()
    Column {
        window.forEach { i ->
            Text(l.lines[i].text.ifBlank { "♪" }, fontSize = if (i == cur) 22.sp else 17.sp,
                color = if (i == cur) TextHi else Muted, fontWeight = if (i == cur) FontWeight.SemiBold else FontWeight.Normal,
                maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Start, modifier = Modifier.padding(vertical = 2.dp))
        }
    }
}


// ---------------------------------------------------------------- requests (aurral): find, get, follow

@Composable
private fun RequestedRow(app: AppState) {
    if (!app.musicRequestsEnabled) return
    var items by remember { mutableStateOf<List<com.streaminc.tv.data.MusicRequestItem>>(emptyList()) }
    LaunchedEffect(Unit) {
        while (true) {
            kotlinx.coroutines.withTimeoutOrNull(8_000) { runCatching { app.api.musicRequests().requests }.getOrNull() }?.let { items = it }
            delay(30_000)
        }
    }
    if (items.isEmpty()) return
    Column {
        Text("Requested", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            items(items, key = { "${it.kind}:${it.id}" }) { r ->
                val badge = when (r.state) { "ready" -> "✓ "; "downloading" -> "↓ "; "following" -> "★ "; else -> "… " }
                CoverTile(app, r.cover, r.title.ifBlank { r.artist }, badge + r.status, round = r.kind == "artist") {
                    if (r.kind == "artist") app.nav.navigate("music/catalog/${r.id}")
                }
            }
        }
    }
}

/** "Get album": ask aurral for it; the answer says what happened. */
private suspend fun getAlbum(app: AppState, a: com.streaminc.tv.data.CatalogAlbum): String = try {
    val r = app.api.musicRequest(com.streaminc.tv.data.MusicRequestBody("album", a.foreignAlbumId, a.title, a.artist, a.cover,
        artistId = a.foreignArtistId ?: ""))
    when (r.state) {
        "already" -> "Already in your library: ${a.title}"
        "downloading" -> "Already downloading: ${a.title}"
        else -> "Requested ${a.title}: aurral is fetching it"
    }
} catch (e: Exception) { "Couldn't request: ${e.message}" }

@Composable
private fun CatalogAlbumGrid(app: AppState, albums: List<com.streaminc.tv.data.CatalogAlbum>, onNote: (String) -> Unit,
                             first: Modifier = Modifier) {
    val scope = rememberCoroutineScope()
    var asked by remember { mutableStateOf(setOf<String>()) }
    LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
        itemsIndexed(albums, key = { _, a -> a.foreignAlbumId }) { i, a ->
            val state = when {
                a.complete -> "✓ In your library"
                a.foreignAlbumId in asked -> "… Requested"
                a.tracksOnDisk > 0 -> "${a.tracksOnDisk}/${a.tracks} tracks · OK = get the rest"
                else -> listOfNotNull(a.year, a.type.ifBlank { null }).joinToString(" · ") + "  ·  OK = get"
            }
            CoverTile(app, a.cover, a.title, state, if (i == 0) first else Modifier) {
                if (a.complete) { onNote("Already in your library: ${a.title}"); return@CoverTile }
                scope.launch { onNote(getAlbum(app, a)); asked = asked + a.foreignAlbumId }
            }
        }
    }
}

@Composable
private fun NoteBar(note: String?) {
    note ?: return
    Box(Modifier.fillMaxWidth().padding(start = 64.dp, top = 8.dp)) {
        Text(note, color = Accent, fontSize = 15.sp,
            modifier = Modifier.background(Navy800.copy(alpha = 0.9f), RoundedCornerShape(10.dp)).padding(horizontal = 14.dp, vertical = 8.dp))
    }
}

@Composable
fun MusicFindScreen(app: AppState) {
    var query by remember { mutableStateOf("") }
    var results by remember { mutableStateOf<com.streaminc.tv.data.Catalog?>(null) }
    var note by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    val field = remember { FocusRequester() }
    LaunchedEffect(query) {
        if (query.trim().length < 2) { results = null; return@LaunchedEffect }
        delay(600)
        busy = true
        results = runCatching { app.api.musicCatalog(query.trim()) }.onFailure { note = it.message }.getOrNull()
        busy = false
    }
    LaunchedEffect(note) { if (note != null) { delay(5_000); note = null } }
    AppFrame(app, "music") {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 200.dp)) {
            item {
                Column(Modifier.padding(start = 64.dp, top = 36.dp)) {
                    Text("Get new music", fontSize = 28.sp, fontWeight = FontWeight.Bold, color = TextHi)
                    Text("Find any artist or album. OK on an album gets it (aurral downloads it); " +
                        "open an artist to follow them for new releases.", color = Muted, fontSize = 13.sp,
                        modifier = Modifier.fillMaxWidth(0.7f).padding(bottom = 10.dp))
                    androidx.compose.material3.OutlinedTextField(
                        value = query, onValueChange = { query = it }, singleLine = true,
                        placeholder = { androidx.compose.material3.Text("Artist or album…") },
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        colors = textFieldColors(),
                        modifier = Modifier.fillMaxWidth(0.55f).focusRequester(field).dpadLeaves(),
                    )
                }
            }
            item { NoteBar(note) }
            if (busy) item { Text("Searching…", color = Muted, modifier = Modifier.padding(start = 64.dp, top = 16.dp)) }
            val r = results
            if (r != null) {
                if (r.artists.isNotEmpty()) item {
                    Column {
                        Text("Artists", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
                            items(r.artists, key = { it.foreignArtistId }) { a ->
                                CoverTile(app, a.image, a.name, if (a.following) "★ Following" else "Open: albums & follow", round = true) {
                                    app.nav.navigate("music/catalog/${a.foreignArtistId}")
                                }
                            }
                        }
                    }
                }
                if (r.albums.isNotEmpty()) item {
                    Column {
                        Text("Albums", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                        CatalogAlbumGrid(app, r.albums, onNote = { note = it })
                    }
                }
                if (r.artists.isEmpty() && r.albums.isEmpty()) item {
                    Text("Nothing found.", color = Muted, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                }
            }
        }
    }
    InitialFocus(field)
}

@Composable
fun CatalogArtistScreen(app: AppState, foreignArtistId: String) {
    val loaded = rememberLoad(foreignArtistId) { app.api.musicCatalogArtist(foreignArtistId) }
    var note by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(note) { if (note != null) { delay(5_000); note = null } }
    val scope = rememberCoroutineScope()
    LoadView(loaded) { page ->
        var following by remember { mutableStateOf(page.artist.following) }
        val first = remember { FocusRequester() }
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 200.dp)) {
            item {
                Row(Modifier.padding(start = 64.dp, top = 40.dp, end = 64.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(150.dp).background(Navy800, RoundedCornerShape(75.dp)), contentAlignment = Alignment.Center) {
                        val url = app.api.assetUrl(page.artist.image)
                        if (url != null) AsyncImage(url, page.artist.name, contentScale = ContentScale.Crop,
                            modifier = Modifier.fillMaxSize().clip(androidx.compose.foundation.shape.CircleShape))
                        else Text(page.artist.name.take(1), fontSize = 54.sp, color = TextBody)
                    }
                    Spacer(Modifier.width(28.dp))
                    Column(Modifier.weight(1f)) {
                        Text(page.artist.name, fontSize = 32.sp, fontWeight = FontWeight.Bold, color = TextHi)
                        if (page.artist.overview.isNotBlank()) Text(page.artist.overview, color = TextBody, fontSize = 13.sp, maxLines = 3,
                            overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(0.8f))
                        Spacer(Modifier.height(12.dp))
                        if (following) Text("★ Following: new releases download by themselves", color = Accent)
                        else PrimaryButton(onClick = {
                            scope.launch {
                                note = try {
                                    app.api.musicRequest(com.streaminc.tv.data.MusicRequestBody("artist", foreignArtistId, page.artist.name, cover = page.artist.image))
                                    following = true
                                    "Following ${page.artist.name}: aurral will get their new releases"
                                } catch (e: Exception) { "Couldn't follow: ${e.message}" }
                            }
                        }, modifier = Modifier.focusRequester(first)) { Text("★  Follow (new releases)") }
                    }
                }
            }
            item { NoteBar(note) }
            item {
                Text("Albums  ·  OK = get", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp, top = 20.dp))
                CatalogAlbumGrid(app, page.albums, onNote = { note = it }, first = if (following) Modifier.focusRequester(first) else Modifier)
            }
        }
        InitialFocus(first)
    }
}

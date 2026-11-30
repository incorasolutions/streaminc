package com.streaminc.tablet

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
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
import com.streaminc.tv.data.CatalogAlbum
import com.streaminc.tv.data.DiscoverArtist
import com.streaminc.tv.data.DiscoverNews
import com.streaminc.tv.data.DiscoverPlaylistCard
import com.streaminc.tv.data.MusicRequestBody
import com.streaminc.tv.data.MusicTracks
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

// aurral's Discover on the phone / tablet (Music tab, only with the aurral API key on the bridge), like on the TV.

private fun today() = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date())

/** "2026-11-19" → "Released 19 Nov" / "Out 5 Dec" (upcoming). */
fun releaseLabel(date: String, today: String = today()): String {
    if (date.length < 10) return ""
    val pretty = runCatching {
        val d = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).parse(date.take(10))!!
        java.text.SimpleDateFormat("d MMM", java.util.Locale.getDefault()).format(d)
    }.getOrDefault(date.take(10))
    return if (date.take(10) <= today) "Released $pretty" else "Out $pretty"
}

/** "2026-11-22T10:00:00Z" → "3 hours ago". */
fun newsAge(iso: String, now: Long = System.currentTimeMillis()): String {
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

/** "Get album": ask aurral for it; the answer says what happened. */
suspend fun getAlbum(app: PhoneState, a: CatalogAlbum): String = try {
    val r = app.api.musicRequest(MusicRequestBody("album", a.foreignAlbumId, a.title, a.artist, a.cover, artistId = a.foreignArtistId ?: ""))
    when (r.state) {
        "already" -> "Already in your library: ${a.title}"
        "downloading" -> "Already downloading: ${a.title}"
        else -> "Requested ${a.title}: aurral is fetching it"
    }
} catch (e: Exception) { "Couldn't request: ${e.message}" }

/** A short message at the bottom of the screen for a few seconds. */
@Composable
fun NoteBar(note: String?, modifier: Modifier = Modifier) {
    note ?: return
    Text(note, color = TextHi, fontSize = 14.sp, modifier = modifier.padding(16.dp).fillMaxWidth()
        .background(Navy700, RoundedCornerShape(10.dp)).padding(12.dp))
}

@Composable
fun DiscoverPlaylistRow(app: PhoneState, title: String, list: List<DiscoverPlaylistCard>) {
    if (list.isEmpty()) return
    Section(title) {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(list, key = { it.id }) { p ->
                AlbumTile(app, p.cover, p.name, p.subtitle) { app.nav.navigate("music-discover/" + android.net.Uri.encode(p.id)) }
            }
        }
    }
}

@Composable
fun DiscoverArtistRow(app: PhoneState, title: String, list: List<DiscoverArtist>) {
    val artists = list.filter { it.id != null }
    if (artists.isEmpty()) return
    Section(title) {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(artists, key = { it.id!! }) { a ->
                AlbumTile(app, a.image, a.name, a.subtitle, round = true) { app.nav.navigate("music-catalog/${a.id}") }
            }
        }
    }
}

/** Recent & upcoming releases: tap = get the album; not out yet = the artist page (Follow gets it on release day). */
@Composable
fun ReleaseRow(app: PhoneState, list: List<CatalogAlbum>, onNote: (String) -> Unit) {
    if (list.isEmpty()) return
    val scope = rememberCoroutineScope()
    var asked by remember { mutableStateOf(setOf<String>()) }
    Section("Recent & upcoming releases", "Tap to get the album") {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(list, key = { it.foreignAlbumId }) { a ->
                val sub = when {
                    a.inLibrary -> "✓ ${a.artist}"
                    a.foreignAlbumId in asked -> "… Requested"
                    else -> listOf(a.artist, releaseLabel(a.releaseDate)).filter { it.isNotBlank() }.joinToString(" · ")
                }
                AlbumTile(app, a.cover, a.title, sub) {
                    when {
                        a.inLibrary -> onNote("Already in your library: ${a.title}")
                        a.releaseDate.take(10) > today() -> a.foreignArtistId?.let { app.nav.navigate("music-catalog/$it") }
                        else -> scope.launch { onNote(getAlbum(app, a)); asked = asked + a.foreignAlbumId }
                    }
                }
            }
        }
    }
}

/** Artist news: tap = the story's summary. */
@Composable
fun NewsRow(app: PhoneState, list: List<DiscoverNews>) {
    if (list.isEmpty()) return
    var open by remember { mutableStateOf<DiscoverNews?>(null) }
    Section("Artist news") {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            itemsIndexed(list, key = { i, n -> "$i-${n.title}" }) { _, n ->
                Row(Modifier.width(300.dp).height(88.dp).clip(RoundedCornerShape(12.dp)).background(Navy800)
                    .clickable { open = n }.padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(72.dp).clip(RoundedCornerShape(8.dp)).background(Navy700), contentAlignment = Alignment.Center) {
                        Text("♪", color = Muted, fontSize = 22.sp)
                        AsyncImage(app.api.assetUrl(n.image), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                    }
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(n.title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(listOf(n.source, newsAge(n.publishedAt)).filter { it.isNotBlank() }.joinToString(" · "),
                            color = Muted, fontSize = 11.sp, maxLines = 1)
                    }
                }
            }
        }
    }
    open?.let { n ->
        AlertDialog(onDismissRequest = { open = null }, confirmButton = { TextButton(onClick = { open = null }) { Text("Close") } },
            title = { Text(n.title, fontSize = 18.sp) },
            text = {
                Column {
                    Text(n.description.ifBlank { n.title })
                    Spacer(Modifier.height(8.dp))
                    Text(listOf(n.source, newsAge(n.publishedAt)).filter { it.isNotBlank() }.joinToString(" · "), color = Muted, fontSize = 12.sp)
                }
            })
    }
}

/** An aurral playlist (Made for you / Playlists): play what's there (others as 30 s previews), Get playlist. */
@Composable
fun DiscoverPlaylistScreen(app: PhoneState, id: String) {
    val load = rememberLoad(id) { app.api.musicDiscoverPlaylist(id) }
    val scope = rememberCoroutineScope()
    var note by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(note) { if (note != null) { delay(6_000); note = null } }
    LoadView(load) { p ->
        var saved by remember { mutableStateOf(p.saved) }
        val missing = p.total - p.owned
        val info = when {
            p.total == 0 -> "Empty playlist"
            missing == 0 -> "All ${p.total} songs are in your library"
            p.owned == 0 -> "${p.total} songs · not downloaded yet (30 s previews)"
            else -> "${p.owned} of ${p.total} songs in your library · others: 30 s previews"
        }
        Box(Modifier.fillMaxSize()) {
            TracksPage(app, MusicTracks(p.id, p.name, p.curator, cover = p.cover, songs = p.songs), playlist = true, info = info) {
                if (missing > 0) {
                    if (saved) Text("✓ Downloading in aurral", color = Accent, fontSize = 14.sp, modifier = Modifier.padding(top = 10.dp))
                    else OutlinedButton(onClick = {
                        scope.launch {
                            note = try {
                                app.api.musicGetPlaylist(p.id); saved = true
                                "Getting ${p.name}: aurral downloads the $missing missing songs"
                            } catch (e: Exception) { "Couldn't get it: ${e.message}" }
                        }
                    }) { Text("↓  Get playlist") }
                }
            }
            NoteBar(note, Modifier.align(Alignment.BottomCenter))
        }
    }
}

/** An artist from aurral's catalog: Follow (new releases download by themselves), Get album. */
@Composable
fun CatalogArtistScreen(app: PhoneState, foreignArtistId: String) {
    val load = rememberLoad(foreignArtistId) { app.api.musicCatalogArtist(foreignArtistId) }
    val scope = rememberCoroutineScope()
    var note by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(note) { if (note != null) { delay(5_000); note = null } }
    LoadView(load) { page ->
        var following by remember { mutableStateOf(page.artist.following) }
        var asked by remember { mutableStateOf(setOf<String>()) }
        Box(Modifier.fillMaxSize()) {
            LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = PaddingValues(bottom = 80.dp)) {
                item {
                    Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(110.dp).clip(CircleShape).background(Navy800), contentAlignment = Alignment.Center) {
                            Text(page.artist.name.take(1), fontSize = 40.sp, color = Muted)
                            AsyncImage(app.api.assetUrl(page.artist.image), page.artist.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                        }
                        Spacer(Modifier.width(16.dp))
                        Column(Modifier.weight(1f)) {
                            Text(page.artist.name, fontSize = 24.sp, fontWeight = FontWeight.Bold)
                            if (page.artist.overview.isNotBlank()) Text(page.artist.overview, color = Muted, fontSize = 13.sp, maxLines = 4,
                                overflow = TextOverflow.Ellipsis)
                            Spacer(Modifier.height(10.dp))
                            if (following) Text("★ Following: new releases download by themselves", color = Accent, fontSize = 13.sp)
                            else Button(onClick = {
                                scope.launch {
                                    note = try {
                                        app.api.musicRequest(MusicRequestBody("artist", foreignArtistId, page.artist.name, cover = page.artist.image))
                                        following = true
                                        "Following ${page.artist.name}: aurral will get their new releases"
                                    } catch (e: Exception) { "Couldn't follow: ${e.message}" }
                                }
                            }) { Text("★  Follow") }
                        }
                    }
                }
                item { Text("Albums", fontSize = 18.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(horizontal = 16.dp)) }
                items(page.albums, key = { it.foreignAlbumId }) { a ->
                    val state = when {
                        a.complete -> "✓ In your library"
                        a.foreignAlbumId in asked -> "… Requested"
                        a.tracksOnDisk > 0 -> "${a.tracksOnDisk}/${a.tracks} tracks"
                        else -> listOfNotNull(a.year, a.type.ifBlank { null }).joinToString(" · ")
                    }
                    Row(Modifier.fillMaxWidth().padding(16.dp, 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Cover(app, a.cover, Modifier.size(64.dp))
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(a.title, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(state, color = if (a.complete) Accent else Muted, fontSize = 12.sp)
                        }
                        if (!a.complete && a.foreignAlbumId !in asked) OutlinedButton(onClick = {
                            scope.launch { note = getAlbum(app, a); asked = asked + a.foreignAlbumId }
                        }) { Text(if (a.tracksOnDisk > 0) "Get the rest" else "Get album") }
                    }
                }
            }
            NoteBar(note, Modifier.align(Alignment.BottomCenter))
        }
    }
}

// ---------------------------------------------------------------- music requests (aurral): Get new music, Requested

/** What you asked aurral for (albums, followed artists) and how far each is; refreshed every 30 s. */
@Composable
fun RequestedRow(app: PhoneState) {
    if (!app.features.musicRequests) return
    var list by remember { mutableStateOf<List<com.streaminc.tv.data.MusicRequestItem>>(emptyList()) }
    LaunchedEffect(Unit) {
        while (true) {
            kotlinx.coroutines.withTimeoutOrNull(8_000) { runCatching { app.api.musicRequests().requests }.getOrNull() }?.let { list = it }
            delay(30_000)
        }
    }
    if (list.isEmpty()) return
    Section("Requested") {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(list, key = { "${it.kind}:${it.id}" }) { r ->
                val badge = when (r.state) { "ready" -> "✓ "; "downloading" -> "↓ "; "following" -> "★ "; else -> "… " }
                AlbumTile(app, r.cover, r.title.ifBlank { r.artist }, badge + r.status, round = r.kind == "artist") {
                    if (r.kind == "artist") app.nav.navigate("music-catalog/${r.id}")
                }
            }
        }
    }
}

/** Get new music: any artist or album from aurral's catalogue. Albums: Get album; artists: their page (Follow). */
@Composable
fun MusicFindScreen(app: PhoneState, initial: String = "") {
    var q by remember { mutableStateOf(initial) }
    var results by remember { mutableStateOf<com.streaminc.tv.data.Catalog?>(null) }
    var busy by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf<String?>(null) }
    var asked by remember { mutableStateOf(setOf<String>()) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(q) {
        if (q.trim().length < 2) { results = null; return@LaunchedEffect }
        delay(600)
        busy = true
        results = runCatching { app.api.musicCatalog(q.trim()) }.onFailure { note = "Search failed: ${it.message}" }.getOrNull()
        busy = false
    }
    LaunchedEffect(note) { if (note != null) { delay(5_000); note = null } }
    Box(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = PaddingValues(bottom = 80.dp)) {
            item {
                Column(Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("‹", fontSize = 30.sp, modifier = Modifier.clickable { app.nav.popBackStack() }.padding(end = 12.dp))
                        Text("Get new music", fontSize = 24.sp, fontWeight = FontWeight.Bold)
                    }
                    Text("Any artist or album: Get album downloads it with aurral; open an artist to follow their new releases.",
                        color = Muted, fontSize = 13.sp)
                    androidx.compose.material3.OutlinedTextField(q, { q = it }, placeholder = { Text("Artist or album…") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth().padding(top = 8.dp))
                }
            }
            if (busy) item { Text("Searching…", color = Muted, modifier = Modifier.padding(16.dp)) }
            val r = results
            if (r != null) {
                if (r.artists.isNotEmpty()) item {
                    Section("Artists") {
                        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(r.artists, key = { it.foreignArtistId }) { a ->
                                AlbumTile(app, a.image, a.name, if (a.following) "★ Following" else "Albums & Follow", round = true) {
                                    app.nav.navigate("music-catalog/${a.foreignArtistId}")
                                }
                            }
                        }
                    }
                }
                if (r.albums.isNotEmpty()) item { Section("Albums") {} }
                items(r.albums, key = { "al-" + it.foreignAlbumId }) { a ->
                    val state = when {
                        a.complete -> "✓ In your library"
                        a.foreignAlbumId in asked -> "… Requested"
                        a.tracksOnDisk > 0 -> "${a.tracksOnDisk}/${a.tracks} tracks"
                        else -> listOfNotNull(a.artist.ifBlank { null }, a.year, a.type.ifBlank { null }).joinToString(" · ")
                    }
                    Row(Modifier.fillMaxWidth().padding(16.dp, 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Cover(app, a.cover, Modifier.size(64.dp))
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(a.title, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(state, color = if (a.complete) Accent else Muted, fontSize = 12.sp)
                        }
                        if (!a.complete && a.foreignAlbumId !in asked) OutlinedButton(onClick = {
                            scope.launch { note = getAlbum(app, a); asked = asked + a.foreignAlbumId }
                        }) { Text(if (a.tracksOnDisk > 0) "Get the rest" else "Get album") }
                    }
                }
                if (r.artists.isEmpty() && r.albums.isEmpty()) item { Text("Nothing found.", color = Muted, modifier = Modifier.padding(16.dp)) }
            }
        }
        NoteBar(note, Modifier.align(Alignment.BottomCenter))
    }
}

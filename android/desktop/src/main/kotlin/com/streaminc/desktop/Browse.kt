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
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import com.streaminc.tv.data.audioLine
import com.streaminc.tv.data.Discover
import com.streaminc.tv.data.Episode
import com.streaminc.tv.data.Library
import com.streaminc.tv.data.MediaItem
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.WatchProgress
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

// Home, search, discover, movie and series pages for Windows (the same screens as the phone app, laid out wider).

// ---------------------------------------------------------------- small building blocks

/** Loading / error / content, with a Retry. */
sealed interface Load<out T> {
    data object Loading : Load<Nothing>
    data class Ok<T>(val value: T) : Load<T>
    data class Err(val message: String) : Load<Nothing>
}

@Composable
fun <T> rememberLoad(vararg keys: Any?, block: suspend () -> T): Pair<Load<T>, () -> Unit> {
    var counter by remember { mutableIntStateOf(0) }
    var state by remember(*keys, counter) { mutableStateOf<Load<T>>(Load.Loading) }
    LaunchedEffect(*keys, counter) {
        state = try { Load.Ok(block()) } catch (e: kotlinx.coroutines.CancellationException) { throw e }
            catch (e: Exception) { Load.Err(e.message ?: e.javaClass.simpleName) }
    }
    return state to { counter++ }
}

@Composable
fun <T> LoadView(load: Pair<Load<T>, () -> Unit>, content: @Composable (T) -> Unit) {
    when (val s = load.first) {
        is Load.Loading -> Box(Modifier.fillMaxSize().padding(32.dp), contentAlignment = Alignment.Center) { Text("Loading…", color = Muted) }
        is Load.Err -> Column(Modifier.fillMaxSize().padding(32.dp), verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Something went wrong", fontWeight = FontWeight.SemiBold)
            Text(s.message, color = SoftRed, fontSize = 13.sp, modifier = Modifier.padding(vertical = 8.dp))
            Button(onClick = load.second) { Text("Retry") }
        }
        is Load.Ok -> content(s.value)
    }
}

@Composable
fun Poster(app: DesktopState, item: MediaItem, width: Int = 150, onClick: () -> Unit) {
    Column(Modifier.width(width.dp).clickable(onClick = onClick)) {
        Box(Modifier.fillMaxWidth().aspectRatio(2f / 3f).clip(RoundedCornerShape(10.dp)).background(Navy800)) {
            AsyncImage(app.api.assetUrl(item.poster), item.title, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            if (item.hasFile) Box(Modifier.align(Alignment.TopEnd).padding(6.dp).width(8.dp).height(8.dp)
                .clip(RoundedCornerShape(4.dp)).background(Accent))
            // NEW (Just arrived), TODAY (This week), "New · Season 3" on your series
            item.badge?.let {
                Text(it, color = if (it == "NEW") Navy950 else Accent, fontSize = 9.sp, fontWeight = FontWeight.Bold, maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.align(Alignment.TopStart).padding(5.dp).clip(RoundedCornerShape(50))
                        .background(if (it == "NEW") Accent else Navy950.copy(alpha = 0.8f)).padding(horizontal = 6.dp, vertical = 1.dp))
            }
        }
        Spacer(Modifier.height(4.dp))
        Text(item.title ?: "", fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(item.caption ?: listOfNotNull(item.year?.toString(), item.rating?.let { "★ $it" }).joinToString("  "), color = Muted, fontSize = 11.sp,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
fun Section(title: String, subtitle: String? = null, content: @Composable () -> Unit) {
    Column(Modifier.padding(top = 18.dp)) {
        Text(title, fontSize = 18.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(horizontal = 16.dp))
        if (!subtitle.isNullOrBlank()) Text(subtitle, color = Muted, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 16.dp))
        Spacer(Modifier.height(8.dp))
        content()
    }
}

@Composable
fun PosterRow(app: DesktopState, title: String, subtitle: String?, items: List<MediaItem>) {
    if (items.isEmpty()) return
    Section(title, subtitle) {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(items, key = { "${it.type}-${it.id}-${it.tmdbId}" }) { Poster(app, it) { app.open(it) } }
        }
    }
}

// ---------------------------------------------------------------- home

data class PhoneHome(val library: Library, val discover: Discover)

@Composable
fun HomeTab(app: DesktopState) {
    val load = rememberLoad {
        coroutineScope {
            val lib = async { app.api.library() }
            val disc = async { runCatching { app.api.discover() }.getOrNull() ?: Discover() }
            PhoneHome(lib.await(), disc.await())
        }
    }
    val progress = remember(app.progressVersion) { app.prefs.progressList() }
    LoadView(load) { home ->
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                Wordmark(24.sp, Modifier.padding(start = 16.dp, top = 12.dp))
            }
            if (app.update != null) item { UpdateCard(app) }
            home.discover.hero.firstOrNull()?.let { hero -> item { Hero(app, hero) } }
            if (progress.isNotEmpty()) item { ContinueRow(app, progress) }
            val recent = (home.library.movies + home.library.series).filter { it.hasFile }
                .sortedByDescending { it.addedAt ?: 0 }.take(20)
            item { PosterRow(app, "Recently added", "New on your server", recent) }
            home.discover.rows.take(2).forEach { r -> item { PosterRow(app, r.title, r.subtitle, r.items) } }
            item { PosterRow(app, "Your movies", "Ready to play", home.library.movies.filter { it.hasFile }.take(40)) }
            item { PosterRow(app, "Your series", null, home.library.series.take(40)) }
            home.discover.rows.drop(2).forEach { r -> item { PosterRow(app, r.title, r.subtitle, r.items) } }
        }
    }
}

@Composable
private fun Hero(app: DesktopState, item: MediaItem) {
    Box(Modifier.padding(16.dp).fillMaxWidth().height(340.dp).clip(RoundedCornerShape(14.dp)).background(Navy800)
        .clickable { app.open(item) }) {
        AsyncImage(app.api.assetUrl(item.fanart ?: item.poster), item.title, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Navy950.copy(alpha = 0.9f)))))
        Column(Modifier.align(Alignment.BottomStart).padding(14.dp)) {
            Text(item.title ?: "", fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Text(listOfNotNull(item.year?.toString(), item.genres.take(2).joinToString(", ").ifBlank { null }).joinToString(" · "),
                color = Muted, fontSize = 13.sp)
        }
    }
}

@Composable
private fun ContinueRow(app: DesktopState, list: List<WatchProgress>) {
    Section("Continue watching") {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(list, key = { "${it.target.kind}-${it.target.id}" }) { p ->
                Column(Modifier.width(220.dp).clickable {
                    if (p.upNext) app.prepare(p.target) else app.play(p.target)
                }) {
                    Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f).clip(RoundedCornerShape(10.dp)).background(Navy800)) {
                        AsyncImage(app.api.assetUrl(p.target.poster), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                    }
                    if (!p.upNext && p.durationMs > 0) LinearProgressIndicator(
                        progress = { (p.positionMs.toFloat() / p.durationMs).coerceIn(0f, 1f) },
                        modifier = Modifier.fillMaxWidth().padding(top = 4.dp))
                    Text((if (p.upNext) "Up next · " else "") + p.target.title, fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                }
            }
        }
    }
}

// ---------------------------------------------------------------- search

@Composable
fun SearchTab(app: DesktopState) {
    var q by rememberSaveable { mutableStateOf("") }
    var results by remember { mutableStateOf<Library?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(q) {
        if (q.trim().length < 2) { results = null; return@LaunchedEffect }
        delay(500)
        try { results = app.api.search(q.trim()); error = null }
        catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { error = e.message }
    }
    Column(Modifier.fillMaxSize()) {
        OutlinedTextField(q, { q = it }, label = { Text("Movies and series") }, singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(16.dp))
        error?.let { Text(it, color = SoftRed, modifier = Modifier.padding(horizontal = 16.dp)) }
        val items = results?.let { it.movies + it.series }.orEmpty()
        if (results != null && items.isEmpty()) Text("Nothing found.", color = Muted, modifier = Modifier.padding(16.dp))
        PosterGrid(app, items)
    }
}

@Composable
fun PosterGrid(app: DesktopState, items: List<MediaItem>, onNearEnd: () -> Unit = {}) {
    LazyVerticalGrid(GridCells.Adaptive(150.dp), contentPadding = PaddingValues(16.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        itemsIndexed(items, key = { i, it -> "$i-${it.type}-${it.tmdbId}" }) { i, it ->
            if (i >= items.size - 9) LaunchedEffect(items.size) { onNearEnd() }
            Poster(app, it, width = 150) { app.open(it) }
        }
    }
}

// ---------------------------------------------------------------- discover (What to watch)

@Composable
fun DiscoverTab(app: DesktopState) {
    val options = rememberLoad { app.api.exploreOptions() }
    LoadView(options) { o ->
        var kind by rememberSaveable { mutableStateOf("movie") }
        var sort by rememberSaveable { mutableStateOf("popular") }
        var genre by rememberSaveable { mutableStateOf<Int?>(null) }
        var service by rememberSaveable { mutableStateOf<Int?>(null) }
        val filters = listOf(kind, sort, genre, service)
        var items by remember(filters) { mutableStateOf<List<MediaItem>>(emptyList()) }
        var page by remember(filters) { mutableIntStateOf(0) }
        var total by remember(filters) { mutableIntStateOf(1) }
        var wanted by remember(filters) { mutableIntStateOf(1) }
        var error by remember(filters) { mutableStateOf<String?>(null) }
        LaunchedEffect(filters, wanted) {
            if (page >= wanted || page >= total) return@LaunchedEffect
            try {
                val r = app.api.explore(kind, sort, genre?.toString(), null, null, service?.toString(), page + 1)
                items = (items + r.items).distinctBy { it.type to it.tmdbId }
                page = r.page; total = r.totalPages; error = null
            } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { error = e.message }
        }
        Column(Modifier.fillMaxSize()) {
            Text("What to watch", fontSize = 22.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(start = 16.dp, top = 12.dp))
            Chips(listOf("movie" to "Movies", "tv" to "Series"), kind) { kind = it; genre = null }
            Chips(o.sorts.map { it.id to it.name }, sort) { sort = it }
            Chips(listOf<Pair<Int?, String>>(null to "Any genre") + (if (kind == "movie") o.genres.movie else o.genres.tv).map { it.id to it.name }, genre) { genre = it }
            Chips(listOf<Pair<Int?, String>>(null to "Anywhere") + o.services.map { it.id to "Popular on ${it.name}" }, service) { service = it }
            error?.let { Text(it, color = SoftRed, modifier = Modifier.padding(16.dp)) }
            PosterGrid(app, items) { if (page < total) wanted = page + 1 }
        }
    }
}

@Composable
private fun <T> Chips(options: List<Pair<T, String>>, selected: T, onPick: (T) -> Unit) {
    LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(options.size) { i ->
            val (id, label) = options[i]
            FilterChip(selected = id == selected, onClick = { onPick(id) }, label = { Text(label) })
        }
    }
}

@Composable
private fun Header(app: DesktopState, fanart: String?, poster: String?, title: String, line: String) {
    Box(Modifier.fillMaxWidth().height(380.dp).background(Navy800)) {
        AsyncImage(app.api.assetUrl(fanart ?: poster), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Navy900))))
        Row(Modifier.align(Alignment.BottomStart).padding(16.dp), verticalAlignment = Alignment.Bottom) {
            Box(Modifier.width(150.dp).aspectRatio(2f / 3f).clip(RoundedCornerShape(8.dp)).background(Navy700)) {
                AsyncImage(app.api.assetUrl(poster), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            }
            Spacer(Modifier.width(14.dp))
            Column {
                Text(title, fontSize = 22.sp, fontWeight = FontWeight.Bold, maxLines = 3, overflow = TextOverflow.Ellipsis)
                Text(line, color = Muted, fontSize = 13.sp)
            }
        }
        Text("‹  Back", fontSize = 20.sp, color = TextHi, modifier = Modifier.padding(start = 16.dp, top = 12.dp)
            .clickable { app.back() })
    }
}

// ---------------------------------------------------------------- movie

@Composable
fun MovieScreen(app: DesktopState, tmdbId: Int) {
    val load = rememberLoad(tmdbId) { app.api.movie(tmdbId) }
    val scope = rememberCoroutineScope()
    var note by remember { mutableStateOf<String?>(null) }
    LoadView(load) { m ->
        val target = PlayTarget("movie", tmdbId, m.title ?: "", m.fanart ?: m.poster)
        val resume = remember(app.progressVersion) { app.prefs.progressList().firstOrNull { it.target.kind == "movie" && it.target.id == tmdbId } }
        LazyColumn(Modifier.fillMaxSize().background(Navy900)) {
            item {
                Header(app, m.fanart, m.poster, m.title ?: "", listOfNotNull(m.year?.toString(), m.runtime?.let { "$it min" },
                    m.rating?.let { "★ $it" }, m.certification).joinToString(" · "))
            }
            item {
                Column(Modifier.padding(16.dp).widthIn(max = 900.dp)) {
                    if (m.genres.isNotEmpty()) Text(m.genres.joinToString(", "), color = Muted, fontSize = 13.sp)
                    Spacer(Modifier.height(12.dp))
                    when {
                        m.status.playable || m.hasFile -> {
                            Button(onClick = { app.play(target) }, modifier = Modifier.fillMaxWidth()) {
                                Text(if (resume != null && !resume.upNext) "▶  Resume" else "▶  Play")
                            }
                        }
                        m.status.state == "downloading" || m.status.state == "searching" ->
                            Button(onClick = { app.prepare(target) }, modifier = Modifier.fillMaxWidth()) { Text("▶  Watch when ready") }
                        app.features.requests -> Button(onClick = {
                            scope.launch {
                                try { app.api.autoSearch("movie", tmdbId); app.prepare(target) }
                                catch (e: Exception) { note = "Couldn't start the download: ${e.message}" }
                            }
                        }, modifier = Modifier.fillMaxWidth()) { Text("↓  Download & play") }
                        else -> OutlinedButton(onClick = {}, enabled = false, modifier = Modifier.fillMaxWidth()) { Text("Not on the server yet") }
                    }
                    // Only while nothing is there yet: never a second copy of something on the server or downloading.
                    val nothingYet = !m.hasFile && !m.status.playable && m.status.state !in setOf("ready", "downloading", "searching")
                    if (app.features.requests && nothingYet) OutlinedButton(onClick = { app.releases(target) },
                        modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) { Text("☰  Choose release") }
                    // Watch & burn: watch it without keeping it (not added to the library, no seeding)
                    if (app.features.burn && !m.hasFile && !m.status.playable) OutlinedButton(onClick = { app.releases(target.copy(burn = true)) },
                        modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) { Text("🔥  Watch & burn") }
                    note?.let { Text(it, color = SoftRed, fontSize = 13.sp, modifier = Modifier.padding(top = 8.dp)) }
                    Spacer(Modifier.height(14.dp))
                    Text(m.overview, fontSize = 14.sp)
                    m.file?.let { f ->
                        Spacer(Modifier.height(12.dp))
                        Text(listOfNotNull(f.resolution, f.videoCodec, f.hdr, f.audio).joinToString(" · "), color = Muted, fontSize = 12.sp)
                    }
                }
            }
            item { CastCrewSection(app, "movie", tmdbId) }
            item { CollectionSection(app, tmdbId) }
        }
    }
}

// ---------------------------------------------------------------- series

@Composable
fun SeriesScreen(app: DesktopState, id: Int, byTmdb: Boolean) {
    var reload by remember { mutableIntStateOf(0) }
    val load = rememberLoad(id, byTmdb, reload) { if (byTmdb) app.api.seriesByTmdb(id) else app.api.series(id) }
    val scope = rememberCoroutineScope()
    var note by remember { mutableStateOf<String?>(null) }
    LoadView(load) { s ->
        val seasons = s.seasons.filter { it.seasonNumber > 0 }.ifEmpty { s.seasons }
        var seasonIdx by rememberSaveable(s.tvdbId) { mutableIntStateOf(0) }
        val season = seasons.getOrNull(seasonIdx)
        fun target(e: Episode) = PlayTarget("episode", e.id, "${s.title} · S%02dE%02d · %s".format(e.seasonNumber, e.episodeNumber, e.title),
            e.still ?: s.fanart, s.tvdbId)
        LazyColumn(Modifier.fillMaxSize().background(Navy900)) {
            item {
                Header(app, s.fanart, s.poster, s.title ?: "", listOfNotNull(s.year?.toString(), s.network, s.rating?.let { "★ $it" }).joinToString(" · "))
            }
            item {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp).widthIn(max = 900.dp)) {
                    Text(s.overview, fontSize = 14.sp, maxLines = 6, overflow = TextOverflow.Ellipsis)
                    note?.let { Text(it, color = SoftRed, fontSize = 13.sp, modifier = Modifier.padding(top = 8.dp)) }
                    if (!s.inLibrary) {
                        Spacer(Modifier.height(12.dp))
                        if (app.features.requests) Button(onClick = {
                            scope.launch {
                                try { s.tvdbId?.let { app.api.addSeries(it, null) }; reload++ }
                                catch (e: Exception) { note = "Couldn't add it: ${e.message}" }
                            }
                        }, modifier = Modifier.fillMaxWidth()) { Text("＋  Show episodes (add to your server)") }
                        else Text("Not on the server yet. Ask the owner to add it.", color = Muted)
                    }
                }
            }
            item { CastCrewSection(app, "tv", s.tmdbId) }
            if (seasons.size > 1) item {
                LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(seasons.size) { i ->
                        FilterChip(selected = i == seasonIdx, onClick = { seasonIdx = i }, label = { Text("Season ${seasons[i].seasonNumber}") })
                    }
                }
            }
            items(season?.episodes.orEmpty(), key = { it.id }) { e ->
                val watched = remember(app.progressVersion) { app.prefs.isWatched("episode:${e.id}") }
                Row(Modifier.fillMaxWidth().clickable {
                    when {
                        e.hasFile -> app.play(target(e))
                        e.downloading -> app.prepare(target(e))
                        !app.features.requests -> note = "Not on the server yet. Ask the owner to get it."
                        else -> scope.launch {
                            try { app.api.autoSearch("episode", e.id); app.prepare(target(e)) }
                            catch (x: Exception) { note = "Couldn't start the download: ${x.message}" }
                        }
                    }
                }.padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.width(128.dp).aspectRatio(16f / 9f).clip(RoundedCornerShape(8.dp)).background(Navy800)) {
                        AsyncImage(app.api.assetUrl(e.still), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text("${e.episodeNumber}. ${e.title}", fontSize = 14.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(when {
                            watched -> "✓ Watched"
                            e.hasFile -> "▶ Ready"
                            e.downloading -> "↓ Downloading"
                            else -> e.airDate ?: ""
                        }, color = if (e.hasFile) Accent else Muted, fontSize = 12.sp)
                    }
                    if (app.features.requests && !e.hasFile && !e.downloading) Text("☰ Releases", fontSize = 14.sp, color = Muted,
                        modifier = Modifier.clickable { app.releases(target(e)) }.padding(12.dp))
                }
            }
            item { Spacer(Modifier.height(24.dp)) }
        }
    }
}

// ---------------------------------------------------------------- waiting for the download

@Composable
fun PrepareScreen(app: DesktopState, target: PlayTarget) {
    var status by remember { mutableStateOf<com.streaminc.tv.data.StreamStatus?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(target) {
        while (true) {
            try {
                val s = app.api.statusOf(target)      // Watch & burn: its own status
                status = s; error = null
                if (s.playable) { app.play(target, replace = true); return@LaunchedEffect }
            } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { error = e.message }
            delay(2_500)
        }
    }
    Column(Modifier.fillMaxSize().background(Navy900).padding(24.dp),
        verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
        Text(target.title, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(16.dp))
        val s = status
        Text(when (s?.state) {
            null -> "Asking the server…"
            "searching" -> "Looking for a good release…"
            "downloading" -> "Downloading " + "%.0f%%".format(s.progress * 100) + (s.timeLeft?.let { " · $it left" } ?: "")
            "ready" -> "Ready"
            else -> s.message ?: "Waiting…"
        }, color = Muted)
        Spacer(Modifier.height(12.dp))
        LinearProgressIndicator(progress = { (s?.buffered ?: 0.0).toFloat().coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth())
        Text("Playback starts as soon as enough is downloaded.", color = Muted, fontSize = 12.sp, modifier = Modifier.padding(top = 8.dp))
        error?.let { Text(it, color = SoftRed, fontSize = 12.sp, modifier = Modifier.padding(top = 8.dp)) }
        Spacer(Modifier.height(20.dp))
        OutlinedButton(onClick = { app.back() }) { Text("Back") }
        Spacer(Modifier.size(1.dp))
    }
}

// ---------------------------------------------------------------- choose a release (like "Choose stream" on the TV)

/** "1.4 GB" */
fun formatSize(bytes: Long): String = when {
    bytes >= 1L shl 30 -> "%.1f GB".format(bytes / (1L shl 30).toDouble())
    bytes >= 1L shl 20 -> "%.0f MB".format(bytes / (1L shl 20).toDouble())
    else -> "$bytes B"
}

@Composable
fun ReleasesScreen(app: DesktopState, target: PlayTarget) {
    val isEpisode = target.kind == "episode"
    // Watch & burn (Prowlarr2): watch it without keeping it (target.burn opens on it)
    var scope by rememberSaveable { mutableStateOf(if (target.burn) "burn" else "episode") }
    val burning = scope == "burn"
    val plain = target.copy(burn = false)
    val load = rememberLoad(target, scope) { app.api.releases(target.kind, target.id, target.root, if (isEpisode || burning) scope else null) }
    val co = rememberCoroutineScope()
    var busy by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }

    fun grab(r: com.streaminc.tv.data.Release) {
        busy = r.guid; note = null
        co.launch {
            try {
                if (burning) { app.api.burnStart(target.kind, target.id, r); app.replace(Route.Prepare(plain.copy(burn = true))) }
                else { app.api.grab(target.kind, target.id, r, target.root, if (isEpisode) scope else null); app.replace(Route.Prepare(plain)) }
            } catch (e: com.streaminc.tv.data.ApiException) {
                note = if (e.code == 409) (e.message ?: "Already there") else "Couldn't download: ${e.message}"
            } catch (e: Exception) { note = "Couldn't download: ${e.message}" }
            busy = null
        }
    }

    Column(Modifier.fillMaxSize().background(Navy900)) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(12.dp)) {
            Text("‹  Back", fontSize = 18.sp, modifier = Modifier.clickable { app.back() }.padding(end = 12.dp))
            Column {
                Text(if (burning) "🔥 Watch & burn" else "Choose a release", fontSize = 20.sp, fontWeight = FontWeight.Bold)
                Text(target.title, color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        if (isEpisode || app.features.burn) Row(Modifier.padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = scope == "episode", onClick = { scope = "episode" }, label = { Text(if (isEpisode) "This episode" else "Download") })
            if (isEpisode) FilterChip(selected = scope == "season", onClick = { scope = "season" }, label = { Text("Whole season") })
            if (app.features.burn) FilterChip(selected = burning, onClick = { scope = "burn" }, label = { Text("🔥 Watch & burn") })
        }
        if (burning) Text("Watch it without keeping it: not added to your library, no seeding, deleted after you've watched it (or 48 hours after you last played it).",
            color = Muted, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp))
        note?.let { Text(it, color = SoftRed, fontSize = 13.sp, modifier = Modifier.padding(12.dp)) }
        when (val s = load.first) {
            is Load.Loading -> Text("Searching all your sources… (can take a minute)", color = Muted, modifier = Modifier.padding(16.dp))
            is Load.Err -> Text(if (s.message.startsWith("Already") || s.message.startsWith("Some episodes")) s.message
                else "Search failed: ${s.message}", color = SoftRed, modifier = Modifier.padding(16.dp))
            is Load.Ok -> LazyColumn(Modifier.fillMaxSize()) {
                val res = s.value
                if (res.limit.isNotBlank()) item {
                    Text("Only ${res.limit}" + (if (res.hidden > 0) " · ${res.hidden} other${if (res.hidden == 1) "" else "s"} hidden" else ""),
                        color = Muted, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp))
                }
                if (res.releases.isEmpty()) item { Text("Nothing found.", color = Muted, modifier = Modifier.padding(16.dp)) }
                items(res.releases, key = { it.guid }) { r ->
                    Column(Modifier.widthIn(max = 1000.dp).fillMaxWidth().clickable(enabled = busy == null) { grab(r) }.padding(horizontal = 16.dp, vertical = 10.dp)) {
                        Text(listOfNotNull(r.quality, formatSize(r.size), r.seeders?.let { "▲ $it" }, r.indexer,
                            "season pack".takeIf { r.fullSeason }).joinToString(" · "),
                            color = if (r.approved) Accent else TextHi, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                        Text(r.title, color = Muted, fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        r.audioLine()?.let { Text(it, color = if (r.preferredAudio) Accent else Muted, fontSize = 12.sp) }
                        if (busy == r.guid) Text("Starting the download…", color = Accent, fontSize = 12.sp)
                    }
                }
            }
        }
    }
}

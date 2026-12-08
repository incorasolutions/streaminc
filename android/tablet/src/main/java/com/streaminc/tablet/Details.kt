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
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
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
import coil.compose.AsyncImage
import com.streaminc.tv.data.audioLine
import com.streaminc.tv.data.Episode
import com.streaminc.tv.data.PlayTarget
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
private fun Header(app: PhoneState, fanart: String?, poster: String?, title: String, line: String) {
    Box(Modifier.fillMaxWidth().height(320.dp).background(Navy800)) {   // tablet: wide, not too tall (episodes stay in view)
        AsyncImage(app.api.assetUrl(fanart ?: poster), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Navy900))))
        Row(Modifier.align(Alignment.BottomStart).padding(24.dp), verticalAlignment = Alignment.Bottom) {
            Box(Modifier.width(150.dp).aspectRatio(2f / 3f).clip(RoundedCornerShape(8.dp)).background(Navy700)) {
                AsyncImage(app.api.assetUrl(poster), null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            }
            Spacer(Modifier.width(14.dp))
            Column {
                Text(title, fontSize = 32.sp, fontWeight = FontWeight.Bold, maxLines = 3, overflow = TextOverflow.Ellipsis)
                Text(line, color = Muted, fontSize = 16.sp)
            }
        }
        Text("‹", fontSize = 34.sp, color = TextHi, modifier = Modifier.statusBarsPadding().padding(start = 12.dp)
            .clickable { app.nav.popBackStack() })
    }
}

// ---------------------------------------------------------------- movie

@Composable
fun MovieScreen(app: PhoneState, tmdbId: Int) {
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
                // Tablet: a comfortable reading width instead of buttons across the whole screen.
                Column(Modifier.padding(horizontal = 24.dp, vertical = 16.dp).widthIn(max = 760.dp)) {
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
                    Text(m.overview, fontSize = 16.sp, lineHeight = 24.sp)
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
fun SeriesScreen(app: PhoneState, id: Int, byTmdb: Boolean) {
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
                Column(Modifier.padding(horizontal = 24.dp, vertical = 8.dp).widthIn(max = 900.dp)) {
                    Text(s.overview, fontSize = 16.sp, lineHeight = 24.sp, maxLines = 6, overflow = TextOverflow.Ellipsis)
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
                    Box(Modifier.width(220.dp).aspectRatio(16f / 9f).clip(RoundedCornerShape(10.dp)).background(Navy800)) {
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
                    if (app.features.requests && !e.hasFile && !e.downloading) Text("☰", fontSize = 20.sp, color = Muted,
                        modifier = Modifier.clickable { app.releases(target(e)) }.padding(12.dp))
                }
            }
            item { Spacer(Modifier.height(24.dp)) }
        }
    }
}

// ---------------------------------------------------------------- waiting for the download

@Composable
fun PrepareScreen(app: PhoneState, target: PlayTarget) {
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
    Column(Modifier.fillMaxSize().background(Navy900).statusBarsPadding().padding(24.dp),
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
        OutlinedButton(onClick = { app.nav.popBackStack() }) { Text("Back") }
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
fun ReleasesScreen(app: PhoneState, target: PlayTarget) {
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
                if (burning) { app.api.burnStart(target.kind, target.id, r); app.prepare(plain.copy(burn = true), replace = true) }
                else { app.api.grab(target.kind, target.id, r, target.root, if (isEpisode) scope else null); app.prepare(plain, replace = true) }
            } catch (e: com.streaminc.tv.data.ApiException) {
                note = if (e.code == 409) (e.message ?: "Already there") else "Couldn't download: ${e.message}"
            } catch (e: Exception) { note = "Couldn't download: ${e.message}" }
            busy = null
        }
    }

    Column(Modifier.fillMaxSize().background(Navy900).statusBarsPadding()) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(12.dp)) {
            Text("‹", fontSize = 30.sp, modifier = Modifier.clickable { app.nav.popBackStack() }.padding(end = 12.dp))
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
                    Column(Modifier.fillMaxWidth().clickable(enabled = busy == null) { grab(r) }.padding(horizontal = 16.dp, vertical = 10.dp)) {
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

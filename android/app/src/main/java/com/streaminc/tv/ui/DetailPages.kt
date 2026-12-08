package com.streaminc.tv.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.BorderStroke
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.foundation.gestures.animateScrollBy
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.focusable
import androidx.compose.foundation.border
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.focusRestorer
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Border
import androidx.tv.material3.Card
import androidx.tv.material3.CardDefaults
import androidx.tv.material3.Glow
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.streaminc.tv.data.Company
import com.streaminc.tv.data.Credit
import com.streaminc.tv.data.Episode
import com.streaminc.tv.data.FileInfo
import com.streaminc.tv.data.MediaItem
import com.streaminc.tv.data.Meta
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.StreamStatus
import com.streaminc.tv.data.Trailer
import com.streaminc.tv.data.formatBytes
import kotlinx.coroutines.delay
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.async
import kotlinx.coroutines.launch

// ---------------------------------------------------------------- shared pieces

/** Open a YouTube trailer in the YouTube app (or SmartTube / browser as fallback). */
fun openTrailer(context: Context, key: String): Boolean {
    val intents = listOf(
        Intent(Intent.ACTION_VIEW, Uri.parse("vnd.youtube:$key")),
        Intent(Intent.ACTION_VIEW, Uri.parse("https://www.youtube.com/watch?v=$key")),
    )
    for (i in intents) {
        try {
            context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            return true
        } catch (_: ActivityNotFoundException) {
        }
    }
    return false
}

@Composable
private fun rememberMeta(app: AppState, kind: String, tmdbId: Int?, version: Int = 0): Meta? {
    var meta by remember(kind, tmdbId) { mutableStateOf<Meta?>(null) }
    LaunchedEffect(kind, tmdbId, version) {
        if (tmdbId != null) meta = runCatching { app.api.meta(kind, tmdbId) }.getOrNull()
    }
    return meta
}

/** Big artwork on the right, fading into navy on the left and bottom. */
@Composable
private fun DetailArt(url: String?) {
    Box(Modifier.fillMaxSize().background(Navy900)) {
        if (url != null) {
            AsyncImage(url, null, contentScale = ContentScale.Crop,
                modifier = Modifier.align(Alignment.TopEnd).fillMaxWidth(0.75f).fillMaxHeight(0.8f))
        }
        Box(Modifier.fillMaxSize().background(Brush.horizontalGradient(
            0f to Navy950, 0.3f to Navy900.copy(alpha = 0.97f), 0.6f to Navy900.copy(alpha = 0.55f), 1f to Color.Transparent)))
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(
            0f to Color.Transparent, 0.55f to Navy900.copy(alpha = 0.7f), 0.8f to Navy900, 1f to Navy950)))
    }
}

@Composable
private fun TitleBlock(title: String, metaLine: List<String>, rating: Double?, imdb: Double?, tmdb: Double?,
                       cert: String?, badges: List<String>, tagline: String, overview: String,
                       more: List<com.streaminc.tv.data.ExtRating> = emptyList()) {
    Text(title, fontSize = 40.sp, lineHeight = 44.sp, fontWeight = FontWeight.Bold, color = TextHi,
        maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(0.62f))
    Spacer(Modifier.height(10.dp))
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        if (!cert.isNullOrBlank()) Chip(cert, TextBody)
        Text(metaLine.joinToString("   ·   "), color = Muted, fontSize = 15.sp)
    }
    // Ratings on their own line: IMDb, TMDB, then Rotten Tomatoes / audience / Metacritic / Letterboxd (MDBList).
    val imdbValue = imdb ?: more.firstOrNull { it.source == "imdb" }?.value
    val tmdbValue = tmdb ?: rating.takeIf { imdbValue == null }
    val extra = more.filter { it.source in listOf("tomatoes", "popcorn", "metacritic", "letterboxd") }
    if (imdbValue != null || tmdbValue != null || extra.isNotEmpty()) {
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            imdbValue?.let { RatingPill("IMDb", "%.1f".format(it), Color(0xFFF5C518)) }
            tmdbValue?.let { RatingPill("TMDB", "%.1f".format(it), Accent) }
            extra.forEach { ExtraRating(it) }
        }
    }
    if (badges.isNotEmpty()) {
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) { badges.forEach { Chip(it, Accent) } }
    }
    if (tagline.isNotBlank()) {
        Spacer(Modifier.height(12.dp))
        Text(tagline, color = Accent, fontStyle = FontStyle.Italic, fontSize = 15.sp)
    }
    Spacer(Modifier.height(10.dp))
    Text(overview, color = TextBody, fontSize = 15.sp, lineHeight = 22.sp, maxLines = 3,
        overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(0.58f))
}

/** 🍅 81%  ·  🍿 96%  ·  [67] Metacritic  ·  Letterboxd ★ 4.3 */
@Composable
private fun ExtraRating(r: com.streaminc.tv.data.ExtRating) {
    when (r.source) {
        "tomatoes" -> Row(verticalAlignment = Alignment.CenterVertically) {
            Text(if (r.value >= 60) "🍅" else "🥀", fontSize = 15.sp)
            Text(" ${r.display}", color = TextHi, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
        }
        "popcorn" -> Row(verticalAlignment = Alignment.CenterVertically) {
            Text("🍿", fontSize = 15.sp)
            Text(" ${r.display}", color = TextHi, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
        }
        "metacritic" -> {
            val c = when { r.value >= 61 -> Color(0xFF66CC33); r.value >= 40 -> Color(0xFFFFCC33); else -> Color(0xFFFF0000) }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.background(c, RoundedCornerShape(4.dp)).padding(horizontal = 5.dp, vertical = 1.dp)) {
                    Text(r.display, color = Navy950, fontSize = 13.sp, fontWeight = FontWeight.Black)
                }
                Text(" Metacritic", color = Muted, fontSize = 13.sp)
            }
        }
        "letterboxd" -> RatingPill("Letterboxd", "★ ${r.display}", Color(0xFF00E054))
    }
}

@Composable
private fun RatingPill(label: String, value: String, color: Color) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.background(color, RoundedCornerShape(4.dp)).padding(horizontal = 5.dp, vertical = 1.dp)) {
            Text(label, color = Navy950, fontSize = 11.sp, fontWeight = FontWeight.Black)
        }
        Text(" $value", color = TextHi, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun CreditsLine(meta: Meta?) {
    meta ?: return
    val directors = meta.crew.filter { it.role in listOf("Director", "Creator") }.mapNotNull { it.name }
    val stars = meta.cast.take(4).mapNotNull { it.name }
    Spacer(Modifier.height(10.dp))
    if (directors.isNotEmpty()) LabelLine(if (meta.crew.any { it.role == "Creator" }) "Created by" else "Directed by", directors.joinToString(", "))
    if (stars.isNotEmpty()) LabelLine("Starring", stars.joinToString(", "))
}

@Composable
private fun LabelLine(label: String, value: String) {
    Row {
        Text(label, color = Muted, fontSize = 13.sp, modifier = Modifier.width(96.dp))
        Text(value, color = TextBody, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

private fun fileBadges(f: FileInfo?): List<String> {
    f ?: return emptyList()
    val res = f.resolution?.substringAfter("x")?.toIntOrNull()?.let {
        when { it >= 2000 -> "4K"; it >= 1000 -> "1080p"; it >= 700 -> "720p"; else -> "SD" }
    } ?: f.quality
    return listOfNotNull(res, f.hdr?.takeIf { it.isNotBlank() && it != "SDR" }, f.videoCodec, f.audio?.takeIf { it.isNotBlank() })
}

@Composable
private fun ActionButton(text: String, primary: Boolean = false, modifier: Modifier = Modifier, onClick: () -> Unit) {
    if (primary) PrimaryButton(onClick = onClick, modifier = modifier) { Text(text) }
    else SecondaryButton(onClick = onClick, modifier = modifier) { Text(text) }
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
private fun CastRow(app: AppState, meta: Meta?) {
    val people = (meta?.crew?.filter { it.role in listOf("Director", "Creator") } ?: emptyList()) + (meta?.cast ?: emptyList())
    if (people.isEmpty()) return
    DetailShelf("Cast & crew") {
        LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            items(people.size) { i -> PersonCard(people[i]) { app.openPerson(people[i].id) } }
        }
    }
}

@Composable
fun PersonCard(c: Credit, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Column(modifier.width(112.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Card(
            onClick = onClick,
            modifier = Modifier.size(104.dp),
            shape = CardDefaults.shape(CircleShape),
            scale = CardDefaults.scale(focusedScale = 1.1f),
            border = CardDefaults.border(focusedBorder = Border(BorderStroke(3.dp, Accent), shape = CircleShape)),
            colors = CardDefaults.colors(containerColor = Navy700),
        ) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text((c.name ?: "?").split(" ").mapNotNull { it.firstOrNull()?.toString() }.take(2).joinToString(""),
                    fontSize = 28.sp, color = Muted)
                AsyncImage(c.photo, c.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(c.name ?: "", color = TextHi, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(c.role, color = Muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
private fun TrailerRow(trailers: List<Trailer>) {
    if (trailers.isEmpty()) return
    val context = LocalContext.current
    var note by remember { mutableStateOf<String?>(null) }
    DetailShelf("Trailers & extras") {
        LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            items(trailers.size) { i ->
                val t = trailers[i]
                LandscapeCard(image = t.thumb, title = t.name ?: "Trailer", caption = "▶ ${t.type ?: "Video"} · YouTube", width = 260.dp) {
                    if (!openTrailer(context, t.key)) note = "Install YouTube or SmartTube to watch trailers."
                }
            }
        }
        note?.let { Text(it, color = Gold, fontSize = 13.sp, modifier = Modifier.padding(start = 64.dp)) }
    }
}

// ---------------------------------------------------------------- rows: data loaded once per page

private fun similarKey(kind: String, id: Int) = "similar:$kind:$id"
private suspend fun loadSimilar(app: AppState, kind: String, id: Int): List<MediaItem> = app.api.similar(kind, id).items

private fun castCrewPeople(meta: Meta) =
    (meta.crew.filter { it.role in listOf("Director", "Creator") }.take(1) + meta.cast.take(3)).distinctBy { it.id }
private fun castCrewKey(meta: Meta, exclude: Int?) = "castcrew:${castCrewPeople(meta).joinToString(",") { it.id.toString() }}:$exclude"
private suspend fun loadCastCrew(app: AppState, meta: Meta, exclude: Int?): List<MediaItem> {
    val lists = coroutineScope {
        castCrewPeople(meta).map { p -> async { runCatching { app.api.person(p.id).knownFor }.getOrDefault(emptyList()) } }
            .map { it.await() }
    }
    // Interleave: 1st of each person, then 2nd of each… so every name is represented early.
    val merged = LinkedHashMap<String, MediaItem>()
    val max = lists.maxOfOrNull { it.size } ?: 0
    for (i in 0 until max) for (l in lists) l.getOrNull(i)?.let { m ->
        val k = "${m.type}:${m.tmdbId}"
        if (m.tmdbId != exclude && !merged.containsKey(k)) merged[k] = m
    }
    return merged.values.take(30)
}

private fun companyKey(kind: String, c: Company, exclude: Int?) = "company:$kind:${c.id}:$exclude"
private suspend fun loadCompany(app: AppState, kind: String, c: Company, exclude: Int?): List<MediaItem> =
    app.api.moreFromCompany(kind, c).items.filter { it.tmdbId != exclude }

private fun personKey(id: Int, exclude: Int?) = "person:$id:$exclude"
private suspend fun loadPerson(app: AppState, id: Int, exclude: Int?): List<MediaItem> =
    app.api.person(id).knownFor.filter { it.tmdbId != exclude }.take(20)

private fun reviewsKey(kind: String, id: Int) = "reviews:$kind:$id"
private suspend fun loadReviews(app: AppState, kind: String, id: Int): List<com.streaminc.tv.data.Review> =
    app.api.reviews(kind, id).reviews

/** Row data from the page-wide store; loads it if nobody has yet. */
@Suppress("UNCHECKED_CAST")
@Composable
private fun <T : Any> rememberRow(app: AppState, key: String, load: suspend () -> T): T? {
    LaunchedEffect(key) {
        if (!app.rowData.containsKey(key)) runCatching { load() }.getOrNull()?.let { app.putRow(key, it) }
    }
    return app.rowData[key] as T?
}

/** Start loading every row of the page as soon as it opens, so rows are ready before the D-pad gets there. */
@Composable
private fun PrefetchRows(app: AppState, kind: String, tmdbId: Int?, meta: Meta?, lead: Credit?, maker: Credit?) {
    LaunchedEffect(kind, tmdbId, meta) {
        tmdbId ?: return@LaunchedEffect
        val jobs = mutableListOf<Pair<String, suspend () -> Any>>(
            similarKey(kind, tmdbId) to { loadSimilar(app, kind, tmdbId) },
            reviewsKey(kind, tmdbId) to { loadReviews(app, kind, tmdbId) },
        )
        if (meta != null) {
            if (castCrewPeople(meta).isNotEmpty()) jobs += castCrewKey(meta, tmdbId) to { loadCastCrew(app, meta, tmdbId) }
            meta.companies.firstOrNull()?.let { c -> jobs += companyKey(kind, c, tmdbId) to { loadCompany(app, kind, c, tmdbId) } }
            listOfNotNull(lead, maker).forEach { p -> jobs += personKey(p.id, tmdbId) to { loadPerson(app, p.id, tmdbId) } }
        }
        coroutineScope {
            jobs.filter { !app.rowData.containsKey(it.first) }.forEach { (k, load) ->
                launch { runCatching { load() }.getOrNull()?.let { app.putRow(k, it) } }
            }
        }
    }
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
private fun SimilarRow(app: AppState, kind: String, tmdbId: Int?) {
    tmdbId ?: return
    val items = rememberRow(app, similarKey(kind, tmdbId)) { loadSimilar(app, kind, tmdbId) } ?: return
    if (items.isEmpty()) return
    DetailShelf("More like this") {
        LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            items(items.size) { i -> CaptionedPoster(items[i]) { app.open(items[i]) } }
        }
    }
}

/** "Mission: Impossible Collection · 5 of 8 on your server": the other films, and the whole collection's page. */
@OptIn(ExperimentalComposeUiApi::class)
@Composable
private fun CollectionRow(app: AppState, meta: Meta?, tmdbId: Int?) {
    val cid = meta?.collectionId ?: return
    val c = rememberRow(app, "collection:$cid") { app.api.collection(cid) } ?: return
    val others = c.items.filter { it.tmdbId != tmdbId }
    if (others.isEmpty()) return
    DetailShelf(c.title) {
        LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            item {
                LandscapeCard(image = c.fanart ?: c.poster, title = "The whole collection", caption = c.caption,
                    badge = if (c.missing.isNotEmpty()) "${c.missing.size} missing" else "✓ complete",
                    width = 300.dp) { app.openCollection(cid) }
            }
            items(others.size) { i -> CaptionedPoster(others[i]) { app.open(others[i]) } }
        }
    }
}

// ---------------------------------------------------------------- collection

/** A collection's page: every film in order, which are here, and "Get the N missing" in one go. */
@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun CollectionScreen(app: AppState, id: Int) {
    var version by remember { mutableStateOf(0) }
    val loaded = rememberLoad(id, version) { app.api.collection(id) }
    LoadView(loaded) { c ->
        val first = remember { FocusRequester() }
        val scope = rememberCoroutineScope()
        var busy by remember { mutableStateOf(false) }
        AppBackground {
            c.fanart?.let {
                AsyncImage(it, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxWidth().height(420.dp))
                Box(Modifier.fillMaxWidth().height(420.dp).background(Brush.verticalGradient(0f to Navy950.copy(alpha = 0.35f), 1f to Navy950)))
            }
            MinimalScroll {
                LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 220.dp)) {
                    item {
                        Column(Modifier.padding(start = 64.dp, top = 120.dp, end = 64.dp)) {
                            Text(c.title, fontSize = 38.sp, fontWeight = FontWeight.Bold, color = TextHi)
                            Text(c.caption, color = Gold, fontSize = 15.sp)
                            Spacer(Modifier.height(12.dp))
                            if (c.overview.isNotBlank()) Text(c.overview, color = TextBody, fontSize = 14.sp, lineHeight = 21.sp,
                                maxLines = 4, overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(0.7f))
                            Spacer(Modifier.height(16.dp))
                            if (c.missing.isNotEmpty() && app.requestsEnabled) {
                                PrimaryButton(onClick = {
                                    if (!busy) { busy = true; scope.launch {
                                        runCatching { app.api.collectionGet(id) }
                                            .onSuccess { r -> app.toast(if (r.requested.isEmpty()) "Nothing to get" else "Getting " + r.requested.joinToString(", ")); app.invalidateHome(); version++ }
                                            .onFailure { e -> app.toast(e.message ?: "Couldn't get them") }
                                        busy = false
                                    } }
                                }, modifier = Modifier.focusRequester(first)) {
                                    Text(if (busy) "Asking…" else "↓  Get the ${c.missing.size} missing")
                                }
                            }
                        }
                    }
                    item {
                        DetailShelf("Films") {
                            LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
                                horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                                items(c.items.size) { i ->
                                    val it = c.items[i]
                                    Column(Modifier.width(132.dp)) {
                                        PosterTile(it, (if (i == 0 && (c.missing.isEmpty() || !app.requestsEnabled)) Modifier.focusRequester(first) else Modifier).width(132.dp)) { app.open(it) }
                                        Spacer(Modifier.height(8.dp))
                                        Text(it.title ?: "", color = TextHi, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                        Text(it.caption ?: listOfNotNull(it.year?.toString(), if (it.hasFile) "● on your server" else if (it.inLibrary) "wanted" else null).joinToString(" · "),
                                            color = if (it.hasFile) Accent else Muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        InitialFocus(first)
    }
}

/** Poster with title and year underneath (Plex-style tile). */
@Composable
fun CaptionedPoster(item: MediaItem, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Column(Modifier.width(132.dp)) {
        PosterTile(item, modifier.width(132.dp), onClick = onClick)
        Spacer(Modifier.height(8.dp))
        Text(item.title ?: "", color = TextHi, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(listOfNotNull(item.year?.toString(), item.role?.ifBlank { null }).joinToString(" · "),
            color = Muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** "More from this cast & crew": the director's and the main actors' other work, merged (like Plex). */
@Composable
private fun CastCrewWorkRow(app: AppState, meta: Meta?, excludeTmdbId: Int?) {
    meta ?: return
    if (castCrewPeople(meta).isEmpty()) return
    val items = rememberRow(app, castCrewKey(meta, excludeTmdbId)) { loadCastCrew(app, meta, excludeTmdbId) } ?: return
    PosterShelf("More from this cast & crew", items, app)
}

/** ⟳ Refresh metadata: Radarr/Sonarr re-read the title, cached TMDB data is dropped, the page reloads. */
@Composable
private fun RefreshButton(app: AppState, action: suspend () -> Unit) {
    val scope = rememberCoroutineScope()
    var state by remember { mutableStateOf<String?>(null) }
    SecondaryButton(onClick = {
        if (state == "…") return@SecondaryButton
        state = "…"
        scope.launch {
            state = try { app.rowData.clear(); action(); app.invalidateHome(); "✓" } catch (e: Exception) { "✗" }
            delay(2500); state = null
        }
    }) {
        Text(when (state) { "…" -> "⟳  Refreshing…"; "✓" -> "✓  Refreshed"; "✗" -> "✗  Refresh failed"; else -> "⟳  Refresh" })
    }
}

/** "＋ My list" / "✓ In my list" toggle. */
@Composable
private fun MyListButton(app: AppState, item: MediaItem) {
    var inList by remember(item) { mutableStateOf(app.prefs.inMyList(item)) }
    SecondaryButton(onClick = {
        inList = app.prefs.toggleMyList(item)
    }) { Text(if (inList) "✓  In my list" else "＋  My list") }
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
private fun PosterShelf(title: String, items: List<MediaItem>, app: AppState) {
    if (items.isEmpty()) return
    DetailShelf(title) {
        LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            items(items.size) { i -> CaptionedPoster(items[i]) { app.open(items[i]) } }
        }
    }
}


/** More from the same studio (movies) / TV network (series). */
@Composable
private fun CompanyRow(app: AppState, kind: String, meta: Meta?, excludeTmdbId: Int?) {
    val company = meta?.companies?.firstOrNull() ?: return
    val items = rememberRow(app, companyKey(kind, company, excludeTmdbId)) {
        loadCompany(app, kind, company, excludeTmdbId)
    } ?: return
    PosterShelf("More from ${company.name ?: "this studio"}", items, app)
}

/** More with an actor / from a director, from their filmography. */
@Composable
private fun PersonWorkRow(app: AppState, person: Credit?, prefix: String, excludeTmdbId: Int?) {
    person ?: return
    val items = rememberRow(app, personKey(person.id, excludeTmdbId)) { loadPerson(app, person.id, excludeTmdbId) } ?: return
    PosterShelf("$prefix ${person.name}", items, app)
}

/** Reader reviews ("Recenzii") from TMDB; OK opens the full review. */
@OptIn(ExperimentalComposeUiApi::class)
@Composable
private fun ReviewsRow(app: AppState, kind: String, tmdbId: Int?) {
    tmdbId ?: return

    var open by remember { mutableStateOf<com.streaminc.tv.data.Review?>(null) }
    val loaded = rememberRow(app, reviewsKey(kind, tmdbId)) { loadReviews(app, kind, tmdbId) } ?: return
    if (loaded.isEmpty()) {
        DetailShelf("Reviews") {
            Text("No reviews on TMDB yet.", color = Muted, fontSize = 14.sp,
                modifier = Modifier.padding(start = 52.dp, top = 8.dp).readable().padding(horizontal = 12.dp, vertical = 6.dp))
        }
        return
    }
    val reviews = loaded
    DetailShelf("Reviews") {
        LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            items(reviews.size) { i ->
                val r = reviews[i]
                Card(
                    onClick = { open = r },
                    modifier = Modifier.width(380.dp).height(190.dp),
                    shape = CardDefaults.shape(RoundedCornerShape(14.dp)),
                    scale = CardDefaults.scale(focusedScale = 1.04f),
                    border = CardDefaults.border(focusedBorder = Border(BorderStroke(3.dp, Accent), shape = RoundedCornerShape(14.dp))),
                    colors = CardDefaults.colors(containerColor = Navy800.copy(alpha = 0.85f)),
                ) {
                    Column(Modifier.padding(16.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(r.author, color = TextHi, fontWeight = FontWeight.SemiBold, fontSize = 14.sp,
                                maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                            r.rating?.let { Text("★ ${"%.0f".format(it)}/10", color = Gold, fontSize = 13.sp) }
                        }
                        r.date?.let { Text(it, color = Muted, fontSize = 11.sp) }
                        Spacer(Modifier.height(6.dp))
                        Text(r.content, color = TextBody, fontSize = 13.sp, lineHeight = 18.sp, maxLines = 6,
                            overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }
    }
    open?.let { r -> ReviewDialog(r) { open = null } }
}

@Composable
private fun ReviewDialog(r: com.streaminc.tv.data.Review, onClose: () -> Unit) {
    val scroll = androidx.compose.foundation.rememberScrollState()
    val scope = rememberCoroutineScope()
    val focus = remember { FocusRequester() }
    androidx.activity.compose.BackHandler(onBack = onClose)
    androidx.compose.ui.window.Dialog(onDismissRequest = onClose,
        properties = androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth = false)) {
        Box(Modifier.fillMaxSize().background(Navy950.copy(alpha = 0.85f)), contentAlignment = Alignment.Center) {
            Column(
                Modifier.fillMaxWidth(0.7f).fillMaxHeight(0.8f).background(Navy800, RoundedCornerShape(18.dp))
                    .padding(28.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(r.author, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.weight(1f))
                    r.rating?.let { Text("★ ${"%.0f".format(it)}/10", color = Gold, fontSize = 16.sp) }
                }
                r.date?.let { Text(it, color = Muted, fontSize = 12.sp) }
                Spacer(Modifier.height(12.dp))
                // ▲/▼ scroll the text.
                Box(
                    Modifier.weight(1f).focusRequester(focus)
                        .onKeyEvent { e ->
                            if (e.type != KeyEventType.KeyDown) return@onKeyEvent false
                            when (e.key) {
                                Key.DirectionDown -> { scope.launch { scroll.animateScrollBy(220f) }; true }
                                Key.DirectionUp -> { scope.launch { scroll.animateScrollBy(-220f) }; true }
                                Key.DirectionCenter, Key.Enter -> { onClose(); true }
                                else -> false
                            }
                        }
                        .focusable()
                        .verticalScroll(scroll)
                ) {
                    Text(r.content, color = TextBody, fontSize = 16.sp, lineHeight = 24.sp)
                }
                Spacer(Modifier.height(10.dp))
                Text("▲ ▼ to scroll · OK or Back to close", color = Muted, fontSize = 12.sp)
            }
        }
    }
    LaunchedEffect(Unit) { delay(80); runCatching { focus.requestFocus() } }
}

@Composable
private fun DetailShelf(title: String, content: @Composable () -> Unit) {
    Column(Modifier.padding(top = 18.dp)) {
        Text(title, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi, modifier = Modifier.padding(start = 64.dp))
        content()
    }
}

/**
 * Lets the D-pad stop on information that has no button (Details, "No reviews yet"), so ▼ always reaches the end
 * of a page through normal TV navigation and ▲ walks back row by row. A soft outline shows where you are.
 */
@Composable
private fun Modifier.readable(): Modifier {
    var focused by remember { mutableStateOf(false) }
    return this.onFocusChanged { focused = it.isFocused }.focusable()
        .border(2.dp, if (focused) Accent.copy(alpha = 0.7f) else Color.Transparent, RoundedCornerShape(14.dp))
}

@Composable
private fun DetailsPanel(rows: List<Pair<String, String?>>) {
    val shown = rows.filter { !it.second.isNullOrBlank() }
    if (shown.isEmpty()) return
    Column(Modifier.padding(start = 64.dp, end = 64.dp, top = 22.dp)) {
        Text("Details", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = TextHi)
        Spacer(Modifier.height(8.dp))
        Column(Modifier.fillMaxWidth(0.7f).readable().background(Navy800.copy(alpha = 0.6f), RoundedCornerShape(14.dp)).padding(18.dp)) {
            shown.forEach { (k, v) ->
                Row(Modifier.padding(vertical = 3.dp)) {
                    Text(k, color = Muted, fontSize = 13.sp, modifier = Modifier.width(150.dp))
                    Text(v!!, color = TextBody, fontSize = 13.sp)
                }
            }
        }
    }
}

// ---------------------------------------------------------------- movie

@Composable
fun MovieScreen(app: AppState, tmdbId: Int) {
    var version by remember { mutableIntStateOf(0) }
    val loaded = rememberLoad(tmdbId, version) { app.api.movie(tmdbId) }
    var status by remember { mutableStateOf<StreamStatus?>(null) }
    LaunchedEffect(tmdbId) {
        while (true) {
            delay(4000)
            runCatching { app.api.status("movie", tmdbId) }.onSuccess { status = it }
        }
    }
    val meta = rememberMeta(app, "movie", tmdbId, version)
    PrefetchRows(app, "movie", tmdbId, meta, meta?.cast?.firstOrNull(), meta?.crew?.firstOrNull { it.role == "Director" })
    val context = LocalContext.current
    LoadView(loaded) { m ->
        val st = status ?: m.status
        var chosenRoot by remember(m) { mutableStateOf(m.rootFolder) }
        val target = PlayTarget("movie", tmdbId, listOfNotNull(m.title, m.year?.let { "($it)" }).joinToString(" "),
            m.fanart ?: m.poster, root = if (m.inLibrary) null else chosenRoot)
        val resume = remember { app.prefs.progressFor(target) }
        val primary = remember { FocusRequester() }
        var note by remember { mutableStateOf<String?>(null) }
        val runtime = meta?.runtime ?: m.runtime
        val listState = androidx.compose.foundation.lazy.rememberLazyListState()
        val scope = rememberCoroutineScope()
        val myItem = MediaItem(type = "movie", id = tmdbId, tmdbId = tmdbId, title = m.title, year = m.year,
            overview = m.overview, poster = m.poster, fanart = m.fanart, rating = m.rating, genres = m.genres,
            inLibrary = m.inLibrary, hasFile = m.hasFile)
        Box(Modifier.fillMaxSize()) {
            DetailArt(m.fanart)
            MinimalScroll {
                LazyColumn(Modifier.fillMaxSize(), state = listState, contentPadding = PaddingValues(bottom = 220.dp)) {
                    item {
                        // Focus on the top buttons always shows the whole top of the page.
                        Column(Modifier.padding(start = 64.dp, top = 44.dp, end = 64.dp)
                            .onFocusChanged { if (it.hasFocus) scope.launch { listState.animateScrollToItem(0) } }) {
                            TitleBlock(
                                title = m.title ?: "",
                                metaLine = listOfNotNull(m.year?.toString(), runtime?.takeIf { it > 0 }?.let { "${it / 60}h ${it % 60}m" },
                                    (meta?.genres?.ifEmpty { null } ?: m.genres).take(3).joinToString(", ").ifBlank { null }),
                                rating = m.rating, imdb = m.imdbRating, tmdb = meta?.tmdbRating,
                                cert = meta?.certification?.ifBlank { null } ?: m.certification,
                                badges = fileBadges(m.file),
                                tagline = meta?.tagline ?: "", overview = meta?.overview?.ifBlank { null } ?: m.overview,
                                more = meta?.ratings ?: emptyList(),
                            )
                            CreditsLine(meta)
                            Spacer(Modifier.height(14.dp))
                            StatusLine(st)
                            Spacer(Modifier.height(16.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                PlayActions(app, target, st, resume?.positionMs, primary)
                                meta?.trailers?.firstOrNull()?.let { t ->
                                    ActionButton("▷  Trailer") {
                                        if (!openTrailer(context, t.key)) note = "Install YouTube or SmartTube to watch trailers."
                                    }
                                }
                                // Only while nothing is there yet: never a second copy of something on the server or downloading.
                                if (app.requestsEnabled && !m.hasFile && !st.playable && st.state !in setOf("ready", "downloading", "searching"))
                                    ActionButton("☰  Choose stream") { app.openSources(target) }
                                // Watch & burn: watch it without keeping it (not added to the library, no seeding)
                                if (app.burnEnabled && !m.hasFile && !st.playable)
                                    ActionButton("🔥  Watch & burn") { app.openSources(target.copy(burn = true)) }
                                MyListButton(app, myItem)
                                val seen = app.watchVersion >= 0 && app.prefs.isWatched("movie:$tmdbId")
                                ActionButton(if (seen) "✓  Watched" else "○  Mark watched") { app.setWatched(listOf("movie:$tmdbId"), !seen) }
                                RefreshButton(app) { app.api.refresh("movie", tmdbId); version++ }
                            }
                            note?.let { Text(it, color = Gold, fontSize = 13.sp) }
                            LibraryPicker(m.roots, chosenRoot, m.inLibrary, onSelect = { chosenRoot = it },
                                check = { root -> app.api.moveStatus("movie", tmdbId, root) }) { root ->
                                app.api.move("movie", tmdbId, root)
                                chosenRoot = root
                            }
                        }
                    }
                    item { CastRow(app, meta) }
                    item { TrailerRow(meta?.trailers ?: emptyList()) }
                    item { CollectionRow(app, meta, tmdbId) }
                    item { SimilarRow(app, "movie", tmdbId) }
                    item { CastCrewWorkRow(app, meta, tmdbId) }
                    item { CompanyRow(app, "movie", meta, tmdbId) }
                    item { PersonWorkRow(app, meta?.cast?.firstOrNull(), "More with", tmdbId) }
                    item { PersonWorkRow(app, meta?.crew?.firstOrNull { it.role == "Director" }, "More from", tmdbId) }
                    item { ReviewsRow(app, "movie", tmdbId) }
                    item {
                        DetailsPanel(listOf(
                            "Released" to meta?.releaseDate,
                            "Studio" to (meta?.studios?.joinToString(", ")?.ifBlank { null } ?: m.studio),
                            "Collection" to meta?.collection,
                            "IMDb" to (meta?.imdbId ?: m.imdbId),
                            "File" to m.file?.let { f -> listOfNotNull(f.quality, f.resolution, f.videoCodec, f.hdr, f.audio).joinToString(" · ") },
                            "Size" to m.file?.size?.let { formatBytes(it) },
                            "Release group" to m.file?.releaseGroup,
                            "Audio languages" to m.file?.audioLanguages,
                            "Subtitles in file" to m.file?.subtitles,
                        ))
                    }
                }
            }
        }
        InitialFocus(primary)
    }
}

@Composable
private fun PlayActions(app: AppState, target: PlayTarget, st: StreamStatus, resumeMs: Long?, primary: FocusRequester) {
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    when {
        st.playable -> {
            PrimaryButton(onClick = { app.play(target) }, modifier = Modifier.focusRequester(primary)) {
                Text(if (resumeMs != null) "▶  Resume from ${formatTime(resumeMs)}" else "▶  Play")
            }
            if (resumeMs != null) {
                SecondaryButton(onClick = {
                    app.prefs.saveProgress(target, 0, 1)
                    app.play(target)
                }) { Text("↺  From start") }
            }
        }
        st.state == "downloading" || st.state == "searching" ->
            PrimaryButton(onClick = { app.openPrepare(target) }, modifier = Modifier.focusRequester(primary)) {
                Text("▶  Watch when ready")
            }
        !app.requestsEnabled -> PrimaryButton(
            onClick = { app.toast("Not on the server yet. Ask the owner to get it.") },
            modifier = Modifier.focusRequester(primary),
        ) { Text("Not on the server yet") }
        else -> PrimaryButton(
            onClick = {
                busy = true
                scope.launch {
                    runCatching { app.api.autoSearch(target.kind, target.id, target.root) }
                    busy = false
                    app.openPrepare(target)
                }
            },
            modifier = Modifier.focusRequester(primary),
        ) { Text(if (busy) "Starting…" else "▶  Play") }
    }
}

// ---------------------------------------------------------------- series

@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun SeriesScreen(app: AppState, id: Int, byTmdb: Boolean = false) {
    var reloadKey by remember { mutableIntStateOf(0) }
    val loaded = rememberLoad(id, reloadKey) { if (byTmdb) app.api.seriesByTmdb(id) else app.api.series(id) }
    val scope = rememberCoroutineScope()
    LoadView(loaded) { s ->
        val tvdbId = s.tvdbId ?: id
        val meta = rememberMeta(app, "tv", s.tmdbId, reloadKey)
        PrefetchRows(app, "tv", s.tmdbId, meta, meta?.cast?.firstOrNull(), meta?.crew?.firstOrNull { it.role == "Creator" })
        val context = LocalContext.current
        var seasonIdx by rememberSaveable { mutableIntStateOf(
            s.seasons.indexOfFirst { it.seasonNumber > 0 }.coerceAtLeast(0)
        ) }
        val primary = remember { FocusRequester() }
        var chosenRoot by remember(s) { mutableStateOf(s.rootFolder) }
        var adding by remember { mutableStateOf(false) }
        var addError by remember { mutableStateOf<String?>(null) }
        var focusedEp by remember { mutableStateOf<Episode?>(null) }
        var note by remember { mutableStateOf<String?>(null) }

        fun target(e: Episode) = PlayTarget(
            "episode", e.id, "${s.title} · S%02dE%02d · %s".format(e.seasonNumber, e.episodeNumber, e.title),
            e.still ?: s.fanart, tvdbId,
        )
        fun openEpisode(e: Episode) = when {
            e.hasFile -> app.play(target(e))
            e.downloading -> app.openPrepare(target(e))
            !app.requestsEnabled -> { note = "Not on the server yet. Ask the owner to get it." }
            else -> app.openSources(target(e))
        }

        val season = s.seasons.getOrNull(seasonIdx)
        // "Play" = next episode to watch: first with progress, else first unwatched ready one, else first.
        val nextUp = remember(s, seasonIdx, app.watchVersion) {
            val eps = s.seasons.flatMap { it.episodes }.filter { it.seasonNumber > 0 }
            val seen = { e: Episode -> app.prefs.isWatched("episode:${e.id}") }
            eps.firstOrNull { app.prefs.progressFor(target(it)) != null }
                // After the last episode you watched: the next one.
                ?: eps.indexOfLast(seen).takeIf { it >= 0 }?.let { eps.getOrNull(it + 1) }
                ?: eps.firstOrNull { it.hasFile && !seen(it) } ?: eps.firstOrNull()
        }

        val listState = androidx.compose.foundation.lazy.rememberLazyListState()
        val myItem = MediaItem(type = "series", id = tvdbId, tmdbId = s.tmdbId, tvdbId = tvdbId, title = s.title,
            year = s.year, overview = s.overview, poster = s.poster, fanart = s.fanart, rating = s.rating,
            genres = s.genres, inLibrary = s.inLibrary)
        Box(Modifier.fillMaxSize()) {
            DetailArt(s.fanart)
            MinimalScroll {
                LazyColumn(Modifier.fillMaxSize(), state = listState, contentPadding = PaddingValues(bottom = 220.dp)) {
                    item {
                        Column(Modifier.padding(start = 64.dp, top = 44.dp, end = 64.dp)
                            .onFocusChanged { if (it.hasFocus) scope.launch { listState.animateScrollToItem(0) } }) {
                            TitleBlock(
                                title = s.title ?: "",
                                metaLine = listOfNotNull(s.year?.toString(), s.network,
                                    meta?.seasons?.let { "$it season${if (it > 1) "s" else ""}" },
                                    (meta?.genres?.ifEmpty { null } ?: s.genres).take(3).joinToString(", ").ifBlank { null }),
                                rating = s.rating, imdb = null, tmdb = meta?.tmdbRating, cert = meta?.certification,
                                badges = listOfNotNull(meta?.status, meta?.nextEpisode?.let { "Next: $it" }),
                                tagline = meta?.tagline ?: "", overview = meta?.overview?.ifBlank { null } ?: s.overview,
                                more = meta?.ratings ?: emptyList(),
                            )
                            CreditsLine(meta)
                            Spacer(Modifier.height(16.dp))
                            if (!s.inLibrary) {
                                Text("Add it to Sonarr to see the episodes. Nothing downloads until you pick one.", color = Muted)
                                Spacer(Modifier.height(12.dp))
                                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                    PrimaryButton(onClick = {
                                        if (!app.requestsEnabled) { addError = "Not on the server yet. Ask the owner to add it."; return@PrimaryButton }
                                        adding = true
                                        scope.launch {
                                            try { app.api.addSeries(tvdbId, chosenRoot); reloadKey++ } catch (e: Exception) { addError = e.message }
                                            adding = false
                                        }
                                    }, modifier = Modifier.focusRequester(primary)) { Text(if (adding) "Adding…" else "＋  Show episodes") }
                                    MyListButton(app, myItem)
                                    meta?.trailers?.firstOrNull()?.let { t ->
                                        ActionButton("▷  Trailer") { if (!openTrailer(context, t.key)) note = "Install YouTube or SmartTube." }
                                    }
                                }
                                LibraryPicker(s.roots, chosenRoot, false, onSelect = { chosenRoot = it }) { }
                                addError?.let { Text(it, color = SoftRed) }
                            } else {
                                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                    nextUp?.let { e ->
                                        val p = app.prefs.progressFor(target(e))
                                        PrimaryButton(onClick = { openEpisode(e) }, modifier = Modifier.focusRequester(primary)) {
                                            Text((if (p != null) "▶  Resume " else "▶  Play ") + "S%02dE%02d".format(e.seasonNumber, e.episodeNumber))
                                        }
                                    }
                                    meta?.trailers?.firstOrNull()?.let { t ->
                                        ActionButton("▷  Trailer") { if (!openTrailer(context, t.key)) note = "Install YouTube or SmartTube." }
                                    }
                                    MyListButton(app, myItem)
                                    RefreshButton(app) { app.api.refresh("series", tvdbId, s.tmdbId); reloadKey++ }
                                }
                                LibraryPicker(s.roots, chosenRoot, true, onSelect = {},
                                    check = { root -> app.api.moveStatus("series", tvdbId, root) }) { root ->
                                    app.api.move("series", tvdbId, root)
                                    chosenRoot = root
                                }
                            }
                            note?.let { Text(it, color = Gold, fontSize = 13.sp) }
                        }
                    }
                    if (s.inLibrary) {
                        item {
                            LazyRow(Modifier.focusRestorer().padding(top = 20.dp),
                                contentPadding = PaddingValues(horizontal = 64.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                items(s.seasons.size) { i ->
                                    val n = s.seasons[i].seasonNumber
                                    TabButton(selected = i == seasonIdx, onClick = { seasonIdx = i }) {
                                        Text(if (n == 0) "Specials" else "Season $n")
                                    }
                                }
                                item {
                                    val keys = season?.episodes?.map { "episode:${it.id}" } ?: emptyList()
                                    val all = keys.isNotEmpty() && app.watchVersion >= 0 && keys.all { app.prefs.isWatched(it) }
                                    if (keys.isNotEmpty()) TabButton(selected = false, onClick = { app.setWatched(keys, !all) }) {
                                        Text(if (all) "↺  Mark season unwatched" else "✓  Mark season watched")
                                    }
                                }
                            }
                        }
                        item {
                            val eps = season?.episodes ?: emptyList()
                            LazyRow(Modifier.focusRestorer().padding(top = 8.dp),
                                contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
                                horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                                items(eps.size) { i ->
                                    val e = eps[i]
                                    val p = if (app.watchVersion >= 0) app.prefs.progressFor(target(e)) else null
                                    val seen = app.watchVersion >= 0 && app.prefs.isWatched("episode:${e.id}")
                                    LandscapeCard(
                                        image = e.still ?: s.fanart,
                                        title = "${e.episodeNumber}. ${e.title}",
                                        watched = seen,
                                        caption = when {
                                            seen -> "✓ Watched" + (e.airDate?.let { " · $it" } ?: "")
                                            e.hasFile -> "● Ready" + (e.airDate?.let { " · $it" } ?: "")
                                            e.downloading -> "↓ Downloading"
                                            else -> e.airDate ?: "Not downloaded"
                                        },
                                        progress = p?.let { it.positionMs.toFloat() / it.durationMs },
                                        width = 270.dp,
                                        onFocus = { focusedEp = e },
                                    ) { openEpisode(e) }
                                }
                            }
                            val fe = focusedEp?.takeIf { f -> eps.any { it.id == f.id } }
                            Text(
                                fe?.let { "S%02dE%02d · %s\n%s".format(it.seasonNumber, it.episodeNumber, it.title, it.overview) }
                                    ?: "Choose an episode",
                                color = TextBody, fontSize = 13.sp, maxLines = 3, overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.padding(start = 64.dp, top = 4.dp).fillMaxWidth(0.7f).heightIn(min = 54.dp),
                            )
                        }
                    }
                    item { CastRow(app, meta) }
                    item { TrailerRow(meta?.trailers ?: emptyList()) }
                    item { SimilarRow(app, "tv", s.tmdbId) }
                    item { CastCrewWorkRow(app, meta, s.tmdbId) }
                    item { CompanyRow(app, "tv", meta, s.tmdbId) }
                    item { PersonWorkRow(app, meta?.cast?.firstOrNull(), "More with", s.tmdbId) }
                    item { PersonWorkRow(app, meta?.crew?.firstOrNull { it.role == "Creator" }, "More from", s.tmdbId) }
                    item { ReviewsRow(app, "tv", s.tmdbId) }
                    item {
                        DetailsPanel(listOf(
                            "First aired" to meta?.releaseDate,
                            "Network" to (meta?.studios?.joinToString(", ")?.ifBlank { null } ?: s.network),
                            "Status" to meta?.status,
                            "Next episode" to meta?.nextEpisode,
                            "Library" to s.roots.firstOrNull { it.path == chosenRoot }?.label,
                            "IMDb" to (meta?.imdbId ?: s.imdbId),
                        ))
                    }
                }
            }
        }
        InitialFocus(primary, s.inLibrary)
    }
}

// ---------------------------------------------------------------- person

@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun PersonScreen(app: AppState, personId: Int) {
    val loaded = rememberLoad(personId) { app.api.person(personId) }
    LoadView(loaded) { p ->
        val first = remember { FocusRequester() }
        var expanded by remember { mutableStateOf(false) }
        val longBio = p.biography.length > 500
        AppBackground {
            val listState = androidx.compose.foundation.lazy.rememberLazyListState()
            val scope = rememberCoroutineScope()
            MinimalScroll {
                LazyColumn(Modifier.fillMaxSize(), state = listState, contentPadding = PaddingValues(bottom = 220.dp)) {
                    item {
                        Row(Modifier.padding(start = 64.dp, top = 40.dp, end = 64.dp)
                            .onFocusChanged { if (it.hasFocus) scope.launch { listState.animateScrollToItem(0) } }) {
                            Box(Modifier.width(210.dp).aspectRatio(2f / 3f).clip(RoundedCornerShape(16.dp)).background(Navy700)) {
                                AsyncImage(p.photo, p.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                            }
                            Spacer(Modifier.width(36.dp))
                            Column(Modifier.fillMaxWidth()) {
                                Text(p.name ?: "", fontSize = 38.sp, fontWeight = FontWeight.Bold, color = TextHi)
                                Text(
                                    listOfNotNull(
                                        p.department,
                                        p.birthday?.let { "Born $it" + (p.placeOfBirth?.let { pl -> " in $pl" } ?: "") },
                                        p.deathday?.let { "Died $it" },
                                    ).joinToString("   ·   "),
                                    color = Muted, fontSize = 14.sp,
                                )
                                Spacer(Modifier.height(14.dp))
                                Text(p.biography.ifBlank { "No biography available." }, color = TextBody, fontSize = 14.sp,
                                    lineHeight = 21.sp, maxLines = if (expanded) 40 else 8, overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.fillMaxWidth(0.85f))
                                Spacer(Modifier.height(14.dp))
                                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                    if (longBio) {
                                        SecondaryButton(onClick = { expanded = !expanded }, modifier = Modifier.focusRequester(first)) {
                                            Text(if (expanded) "Show less" else "Read more")
                                        }
                                    }
                                    p.imdbId?.let { Chip("IMDb $it", Color(0xFFF5C518)) }
                                }
                            }
                        }
                    }
                    item {
                        DetailShelf("Known for") {
                            LazyRow(Modifier.focusRestorer(), contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
                                horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                                items(p.knownFor.size) { i ->
                                    val it = p.knownFor[i]
                                    Column(Modifier.width(118.dp)) {
                                        PosterTile(it, if (!longBio && i == 0) Modifier.focusRequester(first) else Modifier) { app.open(it) }
                                        Spacer(Modifier.height(6.dp))
                                        Text(it.title ?: "", color = TextHi, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                        Text(listOfNotNull(it.year?.toString(), it.role?.ifBlank { null })
                                            .joinToString(" · "), color = Muted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        InitialFocus(first)
    }
}

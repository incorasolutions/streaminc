package com.streaminc.tv.ui

import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.tween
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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.focusRestorer
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Border
import androidx.tv.material3.Card
import androidx.tv.material3.CardDefaults
import androidx.tv.material3.Glow
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.streaminc.tv.data.Discover
import com.streaminc.tv.data.DiscoverRow
import com.streaminc.tv.data.Library
import com.streaminc.tv.data.MediaItem
import com.streaminc.tv.data.WatchProgress
import kotlinx.coroutines.async
import kotlinx.coroutines.launch
import androidx.compose.runtime.rememberCoroutineScope
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import java.util.Locale

data class HomeData(
    val library: Library,
    val discover: Discover,
    val requests: List<com.streaminc.tv.data.RequestItem> = emptyList(),
)

/** What the spotlight shows: a library/discover title, or a "continue watching" entry. */
private data class Spot(val item: MediaItem?, val progress: WatchProgress? = null, val rowHint: String? = null)

@Composable
fun HomeScreen(app: AppState) {
    // Coming back (Back) shows the cached home instantly, at the same place; it refreshes after 15 min.
    // Shown right away from memory when coming back; only the library is needed to draw the screen.
    // Everything else (discovery rows, phone requests, Up next) has a time limit or loads in the background,
    // so a slow answer can never keep the home screen on "Loading…".
    val loaded = rememberLoad(instant = {
        app.homeCache?.takeIf { System.currentTimeMillis() - app.homeCachedAt < 15 * 60_000 }
    }) {
        val cached = app.homeCache
        if (cached != null && System.currentTimeMillis() - app.homeCachedAt < 15 * 60_000) cached
        else coroutineScope {
            val lib = async { app.api.library() }
            val disc = async {
                kotlinx.coroutines.withTimeoutOrNull(20_000) { runCatching { app.api.discover() }.getOrNull() }
                    ?: cached?.discover ?: Discover()
            }
            HomeData(lib.await(), disc.await(), cached?.requests ?: emptyList()).also {
                app.homeCache = it
                app.homeCachedAt = System.currentTimeMillis()
            }
        }
    }
    var requests by remember { mutableStateOf(app.homeCache?.requests ?: emptyList()) }
    var progress by remember { mutableStateOf(app.prefs.progressList()) }
    LaunchedEffect(Unit) {
        launch {
            // Phone requests: refreshed every minute while Home is open, so a finished one leaves the row.
            while (true) {
                kotlinx.coroutines.withTimeoutOrNull(8_000) { runCatching { app.api.requests().requests }.getOrNull() }?.let {
                    val before = requests.filter { r -> r.state != "ready" }.map { r -> r.type to (r.tmdbId ?: r.tvdbId) }.toSet()
                    val nowReady = it.any { r -> r.state == "ready" && (r.type to (r.tmdbId ?: r.tvdbId)) in before }
                    requests = it
                    app.homeCache = app.homeCache?.copy(requests = it)
                    // Something just finished: the library rows ("Recently added") reload next time.
                    if (nowReady) app.homeCachedAt = 0
                }
                delay(60_000)
            }
        }
        launch {
            kotlinx.coroutines.withTimeoutOrNull(10_000) { runCatching { app.fillUpNext() } }
            progress = app.prefs.progressList()
        }
    }
    var confirmExit by remember { mutableStateOf(false) }
    androidx.activity.compose.BackHandler(enabled = !confirmExit) { confirmExit = true }
    AppFrame(app, "home") {
        when (val s = loaded.state) {
            is Load.Loading -> SlowLoading(loaded.reload)
            is Load.Err -> ErrorView(s.message, loaded.reload)
            is Load.Ok -> {
                val data = remember(s.value, requests) { s.value.copy(requests = requests) }
                HomeFeed(app, data, progress, remember { app.prefs.myList() })
                RequestNotice(app, requests)
            }
        }
        BridgeNotice(app)
        if (confirmExit) ExitDialog(onStay = { confirmExit = false })
        else if (app.choosingProfile) WhoIsWatching(app)
        else UpdatePrompt(app)
    }
}

/** "Loading…", and after a few seconds an explanation and a Retry button instead of waiting forever. */
@Composable
private fun SlowLoading(retry: () -> Unit) {
    var slow by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { delay(8_000); slow = true }
    if (!slow) { CenterText("Loading…"); return }
    val focus = remember { FocusRequester() }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Still loading… the bridge is taking long to answer.", color = Muted)
            Spacer(Modifier.height(14.dp))
            PrimaryButton(onClick = retry, modifier = Modifier.focusRequester(focus)) { Text("⟳  Retry") }
        }
    }
    InitialFocus(focus)
}

/** "📱 New request from Ana: Dune" for a few seconds when something was requested since you last looked. */
@Composable
private fun RequestNotice(app: AppState, requests: List<com.streaminc.tv.data.RequestItem>) {
    val fresh = remember(requests) { requests.filter { it.at > app.prefs.lastRequestSeen } }
    var show by remember(requests) { mutableStateOf(fresh.isNotEmpty()) }
    LaunchedEffect(requests) {
        requests.maxOfOrNull { it.at }?.let { if (it > app.prefs.lastRequestSeen) app.prefs.lastRequestSeen = it }
        delay(8000); show = false
    }
    if (!show || fresh.isEmpty()) return
    val first = fresh.first()
    val text = "📱  New request" + (if (first.by.isNotBlank()) " from ${first.by}" else "") + ": ${first.title}" +
        (if (fresh.size > 1) " and ${fresh.size - 1} more" else "")
    Box(Modifier.fillMaxSize().padding(top = 28.dp), contentAlignment = Alignment.TopCenter) {
        Box(Modifier.background(Navy800.copy(alpha = 0.95f), RoundedCornerShape(12.dp)).padding(horizontal = 18.dp, vertical = 10.dp)) {
            Text(text, color = TextHi, fontSize = 14.sp)
        }
    }
}

/** If the bridge is older than the app, newer features (studio rows, reviews…) can't work: say so. */
@Composable
private fun BridgeNotice(app: AppState) {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val appVersion = remember { runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrNull() ?: "" }
    var bridge by remember { mutableStateOf(app.bridgeVersion) }
    LaunchedEffect(Unit) { app.loadFeatures() }
    LaunchedEffect(Unit) {
        if (bridge == null) {
            bridge = runCatching {
                app.api.health()["bridge"]?.let { (it as kotlinx.serialization.json.JsonPrimitive).content } ?: "older"
            }.getOrNull()
            app.bridgeVersion = bridge
        }
    }
    val b = bridge ?: return
    fun parts(v: String) = v.split(".").map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
    // Bridges from before the switch to 0.x numbering (1.x / 2.x) are older than any 0.x app.
    val preRenumber = parts(b).firstOrNull()?.let { it >= 1 } == true && parts(appVersion).firstOrNull() == 0
    val old = b == "older" || preRenumber || run {
        val x = parts(b); val y = parts(appVersion)
        // Compare major.minor only: app-only fixes (0.8.x) don't need a bridge update.
        (0 until 2).firstOrNull { (x.getOrNull(it) ?: 0) != (y.getOrNull(it) ?: 0) }
            ?.let { (x.getOrNull(it) ?: 0) < (y.getOrNull(it) ?: 0) } ?: false
    }
    app.update?.let { rel ->
        if (!old) {
            Box(Modifier.fillMaxSize().padding(start = 64.dp, top = 28.dp)) {
                Box(Modifier.background(Accent.copy(alpha = 0.16f), RoundedCornerShape(8.dp)).padding(horizontal = 12.dp, vertical = 6.dp)) {
                    Text("Update available: Streaminc ${rel.versionName} · Settings → Install update", color = Accent, fontSize = 12.sp)
                }
            }
            return
        }
    }
    if (!old) return
    Box(Modifier.fillMaxSize().padding(start = 64.dp, top = 28.dp)) {
        Box(Modifier.background(Gold.copy(alpha = 0.16f), RoundedCornerShape(8.dp)).padding(horizontal = 12.dp, vertical = 6.dp)) {
            Text("Bridge ${if (b == "older") "is older" else "v$b"} — update it to v$appVersion for all features " +
                "(studio & cast rows, reviews, refresh…)", color = Gold, fontSize = 12.sp)
        }
    }
}

/** Phone requests on their way, plus finished ones for one day ("✓ Available": OK plays it). After that they
 *  leave the row (they're in "Recently added"); requests removed from Radarr/Sonarr are gone at once. */
internal fun pendingRequests(all: List<com.streaminc.tv.data.RequestItem>, readyAt: (com.streaminc.tv.data.RequestItem) -> Long,
                             now: Long = System.currentTimeMillis() / 1000) =
    all.filter {
        when {
            it.status.startsWith("Not in ") -> false
            it.state == "ready" -> now - readyAt(it) < 86400
            else -> true
        }
    }

@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun HomeFeed(app: AppState, data: HomeData, continueWatching: List<WatchProgress>, myList: List<MediaItem> = emptyList()) {
    val rows = remember(data, myList) {
        listOfNotNull(
            // Only what's still on its way: a finished request is in "Recently added" instead.
            pendingRequests(data.requests, { app.prefs.requestReadyAt("${it.type}:${it.tmdbId ?: it.tvdbId}") })
                .takeIf { it.isNotEmpty() }?.let { r ->
                DiscoverRow("Requested from your phone", "On the way, or just arrived", "wide", r.map { it.toItem() })
            },
            myList.takeIf { it.isNotEmpty() }?.let { DiscoverRow("My list", "Saved for later", items = it) },
        ) + buildRows(data)
    }
    val first = remember { FocusRequester() }
    val scope = rememberCoroutineScope()
    // The card that had focus before you opened something; Back returns to it.
    val keys = remember(rows, continueWatching) {
        continueWatching.indices.map { "continue#$it" } + rows.flatMap { r -> r.items.indices.map { "${r.title}#$it" } }
    }
    val target = app.homeFocus?.takeIf { it in keys } ?: keys.firstOrNull()
    val initial = remember(data) {
        (app.homeSpot as? Spot)
            ?: continueWatching.firstOrNull()?.let { Spot(null, it) }
            ?: data.discover.hero.firstOrNull()?.let { Spot(it) }
            ?: rows.firstOrNull()?.items?.firstOrNull()?.let { Spot(it) }
    }
    var spot by remember { mutableStateOf(initial) }
    // Debounce: only swap the big artwork when focus rests for a moment (smooth when scrolling fast).
    var shownSpot by remember { mutableStateOf(initial) }
    LaunchedEffect(spot) { delay(180); shownSpot = spot; app.homeSpot = spot }
    fun mod(key: String) = if (key == target) Modifier.focusRequester(first) else Modifier
    fun focused(key: String, s: Spot) { spot = s; app.homeFocus = key }

    Box(Modifier.fillMaxSize()) {
        SpotlightArt(shownSpot)
        Column(Modifier.fillMaxSize()) {
            SpotlightInfo(shownSpot, Modifier.fillMaxWidth().height(250.dp))
            PivotScroll(offset = 46.dp) { // room for the row title + the focused card's glow
                LazyColumn(
                    Modifier.fillMaxSize(),
                    state = app.homeListState,
                    contentPadding = PaddingValues(bottom = 240.dp),
                ) {
                    if (continueWatching.isNotEmpty()) {
                        item(key = "continue") {
                            Shelf("Continue watching", "Jump back in") {
                                PivotScroll(offset = 64.dp) { LazyRow(
                                    Modifier.focusRestorer(),
                                    state = app.rowState("continue"),
                                    contentPadding = PaddingValues(start = 64.dp, end = 64.dp, top = 18.dp, bottom = 18.dp),
                                    horizontalArrangement = Arrangement.spacedBy(16.dp),
                                ) {
                                    items(continueWatching.size) { i ->
                                        val p = continueWatching[i]
                                        val key = "continue#$i"
                                        LandscapeCard(
                                            image = p.target.poster, title = p.target.title,
                                            caption = if (p.upNext) "Up next" else "${formatTime(p.positionMs)} of ${formatTime(p.durationMs)}",
                                            progress = if (p.upNext) null else p.positionMs.toFloat() / p.durationMs,
                                            badge = if (p.upNext) "▶ Up next" else null,
                                            modifier = mod(key),
                                            onFocus = { focused(key, Spot(null, p)) },
                                        ) { if (p.upNext) scope.launch { app.openUpNext(p.target) } else app.play(p.target) }
                                    }
                                } }
                            }
                        }
                    }
                    rows.forEach { row ->
                        item(key = "row:${row.title}") {
                            Shelf(row.title, row.subtitle) {
                                PivotScroll(offset = 64.dp) { LazyRow(
                                    Modifier.focusRestorer(),
                                    state = app.rowState(row.title),
                                    contentPadding = PaddingValues(start = 64.dp, end = 64.dp, top = 18.dp, bottom = 18.dp),
                                    horizontalArrangement = Arrangement.spacedBy(16.dp),
                                ) {
                                    items(row.items.size) { i ->
                                        val item = row.items[i]
                                        val key = "${row.title}#$i"
                                        val m = mod(key)
                                        val focus = { focused(key, Spot(item, rowHint = row.subtitle)) }
                                        when (row.style) {
                                            "wide" -> LandscapeCard(
                                                image = item.fanart ?: item.poster, title = item.title ?: "",
                                                caption = item.caption ?: listOfNotNull(
                                                    if (item.type == "series") "Series" else "Movie", item.year?.toString(),
                                                ).joinToString(" · "),
                                                badge = item.badge ?: if (item.hasFile) "● on disk" else null,
                                                modifier = m, onFocus = focus,
                                            ) { app.open(item) }
                                            else -> PosterTile(item, m, focus) { app.open(item) }
                                        }
                                    }
                                } }
                            }
                        }
                    }
                    if (rows.isEmpty() && continueWatching.isEmpty()) {
                        item {
                            Text(
                                "Nothing here yet. Use Search, or add a free TMDB key on the bridge setup page.",
                                color = Muted, modifier = Modifier.padding(64.dp),
                            )
                        }
                    }
                }
            }
        }
    }
    InitialFocus(first)
}

/** Discover rows with your own libraries mixed in after the first two. */
private fun buildRows(data: HomeData): List<DiscoverRow> {
    val disc = data.discover.rows
    fun rowsFor(items: List<MediaItem>, roots: List<com.streaminc.tv.data.RootFolder>, fallback: String, hint: String) =
        if (roots.size < 2) listOfNotNull(
            items.takeIf { it.isNotEmpty() }?.let { DiscoverRow(fallback, hint, items = it.take(60)) }
        ) else roots.mapNotNull { r ->
            val inRoot = items.filter { it.rootFolder == r.path }
            if (inRoot.isEmpty()) null
            else DiscoverRow(r.label, if (r.kids) "For the little ones" else hint, items = inRoot.take(60))
        }
    // Movies and series together, newest first; a series moves up when a new season/episodes arrive.
    val recent = (data.library.movies + data.library.series).filter { it.hasFile }
        .withIndex().sortedWith(compareByDescending<IndexedValue<MediaItem>> { it.value.addedAt ?: 0 }.thenBy { it.index })
        .map { it.value }.take(30)
    val lib = listOfNotNull(
        recent.takeIf { it.size >= 4 }?.let { DiscoverRow("Recently added", "New on your server", "wide", it) }
    ) + rowsFor(data.library.movies, data.library.movieRoots, "Your movies", "On your server, ready to play") +
        rowsFor(data.library.series, data.library.seriesRoots, "Your series", "Pick up where you left off")
    return disc.take(1) + lib + disc.drop(1)
}

// ---------------------------------------------------------------- spotlight (top panel)

@Composable
private fun SpotlightArt(spot: Spot?) {
    val url = spot?.item?.fanart ?: spot?.item?.poster ?: spot?.progress?.target?.poster
    Crossfade(targetState = url, animationSpec = tween(500), label = "spot-art") { u ->
        Box(Modifier.fillMaxSize()) {
            if (u != null) {
                AsyncImage(
                    u, null, contentScale = ContentScale.Crop,
                    modifier = Modifier.align(Alignment.TopEnd).fillMaxWidth(0.72f).fillMaxHeight(0.62f),
                )
            }
            Box(Modifier.fillMaxSize().background(
                Brush.horizontalGradient(0f to Navy900, 0.36f to Navy900, 0.62f to Navy900.copy(alpha = 0.55f), 1f to Color.Transparent)
            ))
            Box(Modifier.fillMaxSize().background(
                Brush.verticalGradient(0f to Color.Transparent, 0.4f to Navy900.copy(alpha = 0.6f), 0.6f to Navy900, 1f to Navy950)
            ))
        }
    }
}

@Composable
private fun SpotlightInfo(spot: Spot?, modifier: Modifier) {
    Crossfade(targetState = spot, animationSpec = tween(250), label = "spot-info", modifier = modifier) { s ->
        Column(Modifier.fillMaxSize().padding(start = 64.dp, top = 28.dp, end = 64.dp), verticalArrangement = Arrangement.Bottom) {
            val item = s?.item
            when {
                item != null -> {
                    s.rowHint?.let { Text(it.uppercase(Locale.getDefault()), color = Accent, fontSize = 11.sp, letterSpacing = 1.5.sp) }
                    Text(item.title ?: "", fontSize = 34.sp, fontWeight = FontWeight.Bold, color = TextHi,
                        maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(0.6f))
                    Spacer(Modifier.height(6.dp))
                    MetaChips(item)
                    Spacer(Modifier.height(8.dp))
                    Text(item.overview, color = TextBody, fontSize = 14.sp, lineHeight = 20.sp, maxLines = 3,
                        overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(0.5f))
                }
                s?.progress != null -> {
                    Text(if (s.progress.upNext) "UP NEXT" else "CONTINUE WATCHING", color = Accent, fontSize = 11.sp, letterSpacing = 1.5.sp)
                    Text(s.progress.target.title, fontSize = 30.sp, fontWeight = FontWeight.Bold, color = TextHi,
                        maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.fillMaxWidth(0.6f))
                    Spacer(Modifier.height(8.dp))
                    if (s.progress.upNext) {
                        Text("The next episode after the one you finished", color = Muted)
                    } else {
                        Text("${formatTime(s.progress.durationMs - s.progress.positionMs)} left", color = Muted)
                        Spacer(Modifier.height(6.dp))
                        ProgressBar(s.progress.positionMs.toFloat() / s.progress.durationMs, Modifier.width(260.dp))
                    }
                }
            }
            Spacer(Modifier.height(10.dp))
        }
    }
}

@Composable
fun MetaChips(item: MediaItem) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        item.rating?.let {
            Text("★ $it", color = Gold, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
        }
        Text(
            listOfNotNull(
                if (item.type == "series") "Series" else "Movie",
                item.year?.toString(),
                item.runtime?.takeIf { it > 0 }?.let { "${it / 60}h ${it % 60}m".removePrefix("0h ") },
                item.genres.take(3).joinToString(", ").ifBlank { null },
            ).joinToString("   ·   "),
            color = Muted, fontSize = 14.sp,
        )
        if (item.hasFile) Chip("On your server", Accent)
        else if (item.inLibrary) Chip(item.library ?: "In library", Muted)
    }
}

@Composable
fun Chip(text: String, color: Color = Muted) {
    Box(Modifier.background(Navy700.copy(alpha = 0.8f), RoundedCornerShape(6.dp)).padding(horizontal = 8.dp, vertical = 2.dp)) {
        Text(text, color = color, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
    }
}

// ---------------------------------------------------------------- rows & tiles

@Composable
private fun Shelf(title: String, subtitle: String?, content: @Composable () -> Unit) {
    Column(Modifier.padding(bottom = 4.dp)) {
        Row(Modifier.padding(start = 64.dp, top = 4.dp), verticalAlignment = Alignment.Bottom) {
            Text(title, fontSize = 19.sp, fontWeight = FontWeight.SemiBold, color = TextHi)
            if (!subtitle.isNullOrBlank()) {
                Text("   $subtitle", color = Muted, fontSize = 12.sp, modifier = Modifier.padding(bottom = 2.dp))
            }
        }
        content()
    }
}

@Composable
fun SectionTitle(text: String, subtitle: String?) {
    Row(Modifier.padding(start = 64.dp, top = 6.dp, bottom = 2.dp), verticalAlignment = Alignment.Bottom) {
        Text(text, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold, color = TextHi)
        if (!subtitle.isNullOrBlank()) {
            Text("   $subtitle", color = Muted, fontSize = 13.sp, modifier = Modifier.padding(bottom = 3.dp))
        }
    }
}

private val TileShape = RoundedCornerShape(10.dp)

@Composable
private fun tileBorder() = CardDefaults.border(focusedBorder = Border(BorderStroke(3.dp, Accent), shape = TileShape))

@Composable
fun PosterTile(item: MediaItem, modifier: Modifier = Modifier, onFocus: () -> Unit = {}, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        modifier = modifier.width(118.dp).aspectRatio(2f / 3f).onFocusChanged { if (it.isFocused) onFocus() },
        shape = CardDefaults.shape(TileShape),
        scale = CardDefaults.scale(focusedScale = 1.08f),
        border = tileBorder(),
        glow = CardDefaults.glow(focusedGlow = Glow(Accent.copy(alpha = 0.35f), 14.dp)),
        colors = CardDefaults.colors(containerColor = Navy800),
    ) {
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Navy700, Navy800)))) {
            if (item.poster != null) {
                AsyncImage(item.poster, item.title, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            } else {
                Text(item.title ?: "", Modifier.align(Alignment.Center).padding(8.dp), fontSize = 12.sp, color = TextBody)
            }
            val app = LocalApp.current
            val movieId = if (item.type == "movie") item.tmdbId ?: item.id else null
            val watched = app != null && movieId != null && app.watchVersion >= 0 && app.prefs.isWatched("movie:$movieId")
            val progress = if (app != null && movieId != null && !watched && app.watchVersion >= 0)
                app.prefs.progressFor(com.streaminc.tv.data.PlayTarget("movie", movieId, ""))?.let { it.positionMs.toFloat() / it.durationMs }
            else null
            when {
                watched -> WatchedBadge(Modifier.align(Alignment.TopEnd).padding(5.dp))
                item.hasFile -> Box(Modifier.align(Alignment.TopEnd).padding(6.dp).size(9.dp).background(Accent, RoundedCornerShape(50)))
            }
            if (progress != null) {
                ProgressBar(progress, Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(horizontal = 6.dp, vertical = 6.dp))
            }
        }
    }
}

/** Small ✓ in a circle: you've seen this. */
@Composable
fun WatchedBadge(modifier: Modifier = Modifier) {
    Box(modifier.size(20.dp).background(Accent, RoundedCornerShape(50)), contentAlignment = Alignment.Center) {
        Text("✓", color = Navy950, fontSize = 12.sp, fontWeight = FontWeight.Bold)
    }
}

@Composable
fun LandscapeCard(
    image: String?,
    title: String,
    caption: String,
    modifier: Modifier = Modifier,
    progress: Float? = null,
    badge: String? = null,
    width: androidx.compose.ui.unit.Dp = 250.dp,
    watched: Boolean = false,
    onFocus: () -> Unit = {},
    onClick: () -> Unit,
) {
    Card(
        onClick = onClick,
        modifier = modifier.width(width).aspectRatio(16f / 9f).onFocusChanged { if (it.isFocused) onFocus() },
        shape = CardDefaults.shape(TileShape),
        scale = CardDefaults.scale(focusedScale = 1.06f),
        border = tileBorder(),
        glow = CardDefaults.glow(focusedGlow = Glow(Accent.copy(alpha = 0.35f), 14.dp)),
        colors = CardDefaults.colors(containerColor = Navy800),
    ) {
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Navy700, Navy800)))) {
            AsyncImage(image, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            Box(Modifier.fillMaxSize().background(Brush.verticalGradient(0.4f to Color.Transparent, 1f to Navy950.copy(alpha = 0.92f))))
            Column(Modifier.align(Alignment.BottomStart).padding(10.dp)) {
                Text(title, color = TextHi, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(caption, color = Muted, fontSize = 11.sp, maxLines = 1)
                if (progress != null) {
                    Spacer(Modifier.height(5.dp))
                    ProgressBar(progress, Modifier.fillMaxWidth())
                }
            }
            if (watched) WatchedBadge(Modifier.align(Alignment.TopEnd).padding(7.dp))
            else badge?.let {
                Box(
                    Modifier.align(Alignment.TopEnd).padding(7.dp)
                        .background(Navy950.copy(alpha = 0.75f), RoundedCornerShape(50))
                        .padding(horizontal = 7.dp, vertical = 2.dp)
                ) { Text(it, color = Accent, fontSize = 10.sp) }
            }
        }
    }
}


/** Guard against leaving the app with an accidental Back press. */
/** A newer TV app on the bridge: Install now (downloads it, Android's installer opens) or Later. */
@Composable
private fun UpdatePrompt(app: AppState) {
    val rel = app.update ?: return
    if (app.updateLater == rel.versionName) return
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
    var progress by remember { mutableStateOf<Float?>(null) }
    var msg by remember { mutableStateOf<String?>(null) }
    val install = remember { FocusRequester() }
    androidx.activity.compose.BackHandler { app.updateLater = rel.versionName }
    Box(Modifier.fillMaxSize().background(Navy950.copy(alpha = 0.78f)), contentAlignment = Alignment.Center) {
        Column(
            Modifier.background(Navy800, RoundedCornerShape(20.dp)).padding(horizontal = 40.dp, vertical = 32.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Row(verticalAlignment = Alignment.Bottom) {
                Wordmark(26.sp)
                Text("  ${rel.versionName} is available", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = TextHi)
            }
            Spacer(Modifier.height(6.dp))
            Text("From your bridge. Your settings and pairing stay.", color = Muted, fontSize = 14.sp)
            msg?.let { Spacer(Modifier.height(8.dp)); Text(it, color = SoftRed, fontSize = 13.sp) }
            Spacer(Modifier.height(24.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                PrimaryButton(onClick = {
                    if (progress != null) return@PrimaryButton
                    progress = 0f; msg = null
                    scope.launch {
                        msg = try { com.streaminc.tv.data.AndroidUpdate.install(app.api, ctx, rel) { progress = it } }
                            catch (e: Exception) { "Update failed: ${e.message}" }
                        progress = null
                    }
                }, modifier = Modifier.focusRequester(install)) { Text(progress?.let { "Downloading ${(it * 100).toInt()}%" } ?: "⇩  Install now") }
                SecondaryButton(onClick = { app.updateLater = rel.versionName }) { Text("Later") }
            }
        }
    }
    InitialFocus(install)
}

@Composable
private fun ExitDialog(onStay: () -> Unit) {
    val activity = androidx.compose.ui.platform.LocalContext.current as? android.app.Activity
    val stay = remember { FocusRequester() }
    androidx.activity.compose.BackHandler(onBack = onStay)
    Box(Modifier.fillMaxSize().background(Navy950.copy(alpha = 0.78f)), contentAlignment = Alignment.Center) {
        Column(
            Modifier.background(Navy800, RoundedCornerShape(20.dp)).padding(horizontal = 40.dp, vertical = 32.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text("Exit Streaminc?", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = TextHi)
            Spacer(Modifier.height(6.dp))
            Text("Downloads keep going and keep seeding on your server.", color = Muted, fontSize = 14.sp)
            Spacer(Modifier.height(24.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                PrimaryButton(onClick = onStay, modifier = Modifier.focusRequester(stay)) { Text("Stay") }
                SecondaryButton(onClick = { activity?.finish() }) { Text("Exit") }
            }
        }
    }
    InitialFocus(stay)
}

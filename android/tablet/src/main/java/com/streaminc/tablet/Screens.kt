package com.streaminc.tablet

import androidx.compose.ui.text.withStyle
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
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.streaminc.tv.data.Discover
import com.streaminc.tv.data.Library
import com.streaminc.tv.data.MediaItem
import com.streaminc.tv.data.Secure
import com.streaminc.tv.data.WatchProgress
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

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
fun Poster(app: PhoneState, item: MediaItem, width: Int = 150, onClick: () -> Unit) {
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
fun PosterRow(app: PhoneState, title: String, subtitle: String?, items: List<MediaItem>) {
    if (items.isEmpty()) return
    Section(title, subtitle) {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(items, key = { "${it.type}-${it.id}-${it.tmdbId}" }) { Poster(app, it) { app.open(it) } }
        }
    }
}

// ---------------------------------------------------------------- app update from the bridge

@Composable
fun UpdateCard(app: PhoneState) {
    val rel = app.update ?: return
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
    var progress by remember { mutableStateOf<Float?>(null) }
    var msg by remember { mutableStateOf<String?>(null) }
    Column(Modifier.padding(16.dp).fillMaxWidth().background(Navy700, RoundedCornerShape(12.dp)).padding(14.dp)) {
        Text("Update available: Streaminc ${rel.versionName}", fontWeight = FontWeight.SemiBold)
        Text("From your bridge. Your settings and pairing stay.", color = Muted, fontSize = 12.sp)
        Spacer(Modifier.height(8.dp))
        Button(enabled = progress == null, onClick = {
            progress = 0f; msg = null
            scope.launch {
                msg = try { com.streaminc.tv.data.AndroidUpdate.install(app.api, ctx, rel) { progress = it } }
                    catch (e: Exception) { "Update failed: ${e.message}" }
                progress = null
            }
        }) { Text(progress?.let { "Downloading ${(it * 100).toInt()}%" } ?: "⇩  Update") }
        msg?.let { Text(it, color = SoftRed, fontSize = 12.sp, modifier = Modifier.padding(top = 6.dp)) }
    }
}

// ---------------------------------------------------------------- setup (first start)

@Composable
fun SetupScreen(app: PhoneState, onDone: () -> Unit) {
    var url by rememberSaveable { mutableStateOf(app.prefs.bridgeUrl.ifBlank { "http://192.168.1.10:8787" }) }
    var key by rememberSaveable { mutableStateOf(app.prefs.apiKey) }
    var invite by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    Column(Modifier.fillMaxSize().background(Navy900).statusBarsPadding().verticalScroll(rememberScrollState()).padding(24.dp)) {
        Wordmark(30.sp)
        Spacer(Modifier.height(8.dp))
        Text("Connect to your Streaminc bridge. Do this once at home: the phone pairs itself and then works " +
            "securely at home and, if remote access is set up, from anywhere.", color = Muted, fontSize = 14.sp)
        Spacer(Modifier.height(20.dp))
        OutlinedTextField(url, { url = it }, label = { Text("Bridge address (at home)") }, singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(10.dp))
        OutlinedTextField(key, { key = it }, label = { Text("Bridge API key") }, singleLine = true,
            visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(10.dp))
        OutlinedTextField(invite, { invite = it.uppercase() }, label = { Text("…or an invite code (e.g. K7Q2-9MXA)") },
            singleLine = true, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(20.dp))
        Button(enabled = !busy, modifier = Modifier.fillMaxWidth(), onClick = {
            // The secure port (e.g. https://myhome.example.com:8788): join from outside with the invite code.
            val remote = com.streaminc.tv.data.RemoteJoin.parse(url)
            if (remote != null) {
                if (invite.isBlank()) { error = "That's the secure port: it needs a paired device. At home use the home address (e.g. http://192.168.7.101:8787); from outside, also enter your invite code."; return@Button }
                busy = true; error = null
                scope.launch {
                    try {
                        com.streaminc.tv.data.RemoteJoin.join(app.prefs, remote.first, remote.second, invite, PhoneState.deviceName())
                        key = app.prefs.apiKey; invite = ""
                        app.connect(force = true)
                        onDone()
                    } catch (e: Exception) { error = "Couldn't join: ${e.message}" }
                    busy = false
                }
                return@Button
            }
            var u = url.trim().trimEnd('/')
            if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://$u"
            url = u
            app.prefs.bridgeUrl = u
            app.prefs.apiKey = key
            busy = true; error = null
            scope.launch {
                try {
                    if (invite.isNotBlank()) {
                        val j = app.api.join(invite, PhoneState.deviceName())
                        key = j.key; app.prefs.apiKey = j.key; invite = ""
                    }
                    app.api.health()
                    app.connect(force = true)
                    onDone()
                } catch (e: Exception) {
                    error = "Couldn't connect: ${e.message}"
                }
                busy = false
            }
        }) { Text(if (busy) "Connecting…" else "Connect") }
        error?.let { Spacer(Modifier.height(12.dp)); Text(it, color = SoftRed, fontSize = 13.sp) }
    }
}

// ---------------------------------------------------------------- main: bottom navigation

@Composable
fun MainScreen(app: PhoneState) {
    var tab by rememberSaveable { mutableStateOf("home") }
    LaunchedEffect(Unit) { app.connect() }
    if (app.choosingProfile) { WhoIsWatching(app); return }
    // Tablet: a navigation rail on the left (instead of the phone's bottom tabs); the mini player under the page.
    Row(Modifier.fillMaxSize().background(Navy900)) {
        androidx.compose.material3.NavigationRail(containerColor = Navy950, modifier = Modifier.fillMaxHeight().statusBarsPadding()) {
            Spacer(Modifier.height(12.dp))
            Text("s", fontSize = 32.sp, fontWeight = FontWeight.Black, color = Accent, modifier = Modifier.padding(bottom = 18.dp))
            val icon: (androidx.compose.ui.graphics.vector.ImageVector) -> @Composable () -> Unit = { v -> { Icon(v, null) } }
            val glyph: (String) -> @Composable () -> Unit = { g -> { Text(g, fontSize = 22.sp) } }
            // Music and Live TV only once they are set up on the bridge (and allowed for this user).
            listOfNotNull(Triple("home", "Home", icon(Icons.Default.Home)), Triple("search", "Search", icon(Icons.Default.Search)),
                Triple("discover", "Discover", icon(Icons.Default.Star)),
                Triple("music", "Music", glyph("♪")).takeIf { app.features.music },
                Triple("live", "Live TV", glyph("▣")).takeIf { app.features.liveTv },
                Triple("settings", "Settings", icon(Icons.Default.Settings)),
            ).forEach { (id, label, ic) ->
                androidx.compose.material3.NavigationRailItem(selected = tab == id, onClick = { tab = id }, icon = ic,
                    label = { Text(label, maxLines = 1, fontSize = 12.sp) })
            }
        }
        Column(Modifier.weight(1f).fillMaxHeight()) {
            Box(Modifier.weight(1f).fillMaxWidth().statusBarsPadding()) {
                when (tab) {
                    "home" -> HomeTab(app)
                    "search" -> SearchTab(app)
                    "discover" -> DiscoverTab(app)
                    "music" -> if (app.features.music) MusicTab(app) else HomeTab(app)
                    "live" -> if (app.features.liveTv) LiveTab(app) else HomeTab(app)
                    else -> SettingsTab(app)
                }
            }
            MiniPlayer(app)
        }
    }
}

// ---------------------------------------------------------------- home

data class PhoneHome(val library: Library, val discover: Discover)

@Composable
fun HomeTab(app: PhoneState) {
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
private fun Hero(app: PhoneState, item: MediaItem) {
    Box(Modifier.padding(16.dp).fillMaxWidth().height(380.dp).clip(RoundedCornerShape(16.dp)).background(Navy800)
        .clickable { app.open(item) }) {
        AsyncImage(app.api.assetUrl(item.fanart ?: item.poster), item.title, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Navy950.copy(alpha = 0.9f)))))
        Column(Modifier.align(Alignment.BottomStart).padding(14.dp)) {
            Text(item.title ?: "", fontSize = 30.sp, fontWeight = FontWeight.Bold)
            Text(listOfNotNull(item.year?.toString(), item.genres.take(2).joinToString(", ").ifBlank { null }).joinToString(" · "),
                color = Muted, fontSize = 13.sp)
        }
    }
}

@Composable
private fun ContinueRow(app: PhoneState, list: List<WatchProgress>) {
    Section("Continue watching") {
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(list, key = { "${it.target.kind}-${it.target.id}" }) { p ->
                Column(Modifier.width(300.dp).clickable {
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
fun SearchTab(app: PhoneState) {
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
fun PosterGrid(app: PhoneState, items: List<MediaItem>, onNearEnd: () -> Unit = {}) {
    LazyVerticalGrid(GridCells.Adaptive(150.dp), contentPadding = PaddingValues(20.dp),
        horizontalArrangement = Arrangement.spacedBy(14.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        itemsIndexed(items, key = { i, it -> "$i-${it.type}-${it.tmdbId}" }) { i, it ->
            if (i >= items.size - 9) LaunchedEffect(items.size) { onNearEnd() }
            Poster(app, it, width = 150) { app.open(it) }
        }
    }
}

// ---------------------------------------------------------------- discover (What to watch)

@Composable
fun DiscoverTab(app: PhoneState) {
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

// ---------------------------------------------------------------- settings

@Composable
fun SettingsTab(app: PhoneState) {
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { app.connect() }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp)) {
        Text("Settings", fontSize = 22.sp, fontWeight = FontWeight.Bold)
        UpdateCard(app)
        Spacer(Modifier.height(16.dp))
        Text("Bridge", fontWeight = FontWeight.SemiBold)
        Text(app.prefs.bridgeUrl, color = Muted, fontSize = 13.sp)
        Spacer(Modifier.height(12.dp))
        val s = app.secure
        val fp = Secure.load(app.prefs)?.caFingerprint?.let { Secure.short(it) }
        when (s.state) {
            "on" -> Text("🔒 Secure connection " + (if (s.route == "away") "from outside" else "at home"), color = Accent, fontSize = 14.sp)
            "old" -> Text("Plain connection: update the bridge for the secure connection.", color = Muted, fontSize = 14.sp)
            "plain" -> Text("Not secure: ${s.error ?: ""}" + (if (fp == null) "\nPair this phone once at home." else ""),
                color = SoftRed, fontSize = 14.sp)
            else -> Text("Checking the secure connection…", color = Muted, fontSize = 14.sp)
        }
        app.features.who?.let { w ->
            Spacer(Modifier.height(12.dp))
            Text("Signed in as ${w.name}" + (if (w.kind == "kids") " · Kids" else "") + (if (!w.canRequest) " · watch only" else ""),
                color = Accent, fontSize = 14.sp)
        }
        if (app.features.liveTv) {
            Spacer(Modifier.height(16.dp))
            Text("Live TV picture", fontWeight = FontWeight.SemiBold)
            Text("For all channels (4:3 channels: Stretch to 16:9 fills the screen). The ▭ button while watching changes just that channel.",
                color = Muted, fontSize = 12.sp)
            var pic by remember { mutableStateOf(app.prefs.livePicture) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(2 to "Stretch to 16:9", 1 to "Zoom", 0 to "Fit").forEach { (m, label) ->
                    FilterChip(selected = pic == m, onClick = { pic = m; app.prefs.livePicture = m }, label = { Text(label) })
                }
            }
        }
        ProfileSettings(app)
        Spacer(Modifier.height(16.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedButton(onClick = { scope.launch { app.connect(force = true) } }) { Text("Check again") }
            OutlinedButton(onClick = {
                // E.g. after reinstalling the bridge (it then has a new certificate authority).
                app.prefs.forgetDevice()
                app.secure = com.streaminc.tv.data.SecureResult("")
                scope.launch { app.connect(force = true) }
            }) { Text("Pair again") }
        }
        Spacer(Modifier.height(12.dp))
        OutlinedButton(onClick = { app.nav.navigate("setup") }) { Text("Change bridge / key") }
        Spacer(Modifier.height(24.dp))
        val ctx = androidx.compose.ui.platform.LocalContext.current
        val v = remember { runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrNull() }
        Text("Streaminc for phones v$v", color = Muted, fontSize = 12.sp)
    }
}

/** The name, the same on every device: "stream" in light text, "inc" in the accent blue, all lowercase. */
@Composable
fun Wordmark(fontSize: androidx.compose.ui.unit.TextUnit, modifier: Modifier = Modifier) {
    Text(androidx.compose.ui.text.buildAnnotatedString {
        withStyle(androidx.compose.ui.text.SpanStyle(color = TextHi)) { append("stream") }
        withStyle(androidx.compose.ui.text.SpanStyle(color = Accent)) { append("inc") }
    }, fontSize = fontSize, fontWeight = FontWeight.Bold, modifier = modifier)
}

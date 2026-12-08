package com.streaminc.desktop

import androidx.compose.ui.text.withStyle
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Features
import com.streaminc.tv.data.MediaItem
import com.streaminc.tv.data.Pairing
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs
import com.streaminc.tv.data.Secure
import com.streaminc.tv.data.SecureResult
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

const val APP_VERSION = "1.0-v0009.s0008.t0000.m0001.b0015.os0007"

val Navy950 = Color(0xFF060C1C)
val Navy900 = Color(0xFF0A1530)
val Navy800 = Color(0xFF13234B)
val Navy700 = Color(0xFF1B2F5F)
val Accent = Color(0xFF8DB4FF)
val TextHi = Color(0xFFE9EEF9)
val Muted = Color(0xFF8E9CC0)
val SoftRed = Color(0xFFFF9C9C)

@Composable
fun DesktopTheme(content: @Composable () -> Unit) = MaterialTheme(
    colorScheme = darkColorScheme(
        primary = Accent, onPrimary = Navy950, secondary = Accent, onSecondary = Navy950,
        background = Navy900, onBackground = TextHi, surface = Navy900, onSurface = TextHi,
        surfaceVariant = Navy800, onSurfaceVariant = Muted, surfaceContainer = Navy950,
        secondaryContainer = Navy700, onSecondaryContainer = TextHi, error = SoftRed,
    ),
) { Surface(color = Navy900, contentColor = TextHi, content = content) }

/** Screens of the Windows app (a simple back stack). */
sealed interface Route {
    data object Setup : Route
    data object Main : Route
    data class Movie(val tmdbId: Int) : Route
    data class Series(val id: Int, val byTmdb: Boolean) : Route
    data class Prepare(val target: PlayTarget) : Route
    data class Player(val target: PlayTarget) : Route
    data class Releases(val target: PlayTarget) : Route
    data class MusicTracks(val id: String, val playlist: Boolean) : Route
    data class MusicArtist(val id: String) : Route
    data object MusicArtists : Route
    data object NowPlaying : Route
    data class Live(val channelId: String) : Route
    data class Person(val id: Int) : Route
    data class Collection(val id: Int) : Route
    data object Profiles : Route
    data class DiscoverPlaylist(val id: String) : Route
    data class CatalogArtist(val id: String) : Route
    data class MusicFind(val query: String = "") : Route
}

/** Everything the screens share: bridge client, settings, connection, features and navigation. */
class DesktopState(val api: Api, val prefs: Prefs) {
    val stack = mutableStateListOf<Route>(if (prefs.isConfigured) Route.Main else Route.Setup)
    val route: Route get() = stack.last()
    var tab by mutableStateOf("home")
    var features by mutableStateOf(Features())
    /** A newer Windows app on the bridge (offered on Home and in Settings). */
    var update by mutableStateOf<com.streaminc.tv.data.AppRelease?>(null)
    var secure by mutableStateOf(SecureResult(""))
    var progressVersion by mutableStateOf(0)
    /** Player full screen (the window follows it). */
    var fullScreen by mutableStateOf(false)
    val proxy by lazy { StreamProxy({ api.baseUrl }, { api.apiKey }) }
    private val lock = Mutex()
    private var connected = false
    /** Watched ✓ / Continue watching shared with your other devices (through the bridge). */
    val watchSync = com.streaminc.tv.data.WatchSync(api, prefs).also { it.install() }
    /** Profiles of this account (Who's watching?); null with a bridge from before profiles. */
    var profiles by mutableStateOf<com.streaminc.tv.data.ProfileList?>(null)
    var choosingProfile by mutableStateOf(false)
    private var askedProfile = false

    suspend fun loadProfiles() {
        profiles = runCatching { api.profiles() }.getOrNull()?.also { l ->
            l.current?.let { c ->
                prefs.profileName = c.name; prefs.profileKids = c.kids
                prefs.profileId = if (c.id == "main") "" else c.id   // a removed profile falls back to the main one
            }
        }
    }

    /** Switch to [p]: its own Watched / Continue watching, and what it may see (Kids). */
    suspend fun switchProfile(p: com.streaminc.tv.data.Profile) {
        watchSync.switchProfile(p.copy(id = if (p.id == "main") "" else p.id))
        progressVersion++
        choosingProfile = false
        connect(force = true)
    }
    /** Who's watching?, with the list fresh from the bridge (profiles added on another device show up). */
    fun chooseProfile() {
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch { loadProfiles() }
        choosingProfile = true
    }
    fun manageProfiles() { choosingProfile = false; go(Route.Profiles) }
    fun closeManageProfiles() {
        back()
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch { loadProfiles() }
    }
    /** Music add-on: one queue for the whole app (VLC without a picture). */
    val music by lazy { DesktopMusic(api) { path -> proxy.url(path) } }

    fun go(r: Route) { stack.add(r) }
    fun back() { if (stack.size > 1) stack.removeAt(stack.lastIndex) }
    fun replace(r: Route) { stack[stack.lastIndex] = r }
    fun reset(r: Route) { stack.clear(); stack.add(r) }

    fun open(item: MediaItem) {
        when {
            item.type == "movie" -> (item.id ?: item.tmdbId)?.let { go(Route.Movie(it)) }
            item.type == "collection" -> (item.id ?: item.tmdbId)?.let { go(Route.Collection(it)) }
            item.id != null -> go(Route.Series(item.id!!, false))
            item.tmdbId != null -> go(Route.Series(item.tmdbId!!, true))
        }
    }

    fun play(t: PlayTarget, replace: Boolean = false) = if (replace) replace(Route.Player(t)) else go(Route.Player(t))
    fun prepare(t: PlayTarget) = go(Route.Prepare(t))
    fun releases(t: PlayTarget) = go(Route.Releases(t))

    /** Pair once (at home), then the secure port at home or away; load what this account may use. */
    suspend fun connect(force: Boolean = false) = lock.withLock {
        if (connected && !force) return@withLock
        connected = true
        secure = Pairing.connect(api, prefs, deviceName())
        runCatching { api.health() }.getOrNull()?.let { h ->
            Pairing.learnRemote(prefs, h)
            features = Pairing.features(h)
        }
        loadProfiles()
        if (!askedProfile) { askedProfile = true; if ((profiles?.profiles?.size ?: 0) > 1) choosingProfile = true }
        if (runCatching { watchSync.pull() }.isSuccess) progressVersion++
        update = DesktopUpdate.check(api)
    }

    companion object {
        fun deviceName(): String = "Windows PC " + (runCatching { java.net.InetAddress.getLocalHost().hostName }.getOrNull() ?: "")
    }
}

@Composable
fun StreamincDesktop(app: DesktopState) {
    DesktopTheme {
        when (val r = app.route) {
            Route.Setup -> SetupScreen(app) { app.reset(Route.Main) }
            Route.Main -> MainScreen(app)
            is Route.Movie -> MovieScreen(app, r.tmdbId)
            is Route.Series -> SeriesScreen(app, r.id, r.byTmdb)
            is Route.Prepare -> PrepareScreen(app, r.target)
            is Route.Player -> PlayerScreen(app, r.target)
            is Route.Releases -> ReleasesScreen(app, r.target)
            is Route.MusicTracks -> MusicTracksScreen(app, r.id, r.playlist)
            is Route.MusicArtist -> MusicArtistScreen(app, r.id)
            Route.MusicArtists -> MusicArtistsScreen(app)
            Route.NowPlaying -> NowPlayingScreen(app)
            is Route.Live -> LivePlayerScreen(app, r.channelId)
            is Route.Person -> PersonScreen(app, r.id)
            is Route.Collection -> CollectionScreen(app, r.id)
            Route.Profiles -> ManageProfilesScreen(app)
            is Route.DiscoverPlaylist -> DiscoverPlaylistScreen(app, r.id)
            is Route.CatalogArtist -> CatalogArtistScreen(app, r.id)
            is Route.MusicFind -> MusicFindScreen(app, r.query)
        }
    }
}

// ---------------------------------------------------------------- setup (first start)

@Composable
fun SetupScreen(app: DesktopState, onDone: () -> Unit) {
    var url by remember { mutableStateOf(app.prefs.bridgeUrl.ifBlank { "http://192.168.1.10:8787" }) }
    var key by remember { mutableStateOf(app.prefs.apiKey) }
    var invite by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(Modifier.widthIn(max = 520.dp).padding(32.dp)) {
            Wordmark(34.sp)
            Spacer(Modifier.height(8.dp))
            Text("Connect to your Streaminc bridge. Do this once at home: this PC pairs itself and then works " +
                "securely at home and, if remote access is set up, from anywhere.", color = Muted)
            Spacer(Modifier.height(20.dp))
            OutlinedTextField(url, { url = it }, label = { Text("Bridge address (at home)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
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
                            com.streaminc.tv.data.RemoteJoin.join(app.prefs, remote.first, remote.second, invite, DesktopState.deviceName())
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
                            val j = app.api.join(invite, DesktopState.deviceName())
                            key = j.key; app.prefs.apiKey = j.key; invite = ""
                        }
                        app.api.health()
                        app.connect(force = true)
                        onDone()
                    } catch (e: Exception) { error = "Couldn't connect: ${e.message}" }
                    busy = false
                }
            }) { Text(if (busy) "Connecting…" else "Connect") }
            error?.let { Spacer(Modifier.height(12.dp)); Text(it, color = SoftRed) }
        }
    }
}

// ---------------------------------------------------------------- main: navigation rail

@Composable
fun MainScreen(app: DesktopState) {
    LaunchedEffect(Unit) { app.connect() }
    if (app.choosingProfile) { WhoIsWatching(app); return }
    Row(Modifier.fillMaxSize()) {
        NavigationRail(containerColor = Navy950, modifier = Modifier.fillMaxHeight()) {
            Spacer(Modifier.height(12.dp))
            Text("s", fontSize = 30.sp, fontWeight = FontWeight.Black, color = Accent, modifier = Modifier.padding(bottom = 16.dp))
            val icon: (androidx.compose.ui.graphics.vector.ImageVector) -> @Composable () -> Unit = { v -> { Icon(v, null) } }
            val glyph: (String) -> @Composable () -> Unit = { g -> { Text(g, fontSize = 20.sp) } }
            // Music and Live TV only once they are set up on the bridge (and allowed for this user).
            listOfNotNull(Triple("home", "Home", icon(Icons.Default.Home)), Triple("search", "Search", icon(Icons.Default.Search)),
                Triple("discover", "Discover", icon(Icons.Default.Star)),
                Triple("music", "Music", glyph("♪")).takeIf { app.features.music },
                Triple("live", "Live TV", glyph("▣")).takeIf { app.features.liveTv },
                Triple("settings", "Settings", icon(Icons.Default.Settings)),
            ).forEach { (id, label, ic) ->
                NavigationRailItem(selected = app.tab == id, onClick = { app.tab = id }, icon = ic, label = { Text(label) })
            }
        }
        Column(Modifier.weight(1f).fillMaxHeight()) {
            Box(Modifier.weight(1f).fillMaxWidth()) {
                when (app.tab) {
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

// ---------------------------------------------------------------- app update from the bridge

@Composable
fun UpdateCard(app: DesktopState) {
    val rel = app.update ?: return
    val scope = rememberCoroutineScope()
    var progress by remember { mutableStateOf<Float?>(null) }
    var msg by remember { mutableStateOf<String?>(null) }
    Column(Modifier.padding(16.dp).widthIn(max = 700.dp).background(Navy700, androidx.compose.foundation.shape.RoundedCornerShape(12.dp)).padding(14.dp)) {
        Text("Update available: Streaminc ${rel.versionName}", fontWeight = FontWeight.SemiBold)
        Text("From your bridge. Streaminc restarts in the new version; your settings and pairing stay.", color = Muted, fontSize = 12.sp)
        Spacer(Modifier.height(8.dp))
        Button(enabled = progress == null, onClick = {
            progress = 0f; msg = null
            scope.launch {
                msg = try { DesktopUpdate.install(app.api, rel) { progress = it } } catch (e: Exception) { "Update failed: ${e.message}" }
                progress = null
            }
        }) { Text(progress?.let { "Downloading ${(it * 100).toInt()}%" } ?: "⇩  Update now") }
        msg?.let { Text(it, color = SoftRed, fontSize = 12.sp, modifier = Modifier.padding(top = 6.dp)) }
    }
}

// ---------------------------------------------------------------- settings

@Composable
fun SettingsTab(app: DesktopState) {
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { app.connect() }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(32.dp).widthIn(max = 700.dp)) {
        Text("Settings", fontSize = 28.sp, fontWeight = FontWeight.Bold)
        UpdateCard(app)
        Spacer(Modifier.height(20.dp))
        Text("Bridge", fontWeight = FontWeight.SemiBold)
        Text(app.prefs.bridgeUrl, color = Muted)
        Spacer(Modifier.height(14.dp))
        val s = app.secure
        val fp = Secure.load(app.prefs)?.caFingerprint?.let { Secure.short(it) }
        when (s.state) {
            "on" -> Text("🔒 Secure connection " + (if (s.route == "away") "from outside" else "at home"), color = Accent)
            "old" -> Text("Plain connection: update the bridge for the secure connection.", color = Muted)
            "plain" -> Text("Not secure: ${s.error ?: ""}" + (if (fp == null) "\nPair this PC once at home." else ""), color = SoftRed)
            else -> Text("Checking the secure connection…", color = Muted)
        }
        app.features.who?.let { w ->
            Spacer(Modifier.height(12.dp))
            Text("Signed in as ${w.name}" + (if (w.kind == "kids") " · Kids" else "") + (if (!w.canRequest) " · watch only" else ""), color = Accent)
        }
        ProfileSettings(app)
        Spacer(Modifier.height(18.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedButton(onClick = { scope.launch { app.connect(force = true) } }) { Text("Check again") }
            OutlinedButton(onClick = {
                // E.g. after reinstalling the bridge (it then has a new certificate authority).
                app.prefs.forgetDevice()
                app.secure = SecureResult("")
                scope.launch { app.connect(force = true) }
            }) { Text("Pair again") }
            OutlinedButton(onClick = { app.go(Route.Setup) }) { Text("Change bridge / key") }
        }
        if (app.features.liveTv) {
            Spacer(Modifier.height(22.dp))
            Text("Live TV picture", fontWeight = FontWeight.SemiBold)
            Text("For all channels (4:3 channels: Stretch to 16:9 fills the screen). The ▭ button while watching changes just that channel.",
                color = Muted, fontSize = 12.sp)
            var pic by remember { mutableStateOf(app.prefs.livePicture) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(2 to "Stretch to 16:9", 1 to "Zoom", 0 to "Fit").forEach { (m, label) ->
                    androidx.compose.material3.FilterChip(selected = pic == m, onClick = { pic = m; app.prefs.livePicture = m }, label = { Text(label) })
                }
            }
        }
        Spacer(Modifier.height(22.dp))
        Text("Video plays with VLC media player" + (if (isLinux) " (installed with streaminc)." else " (64-bit), which must be installed on this PC."),
            color = Muted, fontSize = 13.sp)
        Spacer(Modifier.height(8.dp))
        Text("streaminc for ${if (isLinux) "Linux" else "Windows"} v$APP_VERSION", color = Muted, fontSize = 12.sp)
        Spacer(Modifier.width(1.dp).background(Navy900))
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

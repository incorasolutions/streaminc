package com.streaminc.tablet

import android.net.Uri
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.Features
import com.streaminc.tv.data.MediaItem
import com.streaminc.tv.data.Pairing
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs
import com.streaminc.tv.data.SecureResult
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

val Navy950 = Color(0xFF060C1C)
val Navy900 = Color(0xFF0A1530)
val Navy800 = Color(0xFF13234B)
val Navy700 = Color(0xFF1B2F5F)
val Accent = Color(0xFF8DB4FF)
val TextHi = Color(0xFFE9EEF9)
val Muted = Color(0xFF8E9CC0)
val SoftRed = Color(0xFFFF9C9C)

@Composable
fun PhoneTheme(content: @Composable () -> Unit) = MaterialTheme(
    colorScheme = darkColorScheme(
        primary = Accent, onPrimary = Navy950, secondary = Accent, onSecondary = Navy950,
        background = Navy900, onBackground = TextHi, surface = Navy900, onSurface = TextHi,
        surfaceVariant = Navy800, onSurfaceVariant = Muted, surfaceContainer = Navy950,
        secondaryContainer = Navy700, onSecondaryContainer = TextHi, error = SoftRed,
    ),
) {
    // Light text on the dark background on every screen (not only inside the main screen's scaffold).
    androidx.compose.material3.Surface(color = Navy900, contentColor = TextHi, content = content)
}

/** Everything the phone screens share: the bridge client, settings, connection, features and navigation. */
class PhoneState(val api: Api, val prefs: Prefs, val nav: NavHostController) {
    var features by mutableStateOf(Features())
    /** A newer phone app on the bridge (offered at the top of Home and in Settings). */
    var update by mutableStateOf<com.streaminc.tv.data.AppRelease?>(null)
    var secure by mutableStateOf(SecureResult(""))
    /** Bumped when "watched" / progress changes, so lists redraw. */
    var progressVersion by mutableStateOf(0)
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
    fun manageProfiles() { choosingProfile = false; onMain { nav.navigate("profiles") } }
    fun closeManageProfiles() {
        onMain { nav.popBackStack() }
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch { loadProfiles() }
    }
    /** Music add-on: one queue for the whole app (keeps playing in the background). */
    val music = PhoneMusic(nav.context, api)

    /** Shuffle the whole library (random songs from the music server). */
    fun musicShuffleAll() {
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch {
            runCatching { api.musicRandom().songs }.getOrNull()?.takeIf { it.isNotEmpty() }?.let { music.play(it) }
        }
    }

    /** Pair once (at home), then use the secure port at home or away; load what this account may use. */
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
        update = com.streaminc.tv.data.AndroidUpdate.check(api, nav.context.applicationContext, "tablet")
    }

    private val main = android.os.Handler(android.os.Looper.getMainLooper())
    /** Navigation must happen on the main thread (callers may come back from a network call on another one). */
    private fun onMain(block: () -> Unit) {
        if (android.os.Looper.myLooper() == android.os.Looper.getMainLooper()) block() else main.post(block)
    }

    fun open(item: MediaItem) {
        when {
            item.type == "movie" -> (item.id ?: item.tmdbId)?.let { nav.navigate("movie/$it") }
            item.type == "collection" -> (item.id ?: item.tmdbId)?.let { nav.navigate("collection/$it") }
            item.id != null -> nav.navigate("series/${item.id}")
            item.tmdbId != null -> nav.navigate("series-tmdb/${item.tmdbId}")
        }
    }

    fun play(t: PlayTarget, replace: Boolean = false) = onMain {
        nav.navigate("player/${enc(t)}") { if (replace) nav.currentDestination?.route?.let { popUpTo(it) { inclusive = true } } }
    }

    fun prepare(t: PlayTarget, replace: Boolean = false) = onMain {
        nav.navigate("prepare/${enc(t)}") { if (replace) nav.currentDestination?.route?.let { popUpTo(it) { inclusive = true } } }
    }
    fun releases(t: PlayTarget) = onMain { nav.navigate("releases/${enc(t)}") }

    companion object {
        fun deviceName() = listOfNotNull(android.os.Build.MANUFACTURER?.replaceFirstChar { it.uppercase() },
            android.os.Build.MODEL).joinToString(" ").ifBlank { "Tablet" }
        fun enc(t: PlayTarget): String = Uri.encode(Api.json.encodeToString(PlayTarget.serializer(), t))
        fun dec(s: String?): PlayTarget = Api.json.decodeFromString(PlayTarget.serializer(), s!!)
    }
}

@Composable
fun StreamincPhone() {
    val context = LocalContext.current
    val prefs = remember { Prefs(context.applicationContext) }
    val api = remember { Api(prefs) }
    val nav = rememberNavController()
    val app = remember(nav) { PhoneState(api, prefs, nav) }
    val scope = rememberCoroutineScope()

    // Back in the foreground (e.g. you left home): find the right route again (home / away).
    val owner = androidx.lifecycle.compose.LocalLifecycleOwner.current
    DisposableEffect(owner) {
        var first = true
        val obs = androidx.lifecycle.LifecycleEventObserver { _, e ->
            if (e == androidx.lifecycle.Lifecycle.Event.ON_RESUME) {
                if (!first && prefs.isConfigured) scope.launch { app.connect(force = true) }
                first = false
            }
        }
        owner.lifecycle.addObserver(obs)
        onDispose { owner.lifecycle.removeObserver(obs) }
    }

    PhoneTheme {
        NavHost(nav, startDestination = if (prefs.isConfigured) "main" else "setup") {
            composable("setup") { SetupScreen(app) { nav.navigate("main") { popUpTo("setup") { inclusive = true } } } }
            composable("main") { MainScreen(app) }
            composable("movie/{id}") { MovieScreen(app, it.arguments!!.getString("id")!!.toInt()) }
            composable("series/{id}") { SeriesScreen(app, it.arguments!!.getString("id")!!.toInt(), byTmdb = false) }
            composable("series-tmdb/{id}") { SeriesScreen(app, it.arguments!!.getString("id")!!.toInt(), byTmdb = true) }
            composable("prepare/{t}") { PrepareScreen(app, PhoneState.dec(it.arguments?.getString("t"))) }
            composable("releases/{t}") { ReleasesScreen(app, PhoneState.dec(it.arguments?.getString("t"))) }
            composable("player/{t}") { PlayerScreen(app, PhoneState.dec(it.arguments?.getString("t"))) }
            composable("music-album/{id}") { MusicTracksScreen(app, it.arguments!!.getString("id")!!, playlist = false) }
            composable("music-playlist/{id}") { MusicTracksScreen(app, it.arguments!!.getString("id")!!, playlist = true) }
            composable("music-artist/{id}") { MusicArtistScreen(app, it.arguments!!.getString("id")!!) }
            composable("music-artists") { MusicArtistsScreen(app) }
            composable("music-now") { NowPlayingScreen(app) }
            composable("profiles") { ManageProfilesScreen(app) }
            composable("person/{id}") { PersonScreen(app, it.arguments!!.getString("id")!!.toInt()) }
            composable("collection/{id}") { CollectionScreen(app, it.arguments!!.getString("id")!!.toInt()) }
            composable("music-discover/{id}") { DiscoverPlaylistScreen(app, it.arguments!!.getString("id")!!) }
            composable("music-catalog/{id}") { CatalogArtistScreen(app, it.arguments!!.getString("id")!!) }
            composable("music-find/{q}") { MusicFindScreen(app, it.arguments?.getString("q")?.takeIf { q -> q != "_" } ?: "") }
            composable("live/{id}") { LivePlayerScreen(app, it.arguments!!.getString("id")!!) }
        }
    }
}

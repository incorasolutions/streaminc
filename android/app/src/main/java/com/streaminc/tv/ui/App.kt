package com.streaminc.tv.ui

import kotlinx.coroutines.async
import android.net.Uri
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.launch
import com.streaminc.tv.data.Secure
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.streaminc.tv.data.Api
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Prefs

class AppState(val api: Api, val prefs: Prefs, val nav: NavHostController) {
    // Kept while the app runs, so Back returns to the same place on the home screen.
    var homeCache: HomeData? = null
    var homeCachedAt = 0L
    var homeFocus: String? = null
    /** Live screen-margin setting (see Settings → Screen margins). */
    var screenMargin by androidx.compose.runtime.mutableIntStateOf(prefs.screenMargin)
    var bridgeVersion: String? = null
    /** Optional add-ons the bridge has set up (Live TV…); hidden in the app until they are. */
    var liveTvEnabled by androidx.compose.runtime.mutableStateOf(false)
    var musicEnabled by androidx.compose.runtime.mutableStateOf(false)
    var musicRequestsEnabled by androidx.compose.runtime.mutableStateOf(false)
    /** Users & invites: false for invited accounts that may watch but not download or request. */
    var requestsEnabled by androidx.compose.runtime.mutableStateOf(true)
    /** Watch & burn (Prowlarr2 on the bridge). */
    var burnEnabled by androidx.compose.runtime.mutableStateOf(false)
    /** Who this TV is signed in as (invited user), or null for the owner / an older bridge. */
    var who by androidx.compose.runtime.mutableStateOf<com.streaminc.tv.data.WhoAmI?>(null)
    /** App-wide music player (Music add-on); created the first time something plays. */
    val music by lazy { MusicPlayer(nav.context.applicationContext, api) }

    /** Ask the bridge once which optional add-ons are on. */
    /** Secure connection status for Settings: "on", "plain" (secure port didn't answer), "old" (bridge too old), "" (not checked). */
    var secureState by androidx.compose.runtime.mutableStateOf("")
    var secureError by androidx.compose.runtime.mutableStateOf<String?>(null)
    private var secureChecked = false

    /**
     * Pair this device for the secure connection once (the bridge signs a certificate for a key made here), then
     * use the secure port. If the secure port doesn't answer, this session keeps the plain address (home network).
     */
    private val secureLock = kotlinx.coroutines.sync.Mutex()

    suspend fun ensureSecure(force: Boolean = false) = secureLock.withLock {
        if (secureChecked && !force) return@withLock
        secureChecked = true
        connectSecure()
    }

    private suspend fun connectSecure() {
        val r = com.streaminc.tv.data.Pairing.connect(api, prefs, android.os.Build.MODEL ?: "TV")
        secureState = r.state; secureRoute = r.route; secureError = r.error
    }

    /** Where the secure connection goes: "home" or "away" (via the public name). */
    var secureRoute by androidx.compose.runtime.mutableStateOf("")

    /** A newer TV app on the bridge (offered on Home and in Settings). */
    var update by androidx.compose.runtime.mutableStateOf<com.streaminc.tv.data.AppRelease?>(null)

    /** Watched ✓ / Continue watching shared with your other devices (through the bridge). */
    val watchSync = com.streaminc.tv.data.WatchSync(api, prefs).also { it.install() }

    suspend fun loadFeatures() {
        ensureSecure()
        val h = runCatching { api.health() }.getOrNull() ?: return
        com.streaminc.tv.data.Pairing.learnRemote(prefs, h)
        val f = com.streaminc.tv.data.Pairing.features(h)
        liveTvEnabled = f.liveTv
        musicEnabled = f.music
        musicRequestsEnabled = f.musicRequests
        requestsEnabled = f.requests
        burnEnabled = f.burn
        who = f.who
        loadProfiles()
        if (!askedProfile) { askedProfile = true; if ((profiles?.profiles?.size ?: 0) > 1) choosingProfile = true }
        // After the features (home must not wait for these).
        if (runCatching { watchSync.pull() }.isSuccess) watchVersion++
        checkUpdate()
    }
    /** Profiles of this account (Who's watching?); null with a bridge from before profiles. */
    var profiles by androidx.compose.runtime.mutableStateOf<com.streaminc.tv.data.ProfileList?>(null)
    var choosingProfile by androidx.compose.runtime.mutableStateOf(false)
    private var askedProfile = false

    suspend fun loadProfiles() {
        profiles = runCatching { api.profiles() }.getOrNull()?.also { l ->
            l.current?.let { c ->
                prefs.profileName = c.name; prefs.profileKids = c.kids
                prefs.profileId = if (c.id == "main") "" else c.id
            }
        }
    }

    /** Switch to [p]: its own Watched / Continue watching, and what it may see (Kids); Home starts again. */
    suspend fun switchProfile(p: com.streaminc.tv.data.Profile) {
        watchSync.switchProfile(p.copy(id = if (p.id == "main") "" else p.id))
        watchVersion++
        homeCache = null
        choosingProfile = false
        loadFeatures()
        nav.navigate("home") { popUpTo("home") { inclusive = true } }
    }
    /** Who's watching?, with the list fresh from the bridge (profiles added on another device show up). */
    fun chooseProfile() {
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch { loadProfiles() }
        choosingProfile = true
        if (nav.currentDestination?.route != "home") nav.navigate("home") { popUpTo("home") { inclusive = true } }
    }
    fun manageProfiles() { choosingProfile = false; nav.navigate("profiles") }
    fun closeManageProfiles() {
        nav.popBackStack()
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch { loadProfiles() }
    }

    /** A newer TV app on the bridge? Checked at start, when you come back to the app and every 6 hours
     *  (a TV keeps apps open for days). Home then offers it (Install now / Later). */
    suspend fun checkUpdate() {
        update = com.streaminc.tv.data.AndroidUpdate.check(api, nav.context.applicationContext, "tv")
    }
    /** Version offered on Home and answered with "Later" (asked again for the next version). */
    var updateLater by androidx.compose.runtime.mutableStateOf<String?>(null)
    var homeSpot: Any? = null
    val homeListState = androidx.compose.foundation.lazy.LazyListState()
    private val rowStates = HashMap<String, androidx.compose.foundation.lazy.LazyListState>()
    fun rowState(key: String) = rowStates.getOrPut(key) { androidx.compose.foundation.lazy.LazyListState() }

    /**
     * Data of the rows on movie/series pages (More from…, Reviews…). Kept outside the rows so a row that scrolls off
     * screen still has its posters when the D-pad comes back to it (otherwise ▲/▼ skipped the still-empty rows).
     */
    val rowData = androidx.compose.runtime.mutableStateMapOf<String, Any>()
    fun putRow(key: String, value: Any) {
        if (rowData.size > 400) rowData.clear()
        rowData[key] = value
    }

    /** Bumped whenever watched ✓ / progress change, so every poster and episode card updates at once. */
    var watchVersion by androidx.compose.runtime.mutableIntStateOf(0)
    fun setWatched(keys: Collection<String>, watched: Boolean) {
        prefs.setWatched(keys, watched)
        if (watched) prefs.progressList().filter { prefs.key(it.target) in keys }.forEach { prefs.dropProgress(it.target) }
        watchVersion++
    }

    /**
     * For every series whose last episode you finished (last 60 days) and that has nothing in Continue watching,
     * ask the bridge for the next episode and offer it as "Up next". Works even if the player never got to do it.
     */
    suspend fun fillUpNext() = kotlinx.coroutines.coroutineScope {
        val busy = prefs.progressList().mapNotNull { it.target.parentTvdbId }.toSet()
        val cutoff = System.currentTimeMillis() - 60L * 24 * 3600 * 1000
        val todo = prefs.finishedEpisodes()
            .filter { it.updatedAt >= cutoff && it.target.parentTvdbId !in busy }
            .take(12)
        val found = todo.map { f -> async { runCatching { api.nextEpisode(f.target.id).next }.getOrNull() } }.map { it.await() }
        // Oldest first, so the most recently watched series ends up first in the row.
        todo.zip(found).reversed().forEach { (_, n) ->
            if (n != null && n.aired && !prefs.isWatched("episode:${n.id}")) prefs.saveUpNext(n.target())
        }
    }

    /** Open an "Up next" episode: play it if it's on disk, otherwise start the download and wait for it. */
    suspend fun openUpNext(t: PlayTarget) {
        val st = runCatching { api.statusOf(t) }.getOrNull()
        when {
            st?.playable == true -> play(t)
            st != null && st.state == "none" -> { runCatching { api.autoSearch(t.kind, t.id) }; openPrepare(t) }
            else -> openPrepare(t)
        }
    }

    /** A short message at the bottom of the screen. */
    fun toast(msg: String) = android.widget.Toast.makeText(nav.context, msg, android.widget.Toast.LENGTH_LONG).show()

    /** Forget the cached home (e.g. after changing My list) so it is rebuilt next time. */
    fun invalidateHome() { homeCache = null }

    // Search keeps its query and results when you come back.
    var searchQuery = ""
    var searchResults: com.streaminc.tv.data.Library? = null

    fun openMovie(tmdbId: Int) = nav.navigate("movie/$tmdbId")
    fun openSeries(tvdbId: Int) = nav.navigate("series/$tvdbId")
    fun openSeriesByTmdb(tmdbId: Int) = nav.navigate("series-tmdb/$tmdbId")
    fun openPerson(id: Int) = nav.navigate("person/$id")
    fun openCollection(id: Int) = nav.navigate("collection/$id")
    fun openBrowse(kind: String) = nav.navigate("browse/$kind")
    fun openLive(channelId: String? = null) = nav.navigate(if (channelId == null) "live" else "live/$channelId")

    /** Open any card: movies by TMDB id, series by TVDB id (or TMDB id when that's all we know). */
    fun open(item: com.streaminc.tv.data.MediaItem) {
        when {
            item.type == "movie" -> (item.id ?: item.tmdbId)?.let { openMovie(it) }
            item.type == "collection" -> (item.id ?: item.tmdbId)?.let { openCollection(it) }
            item.id != null -> openSeries(item.id!!)
            item.tmdbId != null -> openSeriesByTmdb(item.tmdbId!!)
        }
    }
    fun openSources(t: PlayTarget) = nav.navigate("sources/${enc(t)}")
    fun openPrepare(t: PlayTarget, replaceCurrent: Boolean = false) = nav.navigate("prepare/${enc(t)}") {
        if (replaceCurrent) nav.currentDestination?.route?.let { popUpTo(it) { inclusive = true } }
    }
    fun play(t: PlayTarget, replaceCurrent: Boolean = false) = nav.navigate("player/${enc(t)}") {
        if (replaceCurrent) nav.currentDestination?.route?.let { popUpTo(it) { inclusive = true } }
    }

    companion object {
        fun enc(t: PlayTarget): String = Uri.encode(Api.json.encodeToString(PlayTarget.serializer(), t))
        fun dec(s: String?): PlayTarget = Api.json.decodeFromString(PlayTarget.serializer(), s!!)
    }
}

@Composable
fun StreamincApp() {
    val context = LocalContext.current
    val prefs = remember { Prefs(context.applicationContext) }
    val api = remember { Api(prefs) }
    val nav = rememberNavController()
    val app = remember(nav) { AppState(api, prefs, nav) }

    // Back in the foreground (e.g. you left home with the phone/TV box): find the right route again.
    val owner = androidx.lifecycle.compose.LocalLifecycleOwner.current
    val appScope = androidx.compose.runtime.rememberCoroutineScope()
    androidx.compose.runtime.DisposableEffect(owner) {
        var first = true
        val obs = androidx.lifecycle.LifecycleEventObserver { _, e ->
            if (e == androidx.lifecycle.Lifecycle.Event.ON_RESUME) {
                if (!first && prefs.isConfigured) appScope.launch { app.ensureSecure(force = true); app.loadProfiles(); app.checkUpdate() }
                first = false
            }
        }
        owner.lifecycle.addObserver(obs)
        onDispose { owner.lifecycle.removeObserver(obs) }
    }
    // Look for app updates every 6 hours while the app stays open.
    androidx.compose.runtime.LaunchedEffect(Unit) {
        while (true) {
            kotlinx.coroutines.delay(6 * 3_600_000L)
            if (prefs.isConfigured) runCatching { app.checkUpdate() }
        }
    }
    StreamincTheme { androidx.compose.runtime.CompositionLocalProvider(LocalApp provides app) {
        AppBackground {
            // Overscan-safe area: the background fills the screen, the interface stays inside the visible part.
            // The video player always uses the whole screen: margins are only for menus and pages.
            val route = nav.currentBackStackEntryAsState().value?.destination?.route
            val fullScreen = route?.startsWith("player") == true || route?.startsWith("live") == true
            val margin = if (fullScreen) 0 else app.screenMargin.coerceIn(0, 3)
            val (h, v) = listOf(0 to 0, 12 to 16, 20 to 32, 32 to 48)[margin]
            Box(Modifier.fillMaxSize().padding(horizontal = h.dp, vertical = v.dp)) {
            NavHost(nav, startDestination = if (prefs.isConfigured) "home" else "setup") {
                composable("setup") {
                    SettingsScreen(app, firstRun = true) {
                        nav.navigate("home") { popUpTo("setup") { inclusive = true } }
                    }
                }
                composable("settings") { AppFrame(app, "settings") { SettingsScreen(app, firstRun = false) { nav.popBackStack() } } }
                composable("home") { HomeScreen(app) }
                composable("search") { AppFrame(app, "search") { SearchScreen(app) } }
                composable("explore") { AppFrame(app, "explore") { ExploreScreen(app) } }
                composable("activity") { AppFrame(app, "activity") { ActivityScreen(app) } }
                composable("movie/{id}") { MovieScreen(app, it.arguments!!.getString("id")!!.toInt()) }
                composable("series/{id}") { SeriesScreen(app, it.arguments!!.getString("id")!!.toInt()) }
                composable("series-tmdb/{id}") {
                    SeriesScreen(app, it.arguments!!.getString("id")!!.toInt(), byTmdb = true)
                }
                composable("sources/{t}") { SourcesScreen(app, AppState.dec(it.arguments?.getString("t"))) }
                composable("prepare/{t}") { PrepareScreen(app, AppState.dec(it.arguments?.getString("t"))) }
                composable("browse/{kind}") { AppFrame(app, "browse") { BrowseScreen(app, it.arguments!!.getString("kind")!!) } }
                composable("person/{id}") { PersonScreen(app, it.arguments!!.getString("id")!!.toInt()) }
                composable("collection/{id}") { CollectionScreen(app, it.arguments!!.getString("id")!!.toInt()) }
                composable("profiles") { ManageProfilesScreen(app) }
                composable("music") { MusicScreen(app) }
                composable("music/now") { NowPlayingScreen(app) }
                composable("music/find") { MusicFindScreen(app) }
                composable("music/discover/{id}") { DiscoverPlaylistScreen(app, it.arguments!!.getString("id")!!) }
                composable("music/catalog/{id}") { CatalogArtistScreen(app, it.arguments!!.getString("id")!!) }
                composable("music/search") { MusicSearchScreen(app) }
                composable("music/artists") { MusicArtistsScreen(app) }
                composable("music/artist/{id}") { MusicArtistScreen(app, it.arguments!!.getString("id")!!) }
                composable("music/album/{id}") { MusicTracksScreen(app, it.arguments!!.getString("id")!!, playlist = false) }
                composable("music/playlist/{id}") { MusicTracksScreen(app, it.arguments!!.getString("id")!!, playlist = true) }
                composable("live") { LiveTvScreen(app) }
                composable("live/{ch}") { LiveTvScreen(app, it.arguments?.getString("ch")) }
                composable("player/{t}") { PlayerScreen(app, AppState.dec(it.arguments?.getString("t"))) }
            }
            }
        }
    }
    }
}

/** The app state for small widgets deep in the tree (watched ✓ on posters). Null in isolated previews/tests. */
val LocalApp = androidx.compose.runtime.staticCompositionLocalOf<AppState?> { null }


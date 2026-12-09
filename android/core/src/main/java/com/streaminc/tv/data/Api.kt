package com.streaminc.tv.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.DeserializationStrategy
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit

/** code = HTTP status (409 = already downloading / on disk). */
class ApiException(message: String, val code: Int = 0) : IOException(message)

/** Client for the Streaminc bridge that runs next to Radarr / Sonarr / qBittorrent. */
/** FastAPI errors: {"detail": "text"} or {"detail": [{"msg": "...", "loc": [...]}]} (validation). */
internal fun errorDetail(body: String): String? = try {
    when (val d = Api.json.decodeFromString(JsonObject.serializer(), body)["detail"]) {
        is kotlinx.serialization.json.JsonPrimitive -> d.content
        is kotlinx.serialization.json.JsonArray -> d.firstOrNull()?.let { e ->
            (e as? JsonObject)?.get("msg")?.jsonPrimitive?.content
        }?.let { "Bridge rejected the request: $it (update the bridge to the same version as the app)" }
        else -> null
    }
} catch (_: Exception) { null }

class Api(private val prefs: Prefs) {
    init { current = this }

    companion object {
        /** The app's bridge connection, for the image loader: a picture address on the bridge ("/img/…") becomes a
         *  full one with this device's key ([bridgePicture]). */
        @Volatile var current: Api? = null

        /** "/img/tmdb/w342/x.jpg" (a picture the bridge keeps) → the full address to load it; anything else: null. */
        fun bridgePicture(data: String): String? =
            if (data.startsWith("/img/")) current?.assetUrl(data) else null

        val json = Json {
            ignoreUnknownKeys = true
            explicitNulls = false
            coerceInputValues = true
        }

        private val plain: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.MINUTES)
            .build()

        /** Used by the player and the pictures too. Long read timeout: a torrent piece may take a while to arrive.
         *  With a secure connection it carries this device's certificate and trusts only the bridge's CA for the
         *  bridge (see [Secure]); [useIdentity] swaps it. */
        @Volatile var http: OkHttpClient = plain
            private set

        /** Bridge API calls: own dispatcher (not limited to 5 at a time), time limit per call (see [call]). */
        @Volatile private var apiHttp: OkHttpClient = apiClient(plain)

        private fun apiClient(base: OkHttpClient) = base.newBuilder()
            .readTimeout(120, TimeUnit.SECONDS)
            .dispatcher(okhttp3.Dispatcher().apply { maxRequests = 32; maxRequestsPerHost = 16 })
            .build()

        /** Use this device's certificate (or none) for every connection from now on. */
        fun useIdentity(id: Secure.Identity?, bridgeHost: () -> String?) {
            val c = if (id == null) plain else {
                val (factory, trust, verifier) = Secure.tls(id, bridgeHost)
                plain.newBuilder().sslSocketFactory(factory, trust).hostnameVerifier(verifier).build()
            }
            http = c
            apiHttp = apiClient(c)
        }

        /** Runs a request; cancelling the coroutine (e.g. a screen's time limit) really cancels it. */
        internal suspend fun execute(client: OkHttpClient, req: Request, timeoutSec: Long): okhttp3.Response =
            kotlinx.coroutines.suspendCancellableCoroutine { cont ->
                val c = client.newCall(req)
                c.timeout().timeout(timeoutSec, TimeUnit.SECONDS)
                cont.invokeOnCancellation { c.cancel() }
                c.enqueue(object : okhttp3.Callback {
                    override fun onFailure(call: okhttp3.Call, e: IOException) { if (cont.isActive) cont.resumeWith(Result.failure(e)) }
                    override fun onResponse(call: okhttp3.Call, response: okhttp3.Response) {
                        if (cont.isActive) cont.resumeWith(Result.success(response)) else response.close()
                    }
                })
            }
    }

    /** The plain address you typed (home network). */
    val plainUrl get() = prefs.bridgeUrl
    /** Where calls go: the secure port when this device is paired and it answered, else the plain address. */
    val baseUrl: String get() {
        val u = prefs.bridgeUrl
        if (!prefs.secureOn || prefs.deviceCert.isBlank()) return u
        val host = prefs.activeHost ?: runCatching { java.net.URI(u).host }.getOrNull() ?: return u
        val port = if (prefs.activePort > 0) prefs.activePort else prefs.securePort
        return "https://$host:$port"
    }
    /** The bridge's own address at home. */
    val homeHost: String? get() = runCatching { java.net.URI(prefs.bridgeUrl).host }.getOrNull()
    /** The address the bridge's CA is pinned for: wherever the secure connection goes right now. */
    val bridgeHost: String? get() = prefs.activeHost ?: homeHost
    val apiKey get() = prefs.apiKey

    fun streamUrl(path: String) = baseUrl + path
    /** What a player plays: Watch & burn has its own stream. On a slow connection (Control's streaming quality, at
     *  home / away) the bridge's smaller copy (HLS), with the preferred audio language. */
    fun streamPath(t: PlayTarget): String {
        val base = (if (t.burn) "/stream/burn/" else "/stream/") + "${t.kind}/${t.id}"
        val away = prefs.secureOn && prefs.activeHost != null && prefs.lastRoute == "away"
        val kbps = if (away) prefs.transcodeAway else prefs.transcodeHome
        if (kbps <= 0) return base
        val lang = prefs.effectiveAudio().take(3).lowercase()
        return "$base/hls/$kbps" + (if (lang.isNotEmpty()) ".$lang" else "") + "/index.m3u8"
    }
    /** The player plays the bridge's smaller copy (one video, one audio track, no subtitles inside). */
    fun transcoded(t: PlayTarget) = streamPath(t).endsWith(".m3u8")

    private suspend fun <T> call(
        method: String,
        path: String,
        de: DeserializationStrategy<T>,
        body: String? = null,
        query: Map<String, String> = emptyMap(),
        // Most bridge calls answer in well under a second; indexer searches can take a minute or more.
        timeoutSec: Long = 30,
    ): T = withContext(Dispatchers.IO) {
        val url = (baseUrl + path).toHttpUrl().newBuilder().apply {
            query.forEach { (k, v) -> addQueryParameter(k, v) }
        }.build()
        val req = Request.Builder().url(url)
            .header("X-Api-Key", apiKey)
            // pictures from the bridge's metadata folder (like Emby), not the internet; older bridges ignore it
            .header("X-Streaminc-Images", "bridge")
            .apply { prefs.profileId.takeIf { it.isNotBlank() }?.let { header("X-Streaminc-Profile", it) } }
            .method(method, body?.toRequestBody("application/json".toMediaType())
                ?: if (method == "POST") ByteArray(0).toRequestBody() else null)
            .build()
        execute(apiHttp, req, timeoutSec).use { r ->
            val text = r.body?.string().orEmpty()
            if (!r.isSuccessful) {
                val detail = try {
                    errorDetail(text)
                } catch (_: Exception) { null }
                throw ApiException(detail ?: "HTTP ${r.code}", r.code)
            }
            json.decodeFromString(de, text)
        }
    }

    suspend fun health(timeoutSec: Long = 30) = call("GET", "/api/health", JsonObject.serializer(), timeoutSec = timeoutSec)
    suspend fun library() = call("GET", "/api/library", Library.serializer())
    suspend fun discover() = call("GET", "/api/discover", Discover.serializer())
    suspend fun search(q: String) = call("GET", "/api/search", Library.serializer(), query = mapOf("q" to q))
    suspend fun activity() = call("GET", "/api/activity", Activity.serializer())

    suspend fun movie(tmdbId: Int) = call("GET", "/api/movie/$tmdbId", MovieDetail.serializer())
    suspend fun series(tvdbId: Int) = call("GET", "/api/series/$tvdbId", SeriesDetail.serializer())
    /** The subtitle this title used last time (kept on the bridge, no new download). */
    suspend fun subtitleSaved(kind: String, id: Int) = call("GET", "/api/subtitles/saved/$kind/$id", SavedSubResult.serializer())
    suspend fun saveSubtitle(kind: String, id: Int, s: SavedSub) = call("PUT", "/api/subtitles/saved/$kind/$id",
        SavedSubResult.serializer(), body = json.encodeToString(SavedSub.serializer(), s))
    suspend fun subtitles(kind: String, id: Int, langs: String) =
        call("GET", "/api/subtitles/$kind/$id", SubtitleList.serializer(), query = mapOf("langs" to langs))
    /** kind = "movie" or "tv" (TMDB ids). */
    suspend fun meta(kind: String, tmdbId: Int) = call("GET", "/api/meta/$kind/$tmdbId", Meta.serializer())
    suspend fun person(id: Int) = call("GET", "/api/person/$id", PersonDetail.serializer())
    suspend fun collection(id: Int) = call("GET", "/api/collection/$id", CollectionPage.serializer())
    /** Get the missing films of a collection (added to Radarr and searched for). */
    suspend fun collectionGet(id: Int) = call("POST", "/api/collection/$id/get", CollectionGot.serializer())
    /** Raw text of an online subtitle (UTF-8 SRT, converted by the bridge). */
    suspend fun subtitleText(id: String): String = withContext(Dispatchers.IO) {
        val req = Request.Builder().url("$baseUrl/api/subtitles/file/$id").header("X-Api-Key", apiKey).build()
        execute(apiHttp, req, 60).use { r ->
            val text = r.body?.string().orEmpty()
            if (!r.isSuccessful) {
                val detail = try {
                    errorDetail(text)
                } catch (_: Exception) { null }
                throw ApiException(detail ?: "HTTP ${r.code}")
            }
            text
        }
    }

    suspend fun similar(kind: String, tmdbId: Int) = call("GET", "/api/similar/$kind/$tmdbId", Similar.serializer())
    suspend fun seriesByTmdb(tmdbId: Int) = call("GET", "/api/series/tmdb/$tmdbId", SeriesDetail.serializer())
    suspend fun addSeries(tvdbId: Int, root: String?) = call(
        "POST", "/api/series/$tvdbId/add", JsonObject.serializer(), query = rootQuery(root),
    )

    /** kind = "movie" (id = tmdbId) or "series" (id = tvdbId). Radarr/Sonarr move the files. */
    suspend fun move(kind: String, id: Int, root: String) = call(
        "POST", "/api/$kind/$id/move", JsonObject.serializer(), body = json.encodeToString(MoveBody(root)),
    )

    /** kind = "movie" (tmdbId) or "series" (tvdbId): is the move to [root] done yet? */
    suspend fun moveStatus(kind: String, id: Int, root: String) =
        call("GET", "/api/$kind/$id/location", MoveStatus.serializer(), query = mapOf("root" to root), timeoutSec = 15)

    // ---------------------------------------------------------------- live TV
    suspend fun liveChannels() = call("GET", "/api/live/channels", LiveChannels.serializer(), timeoutSec = 20)
    suspend fun liveSchedule(channelId: String) =
        call("GET", "/api/live/schedule/$channelId", LiveSchedule.serializer(), timeoutSec = 20)
    fun liveStreamUrl(channelId: String, profile: String? = null) =
        "$baseUrl/live/stream/$channelId" + (profile?.let { "?profile=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: "")
    /** Logos relayed by the bridge need the bridge key in the URL (images are loaded without our headers). */
    fun liveLogoUrl(logo: String?): String? = assetUrl(logo)

    /** A picture the bridge relays (channel logo, cover art): full URL, with the bridge key if one is set. */
    fun assetUrl(path: String?): String? = when {
        path == null -> null
        path.startsWith("http") -> path
        apiKey.isBlank() -> baseUrl + path
        else -> baseUrl + path + (if ('?' in path) "&" else "?") + "api_key=" + java.net.URLEncoder.encode(apiKey, "UTF-8")
    }

    // ---------------------------------------------------------------- music
    suspend fun musicHome() = call("GET", "/api/music/home", MusicHome.serializer(), timeoutSec = 30)
    suspend fun musicArtists() = call("GET", "/api/music/artists", MusicArtists.serializer())
    suspend fun musicArtist(id: String) = call("GET", "/api/music/artist/$id", MusicArtist.serializer())
    suspend fun musicAlbum(id: String) = call("GET", "/api/music/album/$id", MusicTracks.serializer())
    suspend fun musicPlaylist(id: String) = call("GET", "/api/music/playlist/$id", MusicTracks.serializer())
    suspend fun musicSearch(q: String) = call("GET", "/api/music/search", MusicSearch.serializer(), query = mapOf("q" to q))
    suspend fun musicRandom() = call("GET", "/api/music/random", MusicSongs.serializer())
    suspend fun musicLyrics(id: String) = call("GET", "/api/music/lyrics/$id", Lyrics.serializer())
    /** Lyrics for any song: aurral Discover songs are looked up by artist and title. */
    suspend fun musicLyrics(s: MusicSong) = if (s.stream == null) musicLyrics(s.id) else
        call("GET", "/api/music/lyrics-for", Lyrics.serializer(), query = buildMap {
            put("artist", s.artist); put("title", s.title); put("album", s.album); s.duration?.let { put("duration", it.toString()) }
        })
    suspend fun musicPlayed(id: String) = call("POST", "/api/music/played/$id", JsonObject.serializer())
    fun musicStreamUrl(id: String) = "$baseUrl/music/stream/$id"
    // music requests (aurral)
    suspend fun musicCatalog(q: String) = call("GET", "/api/music/catalog", Catalog.serializer(), query = mapOf("q" to q))
    suspend fun musicCatalogArtist(id: String) = call("GET", "/api/music/catalog/artist/$id", CatalogArtistPage.serializer())
    suspend fun musicRequest(body: MusicRequestBody) = call("POST", "/api/music/request", MusicRequestItem.serializer(),
        body = json.encodeToString(MusicRequestBody.serializer(), body), timeoutSec = 60)
    suspend fun musicRequests() = call("GET", "/api/music/requests", MusicRequestList.serializer())
    /** Pair this device for the secure connection (sent over the address you typed, with your key). */
    suspend fun enroll(publicKey: String, name: String) = call("POST", "/api/devices/enroll", Enrolled.serializer(),
        body = json.encodeToString(EnrollBody.serializer(), EnrollBody(publicKey, name)))
    /** App updates the bridge offers (TV, phone, Windows). */
    suspend fun apps() = call("GET", "/api/apps", AppsInfo.serializer())
    /** Watched ✓ / Continue watching shared by all your devices (bridge 0.27+). */
    suspend fun getWatch() = call("GET", "/api/watch", WatchDoc.serializer())
    suspend fun putWatch(d: WatchDoc) = call("PUT", "/api/watch", WatchDoc.serializer(), body = json.encodeToString(WatchDoc.serializer(), d))
    /** Tell the bridge that playback stopped early (shown in the setup page's Playback log). Never fails. */
    suspend fun reportPlayback(device: String, t: PlayTarget, positionMs: Long, durationMs: Long, reason: String) {
        runCatching {
            val body = kotlinx.serialization.json.buildJsonObject {
                put("device", kotlinx.serialization.json.JsonPrimitive(device))
                put("title", kotlinx.serialization.json.JsonPrimitive(t.title))
                put("kind", kotlinx.serialization.json.JsonPrimitive(t.kind))
                put("id", kotlinx.serialization.json.JsonPrimitive(t.id))
                put("positionMs", kotlinx.serialization.json.JsonPrimitive(positionMs))
                put("durationMs", kotlinx.serialization.json.JsonPrimitive(durationMs))
                put("reason", kotlinx.serialization.json.JsonPrimitive(reason.take(300)))
            }
            call("POST", "/api/diag/player", kotlinx.serialization.json.JsonObject.serializer(), body = body.toString())
        }
    }
    // Profiles (Who's watching?)
    suspend fun profiles() = call("GET", "/api/profiles", ProfileList.serializer())
    suspend fun addProfile(name: String, kids: Boolean, color: Int, pin: String?) = call("POST", "/api/profiles", Profile.serializer(),
        body = json.encodeToString(ProfileBody.serializer(), ProfileBody(name, kids, color, pin)))
    suspend fun updateProfile(id: String, changes: Map<String, kotlinx.serialization.json.JsonElement>, pin: String?) =
        call("PUT", "/api/profiles/$id", Profile.serializer(), body = kotlinx.serialization.json.JsonObject(
            changes + (pin?.let { mapOf("pin" to kotlinx.serialization.json.JsonPrimitive(it)) } ?: emptyMap())).toString())
    suspend fun setPin(current: String?, newPin: String?) = call("POST", "/api/profiles/pin", JsonObject.serializer(),
        body = json.encodeToString(PinBody.serializer(), PinBody(current, newPin)))
    /** Leaving a Kids profile: is this the PIN? (throws when it isn't) */
    suspend fun unlockProfiles(pin: String) = call("POST", "/api/profiles/unlock", JsonObject.serializer(),
        body = json.encodeToString(PinBody.serializer(), PinBody(pin, null)))
    suspend fun exploreOptions() = call("GET", "/api/explore/options", ExploreOptions.serializer())
    suspend fun explore(kind: String, sort: String, genre: String?, decade: String?, rating: String?, service: String?, page: Int) =
        call("GET", "/api/explore", ExploreResult.serializer(), query = buildMap {
            put("kind", kind); put("sort", sort); put("page", page.toString())
            genre?.let { put("genre", it) }; decade?.let { put("decade", it) }
            rating?.let { put("rating", it) }; service?.let { put("service", it) }
        })
    /** Redeem an invite code: this TV gets its own key. */
    suspend fun join(code: String, device: String) = call("POST", "/api/join", JoinResult.serializer(),
        body = json.encodeToString(JoinBody.serializer(), JoinBody(code.trim(), device = device)))
    suspend fun musicDiscover() = call("GET", "/api/music/discover", MusicDiscover.serializer(), timeoutSec = 45)
    suspend fun musicDiscoverPlaylist(id: String) =
        call("GET", "/api/music/discover/playlist/" + java.net.URLEncoder.encode(id, "UTF-8"), DiscoverPlaylist.serializer(), timeoutSec = 60)
    suspend fun musicGetPlaylist(id: String) =
        call("POST", "/api/music/discover/playlist/" + java.net.URLEncoder.encode(id, "UTF-8") + "/get", JsonObject.serializer(), timeoutSec = 60)
    /** Where a song's audio is: its own bridge path (aurral) or the Subsonic stream. */
    fun songUrl(s: MusicSong) = s.stream?.let { if (it.startsWith("http")) it else baseUrl + it } ?: musicStreamUrl(s.id)

    private fun rootQuery(root: String?) = if (root.isNullOrBlank()) emptyMap() else mapOf("root" to root)

    /** kind = "movie" (id = tmdbId) or "episode" (id = Sonarr episode id). */
    suspend fun status(kind: String, id: Int) = call("GET", "/api/$kind/$id/status", StreamStatus.serializer())
    /** The "getting it ready" screens: a Watch & burn download has its own status. */
    suspend fun statusOf(t: PlayTarget) =
        if (t.burn) call("GET", "/api/burn/${t.kind}/${t.id}/status", StreamStatus.serializer()) else status(t.kind, t.id)
    /** Watch & burn: the player stopped. Watched (credits / 95%) → the bridge burns it now; else keeps it 48 h. */
    suspend fun burnFinished(t: PlayTarget, posMs: Long, durMs: Long) = call(
        "POST", "/api/burn/${t.kind}/${t.id}/finished", JsonObject.serializer(),
        body = """{"positionMs":$posMs,"durationMs":$durMs}""")
    /** scope = "episode" or "season" (episodes only: search whole-season packs). */
    suspend fun releases(kind: String, id: Int, root: String? = null, scope: String? = null) =
        if (scope == "burn") call("GET", "/api/burn/$kind/$id/releases", Releases.serializer(), timeoutSec = 180)   // Watch & burn (Prowlarr2)
        else call("GET", "/api/$kind/$id/releases", Releases.serializer(), query = rootQuery(root) + scopeQuery(scope), timeoutSec = 180)
    /** Download this release. The bridge refuses (HTTP 409) when the title is already on the server or downloading. */
    /** Watch & burn: Prowlarr2 grabs it with its own download client; then play target.copy(burn = true). */
    suspend fun burnStart(kind: String, id: Int, r: Release) = call(
        "POST", "/api/burn/$kind/$id/start", JsonObject.serializer(),
        body = json.encodeToString(kotlinx.serialization.json.JsonObject.serializer(), kotlinx.serialization.json.buildJsonObject {
            put("guid", kotlinx.serialization.json.JsonPrimitive(r.guid)); put("indexerId", kotlinx.serialization.json.JsonPrimitive(r.indexerId))
            put("title", kotlinx.serialization.json.JsonPrimitive(r.title)); r.infoHash?.let { put("infoHash", kotlinx.serialization.json.JsonPrimitive(it)) }
        }), timeoutSec = 60)
    suspend fun grab(kind: String, id: Int, r: Release, root: String? = null, scope: String? = null) = call(
        "POST", "/api/$kind/$id/grab", JsonObject.serializer(),
        body = json.encodeToString(GrabBody(r.guid, r.indexerId)),
        query = rootQuery(root) + scopeQuery(scope),
        timeoutSec = 60,
    )
    /** What is already downloading / on disk for a movie (TMDB id) or episode (Sonarr id); null = nothing. */
    suspend fun existing(kind: String, id: Int) = call("GET", "/api/$kind/$id/existing", ExistingInfo.serializer())
    suspend fun autoSearch(kind: String, id: Int, root: String? = null, scope: String? = null) =
        call("POST", "/api/$kind/$id/auto", JsonObject.serializer(), query = rootQuery(root) + scopeQuery(scope), timeoutSec = 60)

    private fun scopeQuery(scope: String?) = if (scope.isNullOrBlank()) emptyMap() else mapOf("scope" to scope)

    /** Refresh metadata: kind = "movie" (id = tmdbId) or "series" (id = tvdbId, tmdbId optional). */
    suspend fun refresh(kind: String, id: Int, tmdbId: Int? = null) = call(
        "POST", "/api/$kind/$id/refresh", JsonObject.serializer(),
        query = if (tmdbId != null) mapOf("tmdb_id" to tmdbId.toString()) else emptyMap(),
    )

    /** The episode after this one; prefetch also makes Sonarr download it if needed. */
    suspend fun nextEpisode(episodeId: Int) = call("GET", "/api/episode/$episodeId/next", NextInfo.serializer())
    suspend fun prefetchNext(episodeId: Int) = call("POST", "/api/episode/$episodeId/prefetch-next", NextInfo.serializer())

    /** kind = "movie" (TMDB id) or "episode" (Sonarr id, tvdb = its series for per-series markers). */
    suspend fun segments(kind: String, id: Int, tvdb: Int? = null) = call(
        "GET", "/api/$kind/$id/segments", Segments.serializer(),
        query = if (tvdb != null) mapOf("tvdb" to tvdb.toString()) else emptyMap(),
    )
    /** Save intro / credits markers for a series (kind = "series", TVDB id). null clears a value. */
    suspend fun putMarkers(kind: String, id: Int, values: Map<String, Long?>) = call(
        "PUT", "/api/markers/$kind/$id", JsonObject.serializer(),
        body = json.encodeToString(kotlinx.serialization.json.JsonObject.serializer(),
            kotlinx.serialization.json.JsonObject(values.mapValues { (_, v) ->
                if (v == null) kotlinx.serialization.json.JsonNull else kotlinx.serialization.json.JsonPrimitive(v)
            })),
    )

    /** Requests made from a phone (bridge page /request). Older bridges don't have it. */
    suspend fun requests() = call("GET", "/api/requests", RequestList.serializer())

    /** Analyze this episode's season again for intros / credits (runs in the background on the bridge). */
    suspend fun redetect(episodeId: Int) = call("POST", "/api/detect/episode/$episodeId", JsonObject.serializer())

    suspend fun reviews(kind: String, tmdbId: Int) = call("GET", "/api/reviews/$kind/$tmdbId", Reviews.serializer())
    suspend fun moreFromCompany(kind: String, company: Company) = call(
        "GET", "/api/more/company/$kind/${company.id}", Similar.serializer(),
        query = if (company.network) mapOf("network" to "true") else emptyMap(),
    )
}

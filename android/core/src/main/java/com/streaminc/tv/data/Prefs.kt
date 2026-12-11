package com.streaminc.tv.data

import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.encodeToString

/** Where settings live: Android's SharedPreferences on the TV and phone, a settings file on Windows. */
interface SettingsStore {
    fun getString(key: String, def: String?): String?
    fun getInt(key: String, def: Int): Int
    fun getLong(key: String, def: Long): Long
    fun getBoolean(key: String, def: Boolean): Boolean
    fun getStringSet(key: String, def: Set<String>?): Set<String>?
    fun edit(): Editor

    interface Editor {
        fun putString(key: String, value: String?): Editor
        fun putInt(key: String, value: Int): Editor
        fun putLong(key: String, value: Long): Editor
        fun putBoolean(key: String, value: Boolean): Editor
        fun putStringSet(key: String, value: Set<String>?): Editor
        fun remove(key: String): Editor
        fun apply()
    }
}

class Prefs(store: SettingsStore) {
    private val sp = store

    var bridgeUrl: String
        get() = sp.getString("bridgeUrl", "") ?: ""
        set(v) = sp.edit().putString("bridgeUrl", v.trim().trimEnd('/')).apply()

    // Secure connection (v0.22): this device's own key and certificate, and the bridge's CA (pinned).
    var deviceKey: String
        get() = sp.getString("deviceKey", "") ?: ""
        set(v) = sp.edit().putString("deviceKey", v).apply()
    var deviceCert: String
        get() = sp.getString("deviceCert", "") ?: ""
        set(v) = sp.edit().putString("deviceCert", v).apply()
    var bridgeCa: String
        get() = sp.getString("bridgeCa", "") ?: ""
        set(v) = sp.edit().putString("bridgeCa", v).apply()
    var securePort: Int
        get() = sp.getInt("securePort", 8788)
        set(v) = sp.edit().putInt("securePort", v).apply()
    /** Whether the secure port answered (else this session uses the plain address on the home network). */
    @Volatile var secureOn: Boolean = false
    /** Where the secure connection goes right now: at home (the bridge's address) or the public name (away). */
    @Volatile var activeHost: String? = null
    @Volatile var activePort: Int = 0

    // Remote access (v0.23): the public name of your home and the forwarded port, learned from the bridge.
    var remoteHost: String
        get() = sp.getString("remoteHost", "") ?: ""
        set(v) = sp.edit().putString("remoteHost", v).apply()
    var remotePort: Int
        get() = sp.getInt("remotePort", 0)
        set(v) = sp.edit().putInt("remotePort", v).apply()
    /** Where the secure connection worked last time ("home" or "away"): tried first next time. */
    var lastRoute: String
        get() = sp.getString("lastRoute", "home") ?: "home"
        set(v) = sp.edit().putString("lastRoute", v).apply()

    /** Forget the pairing (e.g. a different bridge): the app pairs again by itself. */
    fun forgetDevice() = sp.edit().remove("deviceKey").remove("deviceCert").remove("bridgeCa").apply()

    var apiKey: String
        get() = sp.getString("apiKey", "") ?: ""
        set(v) = sp.edit().putString("apiKey", v.trim()).apply()

    val isConfigured get() = bridgeUrl.isNotBlank()

    /** ISO 639-1 code ("ro", "en"…), empty = subtitles off by default. */
    var subtitleLanguage: String
        get() = sp.getString("subLang", "") ?: ""
        set(v) = sp.edit().putString("subLang", v).apply()

    /** Screen margins for TVs that crop the picture edges (overscan): 0 none … 3 large. */
    var screenMargin: Int
        get() = sp.getInt("screenMargin", 2)
        set(v) = sp.edit().putInt("screenMargin", v).apply()

    /** Preferred audio language (ISO 639-1); empty = the film's original/default track. */
    var audioLanguage: String
        get() = sp.getString("audioLang", "") ?: ""
        set(v) = sp.edit().putString("audioLang", v).apply()
    /** The bridge's preferred audio language for everyone (setup page), learned from the bridge. */
    var householdAudio: String
        get() = sp.getString("householdAudio", "") ?: ""
        set(v) = sp.edit().putString("householdAudio", v).apply()
    /** Streaming quality from the bridge's Control (kbit/s; 0 = the original file), at home and away. */
    var transcodeHome: Int
        get() = sp.getInt("transcodeHome", 0)
        set(v) = sp.edit().putInt("transcodeHome", v).apply()
    var transcodeAway: Int
        get() = sp.getInt("transcodeAway", 0)
        set(v) = sp.edit().putInt("transcodeAway", v).apply()
    /** Audio language the players start with: this device's own choice, else the household's. */
    fun effectiveAudio(): String = audioLanguage.ifBlank { householdAudio }

    /** Subtitle look: size 0..3 (S, M, L, XL), background 0..2 (none, shadow, box), colour 0..1, raised 0..1. */
    var subSize: Int
        get() = sp.getInt("subSize", 1)
        set(v) = sp.edit().putInt("subSize", v).apply()
    var subBackground: Int
        get() = sp.getInt("subBg", 1)
        set(v) = sp.edit().putInt("subBg", v).apply()
    var subColor: Int
        get() = sp.getInt("subColor", 0)
        set(v) = sp.edit().putInt("subColor", v).apply()
    var subRaised: Int
        get() = sp.getInt("subRaised", 0)
        set(v) = sp.edit().putInt("subRaised", v).apply()

    /** Load an online subtitle automatically when the video has none in [subtitleLanguage]. */
    var autoSubtitles: Boolean
        get() = sp.getBoolean("autoSubs", true)
        set(v) = sp.edit().putBoolean("autoSubs", v).apply()

    // ---------------------------------------------------------------- My list (favourites)

    fun myList(): List<MediaItem> = try {
        Api.json.decodeFromString(ListSerializer(MediaItem.serializer()), sp.getString("myList", "[]")!!)
    } catch (_: Exception) {
        emptyList()
    }

    private fun sameTitle(a: MediaItem, b: MediaItem) =
        a.type == b.type && ((a.tmdbId != null && a.tmdbId == b.tmdbId) || (a.id != null && a.id == b.id))

    fun inMyList(item: MediaItem) = myList().any { sameTitle(it, item) }

    /** Adds or removes; returns true when the title is now in the list. */
    fun toggleMyList(item: MediaItem): Boolean {
        val list = myList()
        val now = if (list.any { sameTitle(it, item) }) list.filterNot { sameTitle(it, item) } else listOf(item) + list
        sp.edit().putString("myList", Api.json.encodeToString(ListSerializer(MediaItem.serializer()), now.take(200))).apply()
        return now.size > list.size
    }

    // ---------------------------------------------------------------- recent searches

    fun recentSearches(): List<String> =
        (sp.getString("recentSearches", "") ?: "").split("\n").filter { it.isNotBlank() }

    fun addRecentSearch(q: String) {
        val t = q.trim()
        if (t.length < 2) return
        val list = (listOf(t) + recentSearches().filterNot { it.equals(t, ignoreCase = true) }).take(8)
        sp.edit().putString("recentSearches", list.joinToString("\n")).apply()
    }

    fun progressList(): List<WatchProgress> = try {
        Api.json.decodeFromString(ListSerializer(WatchProgress.serializer()), sp.getString("progress", "[]")!!)
    } catch (_: Exception) {
        emptyList()
    }

    private fun writeProgress(list: List<WatchProgress>) {
        val old = if (onProgressChange != null) progressList() else emptyList()
        val kept = list.take(30)
        sp.edit().putString("progress", Api.json.encodeToString(kept)).apply()
        onProgressChange?.invoke(old, kept)
    }

    // Sync with the bridge (see WatchSync): told about every local change; sync itself writes silently.
    @Volatile var onProgressChange: ((old: List<WatchProgress>, new: List<WatchProgress>) -> Unit)? = null
    @Volatile var onWatchedChange: ((keys: Collection<String>, watched: Boolean) -> Unit)? = null

    internal fun replaceProgressSilently(list: List<WatchProgress>) =
        sp.edit().putString("progress", Api.json.encodeToString(list.take(30))).apply()

    internal fun setWatchedSilently(key: String, watched: Boolean) {
        val now = watchedKeys().toMutableSet()
        if (watched) now.add(key) else now.remove(key)
        sp.edit().putStringSet("watched", HashSet(now)).apply()
    }

    /** When each watched ✓ last changed here (ms), and whether this device already uploaded its history. */
    internal fun markTimes(): MutableMap<String, Long> = runCatching {
        Api.json.decodeFromString(kotlinx.serialization.builtins.MapSerializer(
            kotlinx.serialization.serializer<String>(), kotlinx.serialization.serializer<Long>()), sp.getString("markAt", "{}")!!)
            .toMutableMap()
    }.getOrDefault(mutableMapOf())

    internal fun saveMarkTimes(m: Map<String, Long>) = sp.edit().putString("markAt", Api.json.encodeToString(
        kotlinx.serialization.builtins.MapSerializer(kotlinx.serialization.serializer<String>(), kotlinx.serialization.serializer<Long>()),
        m.entries.sortedByDescending { it.value }.take(3000).associate { it.key to it.value })).apply()

    /** The profile this device is on (empty = the account's main one), and its name / Kids flag for the screens. */
    var profileId: String
        get() = sp.getString("profileId", "") ?: ""
        set(v) = sp.edit().putString("profileId", v).apply()
    var profileName: String
        get() = sp.getString("profileName", "") ?: ""
        set(v) = sp.edit().putString("profileName", v).apply()
    var profileKids: Boolean
        get() = sp.getBoolean("profileKids", false)
        set(v) = sp.edit().putBoolean("profileKids", v).apply()

    /** Switching profile: this device's Watched / Continue watching are replaced by the new profile's (from the bridge). */
    internal fun clearWatchLocal() {
        sp.edit().putString("progress", "[]").putStringSet("watched", HashSet()).putString("markAt", "{}").apply()
    }

    internal var watchUploaded: Boolean
        get() = sp.getBoolean("watchUploaded", false)
        set(v) = sp.edit().putBoolean("watchUploaded", v).apply()

    private fun same(a: PlayTarget, b: PlayTarget) = a.kind == b.kind && a.id == b.id

    /** Real progress only (an "Up next" entry has not been started). */
    fun progressFor(t: PlayTarget): WatchProgress? =
        progressList().firstOrNull { same(it.target, t) && !it.upNext }

    fun saveProgress(t: PlayTarget, pos: Long, dur: Long) {
        if (dur <= 0) return
        val old = progressList()
        val finished = pos >= dur * 0.92
        val keep = pos > 60_000 && !finished
        if (finished) {
            setWatched(key(t), true)
            if (t.kind == "episode" && t.parentTvdbId != null) rememberFinished(t)
        }
        // Barely started an "Up next" episode: leave it in Continue watching as Up next.
        if (!keep && !finished && old.any { same(it.target, t) && it.upNext }) return
        var rest = old.filterNot { same(it.target, t) }
        // Watching an episode replaces that series' "Up next" suggestion.
        if (keep && t.parentTvdbId != null) rest = rest.filterNot { it.upNext && it.target.parentTvdbId == t.parentTvdbId }
        writeProgress((if (keep) listOf(WatchProgress(t, pos, dur, System.currentTimeMillis())) else emptyList()) + rest)
    }

    /** After finishing an episode: suggest the next one at the front of Continue watching. */
    fun saveUpNext(next: PlayTarget) {
        if (isWatched(key(next))) return
        val rest = progressList().filterNot {
            same(it.target, next) || (it.upNext && it.target.parentTvdbId != null && it.target.parentTvdbId == next.parentTvdbId)
        }
        writeProgress(listOf(WatchProgress(next, 0, 1, System.currentTimeMillis(), upNext = true)) + rest)
    }

    /** Last finished episode per series, so the next one can always be offered in Continue watching. */
    fun finishedEpisodes(): List<WatchProgress> = try {
        Api.json.decodeFromString(ListSerializer(WatchProgress.serializer()), sp.getString("finishedEps", "[]")!!)
    } catch (_: Exception) {
        emptyList()
    }

    private fun rememberFinished(t: PlayTarget) {
        val rest = finishedEpisodes().filterNot { it.target.parentTvdbId == t.parentTvdbId }
        val list = listOf(WatchProgress(t, 1, 1, System.currentTimeMillis())) + rest
        sp.edit().putString("finishedEps", Api.json.encodeToString(list.take(40))).apply()
    }

    fun dropProgress(t: PlayTarget) = writeProgress(progressList().filterNot { same(it.target, t) })

    // ---------------------------------------------------------------- watched ✓

    fun key(t: PlayTarget) = "${t.kind}:${t.id}"

    fun watchedKeys(): Set<String> = sp.getStringSet("watched", emptySet()) ?: emptySet()
    fun isWatched(key: String) = key in watchedKeys()

    fun setWatched(key: String, watched: Boolean) = setWatched(listOf(key), watched)
    fun setWatched(keys: Collection<String>, watched: Boolean) {
        val now = watchedKeys().toMutableSet()
        if (watched) now.addAll(keys) else now.removeAll(keys.toSet())
        sp.edit().putStringSet("watched", HashSet(now)).apply()
        onWatchedChange?.invoke(keys, watched)
    }

    // ---------------------------------------------------------------- per-series audio & subtitles

    /** Download the next episode while you watch one (Sonarr's automatic search). */
    var prefetchNext: Boolean
        get() = sp.getBoolean("prefetchNext", true)
        set(v) = sp.edit().putBoolean("prefetchNext", v).apply()

    /** Play the next episode automatically after a 10-second countdown. */
    var autoplayNext: Boolean
        get() = sp.getBoolean("autoplayNext", true)
        set(v) = sp.edit().putBoolean("autoplayNext", v).apply()

    /** Live TV: the channel you watched last, and the one before it ("last channel" key). */
    var liveChannel: String
        get() = sp.getString("liveChannel", "") ?: ""
        set(v) = sp.edit().putString("liveChannel", v).apply()
    var livePrevious: String
        get() = sp.getString("livePrevious", "") ?: ""
        set(v) = sp.edit().putString("livePrevious", v).apply()

    /** Live TV picture size per channel: 0 fit (default), 1 zoom (fill, crops), 2 stretch. */
    /** Picture of Live TV channels: 0 = fit (whole picture, bars on 4:3 channels), 1 = zoom (fill, edges cut),
     *  2 = stretch to 16:9 (default: every channel fills the 16:9 screen, also the 4:3 ones). */
    var livePicture: Int
        get() = sp.getInt("livePicture", 2)
        set(v) = sp.edit().putInt("livePicture", v).apply()
    /** This channel's picture: its own choice (the picture button while watching) or [livePicture]. */
    fun liveZoom(channelId: String): Int = sp.getInt("liveZoom2:$channelId", -1).takeIf { it in 0..2 } ?: livePicture
    fun setLiveZoom(channelId: String, mode: Int) = sp.edit().putInt("liveZoom2:$channelId", mode).apply()

    /** Live TV subtitles: "" = off, else the language last chosen ("und" = a track without a language); every channel. */
    var liveSubs: String
        get() = sp.getString("liveSubs", "") ?: ""
        set(v) = sp.edit().putString("liveSubs", v).apply()

    /** Channels the TV couldn't decode directly: always played through Tvheadend's transcoding profile. */
    fun liveTranscode(): Set<String> = sp.getStringSet("liveTranscode", emptySet()) ?: emptySet()
    fun addLiveTranscode(channelId: String) =
        sp.edit().putStringSet("liveTranscode", HashSet(liveTranscode() + channelId)).apply()

    /** Newest phone request already announced on the TV (unix seconds). */
    /** When this TV first saw a phone request as downloaded (unix s): it shows "✓ Available" for a day after that. */
    fun requestReadyAt(key: String, now: Long = System.currentTimeMillis() / 1000): Long {
        val ser = kotlinx.serialization.builtins.MapSerializer(
            kotlinx.serialization.serializer<String>(), kotlinx.serialization.serializer<Long>())
        val map: Map<String, Long> = runCatching { Api.json.decodeFromString(ser, sp.getString("requestReady", "{}")!!) }
            .getOrDefault(emptyMap())
        map[key]?.let { return it }
        // Remember it (and forget entries older than a month).
        val kept = map.filterValues { now - it < 30 * 86400 } + (key to now)
        sp.edit().putString("requestReady", Api.json.encodeToString(ser, kept)).apply()
        return now
    }

    var lastRequestSeen: Long
        get() = sp.getLong("lastRequestSeen", 0)
        set(v) = sp.edit().putLong("lastRequestSeen", v).apply()

    /** Skip intros automatically instead of showing the "Skip intro" button. */
    /** Send DTS/Dolby audio as-is to an amplifier (off: decoded in the app, works everywhere). */
    var audioPassthrough: Boolean
        get() = sp.getBoolean("audioPassthrough", false)
        set(v) = sp.edit().putBoolean("audioPassthrough", v).apply()
    var autoSkipIntro: Boolean
        get() = sp.getBoolean("autoSkipIntro", false)
        set(v) = sp.edit().putBoolean("autoSkipIntro", v).apply()

    /** Audio language chosen for a series (applies to all its episodes); null = use the general setting. */
    fun seriesAudio(tvdbId: Int): String? = sp.getString("sAudio:$tvdbId", null)
    fun setSeriesAudio(tvdbId: Int, lang: String) = sp.edit().putString("sAudio:$tvdbId", lang).apply()

    /** Subtitle choice for a series: "off", "file:<lang>" or "online:<lang>"; null = general setting. */
    fun seriesSubs(tvdbId: Int): String? = sp.getString("sSubs:$tvdbId", null)
    fun setSeriesSubs(tvdbId: Int, choice: String) = sp.edit().putString("sSubs:$tvdbId", choice).apply()
}

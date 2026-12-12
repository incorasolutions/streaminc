package com.streaminc.tv.data

import kotlinx.serialization.Serializable

@Serializable
data class MediaItem(
    val type: String,
    val id: Int? = null,
    val tmdbId: Int? = null,
    val tvdbId: Int? = null,
    val title: String? = null,
    val year: Int? = null,
    val overview: String = "",
    val poster: String? = null,
    val fanart: String? = null,
    val runtime: Int? = null,
    val genres: List<String> = emptyList(),
    val rating: Double? = null,
    val inLibrary: Boolean = false,
    val hasFile: Boolean = false,
    val rootFolder: String? = null,
    val library: String? = null,
    /** Character or job, on an actor's filmography. */
    val role: String? = null,
    /** Optional texts for wide cards (e.g. requests: "Downloading 40%", "by Ana · 2 h ago"). */
    val badge: String? = null,
    val caption: String? = null,
    /** When it last got something new on the server (a movie's file, a series' newest episode), unix seconds. */
    val addedAt: Long? = null,
)

/** Something requested from a phone (bridge page /request). */
@Serializable
data class RequestItem(
    val type: String,
    val tmdbId: Int? = null,
    val tvdbId: Int? = null,
    val title: String? = null,
    val year: Int? = null,
    val poster: String? = null,
    val fanart: String? = null,
    val seasons: List<Int> = emptyList(),
    val by: String = "",
    val at: Long = 0,
    val state: String = "wanted", // wanted | downloading | ready
    val status: String = "",
    val progress: Double = 0.0,
) {
    fun toItem(now: Long = System.currentTimeMillis() / 1000): MediaItem {
        val age = (now - at).coerceAtLeast(0)
        val ago = when {
            age < 3600 -> "${(age / 60).coerceAtLeast(1)} min ago"
            age < 86400 -> "${age / 3600} h ago"
            else -> "${age / 86400} days ago"
        }
        return MediaItem(
            type = type, id = if (type == "movie") tmdbId else tvdbId, tmdbId = tmdbId, tvdbId = tvdbId,
            title = title, year = year, poster = poster, fanart = fanart, hasFile = state == "ready",
            badge = when (state) { "ready" -> "✓ Available"; "downloading" -> "↓ " + status; else -> "… Searching" },
            caption = listOfNotNull(if (by.isNotBlank()) "Requested by $by" else "Requested", ago).joinToString(" · "),
        )
    }
}

@Serializable
data class RequestList(val requests: List<RequestItem> = emptyList())

/** A Radarr/Sonarr root folder, e.g. "Movies" or "Kids movies". */
@Serializable
data class RootFolder(val path: String, val label: String, val kids: Boolean = false)

@Serializable
data class Library(
    val movies: List<MediaItem> = emptyList(),
    val series: List<MediaItem> = emptyList(),
    /** Search results only: people from TMDB. */
    val people: List<Credit> = emptyList(),
    val movieRoots: List<RootFolder> = emptyList(),
    val seriesRoots: List<RootFolder> = emptyList(),
)

@Serializable
data class DiscoverRow(
    val title: String,
    val subtitle: String? = null,
    val style: String = "poster", // poster | wide | top10
    val items: List<MediaItem> = emptyList(),
)

/** A collection's page: its films in release order, how many are on the server, what's missing. */
@Serializable
data class CollectionPage(
    val id: Int,
    val title: String = "",
    val overview: String = "",
    val poster: String? = null,
    val fanart: String? = null,
    val have: Int = 0,
    val total: Int = 0,
    val caption: String = "",
    val items: List<MediaItem> = emptyList(),
    val missing: List<MissingFilm> = emptyList(),
)

@Serializable
data class MissingFilm(val tmdbId: Int, val title: String? = null)

@Serializable
data class CollectionGot(val requested: List<String> = emptyList(), val title: String = "")

@Serializable
data class Similar(val items: List<MediaItem> = emptyList())

@Serializable
data class Discover(val hero: List<MediaItem> = emptyList(), val rows: List<DiscoverRow> = emptyList())

@Serializable
data class StreamStatus(
    val state: String = "none", // none | searching | downloading | ready
    val progress: Double = 0.0,
    val buffered: Double = 0.0,
    val playable: Boolean = false,
    val streamPath: String? = null,
    val release: String? = null,
    val timeLeft: String? = null,
    val message: String? = null,
    val downloadSpeed: Long? = null,
    val seeds: Int? = null,
    val peers: Int? = null,
    val fileName: String? = null,
    /** false = qBittorrent is not downloading this torrent in order (streaming will wait long). */
    val sequential: Boolean? = null,
    /** Bytes ready continuously from the start of the file. */
    val readyBytes: Long? = null,
)

@Serializable
data class MovieDetail(
    val tmdbId: Int? = null,
    val title: String? = null,
    val year: Int? = null,
    val overview: String = "",
    val poster: String? = null,
    val fanart: String? = null,
    val runtime: Int? = null,
    val genres: List<String> = emptyList(),
    val rating: Double? = null,
    val inLibrary: Boolean = false,
    val hasFile: Boolean = false,
    val certification: String? = null,
    val studio: String? = null,
    val status: StreamStatus = StreamStatus(),
    val roots: List<RootFolder> = emptyList(),
    val rootFolder: String? = null,
    val imdbId: String? = null,
    val imdbRating: Double? = null,
    val file: FileInfo? = null,
)

/** Media info of the file on disk (from Radarr/Sonarr). */
@Serializable
data class FileInfo(
    val quality: String? = null,
    val resolution: String? = null,
    val videoCodec: String? = null,
    val hdr: String? = null,
    val audio: String? = null,
    val audioLanguages: String? = null,
    val subtitles: String? = null,
    val size: Long? = null,
    val releaseGroup: String? = null,
)

@Serializable
data class Credit(val id: Int, val name: String? = null, val role: String = "", val photo: String? = null)

@Serializable
data class Trailer(val key: String, val name: String? = null, val type: String? = null, val thumb: String? = null)

/** TMDB metadata for a detail page. */
@Serializable
data class Meta(
    val tmdbId: Int? = null,
    val imdbId: String? = null,
    val tagline: String = "",
    val overview: String = "",
    val releaseDate: String? = null,
    val runtime: Int? = null,
    val certification: String? = null,
    val genres: List<String> = emptyList(),
    val tmdbRating: Double? = null,
    val voteCount: Int? = null,
    val studios: List<String> = emptyList(),
    val collection: String? = null,
    /** TMDB collection id: "Part of the … Collection" opens its page. */
    val collectionId: Int? = null,
    val status: String? = null,
    val seasons: Int? = null,
    val nextEpisode: String? = null,
    val cast: List<Credit> = emptyList(),
    val crew: List<Credit> = emptyList(),
    val trailers: List<Trailer> = emptyList(),
    val available: Boolean = true,
    val companies: List<Company> = emptyList(),
    /** Rotten Tomatoes, Metacritic, Letterboxd… (bridge + MDBList key). */
    val ratings: List<ExtRating> = emptyList(),
)

@Serializable
data class ExtRating(val source: String, val label: String = "", val value: Double = 0.0, val display: String = "")

/** A studio (movies) or TV network (series). */
@Serializable
data class Company(val id: Int, val name: String? = null, val network: Boolean = false)

@Serializable
data class Review(
    val id: String,
    val author: String = "",
    val rating: Double? = null,
    val content: String = "",
    val date: String? = null,
    val avatar: String? = null,
)

@Serializable
data class Reviews(val reviews: List<Review> = emptyList())

@Serializable
data class PersonDetail(
    val id: Int,
    val name: String? = null,
    val biography: String = "",
    val birthday: String? = null,
    val deathday: String? = null,
    val placeOfBirth: String? = null,
    val department: String? = null,
    val photo: String? = null,
    val imdbId: String? = null,
    val knownFor: List<MediaItem> = emptyList(),
)

@Serializable
data class Episode(
    val id: Int,
    val seasonNumber: Int,
    val episodeNumber: Int,
    val title: String = "",
    val overview: String = "",
    val airDate: String? = null,
    val hasFile: Boolean = false,
    val downloading: Boolean = false,
    val still: String? = null,
)

@Serializable
data class Season(val seasonNumber: Int, val episodes: List<Episode> = emptyList())

@Serializable
data class SeriesDetail(
    val tvdbId: Int? = null,
    val tmdbId: Int? = null,
    val title: String? = null,
    val year: Int? = null,
    val overview: String = "",
    val poster: String? = null,
    val fanart: String? = null,
    val genres: List<String> = emptyList(),
    val rating: Double? = null,
    val inLibrary: Boolean = false,
    val network: String? = null,
    val seasons: List<Season> = emptyList(),
    val roots: List<RootFolder> = emptyList(),
    val rootFolder: String? = null,
    val imdbId: String? = null,
)

@Serializable
data class Release(
    val guid: String,
    val indexerId: Int,
    val indexer: String? = null,
    val title: String = "",
    val size: Long = 0,
    val seeders: Int? = null,
    val leechers: Int? = null,
    val quality: String? = null,
    val protocol: String? = null,
    val ageHours: Double = 0.0,
    val languages: List<String?> = emptyList(),
    val approved: Boolean = false,
    val rejections: List<String> = emptyList(),
    /** A whole-season pack (series). */
    val fullSeason: Boolean = false,
    /** Audio languages found in the release (e.g. "Russian", "English"); a dub / voice-over; your preferred audio. */
    val audio: List<String> = emptyList(),
    val dubbed: Boolean = false,
    val preferredAudio: Boolean = false,
    /** Watch & burn releases (Prowlarr2): the torrent's hash, so the bridge finds the download. */
    val infoHash: String? = null,
)

/** "🔊 Russian, English · dub · ★ your audio language" for the release lists (null when nothing is known). */
fun Release.audioLine(): String? {
    if (audio.isEmpty() && !dubbed) return null
    return listOfNotNull("🔊 " + audio.joinToString(", ").ifBlank { "?" }, "dub / voice-over".takeIf { dubbed },
        "★ your audio language".takeIf { preferredAudio }).joinToString(" · ")
}

@Serializable
data class Releases(
    val releases: List<Release> = emptyList(),
    /** How many were left out by the bridge's download quality limit, and the limit ("720p–1080p", "" = none). */
    val hidden: Int = 0,
    val limit: String = "",
)

@Serializable
data class GrabBody(val guid: String, val indexerId: Int)

@Serializable
data class ActivityItem(
    val kind: String,
    val title: String? = null,
    val release: String? = null,
    val progress: Double = 0.0,
    val status: String? = null,
    val timeLeft: String? = null,
    val tmdbId: Int? = null,
    val episodeId: Int? = null,
    val tvdbId: Int? = null,
)

@Serializable
data class SeedItem(
    val name: String,
    val size: Long? = null,
    val ratio: Double = 0.0,
    val uploadSpeed: Long? = null,
    val state: String? = null,
    val category: String? = null,
)

@Serializable
data class Activity(val downloading: List<ActivityItem> = emptyList(), val seeding: List<SeedItem> = emptyList())

/** Something playable: a movie (id = tmdbId) or an episode (id = Sonarr episode id). */
@Serializable
data class PlayTarget(
    val kind: String, // "movie" | "episode"
    val id: Int,
    val title: String,
    val poster: String? = null,
    val parentTvdbId: Int? = null,
    /** Library folder to add a new movie to (Radarr root folder). */
    val root: String? = null,
    /** Watch & burn: played from its own stream, not kept (the bridge deletes it after you've watched it). */
    val burn: Boolean = false,
)

@Serializable
data class WatchProgress(
    val target: PlayTarget,
    val positionMs: Long,
    val durationMs: Long,
    val updatedAt: Long,
    /** Not started yet: the next episode after one you finished ("Up next" in Continue watching). */
    val upNext: Boolean = false,
)

/** The episode after the one playing (from the bridge). */
@Serializable
data class NextEpisode(
    val id: Int,
    val seasonNumber: Int,
    val episodeNumber: Int,
    val title: String = "",
    val overview: String = "",
    val airDate: String? = null,
    val aired: Boolean = true,
    val hasFile: Boolean = false,
    val downloading: Boolean = false,
    val still: String? = null,
    val seriesTitle: String? = null,
    val tvdbId: Int? = null,
    val fanart: String? = null,
) {
    fun target() = PlayTarget(
        "episode", id, "${seriesTitle ?: ""} · S%02dE%02d · %s".format(seasonNumber, episodeNumber, title),
        still ?: fanart, tvdbId,
    )
}

/** Intro / credits positions for "Skip intro" and "Up next" (from chapters in the file, or set per series). */
@Serializable
data class Segments(
    val intro: IntroRange? = null,
    /** "Previously on…" at the start (from chapters). */
    val recap: IntroRange? = null,
    /** Credits start (from chapters), absolute. */
    val creditsMs: Long? = null,
    /** Credits start relative to the end (set per series). */
    val creditsBeforeEndMs: Long? = null,
    val creditsSource: String? = null,
    val markers: Markers = Markers(),
    val chapters: List<ChapterMark> = emptyList(),
    /** The bridge has analyzed this file (automatic intro/credits detection). */
    val autoDetected: Boolean = false,
) {
    fun creditsAt(durationMs: Long): Long? = creditsMs ?: creditsBeforeEndMs?.let { durationMs - it }
}

@Serializable
data class IntroRange(val startMs: Long, val endMs: Long, val source: String = "")

@Serializable
data class Markers(val introStartMs: Long? = null, val introEndMs: Long? = null, val creditsBeforeEndMs: Long? = null)

@Serializable
data class ChapterMark(val startMs: Long, val title: String = "")

@Serializable
data class Existing(val state: String = "", val release: String? = null, val progress: Double = 0.0)

@Serializable
data class ExistingInfo(val existing: Existing? = null)

@Serializable
data class NextInfo(val next: NextEpisode? = null, val action: String? = null)

fun formatBytes(b: Long?): String {
    if (b == null || b <= 0) return "0 B"
    val units = listOf("B", "KB", "MB", "GB", "TB")
    var v = b.toDouble()
    var i = 0
    while (v >= 1024 && i < units.lastIndex) { v /= 1024; i++ }
    return if (i >= 3) "%.2f %s".format(v, units[i]) else "%.0f %s".format(v, units[i])
}

@Serializable
data class SavedSub(
    val id: String = "",
    val lang: String = "",
    val langName: String = "",
    val provider: String = "",
    val label: String = "",
    val offset: Int = 0,
    val off: Boolean = false,
)

@Serializable
data class SavedSubResult(val saved: SavedSub? = null)

@Serializable
data class SubtitleOption(
    val id: String,
    val provider: String = "",
    val lang: String = "",
    val langName: String = "",
    val label: String = "",
    val score: Double = 0.0,
    /** The service said its download limit is reached (it resets within a day). */
    val limited: Boolean = false,
)

@Serializable
data class SubtitleList(val subtitles: List<SubtitleOption> = emptyList(), val message: String? = null)

@Serializable
data class MoveBody(val root: String)

// ---------------------------------------------------------------- music (Subsonic server via the bridge)

@Serializable
data class MusicAlbum(
    val id: String,
    val name: String = "",
    val artist: String = "",
    val artistId: String? = null,
    val year: Int? = null,
    val songCount: Int? = null,
    val duration: Int? = null,
    val cover: String? = null,
)

@Serializable
data class MusicSong(
    val id: String,
    val title: String = "",
    val artist: String = "",
    val album: String = "",
    val albumId: String? = null,
    val track: Int? = null,
    val duration: Int? = null,
    val cover: String? = null,
    /** Bridge path of the audio for songs that don't come from the Subsonic library (aurral Discover playlists). */
    val stream: String? = null,
    /** A 30-second preview (the song isn't downloaded yet). */
    val preview: Boolean = false,
)

@Serializable
data class MusicArtist(val id: String, val name: String = "", val albumCount: Int? = null, val cover: String? = null,
                       val albums: List<MusicAlbum> = emptyList())

@Serializable
data class MusicPlaylist(val id: String, val name: String = "", val songCount: Int? = null, val cover: String? = null,
                         val subtitle: String = "")

@Serializable
data class MusicHome(
    val enabled: Boolean = false,
    val newest: List<MusicAlbum> = emptyList(),
    val frequent: List<MusicAlbum> = emptyList(),
    val recent: List<MusicAlbum> = emptyList(),
    val random: List<MusicAlbum> = emptyList(),
    val playlists: List<MusicPlaylist> = emptyList(),
    /** Made for you, built by the bridge from the library: Daily Mix, Discover Weekly, Release Radar, On Repeat. */
    val mixes: List<MusicPlaylist> = emptyList(),
)

/** An album or a playlist with its songs. */
@Serializable
data class MusicTracks(
    val id: String,
    val name: String = "",
    val artist: String = "",
    val artistId: String? = null,
    val year: Int? = null,
    val cover: String? = null,
    val songs: List<MusicSong> = emptyList(),
)

@Serializable
data class MusicArtists(val artists: List<MusicArtist> = emptyList())

@Serializable
data class MusicSongs(val songs: List<MusicSong> = emptyList())

@Serializable
data class MusicSearch(val artists: List<MusicArtist> = emptyList(), val albums: List<MusicAlbum> = emptyList(),
                       val songs: List<MusicSong> = emptyList())

// Music requests (aurral)
@Serializable
data class CatalogAlbum(
    val foreignAlbumId: String,
    val title: String = "",
    val artist: String = "",
    val foreignArtistId: String? = null,
    val year: String? = null,
    val type: String = "",
    val cover: String? = null,
    val inLibrary: Boolean = false,
    val tracks: Int = 0,
    val tracksOnDisk: Int = 0,
    val complete: Boolean = false,
    val releaseDate: String = "",
)

@Serializable
data class CatalogArtist(val foreignArtistId: String, val name: String = "", val overview: String = "",
                         val image: String? = null, val following: Boolean = false)

@Serializable
data class Catalog(val artists: List<CatalogArtist> = emptyList(), val albums: List<CatalogAlbum> = emptyList())

@Serializable
data class CatalogArtistPage(val artist: CatalogArtist, val albums: List<CatalogAlbum> = emptyList())

@Serializable
data class MusicRequestBody(val kind: String, val id: String, val title: String = "", val artist: String = "",
                            val cover: String? = null, val artistId: String = "")

@Serializable
data class MusicRequestItem(val kind: String = "album", val id: String = "", val title: String = "", val artist: String = "",
                            val cover: String? = null, val by: String = "", val at: Long = 0,
                            val state: String = "", val status: String = "", val progress: Double = 0.0)

@Serializable
data class MusicRequestList(val requests: List<MusicRequestItem> = emptyList())

// Secure connection
@Serializable
data class EnrollBody(val publicKey: String, val name: String = "")

@Serializable
data class Enrolled(val cert: String, val ca: String, val port: Int = 8788, val caFingerprint: String = "", val serial: String = "")

// What to watch (explore)
@Serializable
data class NamedId(val id: Int, val name: String = "")

@Serializable
data class SortOption(val id: String, val name: String = "")

@Serializable
data class GenreLists(val movie: List<NamedId> = emptyList(), val tv: List<NamedId> = emptyList())

@Serializable
data class ExploreOptions(
    val sorts: List<SortOption> = emptyList(),
    val genres: GenreLists = GenreLists(),
    val services: List<NamedId> = emptyList(),
    val decades: List<Int> = emptyList(),
    val ratings: List<Int> = emptyList(),
    val region: String = "",
)

@Serializable
data class ExploreResult(val items: List<MediaItem> = emptyList(), val page: Int = 1, val totalPages: Int = 1)

// Users & invites
@Serializable
data class WhoAmI(val owner: Boolean = true, val name: String = "", val kind: String = "standard",
                  val canRequest: Boolean = true, val expires: Long? = null)

@Serializable
data class JoinBody(val code: String, val name: String = "", val device: String = "")

@Serializable
data class JoinResult(val key: String, val user: WhoAmI = WhoAmI())

// aurral Discover ("For you")
@Serializable
data class DiscoverPlaylistCard(val id: String, val name: String = "", val subtitle: String = "", val cover: String? = null)

@Serializable
data class DiscoverArtist(val id: String? = null, val name: String = "", val subtitle: String = "", val image: String? = null)

@Serializable
data class DiscoverNews(val title: String = "", val description: String = "", val source: String = "",
                        val publishedAt: String = "", val image: String? = null)

@Serializable
data class DiscoverGenreRow(val title: String = "", val artists: List<DiscoverArtist> = emptyList())

@Serializable
data class MusicDiscover(
    val enabled: Boolean = false,
    val madeForYou: List<DiscoverPlaylistCard> = emptyList(),
    val playlists: List<DiscoverPlaylistCard> = emptyList(),
    val releases: List<CatalogAlbum> = emptyList(),
    val news: List<DiscoverNews> = emptyList(),
    val recommended: List<DiscoverArtist> = emptyList(),
    val trending: List<DiscoverArtist> = emptyList(),
    val genres: List<DiscoverGenreRow> = emptyList(),
)

@Serializable
data class DiscoverPlaylist(
    val id: String,
    val name: String = "",
    val description: String = "",
    val curator: String = "",
    val cover: String? = null,
    val songs: List<MusicSong> = emptyList(),
    val total: Int = 0,
    val owned: Int = 0,
    val saved: Boolean = false,
)

@Serializable
data class LyricLine(val start: Long? = null, val text: String = "")

@Serializable
data class Lyrics(val synced: Boolean = false, val lines: List<LyricLine> = emptyList())

// ---------------------------------------------------------------- live TV (Tvheadend via the bridge)

@Serializable
data class LiveEvent(
    val title: String = "",
    val subtitle: String = "",
    val description: String = "",
    val start: Long = 0,
    val stop: Long = 0,
) {
    /** 0..1 how far the programme is, at [nowSec]. */
    fun progress(nowSec: Long = System.currentTimeMillis() / 1000): Float =
        if (stop > start) ((nowSec - start).toFloat() / (stop - start)).coerceIn(0f, 1f) else 0f
}

@Serializable
data class LiveChannel(
    val id: String,
    val number: Double? = null,
    val name: String = "",
    val logo: String? = null,
    val now: LiveEvent? = null,
    val next: LiveEvent? = null,
) {
    /** "1", "2", "10.1" */
    val numberText: String get() = number?.let { if (it % 1.0 == 0.0) it.toLong().toString() else it.toString() } ?: ""
}

@Serializable
data class LiveChannels(
    val enabled: Boolean = false,
    val channels: List<LiveChannel> = emptyList(),
    /** Tvheadend transcoding profile for channels the TV can't decode (null = none available). */
    val fallbackProfile: String? = null,
)

@Serializable
data class LiveSchedule(val events: List<LiveEvent> = emptyList())

/** Has a move to another library folder finished? */
@Serializable
data class MoveStatus(val done: Boolean = false, val failed: String? = null)


// ---------------------------------------------------------------- profiles (Who's watching?)

@Serializable
data class Profile(val id: String, val name: String = "", val color: Int = 0, val kids: Boolean = false)

@Serializable
data class ProfileList(val profiles: List<Profile> = emptyList(), val pinSet: Boolean = false, val current: Profile? = null)

@Serializable
data class ProfileBody(val name: String, val kids: Boolean = false, val color: Int = 0, val pin: String? = null)

@Serializable
data class PinBody(val pin: String? = null, val newPin: String? = null)

/** The 8 profile colours (ARGB), the same on every device. */
val ProfileColors = longArrayOf(0xFF5A86E6, 0xFFE6735A, 0xFF5AC08C, 0xFFE6B85A, 0xFFB45AE6, 0xFF5AC8E6, 0xFFE65A9B, 0xFF8C8C8C)

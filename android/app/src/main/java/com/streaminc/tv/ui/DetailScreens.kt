package com.streaminc.tv.ui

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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Button
import androidx.tv.material3.ListItem
import androidx.tv.material3.ListItemDefaults
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.OutlinedButton
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.streaminc.tv.data.audioLine
import com.streaminc.tv.data.PlayTarget
import com.streaminc.tv.data.Release
import com.streaminc.tv.data.StreamStatus
import com.streaminc.tv.data.formatBytes
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Which library folder a title goes to / lives in (e.g. "Movies" vs "Kids movies").
 * New titles: pick before playing. Titles already in the library: offer a move.
 */
@Composable
fun LibraryPicker(
    roots: List<com.streaminc.tv.data.RootFolder>,
    selected: String?,
    inLibrary: Boolean,
    onSelect: (String) -> Unit,
    /** Checks a started move: null = can't tell (older bridge). */
    check: (suspend (String) -> com.streaminc.tv.data.MoveStatus?)? = null,
    onMove: suspend (String) -> Unit,
) {
    if (roots.size < 2) return
    val scope = rememberCoroutineScope()
    var confirm by remember { mutableStateOf<String?>(null) }
    var moving by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf<String?>(null) }
    val currentLabel = roots.firstOrNull { it.path == selected }?.label
    Spacer(Modifier.height(14.dp))
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (!inLibrary) {
            Text("Save to", color = Muted, fontSize = 14.sp)
            roots.forEach { r ->
                TabButton(selected = r.path == selected, onClick = { onSelect(r.path) }) { Text(r.label) }
            }
        } else {
            Text("In ${currentLabel ?: "library"}", color = Muted, fontSize = 14.sp)
            roots.filter { it.path != selected }.forEach { r ->
                SecondaryButton(onClick = {
                    if (confirm != r.path) { confirm = r.path; return@SecondaryButton }
                    moving = true
                    scope.launch {
                        try {
                            onMove(r.path)
                            note = "Moving to ${r.label}…"
                            moving = false
                            confirm = null
                            // Radarr/Sonarr move the files in the background: follow it until it's done.
                            if (check != null) {
                                var result: String? = null
                                for (i in 0 until 200) {           // up to ~10 minutes
                                    kotlinx.coroutines.delay(3_000)
                                    val st = runCatching { check(r.path) }.getOrNull() ?: continue
                                    if (st.done) { result = "✓ Moved to ${r.label}"; break }
                                    if (st.failed != null) { result = "✗ Move failed: ${st.failed}"; break }
                                    note = "Moving to ${r.label}… (${(i + 1) * 3} s)"
                                }
                                note = result ?: "Still moving (large files take a while). " +
                                    "Radarr/Sonarr finishes it in the background."
                            }
                        } catch (e: Exception) {
                            note = "✗ ${e.message}"
                            moving = false
                            confirm = null
                        }
                    }
                }) {
                    Text(when {
                        moving && confirm == r.path -> "Moving…"
                        confirm == r.path -> "Press again to move"
                        else -> "Move to ${r.label}"
                    })
                }
            }
        }
    }
    note?.let {
        Text(it, fontSize = 13.sp, color = when {
            it.startsWith("✓") -> Accent
            it.startsWith("✗") -> SoftRed
            else -> Muted
        })
    }
}

@Composable
fun StatusLine(st: StreamStatus) {
    when (st.state) {
        "ready" -> Text("● On disk — plays instantly", color = Accent)
        "searching" -> Text("Searching your indexers…", color = Muted)
        "downloading" -> Column {
            Text(
                buildString {
                    append("Downloading ${(st.progress * 100).toInt()}%")
                    st.downloadSpeed?.let { append("  ·  ${formatBytes(it)}/s") }
                    st.seeds?.let { append("  ·  $it seeds") }
                    if (!st.playable && st.streamPath != null) append("  ·  buffering ${(st.buffered * 100).toInt()}%")
                    if (st.playable) append("  ·  ready to stream")
                },
                color = if (st.playable) Accent else Muted,
            )
            Spacer(Modifier.height(6.dp))
            ProgressBar(st.progress.toFloat(), Modifier.fillMaxWidth(0.6f))
            st.message?.let { Text(it, color = Gold, fontSize = 13.sp) }
        }
        else -> Text("Not downloaded yet", color = Muted)
    }
}

// ---------------------------------------------------------------- sources (Stremio-style stream list)

@Composable
fun SourcesScreen(app: AppState, target: PlayTarget) {
    val isEpisode = target.kind == "episode"
    // Episodes: "This episode" or "Whole season" (season packs), e.g. when nobody uploaded the single episode.
    // Watch & burn (Prowlarr2): a third choice — watch it without keeping it (target.burn opens on it).
    var scope by rememberSaveable { mutableStateOf(if (target.burn) "burn" else "episode") }
    val burning = scope == "burn"
    val loaded = rememberLoad(target, scope) {
        app.api.releases(target.kind, target.id, target.root, if (isEpisode || burning) scope else null)
    }
    val co = rememberCoroutineScope()
    var error by remember { mutableStateOf<String?>(null) }
    var grabbing by remember { mutableStateOf<String?>(null) }
    val first = remember { FocusRequester() }
    val scopeArg = if (isEpisode) scope else null
    val plain = target.copy(burn = false)
    // Already downloading / on the server? Shown at the top (the bridge then refuses another download).
    var existing by remember { mutableStateOf<com.streaminc.tv.data.Existing?>(null) }
    LaunchedEffect(target) { existing = runCatching { app.api.existing(target.kind, target.id).existing }.getOrNull() }
    fun grab(r: com.streaminc.tv.data.Release) {
        grabbing = r.guid
        co.launch {
            try {
                if (burning) {
                    app.api.burnStart(target.kind, target.id, r)
                    app.openPrepare(plain.copy(burn = true))
                } else {
                    app.api.grab(target.kind, target.id, r, target.root, scopeArg)
                    app.openPrepare(plain)
                }
            } catch (e: com.streaminc.tv.data.ApiException) {
                error = e.message   // 409: already on the server / downloading (never a second copy)
            } catch (e: Exception) {
                error = e.message
            }
            grabbing = null
        }
    }

    Column(Modifier.fillMaxSize().padding(start = 64.dp, end = 64.dp, top = 32.dp)) {
        Text(target.title, style = MaterialTheme.typography.headlineSmall, maxLines = 1)
        Text(if (burning) "🔥 Watch & burn: watch it without keeping it — not added to your library, no seeding, deleted after you've watched it (or 48 hours after you last played it)."
             else "Streams found by your indexers. Pick one, or let ${if (target.kind == "movie") "Radarr" else "Sonarr"} choose.",
            color = Muted)
        Spacer(Modifier.height(12.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            if (!burning) PrimaryButton(
                onClick = {
                    co.launch {
                        try { app.api.autoSearch(target.kind, target.id, target.root, scopeArg); app.openPrepare(plain) }
                        catch (e: Exception) { error = e.message }
                    }
                },
                modifier = Modifier.focusRequester(first),
            ) { Text(if (isEpisode && scope == "season") "★  Best season pack" else "★  Best match (your quality profile)") }
            if (isEpisode || app.burnEnabled) {
                Spacer(Modifier.width(16.dp))
                TabButton(selected = scope == "episode", onClick = { scope = "episode" },
                    modifier = if (burning) Modifier.focusRequester(first) else Modifier) { Text(if (isEpisode) "This episode" else "Download") }
                if (isEpisode) TabButton(selected = scope == "season", onClick = { scope = "season" }) { Text("Whole season") }
                if (app.burnEnabled) TabButton(selected = burning, onClick = { scope = "burn" }) { Text("🔥  Watch & burn") }
            }
        }
        existing?.takeIf { !burning }?.let { ex ->
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(
                    if (ex.state == "ready") "✓ Already on your server" + (ex.release?.let { ": $it" } ?: "")
                    else "↓ Already downloading (${(ex.progress * 100).toInt()} %)" + (ex.release?.let { ": $it" } ?: ""),
                    color = Accent, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                SecondaryButton(onClick = { if (ex.state == "ready") app.play(target) else app.openPrepare(target) }) {
                    Text("▶  Watch it")
                }
            }
        }
        error?.let { Text(it, color = SoftRed) }
        Spacer(Modifier.height(12.dp))
        when (val s = loaded.state) {
            is Load.Loading -> Text("Searching indexers… this can take up to a minute.", color = Muted)
            is Load.Err -> Text(if (s.message.startsWith("Already") || s.message.startsWith("Some episodes")) s.message
                else "Search failed: ${s.message}", color = SoftRed)
            is Load.Ok -> if (s.value.releases.isEmpty()) {
                Column {
                    Text(if (isEpisode && scope == "episode") "No releases for this episode." else "No releases found.", color = Muted)
                    if (s.value.limit.isNotBlank() && s.value.hidden > 0) Text(
                        "${s.value.hidden} release${if (s.value.hidden == 1) "" else "s"} outside ${s.value.limit} hidden (download quality on the bridge setup page).",
                        color = Muted, fontSize = 13.sp)
                    if (isEpisode && scope == "episode") {
                        Spacer(Modifier.height(10.dp))
                        SecondaryButton(onClick = { scope = "season" }) { Text("Search the whole season instead") }
                    }
                }
            } else MinimalScroll { LazyColumn(contentPadding = PaddingValues(bottom = 160.dp)) {
                if (s.value.limit.isNotBlank()) item {
                    Text("Only ${s.value.limit}" + (if (s.value.hidden > 0) " · ${s.value.hidden} other${if (s.value.hidden == 1) "" else "s"} hidden" else ""),
                        color = Muted, fontSize = 13.sp, modifier = Modifier.padding(bottom = 6.dp))
                }
                if (isEpisode && scope == "season") item {
                    Text("A season pack downloads every episode; this one starts streaming as soon as it's ready.",
                        color = Muted, fontSize = 13.sp, modifier = Modifier.padding(bottom = 6.dp))
                }
                items(s.value.releases, key = { it.guid }) { r ->
                    ReleaseRow(r, grabbing == r.guid) { grab(r) }
                }
            } }
        }
    }
    InitialFocus(first)
}

@Composable
private fun ReleaseRow(r: Release, busy: Boolean, onClick: () -> Unit) {
    ListItem(
        colors = listItemColors(),
        border = listItemBorder(),
        shape = ListItemDefaults.shape(ListShape),
        selected = false,
        onClick = onClick,
        overlineContent = {
            Text(
                listOfNotNull(r.quality, r.indexer, r.protocol, r.languages.filterNotNull().take(3).joinToString("/").ifBlank { null })
                    .joinToString("  ·  "),
                fontSize = 11.sp,
            )
        },
        headlineContent = {
            Text(if (busy) "Sending to download client…" else (if (r.fullSeason) "📦 Season pack · " else "") + r.title,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        },
        supportingContent = {
            Column {
                r.audioLine()?.let { Text(it, maxLines = 1, fontSize = 12.sp, color = if (r.preferredAudio) Accent else Muted) }
                if (!r.approved && r.rejections.isNotEmpty()) {
                    Text("⚠ " + r.rejections.first(), maxLines = 1, fontSize = 12.sp, color = Gold)
                }
            }
        },
        trailingContent = {
            Column(horizontalAlignment = Alignment.End) {
                Text(formatBytes(r.size), fontSize = 14.sp)
                if (r.protocol == "torrent") Text("▲ ${r.seeders ?: 0}  ▼ ${r.leechers ?: 0}", fontSize = 12.sp,
                    color = if ((r.seeders ?: 0) >= 10) Accent else Muted)
            }
        },
    )
}

// ---------------------------------------------------------------- prepare (wait until streamable)

@Composable
fun PrepareScreen(app: AppState, target: PlayTarget) {
    var status by remember { mutableStateOf<StreamStatus?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var idleSeconds by remember { mutableIntStateOf(0) }
    val first = remember { FocusRequester() }

    LaunchedEffect(target) {
        while (true) {
            try {
                val s = app.api.statusOf(target)
                status = s
                error = null
                if (s.playable) {
                    app.play(target, replaceCurrent = true)
                    return@LaunchedEffect
                }
                idleSeconds = if (s.state == "none") idleSeconds + 2 else 0
            } catch (e: Exception) {
                error = e.message
            }
            delay(2000)
        }
    }

    Box(Modifier.fillMaxSize()) {
        Backdrop(target.poster)
        Column(Modifier.align(Alignment.CenterStart).padding(64.dp).fillMaxWidth(0.6f)) {
            Text(target.title, style = MaterialTheme.typography.headlineMedium, maxLines = 2)
            Spacer(Modifier.height(20.dp))
            val st = status
            when {
                st == null -> Text("Checking…", color = Muted)
                st.state == "none" && idleSeconds >= 20 -> {
                    Text("Nothing was grabbed. The indexers may have no matching release for your quality profile.",
                        color = Gold)
                }
                st.state == "none" || st.state == "searching" -> Text("Searching your indexers…", color = Muted)
                else -> {
                    StatusLine(st)
                    st.release?.let { Text(it, color = Muted, fontSize = 12.sp, maxLines = 1) }
                    if (st.streamPath == null && st.state == "downloading") {
                        Spacer(Modifier.height(8.dp))
                        Text("Waiting for the torrent to start…", color = Muted, fontSize = 13.sp)
                    } else {
                        Spacer(Modifier.height(10.dp))
                        Text(
                            "Getting the start of the video ready" +
                                (st.readyBytes?.let { "  ·  ${formatBytes(it)} ready" } ?: ""),
                            color = Muted, fontSize = 13.sp,
                        )
                        ProgressBar(st.buffered.toFloat(), Modifier.fillMaxWidth(0.6f))
                        if (st.sequential == false) {
                            Spacer(Modifier.height(10.dp))
                            Text(
                                "qBittorrent isn't downloading this in order, so it can't start yet. " +
                                    "Streaminc is switching it on now; for new downloads, turn on 'Sequential Order' " +
                                    "in Radarr/Sonarr → Settings → Download Clients → qBittorrent.",
                                color = Gold, fontSize = 13.sp,
                            )
                        }
                    }
                }
            }
            error?.let { Text(it, color = SoftRed) }
            Spacer(Modifier.height(24.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                SecondaryButton(onClick = { app.nav.popBackStack() }, modifier = Modifier.focusRequester(first)) { Text("Back (keeps downloading)") }
            }
        }
    }
    InitialFocus(first)
}

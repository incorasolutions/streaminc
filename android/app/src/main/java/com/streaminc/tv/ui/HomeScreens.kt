package com.streaminc.tv.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Button
import androidx.tv.material3.Card
import androidx.tv.material3.ListItem
import androidx.tv.material3.ListItemDefaults
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.OutlinedButton
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.streaminc.tv.data.MediaItem
import com.streaminc.tv.data.formatBytes
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive


/** Page title (navigation lives in the side rail, see AppFrame). */
@Composable
fun TopBar(app: AppState, current: String, firstFocus: FocusRequester? = null) {
    val title = mapOf("search" to "Search", "activity" to "Downloads & seeding", "settings" to "Settings")[current] ?: return
    Text(title, fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = TextHi,
        modifier = Modifier.padding(start = 48.dp, top = 28.dp, bottom = 14.dp))
}

// ---------------------------------------------------------------- search

@Composable
fun SearchScreen(app: AppState) {
    var query by remember { mutableStateOf(app.searchQuery) }
    var results by remember {
        mutableStateOf<Load<com.streaminc.tv.data.Library>?>(app.searchResults?.let { Load.Ok(it) })
    }
    var recent by remember { mutableStateOf(app.prefs.recentSearches()) }
    var note by remember { mutableStateOf<String?>(null) }
    val field = remember { FocusRequester() }
    val firstResult = remember { FocusRequester() }
    val focusManager = androidx.compose.ui.platform.LocalFocusManager.current
    val scope = rememberCoroutineScope()

    fun run(q: String) {
        if (q.isBlank()) return
        app.searchQuery = q
        results = Load.Loading
        scope.launch {
            results = try {
                val r = app.api.search(q)
                app.searchResults = r
                if (r.movies.isNotEmpty() || r.series.isNotEmpty() || r.people.isNotEmpty()) {
                    app.prefs.addRecentSearch(q)
                    recent = app.prefs.recentSearches()
                }
                Load.Ok(r)
            } catch (e: Exception) { Load.Err(e.message ?: "Search failed") }
        }
    }

    // Results update while you type (after a short pause); not again for what was already searched.
    var lastRun by remember { mutableStateOf(if (app.searchResults != null) app.searchQuery else "") }
    LaunchedEffect(query) {
        if (query.length >= 2 && query != lastRun) {
            delay(600)
            lastRun = query
            run(query)
        }
    }

    // Voice search (uses the TV's speech recognition, if it has one).
    val voice = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.StartActivityForResult()
    ) { res ->
        val text = res.data?.getStringArrayListExtra(android.speech.RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (!text.isNullOrBlank()) { query = text; run(text) }
    }

    Column(Modifier.fillMaxSize()) {
        TopBar(app, "search")
        Row(Modifier.padding(horizontal = 64.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            androidx.compose.material3.OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                singleLine = true,
                placeholder = { androidx.compose.material3.Text("Movie, series, actor or director…") },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                keyboardActions = KeyboardActions(onSearch = { run(query); focusManager.moveFocus(androidx.compose.ui.focus.FocusDirection.Down) }),
                colors = textFieldColors(),
                modifier = Modifier.fillMaxWidth(0.55f).focusRequester(field).dpadLeaves(),
            )
            SecondaryButton(onClick = {
                try {
                    voice.launch(android.content.Intent(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                        .putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL, android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                        .putExtra(android.speech.RecognizerIntent.EXTRA_PROMPT, "Say a movie, series or actor"))
                } catch (_: Exception) {
                    note = "This TV has no voice recognition installed."
                }
            }) { Text("🎤  Voice") }
            PrimaryButton(onClick = { run(query) }) { Text("Search") }
        }
        note?.let { Text(it, color = Gold, fontSize = 13.sp, modifier = Modifier.padding(start = 64.dp, top = 6.dp)) }
        Spacer(Modifier.height(10.dp))
        if (recent.isNotEmpty()) {
            LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 6.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                item { Text("Recent:", color = Muted, fontSize = 13.sp, modifier = Modifier.padding(top = 10.dp, end = 4.dp)) }
                items(recent.size) { i ->
                    TabButton(selected = recent[i].equals(query, true), onClick = { query = recent[i]; run(recent[i]) }) {
                        Text(recent[i], fontSize = 13.sp)
                    }
                }
            }
        }
        when (val r = results) {
            null -> Text("Results come from Radarr, Sonarr and TMDB.", color = Muted, modifier = Modifier.padding(start = 64.dp, top = 8.dp))
            is Load.Loading -> CenterText("Searching…")
            is Load.Err -> ErrorView(r.message) { run(query) }
            is Load.Ok -> MinimalScroll { LazyColumn(contentPadding = PaddingValues(bottom = 140.dp)) {
                val v = r.value
                val firstRow = when { v.movies.isNotEmpty() -> "m"; v.series.isNotEmpty() -> "s"; else -> "p" }
                item { MediaRow("Movies", v.movies, { app.open(it) }, if (firstRow == "m") firstResult else null) }
                item { MediaRow("Series", v.series, { app.open(it) }, if (firstRow == "s") firstResult else null) }
                if (v.people.isNotEmpty()) item {
                    Column(Modifier.padding(bottom = 20.dp)) {
                        SectionTitle("People")
                        LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
                            horizontalArrangement = Arrangement.spacedBy(20.dp)) {
                            items(v.people.size) { i ->
                                val p = v.people[i]
                                PersonCard(p, if (firstRow == "p" && i == 0) Modifier.focusRequester(firstResult) else Modifier) {
                                    app.openPerson(p.id)
                                }
                            }
                        }
                    }
                }
                if (v.movies.isEmpty() && v.series.isEmpty() && v.people.isEmpty()) {
                    item { Text("No results.", color = Muted, modifier = Modifier.padding(start = 64.dp)) }
                }
            } }
        }
    }
    // Coming back from a result: focus the results, not the keyboard.
    InitialFocus(if (app.searchResults != null && results is Load.Ok) firstResult else field)
}

// ---------------------------------------------------------------- activity

@Composable
fun ActivityScreen(app: AppState) {
    var tick by remember { mutableStateOf(0) }
    val loaded = rememberLoad(tick) { app.api.activity() }
    LaunchedEffect(Unit) { while (true) { delay(5000); tick++ } }
    var last by remember { mutableStateOf<com.streaminc.tv.data.Activity?>(null) }
    (loaded.state as? Load.Ok)?.let { last = it.value }
    val first = remember { FocusRequester() }

    Column(Modifier.fillMaxSize()) {
        TopBar(app, "activity", first)
        val data = last
        if (data == null) {
            if (loaded.state is Load.Err) ErrorView((loaded.state as Load.Err).message, loaded.reload) else CenterText("Loading…")
            return@Column
        }
        LazyColumn(contentPadding = PaddingValues(start = 64.dp, end = 64.dp, bottom = 160.dp)) {
            item { Text("Downloading (${data.downloading.size})", style = MaterialTheme.typography.titleLarge) }
            if (data.downloading.isEmpty()) item { Text("Nothing downloading.", color = Muted) }
            items(data.downloading) { d ->
                ListItem(
                    colors = listItemColors(),
                    border = listItemBorder(),
                    shape = ListItemDefaults.shape(ListShape),
                    selected = false,
                    onClick = {
                        when {
                            d.kind == "movie" && d.tmdbId != null -> app.openMovie(d.tmdbId!!)
                            d.tvdbId != null -> app.openSeries(d.tvdbId!!)
                        }
                    },
                    headlineContent = { Text(d.title ?: "") },
                    supportingContent = {
                        Column {
                            Text(listOfNotNull(d.status, d.timeLeft?.let { "$it left" }, d.release).joinToString(" · "),
                                maxLines = 1, fontSize = 12.sp)
                            Spacer(Modifier.height(4.dp))
                            ProgressBar(d.progress.toFloat(), Modifier.fillMaxWidth(0.6f))
                        }
                    },
                    trailingContent = { Text("${(d.progress * 100).toInt()}%") },
                )
            }
            item {
                Spacer(Modifier.height(24.dp))
                Text("Seeding (${data.seeding.size})", style = MaterialTheme.typography.titleLarge)
                Text("Kept on disk and seeding. Streaminc never deletes files.", color = Muted, fontSize = 13.sp)
            }
            items(data.seeding) { s ->
                ListItem(
                    colors = listItemColors(),
                    border = listItemBorder(),
                    shape = ListItemDefaults.shape(ListShape),
                    selected = false,
                    onClick = {},
                    headlineContent = { Text(s.name, maxLines = 1) },
                    supportingContent = {
                        Text(listOfNotNull(formatBytes(s.size), s.category, s.state).joinToString(" · "), fontSize = 12.sp)
                    },
                    trailingContent = {
                        Text("ratio ${"%.2f".format(s.ratio)}  ↑ ${formatBytes(s.uploadSpeed)}/s", fontSize = 13.sp)
                    },
                )
            }
        }
    }
    InitialFocus(first)
}

// ---------------------------------------------------------------- settings

@Composable
fun SettingsScreen(app: AppState, firstRun: Boolean, onDone: () -> Unit) {
    var url by rememberSaveable { mutableStateOf(app.prefs.bridgeUrl.ifBlank { "http://192.168.1.10:8787" }) }
    var key by rememberSaveable { mutableStateOf(app.prefs.apiKey) }
    var invite by rememberSaveable { mutableStateOf("") }
    var result by remember { mutableStateOf<String?>(null) }
    var ok by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val first = remember { FocusRequester() }
    val focusManager = androidx.compose.ui.platform.LocalFocusManager.current

    Column(Modifier.fillMaxSize()) {
        if (!firstRun) TopBar(app, "settings")
        Column(Modifier.verticalScroll(androidx.compose.foundation.rememberScrollState()).padding(horizontal = 48.dp, vertical = if (firstRun) 48.dp else 8.dp).fillMaxWidth(0.6f)) {
            if (firstRun) {
                Row(verticalAlignment = Alignment.Bottom) {
                    Text("Welcome to ", style = MaterialTheme.typography.headlineMedium)
                    Wordmark(28.sp)
                }
                Spacer(Modifier.height(8.dp))
                Text("Enter the address of the Streaminc bridge running next to Radarr and Sonarr. " +
                    "Invited? Enter the address and your invite code instead of the key.", color = Muted)
                Spacer(Modifier.height(24.dp))
            }
            androidx.compose.material3.OutlinedTextField(
                value = url, onValueChange = { url = it }, singleLine = true,
                label = { androidx.compose.material3.Text("Bridge address") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
                keyboardActions = KeyboardActions(onNext = { focusManager.moveFocus(androidx.compose.ui.focus.FocusDirection.Down) }),
                colors = textFieldColors(),
                modifier = Modifier.fillMaxWidth().focusRequester(first).dpadLeaves(),
            )
            Spacer(Modifier.height(12.dp))
            androidx.compose.material3.OutlinedTextField(
                value = key, onValueChange = { key = it }, singleLine = true,
                label = { androidx.compose.material3.Text("Bridge API key (BRIDGE_API_KEY, optional)") },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                // "Done" on the on-screen keyboard jumps straight to "Save & test".
                keyboardActions = KeyboardActions(onDone = { focusManager.moveFocus(androidx.compose.ui.focus.FocusDirection.Down) }),
                colors = textFieldColors(),
                modifier = Modifier.fillMaxWidth().dpadLeaves(),
            )
            Spacer(Modifier.height(12.dp))
            androidx.compose.material3.OutlinedTextField(
                value = invite, onValueChange = { invite = it.uppercase() }, singleLine = true,
                label = { androidx.compose.material3.Text("I have an invite code (e.g. K7Q2-9MXA)") },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done,
                    capitalization = androidx.compose.ui.text.input.KeyboardCapitalization.Characters),
                keyboardActions = KeyboardActions(onDone = { focusManager.moveFocus(androidx.compose.ui.focus.FocusDirection.Down) }),
                colors = textFieldColors(),
                modifier = Modifier.fillMaxWidth().dpadLeaves(),
            )
            Spacer(Modifier.height(20.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                PrimaryButton(onClick = {
                    // The secure port (e.g. https://myhome.example.com:8788): join from outside with the invite code.
                    val remote = com.streaminc.tv.data.RemoteJoin.parse(url)
                    if (remote != null) {
                        if (invite.isBlank()) { ok = false; result = "That's the secure port: it needs a paired device. At home use the home address (e.g. http://192.168.7.101:8787); from outside, also enter your invite code."; return@PrimaryButton }
                        result = "Joining…"
                        scope.launch {
                            try {
                                com.streaminc.tv.data.RemoteJoin.join(app.prefs, remote.first, remote.second, invite, android.os.Build.MODEL ?: "TV")
                                key = app.prefs.apiKey; invite = ""; url = app.prefs.bridgeUrl
                                app.loadFeatures()
                                val h = app.api.health()
                                ok = true
                                result = describeHealth(h)
                            } catch (e: Exception) { ok = false; result = "Couldn't join: ${e.message}" }
                        }
                        return@PrimaryButton
                    }
                    var u = url.trim().trimEnd('/')
                    if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://$u"
                    url = u
                    app.prefs.bridgeUrl = u
                    app.prefs.apiKey = key
                    result = if (invite.isNotBlank()) "Joining…" else "Testing…"
                    scope.launch {
                        try {
                            if (invite.isNotBlank()) {
                                // Invite code: this TV gets its own key, with the access the invite gives.
                                val j = app.api.join(invite, android.os.Build.MODEL ?: "TV")
                                key = j.key; app.prefs.apiKey = j.key; invite = ""
                            }
                            val h = app.api.health()
                            app.loadFeatures()
                            ok = true
                            result = describeHealth(h)
                        } catch (e: Exception) {
                            ok = false
                            result = "Could not reach the bridge: ${e.message}"
                        }
                    }
                }) { Text("Save & test") }
                if (ok || !firstRun) {
                    SecondaryButton(onClick = onDone) { Text(if (firstRun) "Continue" else "Done") }
                }
            }
            result?.let {
                Spacer(Modifier.height(16.dp))
                Text(it, color = if (ok) Accent else SoftRed)
            }
            if (!firstRun) {
                SecureStatus(app)
                UpdateSection(app)
                app.who?.let { w ->
                    Spacer(Modifier.height(16.dp))
                    Text("Signed in as ${w.name}" + (if (w.kind == "kids") " · Kids" else "") +
                        (if (!w.canRequest) " · watch only" else "") +
                        (w.expires?.let { " · until " + java.text.DateFormat.getDateInstance().format(java.util.Date(it * 1000)) } ?: ""),
                        color = Accent, fontSize = 14.sp)
                }
                ScreenMarginSettings(app)
                SubtitleSettings(app)
                AudioSettings(app)
        LiveTvSettings(app)
        ProfileSettings(app)
                SeriesPlaybackSettings(app)
                Spacer(Modifier.height(24.dp))
                Text("Requests from phones", style = MaterialTheme.typography.titleLarge, color = TextHi)
                Text("On any phone at home, open ${app.prefs.bridgeUrl}/request to search and request movies and series. " +
                    "They download on the server and appear on the home screen (\"Requested from your phone\").",
                    color = Muted, fontSize = 13.sp)
                val ctx = androidx.compose.ui.platform.LocalContext.current
                val v = remember { runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrNull() }
                Spacer(Modifier.height(24.dp))
                Text("Streaminc v$v", color = Muted, fontSize = 12.sp)
                Spacer(Modifier.height(140.dp)) // keep the last controls away from the TV's bottom edge
            }
        }
    }
    InitialFocus(first)
}

/** A newer TV app on the bridge: download it and open Android's installer (you confirm there). */
@Composable
private fun UpdateSection(app: AppState) {
    val rel = app.update ?: return
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
    var progress by remember { mutableStateOf<Float?>(null) }
    var msg by remember { mutableStateOf<String?>(null) }
    Spacer(Modifier.height(16.dp))
    Text("Update available: Streaminc ${rel.versionName} (from your bridge; settings and pairing stay)", color = Accent, fontSize = 14.sp)
    Spacer(Modifier.height(8.dp))
    PrimaryButton(onClick = {
        if (progress != null) return@PrimaryButton
        progress = 0f; msg = null
        scope.launch {
            msg = try { com.streaminc.tv.data.AndroidUpdate.install(app.api, ctx, rel) { progress = it } }
                catch (e: Exception) { "Update failed: ${e.message}" }
            progress = null
        }
    }) { Text(progress?.let { "Downloading ${(it * 100).toInt()}%" } ?: "⇩  Install update") }
    msg?.let { Text(it, color = SoftRed, fontSize = 13.sp) }
}

/** Secure connection: on (with the bridge's fingerprint to compare), or why not, and "Pair again". */
@Composable
private fun SecureStatus(app: AppState) {
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { app.ensureSecure() }
    Spacer(Modifier.height(16.dp))
    when (app.secureState) {
        "on" -> Text("🔒 Secure connection " + (if (app.secureRoute == "away") "from outside" else "at home"), color = Accent, fontSize = 14.sp)
        "old" -> Text("Plain connection: update the bridge for the secure connection.", color = Muted, fontSize = 14.sp)
        "plain" -> Text("Plain connection on your home network. ${app.secureError ?: ""}" +
            (if (com.streaminc.tv.data.Secure.load(app.prefs) == null) " Pair this device once at home; then it works from anywhere." else ""),
            color = SoftRed, fontSize = 14.sp)
        else -> Text("Checking the secure connection…", color = Muted, fontSize = 14.sp)
    }
    if (app.secureState == "plain" || app.secureState == "on") {
        Spacer(Modifier.height(8.dp))
        SecondaryButton(onClick = {
            // E.g. after reinstalling the bridge (it then has a new certificate authority).
            app.prefs.forgetDevice()
            app.secureState = ""
            scope.launch { app.ensureSecure(force = true) }
        }) { Text("Pair again") }
    }
}

private fun describeHealth(h: JsonObject): String = buildString {
    for (name in listOf("radarr", "sonarr", "qbittorrent")) {
        val o = h[name]?.jsonObject ?: continue
        val good = o["ok"]?.jsonPrimitive?.booleanOrNull == true
        val label = name.replaceFirstChar { it.uppercase() }
        if (good) appendLine("✓ $label ${o["version"]?.jsonPrimitive?.contentOrNull ?: ""}")
        else appendLine("✗ $label: ${o["error"]?.jsonPrimitive?.contentOrNull}")
    }
    if (h["tmdb"]?.jsonPrimitive?.booleanOrNull == true) appendLine("✓ TMDB enabled (home rows, cast, trailers)")
    h["bridge"]?.jsonPrimitive?.contentOrNull?.let { appendLine("Bridge v$it") }
}.trim()


private val SUB_LANGS = listOf(
    "" to "Off", "ro" to "Română", "en" to "English", "de" to "Deutsch", "fr" to "Français",
    "es" to "Español", "it" to "Italiano", "hu" to "Magyar",
)

@Composable
private fun SubtitleSettings(app: AppState) {
    var lang by remember { mutableStateOf(app.prefs.subtitleLanguage) }
    var auto by remember { mutableStateOf(app.prefs.autoSubtitles) }
    Spacer(Modifier.height(28.dp))
    Text("Subtitles", style = MaterialTheme.typography.titleLarge, color = TextHi)
    Text("Language shown by default. During playback press OK → CC, or the Menu key, to change it.",
        color = Muted, fontSize = 13.sp)
    Spacer(Modifier.height(10.dp))
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(SUB_LANGS.size) { i ->
            val (code, name) = SUB_LANGS[i]
            TabButton(selected = lang == code, onClick = { lang = code; app.prefs.subtitleLanguage = code }) {
                Text(name)
            }
        }
    }
    Spacer(Modifier.height(10.dp))
    TabButton(selected = auto, onClick = { auto = !auto; app.prefs.autoSubtitles = auto }) {
        Text(if (auto) "✓  Download subtitles automatically when the video has none" else "Download subtitles automatically: off")
    }
}


private val AUDIO_LANGS = listOf(
    "" to "Original", "ro" to "Română", "en" to "English", "de" to "Deutsch", "fr" to "Français",
    "es" to "Español", "it" to "Italiano", "hu" to "Magyar",
)

@Composable
private fun SeriesPlaybackSettings(app: AppState) {
    var autoplay by remember { mutableStateOf(app.prefs.autoplayNext) }
    var prefetch by remember { mutableStateOf(app.prefs.prefetchNext) }
    Spacer(Modifier.height(24.dp))
    Text("Series", style = MaterialTheme.typography.titleLarge, color = TextHi)
    Text("Audio and subtitle choices are remembered per series automatically. Intros and credits come from the " +
        "file's chapters, or mark them once per series in the player (⏭ Intro & credits).", color = Muted, fontSize = 13.sp)
    Spacer(Modifier.height(10.dp))
    TabButton(selected = autoplay, onClick = { autoplay = !autoplay; app.prefs.autoplayNext = autoplay }) {
        Text(if (autoplay) "✓  Play the next episode automatically (10 s countdown)" else "Play the next episode automatically: off")
    }
    Spacer(Modifier.height(8.dp))
    TabButton(selected = prefetch, onClick = { prefetch = !prefetch; app.prefs.prefetchNext = prefetch }) {
        Text(if (prefetch) "✓  Download the next episode while you watch" else "Download the next episode while you watch: off")
    }
    Spacer(Modifier.height(8.dp))
    var autoSkip by remember { mutableStateOf(app.prefs.autoSkipIntro) }
    TabButton(selected = autoSkip, onClick = { autoSkip = !autoSkip; app.prefs.autoSkipIntro = autoSkip }) {
        Text(if (autoSkip) "✓  Skip intros and recaps automatically" else "Skip intros and recaps automatically: off (shows a \"Skip\" button)")
    }
}

/** Live TV picture for every channel (each channel can still be changed with Menu / Zoom while watching). */
@Composable
private fun LiveTvSettings(app: AppState) {
    if (!app.liveTvEnabled) return
    var mode by remember { mutableStateOf(app.prefs.livePicture) }
    Spacer(Modifier.height(24.dp))
    Text("Live TV picture", style = MaterialTheme.typography.titleLarge, color = TextHi)
    Text("For all channels. 4:3 channels: Stretch to 16:9 fills the screen. While watching, Menu / Zoom on the remote " +
        "changes just that channel.", color = Muted, fontSize = 13.sp)
    Spacer(Modifier.height(10.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        listOf(2 to "Stretch to 16:9", 1 to "Zoom (fill, edges cut)", 0 to "Fit (whole picture)").forEach { (m, label) ->
            TabButton(selected = mode == m, onClick = { mode = m; app.prefs.livePicture = m }) { Text(label) }
        }
    }
}

@Composable
private fun AudioSettings(app: AppState) {
    var lang by remember { mutableStateOf(app.prefs.audioLanguage) }
    Spacer(Modifier.height(24.dp))
    Text("Audio", style = MaterialTheme.typography.titleLarge, color = TextHi)
    Text("Preferred audio language. Commentary tracks are never picked automatically.", color = Muted, fontSize = 13.sp)
    Spacer(Modifier.height(10.dp))
    var pass by remember { mutableStateOf(app.prefs.audioPassthrough) }
    TabButton(selected = pass, onClick = { pass = !pass; app.prefs.audioPassthrough = pass }) {
        Text(if (pass) "✓  Send DTS / Dolby audio to the amplifier as-is (passthrough)"
             else "DTS / Dolby audio: decoded by Streaminc (works on every TV and soundbar)")
    }
    Spacer(Modifier.height(10.dp))
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(AUDIO_LANGS.size) { i ->
            val (code, name) = AUDIO_LANGS[i]
            TabButton(selected = lang == code, onClick = { lang = code; app.prefs.audioLanguage = code }) { Text(name) }
        }
    }
}


@Composable
private fun ScreenMarginSettings(app: AppState) {
    Spacer(Modifier.height(28.dp))
    Text("Screen margins", style = MaterialTheme.typography.titleLarge, color = TextHi)
    Text("If the edges of the picture are cut off on your TV (overscan), pick the smallest setting where everything " +
        "is visible. Applies immediately.", color = Muted, fontSize = 13.sp)
    Spacer(Modifier.height(10.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        listOf("None", "Small", "Medium", "Large").forEachIndexed { i, label ->
            TabButton(selected = app.screenMargin == i, onClick = { app.screenMargin = i; app.prefs.screenMargin = i }) {
                Text(label)
            }
        }
    }
}

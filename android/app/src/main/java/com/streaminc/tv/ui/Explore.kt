package com.streaminc.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text
import com.streaminc.tv.data.ExploreOptions
import com.streaminc.tv.data.MediaItem

/** One filter choice: id (null = any) and its label. */
private data class Choice(val id: String?, val name: String)

/**
 * What to watch (JustWatch-style): browse everything, not only what's on your server.
 * Movies / Series, a sort (popular, trending, newest, top rated, hidden gems), and filters: genre, decade,
 * rating, and "popular on" a streaming service in your region. OK on a title opens it (download it from there).
 */
@Composable
fun ExploreScreen(app: AppState) {
    val options = rememberLoad { app.api.exploreOptions() }
    LoadView(options) { o -> ExploreBody(app, o) }
}

@Composable
private fun ExploreBody(app: AppState, o: ExploreOptions) {
    var kind by rememberSaveable { mutableStateOf("movie") }
    var sort by rememberSaveable { mutableStateOf("popular") }
    var genre by rememberSaveable { mutableStateOf<String?>(null) }
    var decade by rememberSaveable { mutableStateOf<String?>(null) }
    var rating by rememberSaveable { mutableStateOf<String?>(null) }
    var service by rememberSaveable { mutableStateOf<String?>(null) }
    var picker by remember { mutableStateOf<String?>(null) }   // which filter list is open

    val genres = listOf(Choice(null, "Any genre")) + (if (kind == "movie") o.genres.movie else o.genres.tv).map { Choice(it.id.toString(), it.name) }
    val decades = listOf(Choice(null, "Any year")) + o.decades.map { Choice(it.toString(), "${it}s") }
    val ratings = listOf(Choice(null, "Any rating")) + o.ratings.map { Choice(it.toString(), "★ $it+") }
    val services = listOf(Choice(null, "Anywhere")) + o.services.map { Choice(it.id.toString(), it.name) }
    fun label(list: List<Choice>, id: String?) = list.firstOrNull { it.id == id }?.name ?: list.first().name

    // Results: page 1 when a filter changes, more pages as you scroll down.
    val filters = listOf(kind, sort, genre, decade, rating, service)
    var items by remember(filters) { mutableStateOf<List<MediaItem>>(emptyList()) }
    var page by remember(filters) { mutableIntStateOf(0) }
    var total by remember(filters) { mutableIntStateOf(1) }
    var wanted by remember(filters) { mutableIntStateOf(1) }
    var error by remember(filters) { mutableStateOf<String?>(null) }
    LaunchedEffect(filters, wanted) {
        if (page >= wanted || page >= total) return@LaunchedEffect
        try {
            val r = app.api.explore(kind, sort, genre, decade, rating, service, page + 1)
            items = (items + r.items).distinctBy { it.type to it.tmdbId }
            page = r.page; total = r.totalPages; error = null
        } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { error = e.message }
    }

    val first = remember { FocusRequester() }
    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            Text("What to watch", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = TextHi,
                modifier = Modifier.padding(start = 64.dp, top = 28.dp))
            Text("Everything, not just your server. Pick one and it downloads like any other title.",
                color = Muted, fontSize = 13.sp, modifier = Modifier.padding(start = 64.dp, top = 2.dp, bottom = 8.dp))
            LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                item { TabButton(selected = kind == "movie", onClick = { kind = "movie"; genre = null }, modifier = Modifier.focusRequester(first)) { Text("Movies", fontSize = 13.sp) } }
                item { TabButton(selected = kind == "tv", onClick = { kind = "tv"; genre = null }) { Text("Series", fontSize = 13.sp) } }
                item { Spacer(Modifier.width(16.dp)) }
                itemsIndexed(o.sorts) { _, s ->
                    TabButton(selected = sort == s.id, onClick = { sort = s.id }) { Text(s.name, fontSize = 13.sp) }
                }
            }
            LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                item { TabButton(selected = genre != null, onClick = { picker = "genre" }) { Text(label(genres, genre) + "  ▾", fontSize = 13.sp) } }
                item { TabButton(selected = decade != null, onClick = { picker = "decade" }) { Text(label(decades, decade) + "  ▾", fontSize = 13.sp) } }
                item { TabButton(selected = rating != null, onClick = { picker = "rating" }) { Text(label(ratings, rating) + "  ▾", fontSize = 13.sp) } }
                item {
                    TabButton(selected = service != null, onClick = { picker = "service" }) {
                        Text((if (service == null) "Popular anywhere" else "Popular on " + label(services, service)) + "  ▾", fontSize = 13.sp)
                    }
                }
                if (genre != null || decade != null || rating != null || service != null) item {
                    TabButton(selected = false, onClick = { genre = null; decade = null; rating = null; service = null }) { Text("✕  Clear", fontSize = 13.sp) }
                }
            }
            when {
                error != null && items.isEmpty() -> Text("Couldn't load: $error", color = SoftRed, modifier = Modifier.padding(64.dp))
                items.isEmpty() && page >= total -> Text("Nothing matches these filters.", color = Muted, modifier = Modifier.padding(64.dp))
                items.isEmpty() -> Text("Loading…", color = Muted, modifier = Modifier.padding(64.dp))
            }
            MinimalScroll {
                LazyVerticalGrid(
                    columns = GridCells.Adaptive(140.dp),
                    contentPadding = PaddingValues(start = 64.dp, end = 64.dp, top = 18.dp, bottom = 140.dp),
                    horizontalArrangement = Arrangement.spacedBy(22.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    itemsIndexed(items, key = { _, it -> "${it.type}-${it.tmdbId}" }) { i, it ->
                        if (i >= items.size - 12 && wanted <= page) LaunchedEffect(page) { wanted = page + 1 }
                        Column {
                            PosterTile(it) { app.open(it) }
                            Spacer(Modifier.height(6.dp))
                            Text(it.title ?: "", color = TextHi, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.width(118.dp))
                            Text(listOfNotNull(it.year?.toString(), it.rating?.let { r -> "★ $r" }, "● on disk".takeIf { _ -> it.hasFile })
                                .joinToString("  "), color = if (it.hasFile) Accent else Muted, fontSize = 11.sp)
                        }
                    }
                }
            }
        }
        picker?.let { which ->
            val (list, current) = when (which) {
                "genre" -> genres to genre
                "decade" -> decades to decade
                "rating" -> ratings to rating
                else -> services to service
            }
            FilterPicker(list, current, onClose = { picker = null }) { id ->
                when (which) { "genre" -> genre = id; "decade" -> decade = id; "rating" -> rating = id; else -> service = id }
                picker = null
            }
        }
    }
    InitialFocus(first)
}

@Composable
private fun FilterPicker(list: List<Choice>, current: String?, onClose: () -> Unit, onPick: (String?) -> Unit) {
    androidx.activity.compose.BackHandler { onClose() }
    val focus = remember { FocusRequester() }
    Box(Modifier.fillMaxSize().background(Navy950.copy(alpha = 0.6f)), contentAlignment = Alignment.CenterStart) {
        LazyColumn(
            Modifier.padding(start = 64.dp).width(320.dp).height(520.dp)
                .background(Navy900.copy(alpha = 0.98f), RoundedCornerShape(16.dp)).padding(8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            itemsIndexed(list) { _, c ->
                TabButton(selected = c.id == current, onClick = { onPick(c.id) },
                    modifier = if (c.id == current) Modifier.focusRequester(focus) else Modifier) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text((if (c.id == current) "✓  " else "    ") + c.name, fontSize = 15.sp)
                    }
                }
            }
        }
    }
    InitialFocus(focus)
}

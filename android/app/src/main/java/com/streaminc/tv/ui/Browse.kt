package com.streaminc.tv.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text
import com.streaminc.tv.data.MediaItem

/** All movies / all series in your libraries, or your My list — as a poster grid. */
@Composable
fun BrowseScreen(app: AppState, kind: String) {
    val loaded = rememberLoad(kind) {
        if (kind == "mylist") com.streaminc.tv.data.Library(movies = app.prefs.myList())
        else app.homeCache?.library ?: app.api.library()
    }
    val title = when (kind) { "movies" -> "All movies"; "series" -> "All series"; else -> "My list" }
    var sort by rememberSaveable { mutableStateOf("added") }
    var root by rememberSaveable { mutableStateOf<String?>(null) }
    val first = remember { FocusRequester() }

    LoadView(loaded) { lib ->
        val all = when (kind) { "movies" -> lib.movies; "series" -> lib.series; else -> lib.movies }
        val roots = when (kind) { "movies" -> lib.movieRoots; "series" -> lib.seriesRoots; else -> emptyList() }
        val shown = remember(all, sort, root) {
            val f = all.filter { root == null || it.rootFolder == root }
            when (sort) {
                "title" -> f.sortedBy { (it.title ?: "").lowercase().removePrefix("the ") }
                "year" -> f.sortedByDescending { it.year ?: 0 }
                "rating" -> f.sortedByDescending { it.rating ?: 0.0 }
                "ready" -> f.sortedByDescending { it.hasFile }
                else -> f // as delivered: most recently added first
            }
        }
        Column(Modifier.fillMaxSize()) {
            Text(title, fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = TextHi,
                modifier = Modifier.padding(start = 64.dp, top = 28.dp, bottom = 10.dp))
            LazyRow(contentPadding = PaddingValues(horizontal = 64.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val sorts = listOf("added" to "Recently added", "title" to "A–Z", "year" to "Year",
                    "rating" to "Rating", "ready" to "On your server first")
                items(sorts.size) { i ->
                    val (k, label) = sorts[i]
                    TabButton(selected = sort == k, onClick = { sort = k }) { Text(label, fontSize = 13.sp) }
                }
                if (roots.size > 1) {
                    item { Spacer(Modifier.width(20.dp)) }
                    item { TabButton(selected = root == null, onClick = { root = null }) { Text("All libraries", fontSize = 13.sp) } }
                    items(roots.size) { i ->
                        TabButton(selected = root == roots[i].path, onClick = { root = roots[i].path }) {
                            Text(roots[i].label, fontSize = 13.sp)
                        }
                    }
                }
            }
            Text("${shown.size} titles", color = Muted, fontSize = 13.sp, modifier = Modifier.padding(start = 64.dp, top = 6.dp))
            if (shown.isEmpty()) {
                Text(if (kind == "mylist") "Nothing saved yet. Use \"＋ My list\" on any movie or series." else "Nothing here yet.",
                    color = Muted, modifier = Modifier.padding(64.dp))
            }
            MinimalScroll {
                LazyVerticalGrid(
                    columns = GridCells.Adaptive(140.dp),
                    contentPadding = PaddingValues(start = 64.dp, end = 64.dp, top = 18.dp, bottom = 140.dp),
                    horizontalArrangement = Arrangement.spacedBy(22.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    items(shown.size) { i ->
                        val it: MediaItem = shown[i]
                        Column {
                            PosterTile(it, if (i == 0) Modifier.focusRequester(first) else Modifier) { app.open(it) }
                            Spacer(Modifier.height(6.dp))
                            Text(it.title ?: "", color = TextHi, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.width(118.dp))
                            Text(listOfNotNull(it.year?.toString(), it.rating?.let { r -> "★ $r" }).joinToString("  "),
                                color = Muted, fontSize = 11.sp)
                        }
                    }
                }
            }
        }
        InitialFocus(first, sort to root)
    }
}

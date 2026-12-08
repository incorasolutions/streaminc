package com.streaminc.tablet

import androidx.compose.foundation.background
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.foundation.layout.aspectRatio
import kotlinx.coroutines.launch
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.remember
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.getValue
import androidx.compose.material3.Button
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.streaminc.tv.data.Credit
import com.streaminc.tv.data.Meta

/** Directors / creators first, then the cast (no one twice). */
fun castAndCrew(meta: Meta): List<Credit> =
    (meta.crew.filter { it.role in listOf("Director", "Creator") } + meta.cast).distinctBy { it.id }

/** Cast & crew of a movie ("movie") or series ("tv"): Directed/Created by, Starring, and photos; tap = the person. */
@Composable
fun CastCrewSection(app: PhoneState, kind: String, tmdbId: Int?) {
    tmdbId ?: return
    val load = rememberLoad(kind, tmdbId) { app.api.meta(kind, tmdbId) }
    val meta = (load.first as? Load.Ok)?.value ?: return
    val people = castAndCrew(meta)
    if (people.isEmpty()) return
    val directors = meta.crew.filter { it.role in listOf("Director", "Creator") }.mapNotNull { it.name }
    val stars = meta.cast.take(4).mapNotNull { it.name }
    Column(Modifier.padding(top = 8.dp)) {
        Column(Modifier.padding(horizontal = 24.dp)) {
            if (directors.isNotEmpty()) LabelLine(if (meta.crew.any { it.role == "Creator" }) "Created by" else "Directed by", directors.joinToString(", "))
            if (stars.isNotEmpty()) LabelLine("Starring", stars.joinToString(", "))
        }
        Section("Cast & crew") {
            LazyRow(contentPadding = PaddingValues(horizontal = 24.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                items(people.take(30), key = { it.id }) { p -> PersonTile(app, p) { app.nav.navigate("person/${p.id}") } }
            }
        }
    }
}

@Composable
private fun LabelLine(label: String, value: String) {
    Row(Modifier.padding(vertical = 2.dp)) {
        Text(label, color = Muted, fontSize = 13.sp, modifier = Modifier.width(96.dp))
        Text(value, fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun PersonTile(app: PhoneState, p: Credit, onClick: () -> Unit) {
    Column(Modifier.width(110.dp).clickable(onClick = onClick), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(110.dp).clip(CircleShape).background(Navy800), contentAlignment = Alignment.Center) {
            Text((p.name ?: "?").take(1), color = Muted, fontSize = 24.sp)
            AsyncImage(app.api.assetUrl(p.photo), p.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        }
        Spacer(Modifier.height(4.dp))
        Text(p.name ?: "", fontSize = 12.sp, maxLines = 2, textAlign = TextAlign.Center, overflow = TextOverflow.Ellipsis)
        Text(p.role, color = Muted, fontSize = 11.sp, maxLines = 1, textAlign = TextAlign.Center, overflow = TextOverflow.Ellipsis)
    }
}

/** A person: photo, details, biography and what they're known for (tap a poster = that movie / series). */
@Composable
fun PersonScreen(app: PhoneState, id: Int) {
    val load = rememberLoad(id) { app.api.person(id) }
    LoadView(load) { p ->
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                Text("‹", fontSize = 30.sp, modifier = Modifier.clickable { app.nav.popBackStack() }.padding(12.dp))
                Row(Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(120.dp).clip(CircleShape).background(Navy800), contentAlignment = Alignment.Center) {
                        Text((p.name ?: "?").take(1), color = Muted, fontSize = 40.sp)
                        AsyncImage(app.api.assetUrl(p.photo), p.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                    }
                    Spacer(Modifier.width(16.dp))
                    Column {
                        Text(p.name ?: "", fontSize = 24.sp, fontWeight = FontWeight.Bold)
                        p.department?.let { Text(it, color = Accent, fontSize = 13.sp) }
                        val life = listOfNotNull(p.birthday?.let { "Born $it" }, p.deathday?.let { "Died $it" }, p.placeOfBirth).joinToString(" · ")
                        if (life.isNotBlank()) Text(life, color = Muted, fontSize = 12.sp)
                    }
                }
                if (p.biography.isNotBlank()) Text(p.biography, fontSize = 14.sp, lineHeight = 20.sp, maxLines = 12, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.padding(16.dp))
            }
            item { PosterRow(app, "Known for", null, p.knownFor) }
        }
    }
}


/** On a movie's page: the other films of its collection, and the whole collection's page (tap the header). */
@Composable
fun CollectionSection(app: PhoneState, tmdbId: Int) {
    val metaLoad = rememberLoad("movie", tmdbId) { app.api.meta("movie", tmdbId) }
    val cid = (metaLoad.first as? Load.Ok)?.value?.collectionId ?: return
    val load = rememberLoad("collection", cid) { app.api.collection(cid) }
    val c = (load.first as? Load.Ok)?.value ?: return
    val others = c.items.filter { it.tmdbId != tmdbId }
    if (others.isEmpty()) return
    Column(Modifier.clickable { app.nav.navigate("collection/$cid") }) {
        PosterRow(app, c.title + "  ›", c.caption + if (c.missing.isNotEmpty()) " · ${c.missing.size} missing" else "", others)
    }
}

/** A collection: its films in order, which are on your server, and "Get the N missing" in one go. */
@Composable
fun CollectionScreen(app: PhoneState, id: Int) {
    var version by remember { mutableIntStateOf(0) }
    val load = rememberLoad(id, version) { app.api.collection(id) }
    val scope = rememberCoroutineScope()
    var note by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    LoadView(load) { c ->
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                Box(Modifier.fillMaxWidth().aspectRatio(16f / 7f).background(Navy800)) {
                    AsyncImage(app.api.assetUrl(c.fanart ?: c.poster), c.title, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                    Box(Modifier.fillMaxSize().background(Brush.verticalGradient(0.3f to Color.Transparent, 1f to Navy900)))
                    Text("‹", fontSize = 30.sp, modifier = Modifier.clickable { app.nav.popBackStack() }.padding(12.dp))
                }
                Column(Modifier.padding(horizontal = 16.dp)) {
                    Text(c.title, fontSize = 24.sp, fontWeight = FontWeight.Bold)
                    Text(c.caption, color = Accent, fontSize = 13.sp)
                    if (c.overview.isNotBlank()) Text(c.overview, fontSize = 14.sp, lineHeight = 20.sp, maxLines = 6,
                        overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 10.dp))
                    if (c.missing.isNotEmpty() && app.features.requests) Button(onClick = {
                        if (!busy) { busy = true; scope.launch {
                            note = runCatching { app.api.collectionGet(id) }.fold(
                                { r -> if (r.requested.isEmpty()) "Nothing to get" else "Getting " + r.requested.joinToString(", ") },
                                { e -> e.message ?: "Couldn't get them" })
                            busy = false; version++
                        } }
                    }, modifier = Modifier.fillMaxWidth().padding(top = 12.dp)) { Text(if (busy) "Asking…" else "↓  Get the ${c.missing.size} missing") }
                    note?.let { Text(it, color = Accent, fontSize = 13.sp, modifier = Modifier.padding(top = 8.dp)) }
                }
            }
            item { PosterRow(app, "Films", null, c.items) }
        }
    }
}

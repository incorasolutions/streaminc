package com.streaminc.tablet

import androidx.compose.foundation.background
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

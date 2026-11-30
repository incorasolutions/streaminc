package com.streaminc.tv.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Border
import androidx.tv.material3.Card
import androidx.tv.material3.Glow
import androidx.tv.material3.CardDefaults
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.streaminc.tv.data.MediaItem
import kotlinx.coroutines.delay

// ---------------------------------------------------------------- loading

sealed interface Load<out T> {
    data object Loading : Load<Nothing>
    data class Ok<T>(val value: T) : Load<T>
    data class Err(val message: String) : Load<Nothing>
}

class Loaded<T>(val state: Load<T>, val reload: () -> Unit)

@Composable
fun <T> rememberLoad(vararg keys: Any?, instant: (() -> T?)? = null, block: suspend () -> T): Loaded<T> {
    var counter by remember { mutableIntStateOf(0) }
    // [instant]: data already in memory (e.g. the cached home) is shown at once, without waiting for a coroutine.
    val ready = remember(*keys, counter) { if (counter == 0) instant?.invoke() else null }  // Retry = really reload
    val state by produceState<Load<T>>(ready?.let { Load.Ok(it) } ?: Load.Loading, *keys, counter) {
        if (ready != null) { value = Load.Ok(ready); return@produceState }
        val gen = counter
        value = Load.Loading
        value = try {
            Load.Ok(block())
        } catch (e: kotlinx.coroutines.CancellationException) {
            // A cancelled load is not an error: never show "The coroutine scope left the composition".
            // If nothing newer replaced it (seen on TVs when coming back to Home), simply load again;
            // when the screen is really gone, this does nothing.
            if (counter == gen) counter = gen + 1
            throw e
        } catch (e: Exception) {
            Load.Err(e.message ?: e.javaClass.simpleName)
        }
    }
    return Loaded(state) { counter++ }
}

@Composable
fun <T> LoadView(loaded: Loaded<T>, content: @Composable (T) -> Unit) {
    when (val s = loaded.state) {
        is Load.Loading -> CenterText("Loading…")
        is Load.Err -> ErrorView(s.message, loaded.reload)
        is Load.Ok -> content(s.value)
    }
}

@Composable
fun CenterText(text: String, color: Color = Muted) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(text, color = color, style = MaterialTheme.typography.titleMedium)
    }
}

@Composable
fun ErrorView(message: String, retry: () -> Unit) {
    val fr = remember { FocusRequester() }
    Column(
        Modifier.fillMaxSize().padding(48.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("Something went wrong", style = MaterialTheme.typography.headlineSmall, color = TextHi)
        Spacer(Modifier.height(8.dp))
        Text(message, color = SoftRed, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        Spacer(Modifier.height(20.dp))
        PrimaryButton(onClick = retry, modifier = Modifier.focusRequester(fr)) { Text("Retry") }
    }
    InitialFocus(fr)
}

/** Ask for focus once the element is laid out (D-pad needs a starting point). */
@Composable
fun InitialFocus(fr: FocusRequester, key: Any? = Unit) {
    LaunchedEffect(key) {
        repeat(5) {
            delay(80)
            if (runCatching { fr.requestFocus() }.isSuccess) return@LaunchedEffect
        }
    }
}

// ---------------------------------------------------------------- cards & rows

@Composable
fun PosterCard(item: MediaItem, onClick: () -> Unit, modifier: Modifier = Modifier, compact: Boolean = false) {
    Column(if (compact) modifier else modifier.width(150.dp)) {
        Card(
            onClick = onClick,
            modifier = Modifier.fillMaxWidth().aspectRatio(2f / 3f),
            shape = CardDefaults.shape(CardShape),
            scale = CardDefaults.scale(focusedScale = 1.07f),
            border = CardDefaults.border(
                focusedBorder = Border(BorderStroke(3.dp, Accent), shape = CardShape),
            ),
            glow = CardDefaults.glow(focusedGlow = Glow(Accent.copy(alpha = 0.45f), 18.dp)),
            colors = CardDefaults.colors(containerColor = Navy800),
        ) {
            Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Navy700, Navy800)))) {
                if (item.poster != null) {
                    AsyncImage(
                        model = item.poster,
                        contentDescription = item.title,
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.fillMaxSize(),
                    )
                } else {
                    Text(
                        item.title ?: "",
                        modifier = Modifier.align(Alignment.Center).padding(8.dp),
                        style = MaterialTheme.typography.labelLarge,
                        color = TextBody,
                    )
                }
                if (item.hasFile) {
                    // "On disk" badge
                    Box(
                        Modifier.align(Alignment.TopEnd).padding(8.dp)
                            .background(Navy950.copy(alpha = 0.75f), RoundedCornerShape(50))
                            .padding(horizontal = 8.dp, vertical = 3.dp)
                    ) { Text("● on disk", color = Accent, fontSize = 10.sp) }
                }
            }
        }
        if (compact) return@Column
        Spacer(Modifier.height(6.dp))
        Text(
            item.title ?: "",
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            style = MaterialTheme.typography.labelLarge,
            color = TextHi,
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            item.year?.let { Text("$it", color = Muted, fontSize = 12.sp) }
            item.rating?.let {
                Text("   ★ ", color = Gold, fontSize = 12.sp)
                Text("$it", color = Muted, fontSize = 12.sp)
            }
        }
    }
}

@Composable
fun MediaRow(
    title: String?,
    items: List<MediaItem>,
    onClick: (MediaItem) -> Unit,
    firstFocus: FocusRequester? = null,
) {
    if (items.isEmpty()) return
    Column(Modifier.padding(bottom = 12.dp)) {
        if (title != null) SectionTitle(title)
        LazyRow(
            contentPadding = PaddingValues(horizontal = 64.dp, vertical = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(18.dp),
        ) {
            items(items.size) { i ->
                val item = items[i]
                val mod = if (i == 0 && firstFocus != null) Modifier.focusRequester(firstFocus) else Modifier
                PosterCard(item, { onClick(item) }, mod)
            }
        }
    }
}

@Composable
fun SectionTitle(text: String) = SectionTitle(text, null)

@Composable
fun ProgressBar(value: Float, modifier: Modifier = Modifier, color: Color = Accent) {
    Box(modifier.height(6.dp).background(Navy700, RoundedCornerShape(3.dp))) {
        Box(
            Modifier.fillMaxWidth(value.coerceIn(0f, 1f)).height(6.dp)
                .background(Brush.horizontalGradient(listOf(AccentDeep, color)), RoundedCornerShape(3.dp))
        )
    }
}

/** Fanart behind a detail page, faded so text stays readable. */
@Composable
fun Backdrop(url: String?) {
    AppBackground {
        if (url != null) {
            AsyncImage(
                model = url, contentDescription = null, contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(), alpha = 0.5f,
            )
        }
        // Navy wash: keeps text readable and tints the artwork blue so it's easy on the eyes.
        Box(
            Modifier.fillMaxSize().background(
                Brush.horizontalGradient(
                    0f to Navy950, 0.45f to Navy900.copy(alpha = 0.88f), 1f to Navy900.copy(alpha = 0.25f)
                )
            )
        )
        Box(
            Modifier.fillMaxSize().background(
                Brush.verticalGradient(0.6f to Color.Transparent, 1f to Navy950)
            )
        )
    }
}

val CardShape = RoundedCornerShape(12.dp)

fun formatTime(ms: Long): String {
    val s = ms / 1000
    return if (s >= 3600) "%d:%02d:%02d".format(s / 3600, (s / 60) % 60, s % 60)
    else "%d:%02d".format(s / 60, s % 60)
}

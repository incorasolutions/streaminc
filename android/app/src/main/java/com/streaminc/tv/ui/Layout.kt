package com.streaminc.tv.ui

import androidx.compose.ui.text.withStyle
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.tween
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.BringIntoViewSpec
import androidx.compose.foundation.gestures.LocalBringIntoViewSpec
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Star
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import kotlinx.coroutines.launch
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Icon
import androidx.tv.material3.NavigationDrawerItemDefaults
import androidx.tv.material3.Surface
import androidx.tv.material3.SurfaceDefaults
import androidx.tv.material3.Text
import androidx.tv.material3.ClickableSurfaceDefaults

/**
 * Clean frame: the screen gets the full width. Two quiet icons sit at the top right
 * (search, and a gear with Downloads + Settings). They are faded until you move up to them.
 */
@Composable
fun AppFrame(app: AppState, current: String, content: @Composable BoxScope.() -> Unit) {
    var menuOpen by remember { mutableStateOf(false) }
    Box(Modifier.fillMaxSize()) {
        content()
        if (current == "home") Wordmark(26.sp, Modifier.align(Alignment.TopStart).padding(top = 24.dp, start = 48.dp))
        Row(
            Modifier.align(Alignment.TopEnd).padding(top = 22.dp, end = 32.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (current != "home") {
                TopIcon(Icons.Default.Home, "Home") { app.nav.popBackStack("home", false) }
            }
            TopIcon(ExploreIcon, "What to watch", active = current == "explore") {
                if (current != "explore") app.nav.navigate("explore") { launchSingleTop = true }
            }
            // Optional add-ons, one press away (only once they are set up on the bridge).
            if (app.liveTvEnabled) TopIcon(TvIcon, "Live TV", active = current == "live") { app.openLive() }
            if (app.musicEnabled) TopIcon(MusicIcon, "Music", active = current == "music") {
                if (current != "music") app.nav.navigate("music") { launchSingleTop = true }
            }
            // Music playing (Music add-on): one press to "Now playing".
            if (app.musicEnabled && app.music.current != null) {
                TopIcon(Icons.Default.PlayArrow, "Now playing", active = app.music.playing) { app.nav.navigate("music/now") }
            }
            TopIcon(Icons.Default.Search, "Search", active = current == "search") {
                if (current != "search") app.nav.navigate("search") { launchSingleTop = true }
            }
            TopIcon(Icons.Default.Settings, "Menu", active = current == "settings" || current == "activity" || menuOpen) {
                menuOpen = !menuOpen
            }
        }
        if (menuOpen) {
            androidx.activity.compose.BackHandler { menuOpen = false }
            val first = remember { FocusRequester() }
            Column(
                Modifier.align(Alignment.TopEnd).padding(top = 76.dp, end = 32.dp).width(260.dp)
                    .background(Navy900.copy(alpha = 0.97f), RoundedCornerShape(16.dp))
                    .padding(8.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                // Optional add-on: only when Live TV is set up on the bridge.
                if (app.liveTvEnabled) MenuItem(Icons.Default.Star, "Live TV", Modifier.focusRequester(first)) {
                    menuOpen = false
                    app.openLive()
                }
                if (app.musicEnabled) MenuItem(Icons.Default.Favorite, "Music",
                    if (app.liveTvEnabled) Modifier else Modifier.focusRequester(first)) {
                    menuOpen = false
                    app.nav.navigate("music")
                }
                MenuItem(Icons.Default.PlayArrow, "All movies",
                    if (app.liveTvEnabled || app.musicEnabled) Modifier else Modifier.focusRequester(first)) {
                    menuOpen = false
                    app.openBrowse("movies")
                }
                MenuItem(Icons.Default.Search, "What to watch") {
                    menuOpen = false
                    if (current != "explore") app.nav.navigate("explore") { launchSingleTop = true }
                }
                MenuItem(Icons.Default.Menu, "All series") {
                    menuOpen = false
                    app.openBrowse("series")
                }
                MenuItem(Icons.Default.Favorite, "My list") {
                    menuOpen = false
                    app.openBrowse("mylist")
                }
                MenuItem(Icons.Default.List, "Downloads & seeding") {
                    menuOpen = false
                    if (current != "activity") app.nav.navigate("activity") { launchSingleTop = true }
                }
                MenuItem(Icons.Default.Settings, "Settings") {
                    menuOpen = false
                    if (current != "settings") app.nav.navigate("settings") { launchSingleTop = true }
                }
            }
            InitialFocus(first)
        }
    }
}

/** Two small icons the core icon set doesn't have (Material "tv" and "music note" shapes). */
private fun glyph(name: String, path: String): ImageVector =
    ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f)
        .addPath(androidx.compose.ui.graphics.vector.addPathNodes(path), fill = androidx.compose.ui.graphics.SolidColor(Color.Black))
        .build()

private val TvIcon by lazy {
    glyph("tv", "M21,3H3c-1.1,0 -2,0.9 -2,2v12c0,1.1 0.9,2 2,2h5v2h8v-2h5c1.1,0 1.99,-0.9 1.99,-2L23,5c0,-1.1 -0.9,-2 -2,-2zM21,17H3V5h18v12z")
}
private val ExploreIcon by lazy {  // Material "explore" (compass)
    glyph("explore", "M12,2C6.48,2 2,6.48 2,12s4.48,10 10,10 10,-4.48 10,-10S17.52,2 12,2zM12,20c-4.41,0 -8,-3.59 -8,-8s3.59,-8 8,-8 8,3.59 8,8 -3.59,8 -8,8zM6.5,17.5l7.51,-3.49L17.5,6.5 9.99,9.99 6.5,17.5zM12,10.9c0.61,0 1.1,0.49 1.1,1.1s-0.49,1.1 -1.1,1.1 -1.1,-0.49 -1.1,-1.1 0.49,-1.1 1.1,-1.1z")
}
private val MusicIcon by lazy {
    glyph("music", "M12,3v10.55c-0.59,-0.34 -1.27,-0.55 -2,-0.55 -2.21,0 -4,1.79 -4,4s1.79,4 4,4 4,-1.79 4,-4V7h4V3h-6z")
}

@Composable
private fun TopIcon(icon: ImageVector, label: String, active: Boolean = false, onClick: () -> Unit) {
    var focused by remember { mutableStateOf(false) }
    Surface(
        onClick = onClick,
        modifier = Modifier.size(44.dp).onFocusChanged { focused = it.isFocused },
        shape = ClickableSurfaceDefaults.shape(CircleShape),
        colors = ClickableSurfaceDefaults.colors(
            containerColor = if (active) Navy700.copy(alpha = 0.7f) else Color.Transparent,
            contentColor = if (active) TextHi.copy(alpha = 0.85f) else TextHi.copy(alpha = 0.45f),
            focusedContainerColor = Accent,
            focusedContentColor = Navy950,
        ),
        scale = ClickableSurfaceDefaults.scale(focusedScale = 1.12f),
    ) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Icon(icon, contentDescription = label, modifier = Modifier.size(22.dp))
        }
    }
}

@Composable
private fun MenuItem(icon: ImageVector, label: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        modifier = modifier.fillMaxWidth().height(46.dp),
        shape = ClickableSurfaceDefaults.shape(RoundedCornerShape(10.dp)),
        colors = ClickableSurfaceDefaults.colors(
            containerColor = Color.Transparent, contentColor = TextBody,
            focusedContainerColor = Accent, focusedContentColor = Navy950,
        ),
        scale = ClickableSurfaceDefaults.scale(focusedScale = 1.02f),
    ) {
        Row(Modifier.fillMaxSize().padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, contentDescription = null, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(14.dp))
            Text(label, fontSize = 15.sp)
        }
    }
}

/**
 * Smooth vertical scrolling for TV lists: the focused row always settles at the same height
 * (like Plex), instead of the list jumping only when focus reaches the screen edge.
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun PivotScroll(offset: Dp = 0.dp, content: @Composable () -> Unit) {
    val px = with(LocalDensity.current) { offset.toPx() }
    val spec = remember(px) {
        object : BringIntoViewSpec {
            override fun calculateScrollDistance(offset: Float, size: Float, containerSize: Float): Float =
                offset - px
        }
    }
    CompositionLocalProvider(LocalBringIntoViewSpec provides spec, content = content)
}

/**
 * Calm scrolling for detail pages: only scroll when the focused element would be off-screen.
 * (Android TV's default keeps the focused element ~30% down the screen, which pushed the
 * title of a movie page out of view as soon as the page opened.)
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun MinimalScroll(content: @Composable () -> Unit) {
    // Keep a clear margin so a row never ends exactly at the screen edge (TVs crop the edges: overscan).
    val density = LocalDensity.current
    val top = with(density) { 48.dp.toPx() }
    val bottom = with(density) { 96.dp.toPx() }
    val spec = remember(top, bottom) {
        object : BringIntoViewSpec {
            override fun calculateScrollDistance(offset: Float, size: Float, containerSize: Float): Float {
                val free = containerSize - top - bottom
                return when {
                    offset >= top && offset + size <= containerSize - bottom -> 0f // comfortably visible
                    size > free || offset < top -> offset - top                    // too tall / above: align near top
                    else -> offset + size - (containerSize - bottom)               // below: lift above the margin
                }
            }
        }
    }
    CompositionLocalProvider(LocalBringIntoViewSpec provides spec, content = content)
}

/**
 * A text field normally swallows ▲/▼, so the remote could not leave it (e.g. reach "Save & test").
 * With this, ▲/▼ move to the element above/below like everywhere else.
 */
@Composable
fun Modifier.dpadLeaves(): Modifier {
    val focusManager = androidx.compose.ui.platform.LocalFocusManager.current
    return this.onPreviewKeyEvent { e ->
        if (e.type != androidx.compose.ui.input.key.KeyEventType.KeyDown) return@onPreviewKeyEvent false
        when (e.key) {
            androidx.compose.ui.input.key.Key.DirectionDown ->
                focusManager.moveFocus(androidx.compose.ui.focus.FocusDirection.Down)
            androidx.compose.ui.input.key.Key.DirectionUp ->
                focusManager.moveFocus(androidx.compose.ui.focus.FocusDirection.Up)
            else -> false
        }
    }
}

/** The name, the same on every device: "stream" in light text, "inc" in the accent blue, all lowercase. */
@Composable
fun Wordmark(fontSize: androidx.compose.ui.unit.TextUnit, modifier: Modifier = Modifier) {
    Text(androidx.compose.ui.text.buildAnnotatedString {
        withStyle(androidx.compose.ui.text.SpanStyle(color = TextHi)) { append("stream") }
        withStyle(androidx.compose.ui.text.SpanStyle(color = Accent)) { append("inc") }
    }, fontSize = fontSize, fontWeight = androidx.compose.ui.text.font.FontWeight.Bold, modifier = modifier)
}

package com.streaminc.tv.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.tv.material3.Border
import androidx.tv.material3.Button
import androidx.tv.material3.ButtonDefaults
import androidx.tv.material3.ListItemDefaults
import androidx.tv.material3.LocalContentColor
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.darkColorScheme

// ---------------------------------------------------------------- palette (navy, low-glare)

val Navy950 = Color(0xFF060C1C)
val Navy900 = Color(0xFF0A1530)
val Navy850 = Color(0xFF0E1B3C)
val Navy800 = Color(0xFF13234B)
val Navy700 = Color(0xFF1B2F5F)
val Navy600 = Color(0xFF26407A)
val Navy500 = Color(0xFF34558F)

/** Soft periwinkle blue: the single highlight colour (focus, primary actions, progress). */
val Accent = Color(0xFF8DB4FF)
val AccentDeep = Color(0xFF5A86E6)
val Gold = Color(0xFFF2C879)      // ratings, warnings
val SoftRed = Color(0xFFFF9C9C)   // errors
val TextHi = Color(0xFFE9EEF9)    // main text (off-white, less harsh than pure white)
val TextBody = Color(0xFFC6D0E6)  // paragraphs
val Muted = Color(0xFF8E9CC0)     // secondary text
val Bg = Navy900

@Composable
fun StreamincTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Accent,
            onPrimary = Navy950,
            primaryContainer = Navy600,
            onPrimaryContainer = TextHi,
            secondary = Navy500,
            onSecondary = TextHi,
            background = Navy900,
            onBackground = TextHi,
            surface = Navy800,
            onSurface = TextHi,
            surfaceVariant = Navy700,
            onSurfaceVariant = Muted,
            inverseSurface = Navy600,
            inverseOnSurface = TextHi,
            border = Navy600,
            borderVariant = Navy700,
            error = SoftRed,
        ),
    ) {
        // Default text colour for everything (otherwise text outside a Surface is black).
        CompositionLocalProvider(LocalContentColor provides TextHi, content = content)
    }
}

/** Navy gradient with a soft glow in the top-left corner: used behind every screen. */
@Composable
fun AppBackground(modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    Box(
        modifier
            .fillMaxSize()
            .background(Brush.verticalGradient(listOf(Navy850, Navy900, Navy950)))
            .background(
                Brush.radialGradient(
                    colors = listOf(Navy500.copy(alpha = 0.35f), Color.Transparent),
                    center = Offset(250f, 0f),
                    radius = 1300f,
                )
            ),
        content = content,
    )
}

// ---------------------------------------------------------------- buttons

private val ButtonShape = RoundedCornerShape(12.dp)
private val ButtonPadding = PaddingValues(horizontal = 22.dp, vertical = 10.dp)

/** Main action (Play…): blue, turns brighter when focused. */
@Composable
fun PrimaryButton(onClick: () -> Unit, modifier: Modifier = Modifier, content: @Composable RowScope.() -> Unit) {
    Button(
        onClick = onClick,
        modifier = modifier,
        shape = ButtonDefaults.shape(ButtonShape),
        contentPadding = ButtonPadding,
        colors = ButtonDefaults.colors(
            containerColor = AccentDeep,
            contentColor = Color.White,
            focusedContainerColor = Accent,
            focusedContentColor = Navy950,
            pressedContainerColor = Accent,
            pressedContentColor = Navy950,
        ),
        scale = ButtonDefaults.scale(focusedScale = 1.06f),
        content = content,
    )
}

/** Secondary action: translucent navy, highlighted with a blue fill when focused. */
@Composable
fun SecondaryButton(onClick: () -> Unit, modifier: Modifier = Modifier, content: @Composable RowScope.() -> Unit) {
    Button(
        onClick = onClick,
        modifier = modifier,
        shape = ButtonDefaults.shape(ButtonShape),
        contentPadding = ButtonPadding,
        colors = ButtonDefaults.colors(
            containerColor = Navy700.copy(alpha = 0.7f),
            contentColor = TextBody,
            focusedContainerColor = Accent,
            focusedContentColor = Navy950,
            pressedContainerColor = Accent,
            pressedContentColor = Navy950,
        ),
        border = ButtonDefaults.border(
            border = Border(BorderStroke(1.dp, Navy600), shape = ButtonShape),
            focusedBorder = Border(BorderStroke(2.dp, Accent), shape = ButtonShape),
        ),
        scale = ButtonDefaults.scale(focusedScale = 1.06f),
        content = content,
    )
}

/** Tab / season chip. The selected one stays tinted even without focus. */
@Composable
fun TabButton(
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    content: @Composable RowScope.() -> Unit,
) {
    Button(
        onClick = onClick,
        modifier = modifier,
        shape = ButtonDefaults.shape(RoundedCornerShape(50)),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 8.dp),
        colors = ButtonDefaults.colors(
            containerColor = if (selected) Navy600 else Color.Transparent,
            contentColor = if (selected) TextHi else Muted,
            focusedContainerColor = Accent,
            focusedContentColor = Navy950,
            pressedContainerColor = Accent,
            pressedContentColor = Navy950,
        ),
        scale = ButtonDefaults.scale(focusedScale = 1.05f),
        content = content,
    )
}

/** Rows in lists (episodes, streams, downloads): calm until focused. */
@Composable
fun listItemColors() = ListItemDefaults.colors(
    containerColor = Navy800.copy(alpha = 0.55f),
    contentColor = TextHi,
    focusedContainerColor = Navy600,
    focusedContentColor = Color.White,
    pressedContainerColor = Navy500,
    pressedContentColor = Color.White,
    selectedContainerColor = Navy700,
    selectedContentColor = TextHi,
)

@Composable
fun listItemBorder() = ListItemDefaults.border(
    focusedBorder = Border(BorderStroke(2.dp, Accent), shape = RoundedCornerShape(10.dp)),
)

val ListShape = RoundedCornerShape(10.dp)

@Composable
fun textFieldColors() = androidx.compose.material3.OutlinedTextFieldDefaults.colors(
    focusedTextColor = Color.White,
    unfocusedTextColor = TextHi,
    focusedContainerColor = Navy800,
    unfocusedContainerColor = Navy800.copy(alpha = 0.6f),
    focusedBorderColor = Accent,
    unfocusedBorderColor = Navy600,
    cursorColor = Accent,
    focusedPlaceholderColor = Muted,
    unfocusedPlaceholderColor = Muted,
    focusedLabelColor = Accent,
    unfocusedLabelColor = Muted,
)

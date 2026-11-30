package com.streaminc.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Card
import androidx.tv.material3.CardDefaults
import androidx.tv.material3.Text
import com.streaminc.tv.data.Profile
import com.streaminc.tv.data.ProfileColors
import kotlinx.coroutines.launch

// Profiles on the TV: "Who's watching?" with the remote, a PIN pad (also the remote's number keys) and managing them.

private fun profileColor(c: Int) = Color(ProfileColors[((c % 8) + 8) % 8])

@Composable
fun ProfileAvatar(p: Profile, size: Int) {
    Box(Modifier.size(size.dp).clip(CircleShape).background(profileColor(p.color)), contentAlignment = Alignment.Center) {
        Text(p.name.take(1).uppercase(), color = Color.White, fontSize = (size / 2.4).sp, fontWeight = FontWeight.Bold)
    }
}

/** A PIN pad for the remote: arrows + OK on the digits, or the remote's number keys. [check] returns an error or null. */
@Composable
fun PinPad(title: String, onDismiss: () -> Unit, check: suspend (String) -> String?) {
    var pin by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val first = remember { FocusRequester() }
    fun submit() { if (pin.length >= 4) scope.launch { error = check(pin); if (error != null) pin = "" } }
    androidx.activity.compose.BackHandler(onBack = onDismiss)
    Box(Modifier.fillMaxSize().background(Navy950.copy(alpha = 0.85f)).onPreviewKeyEvent { e ->
        if (e.type != KeyEventType.KeyDown) return@onPreviewKeyEvent false
        val digit = when (e.key) {
            Key.Zero, Key.NumPad0 -> 0; Key.One, Key.NumPad1 -> 1; Key.Two, Key.NumPad2 -> 2; Key.Three, Key.NumPad3 -> 3
            Key.Four, Key.NumPad4 -> 4; Key.Five, Key.NumPad5 -> 5; Key.Six, Key.NumPad6 -> 6; Key.Seven, Key.NumPad7 -> 7
            Key.Eight, Key.NumPad8 -> 8; Key.Nine, Key.NumPad9 -> 9; else -> null
        }
        if (digit != null) { if (pin.length < 8) pin += digit; true } else false
    }, contentAlignment = Alignment.Center) {
        Column(Modifier.background(Navy800, RoundedCornerShape(20.dp)).padding(32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(title, fontSize = 24.sp, color = TextHi, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(10.dp))
            Text(if (pin.isEmpty()) "–  –  –  –" else "●".repeat(pin.length).toList().joinToString("  "), fontSize = 28.sp, color = Accent)
            error?.let { Text(it, color = SoftRed, fontSize = 14.sp) }
            Spacer(Modifier.height(16.dp))
            listOf(listOf("1", "2", "3"), listOf("4", "5", "6"), listOf("7", "8", "9"), listOf("⌫", "0", "OK")).forEachIndexed { r, row ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(vertical = 5.dp)) {
                    row.forEachIndexed { c, k ->
                        val mod = Modifier.width(76.dp).let { if (r == 0 && c == 0) it.focusRequester(first) else it }
                        SecondaryButton(onClick = {
                            when (k) {
                                "⌫" -> pin = pin.dropLast(1)
                                "OK" -> submit()
                                else -> if (pin.length < 8) pin += k
                            }
                        }, modifier = mod) { Text(k, fontSize = 20.sp) }
                    }
                }
            }
        }
    }
    InitialFocus(first)
}

/** "Who's watching?": the remote moves between profiles, OK picks one (leaving a Kids profile asks for the PIN). */
@Composable
fun WhoIsWatching(app: AppState) {
    val list = app.profiles ?: return
    val scope = rememberCoroutineScope()
    var askPinFor by remember { mutableStateOf<Profile?>(null) }
    val inKids = app.prefs.profileKids
    val first = remember { FocusRequester() }
    Box(Modifier.fillMaxSize().background(Navy950), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Wordmark(34.sp)
            Spacer(Modifier.height(20.dp))
            Text("Who's watching?", fontSize = 34.sp, color = TextHi, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(36.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(28.dp)) {
                val current = app.prefs.profileId.ifBlank { "main" }
                list.profiles.forEach { p ->
                    Card(onClick = { if (inKids && !p.kids && list.pinSet) askPinFor = p else scope.launch { app.switchProfile(p) } },
                        modifier = Modifier.width(150.dp).let { if (p.id == current) it.focusRequester(first) else it },
                        colors = CardDefaults.colors(containerColor = Color.Transparent),
                        scale = CardDefaults.scale(focusedScale = 1.1f)) {
                        Column(Modifier.fillMaxWidth().padding(10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                            ProfileAvatar(p, 110)
                            Spacer(Modifier.height(10.dp))
                            Text(p.name, fontSize = 18.sp, color = TextHi, maxLines = 1)
                            Text(if (p.kids) "Kids" else " ", color = Accent, fontSize = 13.sp)
                        }
                    }
                }
            }
            Spacer(Modifier.height(30.dp))
            if (!inKids) SecondaryButton(onClick = { app.manageProfiles() }) { Text("Manage profiles") }
        }
    }
    InitialFocus(first)
    askPinFor?.let { target ->
        PinPad("PIN to switch to ${target.name}", onDismiss = { askPinFor = null }) { pin ->
            runCatching { app.api.unlockProfiles(pin) }.fold(
                onSuccess = { askPinFor = null; app.switchProfile(target); null },
                onFailure = { it.message ?: "Wrong PIN" })
        }
    }
}

/** Settings: the profile in use, Switch, and (not in a Kids profile) Manage. */
@Composable
fun ProfileSettings(app: AppState) {
    androidx.compose.runtime.LaunchedEffect(Unit) { app.loadProfiles() }   // changes made on other devices
    Spacer(Modifier.height(24.dp))
    Text("Profile", style = androidx.tv.material3.MaterialTheme.typography.titleLarge, color = TextHi)
    Spacer(Modifier.height(8.dp))
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        app.profiles?.current?.let { ProfileAvatar(it, 40) }
        Text(app.prefs.profileName.ifBlank { app.profiles?.current?.name ?: "" } + if (app.prefs.profileKids) " · Kids" else "", color = TextHi)
        SecondaryButton(onClick = { app.chooseProfile() }) { Text("Switch profile") }
        if (!app.prefs.profileKids) SecondaryButton(onClick = { app.manageProfiles() }) { Text("Manage profiles") }
    }
}

/** Manage profiles on the TV: add (name + Kids), Kids on/off, remove (hidden; history kept), and the PIN. */
@Composable
fun ManageProfilesScreen(app: AppState) {
    val scope = rememberCoroutineScope()
    var pin by remember { mutableStateOf<String?>(null) }
    var askPin by remember { mutableStateOf(app.profiles?.pinSet == true) }
    var newPin by remember { mutableStateOf<String?>(null) }   // first entry of a new PIN, waiting for "again"
    var settingPin by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf<String?>(null) }
    var name by remember { mutableStateOf("") }
    var kids by remember { mutableStateOf(false) }
    val first = remember { FocusRequester() }
    fun run(block: suspend () -> Unit) = scope.launch {
        note = try { block(); app.loadProfiles(); null } catch (e: Exception) { e.message }
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 64.dp, vertical = 36.dp)) {
        Text("Profiles", fontSize = 30.sp, color = TextHi, fontWeight = FontWeight.Bold)
        Text("Each profile has its own Watched and Continue watching. Kids profiles see family titles only and can't " +
            "download. The PIN is asked to leave a Kids profile and to change profiles.", color = Muted, fontSize = 14.sp)
        note?.let { Text(it, color = SoftRed, fontSize = 14.sp) }
        Spacer(Modifier.height(16.dp))
        app.profiles?.profiles.orEmpty().forEachIndexed { i, p ->
            Row(Modifier.padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                ProfileAvatar(p, 44)
                Text(p.name, color = TextHi, fontSize = 18.sp, modifier = Modifier.width(220.dp))
                TabButton(selected = p.kids, onClick = {
                    run { app.api.updateProfile(p.id, mapOf("kids" to kotlinx.serialization.json.JsonPrimitive(!p.kids)), pin) }
                }, modifier = if (i == 0) Modifier.focusRequester(first) else Modifier) { Text(if (p.kids) "✓ Kids" else "Kids: off") }
                if (p.id != "main") SecondaryButton(onClick = {
                    run { app.api.updateProfile(p.id, mapOf("hidden" to kotlinx.serialization.json.JsonPrimitive(true)), pin) }
                }) { Text("Remove (history kept)") }
            }
        }
        Spacer(Modifier.height(20.dp))
        Text("Add a profile", color = TextHi, fontSize = 18.sp)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            androidx.compose.material3.OutlinedTextField(name, { name = it.take(30) }, singleLine = true,
                placeholder = { androidx.compose.material3.Text("Name") }, colors = textFieldColors(), modifier = Modifier.width(300.dp).dpadLeaves())
            TabButton(selected = kids, onClick = { kids = !kids }) { Text(if (kids) "✓ Kids" else "Kids: off") }
            PrimaryButton(onClick = {
                if (name.isNotBlank()) { val n = name.trim(); val k = kids; name = ""; kids = false
                    run { app.api.addProfile(n, k, (app.profiles?.profiles?.size ?: 0) % 8, pin) } }
            }) { Text("＋ Add") }
        }
        Spacer(Modifier.height(20.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            SecondaryButton(onClick = { settingPin = true; newPin = null }) { Text(if (app.profiles?.pinSet == true) "Change PIN" else "Set a PIN") }
            if (app.profiles?.pinSet == true) SecondaryButton(onClick = { run { app.api.setPin(pin, null); pin = null } }) { Text("Remove the PIN") }
            SecondaryButton(onClick = { app.closeManageProfiles() }) { Text("Done") }
        }
    }
    InitialFocus(first)
    if (askPin) PinPad("Enter the PIN", onDismiss = { askPin = false; app.closeManageProfiles() }) { entered ->
        runCatching { app.api.unlockProfiles(entered) }.fold(onSuccess = { pin = entered; askPin = false; null }, onFailure = { it.message ?: "Wrong PIN" })
    }
    if (settingPin) PinPad(if (newPin == null) "New PIN (4–8 digits)" else "The new PIN again", onDismiss = { settingPin = false }) { entered ->
        val firstEntry = newPin
        when {
            firstEntry == null -> { newPin = entered; "Now once more" }
            firstEntry != entered -> { newPin = null; "They didn't match: start again" }
            else -> {
                settingPin = false
                run { app.api.setPin(pin, entered); pin = entered }
                null
            }
        }
    }
}

package com.streaminc.desktop

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.streaminc.tv.data.Profile
import com.streaminc.tv.data.ProfileColors
import kotlinx.coroutines.launch

// Profiles: "Who's watching?", switching (the PIN to leave a Kids profile) and managing them.

fun profileColor(c: Int) = Color(ProfileColors[((c % 8) + 8) % 8])

@Composable
fun ProfileAvatar(p: Profile, size: Int) {
    Box(Modifier.size(size.dp).clip(CircleShape).background(profileColor(p.color)), contentAlignment = Alignment.Center) {
        Text(p.name.take(1).uppercase(), color = Color.White, fontSize = (size / 2.4).sp, fontWeight = FontWeight.Bold)
    }
}

/** Asks for the PIN; [check] returns an error message, or null when it was right (the dialog then closes). */
@Composable
fun PinDialog(title: String, onDismiss: () -> Unit, check: suspend (String) -> String?) {
    var pin by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    AlertDialog(onDismissRequest = onDismiss, title = { Text(title) },
        text = {
            Column {
                OutlinedTextField(pin, { if (it.length <= 8 && it.all(Char::isDigit)) pin = it }, label = { Text("PIN") }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
                error?.let { Text(it, color = SoftRed, fontSize = 13.sp, modifier = Modifier.padding(top = 6.dp)) }
            }
        },
        confirmButton = {
            Button(enabled = pin.length >= 4 && !busy, onClick = {
                busy = true
                scope.launch { error = check(pin); busy = false }
            }) { Text("OK") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

/** "Who's watching?": tap a profile (leaving a Kids profile asks for the PIN). */
@Composable
fun WhoIsWatching(app: DesktopState) {
    val list = app.profiles ?: return
    val scope = rememberCoroutineScope()
    var askPinFor by remember { mutableStateOf<Profile?>(null) }
    val inKids = app.prefs.profileKids
    Column(Modifier.fillMaxSize().background(Navy900).padding(24.dp), verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally) {
        Wordmark(28.sp)
        Spacer(Modifier.height(18.dp))
        Text("Who's watching?", fontSize = 26.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(28.dp))
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(22.dp)) {
            list.profiles.forEach { p ->
                Column(Modifier.width(110.dp).clickable {
                    if (inKids && !p.kids && list.pinSet) askPinFor = p else scope.launch { app.switchProfile(p) }
                }, horizontalAlignment = Alignment.CenterHorizontally) {
                    ProfileAvatar(p, 92)
                    Spacer(Modifier.height(8.dp))
                    Text(p.name, fontSize = 15.sp, textAlign = TextAlign.Center, maxLines = 1)
                    if (p.kids) Text("Kids", color = Accent, fontSize = 12.sp)
                    if (p.id == (app.prefs.profileId.ifBlank { "main" })) Text("● now", color = Muted, fontSize = 11.sp)
                }
            }
        }
        Spacer(Modifier.height(28.dp))
        if (!inKids) OutlinedButton(onClick = { app.manageProfiles() }) { Text("Manage profiles") }
    }
    askPinFor?.let { target ->
        PinDialog("PIN to switch to ${target.name}", onDismiss = { askPinFor = null }) { pin ->
            runCatching { app.api.unlockProfiles(pin) }.fold(
                onSuccess = { askPinFor = null; app.switchProfile(target); null },
                onFailure = { it.message ?: "Wrong PIN" })
        }
    }
}

/** Add, rename, Kids on/off, colour, remove (hidden: its history stays), and the PIN. Not from a Kids profile. */
@Composable
fun ManageProfilesScreen(app: DesktopState) {
    val list = app.profiles
    val scope = rememberCoroutineScope()
    var pin by remember { mutableStateOf<String?>(null) }          // the PIN, once entered on this screen
    var askPin by remember { mutableStateOf(list?.pinSet == true) }
    var note by remember { mutableStateOf<String?>(null) }
    var editing by remember { mutableStateOf<Profile?>(null) }
    var adding by remember { mutableStateOf(false) }
    var pinDialog by remember { mutableStateOf(false) }
    fun run(block: suspend () -> Unit) = scope.launch {
        note = try { block(); app.loadProfiles(); null } catch (e: Exception) { e.message }
    }
    LazyColumn(Modifier.fillMaxSize().background(Navy900).padding(20.dp).widthIn(max = 700.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("‹", fontSize = 30.sp, modifier = Modifier.clickable { app.closeManageProfiles() }.padding(end = 14.dp))
                Text("Profiles", fontSize = 24.sp, fontWeight = FontWeight.Bold)
            }
            Text("Each profile has its own Watched and Continue watching. Kids profiles see family titles only and can't " +
                "download. The PIN is asked to leave a Kids profile and to change profiles.", color = Muted, fontSize = 13.sp)
            note?.let { Text(it, color = SoftRed, fontSize = 13.sp, modifier = Modifier.padding(top = 8.dp)) }
            Spacer(Modifier.height(12.dp))
        }
        items(list?.profiles.orEmpty(), key = { it.id }) { p ->
            Row(Modifier.fillMaxWidth().clickable { editing = p }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                ProfileAvatar(p, 48)
                Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f)) {
                    Text(p.name, fontSize = 16.sp)
                    Text(if (p.kids) "Kids" else "Standard", color = Muted, fontSize = 12.sp)
                }
                Text("Edit", color = Accent)
            }
        }
        item {
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(onClick = { adding = true }) { Text("＋ Add profile") }
                OutlinedButton(onClick = { pinDialog = true }) { Text(if (list?.pinSet == true) "Change PIN" else "Set a PIN") }
            }
        }
    }
    if (askPin) PinDialog("Enter the PIN", onDismiss = { askPin = false; app.closeManageProfiles() }) { entered ->
        runCatching { app.api.unlockProfiles(entered) }.fold(onSuccess = { pin = entered; askPin = false; null }, onFailure = { it.message ?: "Wrong PIN" })
    }
    if (adding || editing != null) ProfileEditor(editing, onDismiss = { adding = false; editing = null },
        onSave = { name, kids, color ->
            val e = editing
            adding = false; editing = null
            run {
                if (e == null) app.api.addProfile(name, kids, color, pin)
                else app.api.updateProfile(e.id, mapOf("name" to kotlinx.serialization.json.JsonPrimitive(name),
                    "kids" to kotlinx.serialization.json.JsonPrimitive(kids), "color" to kotlinx.serialization.json.JsonPrimitive(color)), pin)
            }
        },
        onRemove = editing?.takeIf { it.id != "main" }?.let { e -> {
            editing = null
            run { app.api.updateProfile(e.id, mapOf("hidden" to kotlinx.serialization.json.JsonPrimitive(true)), pin) }
        } })
    if (pinDialog) NewPinDialog(hasPin = list?.pinSet == true, onDismiss = { pinDialog = false }) { newPin ->
        pinDialog = false
        run { app.api.setPin(pin, newPin); pin = newPin }
    }
}

@Composable
private fun ProfileEditor(p: Profile?, onDismiss: () -> Unit, onSave: (String, Boolean, Int) -> Unit, onRemove: (() -> Unit)?) {
    var name by remember { mutableStateOf(p?.name.orEmpty()) }
    var kids by remember { mutableStateOf(p?.kids ?: false) }
    var color by remember { mutableStateOf(p?.color ?: 1) }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(if (p == null) "New profile" else "Edit ${p.name}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(name, { name = it.take(30) }, label = { Text("Name") }, singleLine = true)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Switch(checked = kids, onCheckedChange = { kids = it })
                    Spacer(Modifier.width(10.dp))
                    Text("Kids profile (family titles only, no downloads)", fontSize = 13.sp)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    (0 until 8).forEach { c ->
                        Box(Modifier.size(28.dp).clip(CircleShape).background(profileColor(c)).clickable { color = c },
                            contentAlignment = Alignment.Center) { if (c == color) Text("✓", color = Color.White, fontSize = 14.sp) }
                    }
                }
                onRemove?.let { TextButton(onClick = it) { Text("Remove this profile (its history is kept)", color = SoftRed) } }
            }
        },
        confirmButton = { Button(enabled = name.isNotBlank(), onClick = { onSave(name.trim(), kids, color) }) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

@Composable
private fun NewPinDialog(hasPin: Boolean, onDismiss: () -> Unit, onSet: (String?) -> Unit) {
    var a by remember { mutableStateOf("") }
    var b by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(if (hasPin) "Change PIN" else "Set a PIN") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("4 to 8 digits. Asked to leave a Kids profile and to change profiles.", color = Muted, fontSize = 13.sp)
                OutlinedTextField(a, { if (it.length <= 8 && it.all(Char::isDigit)) a = it }, label = { Text("New PIN") }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
                OutlinedTextField(b, { if (it.length <= 8 && it.all(Char::isDigit)) b = it }, label = { Text("Again") }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
                if (hasPin) TextButton(onClick = { onSet(null) }) { Text("Remove the PIN", color = SoftRed) }
            }
        },
        confirmButton = { Button(enabled = a.length >= 4 && a == b, onClick = { onSet(a) }) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

/** Settings: the profile in use, Switch, and (not in a Kids profile) Manage. */
@Composable
fun ProfileSettings(app: DesktopState) {
    androidx.compose.runtime.LaunchedEffect(Unit) { app.loadProfiles() }   // changes made on other devices
    val name = app.prefs.profileName.ifBlank { app.profiles?.current?.name ?: "" }
    Spacer(Modifier.height(16.dp))
    Text("Profile", fontWeight = FontWeight.SemiBold)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        app.profiles?.current?.let { ProfileAvatar(it, 36) }
        Text(name + if (app.prefs.profileKids) " · Kids" else "", modifier = Modifier.weight(1f, fill = false))
        OutlinedButton(onClick = { app.chooseProfile() }) { Text("Switch") }
        if (!app.prefs.profileKids) OutlinedButton(onClick = { app.manageProfiles() }) { Text("Manage") }
    }
}


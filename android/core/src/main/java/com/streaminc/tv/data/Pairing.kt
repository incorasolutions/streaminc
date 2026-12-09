package com.streaminc.tv.data

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** Result of [Pairing.connect]: state "on" / "plain" / "old" (bridge too old), route "home" / "away". */
data class SecureResult(val state: String, val route: String = "", val error: String? = null)

/** Optional add-ons and the account, from the bridge's /api/health (same for every app). */
data class Features(
    val liveTv: Boolean = false,
    val music: Boolean = false,
    val musicRequests: Boolean = false,
    val requests: Boolean = true,
    /** Watch & burn (Prowlarr2 on the bridge). */
    val burn: Boolean = false,
    val who: WhoAmI? = null,
)

/**
 * Secure connection, shared by the TV and phone apps:
 * pair once (the bridge signs a certificate for a key made on this device), then use the secure port at home
 * or through the public name when away (whichever worked last first). Falls back to the plain address at home.
 */
object Pairing {
    suspend fun connect(api: Api, prefs: Prefs, deviceName: String, again: Boolean = true): SecureResult {
        if (Secure.load(prefs) == null) {
            prefs.secureOn = false
            prefs.activeHost = null; prefs.activePort = 0
            Api.useIdentity(null) { api.bridgeHost }
            val h = runCatching { api.health() }.getOrNull()
                ?: return SecureResult("plain", error = "The bridge didn't answer. Pair this device once at home.")
            val sec = h["secure"] as? JsonObject ?: return SecureResult("old")
            if ((sec["running"] as? JsonPrimitive)?.content != "true") {
                return SecureResult("plain", error = "The bridge's secure port isn't running.")
            }
            val (priv, pub) = Secure.newKeyPair()
            val e = try { api.enroll(pub, deviceName) } catch (x: Exception) {
                return SecureResult("plain", error = "Pairing failed: ${x.message}")
            }
            prefs.deviceKey = priv; prefs.deviceCert = e.cert; prefs.bridgeCa = e.ca; prefs.securePort = e.port
            learnRemote(prefs, h)
        }
        val id = Secure.load(prefs) ?: return SecureResult("plain", error = "Pairing data unreadable: pair again.")
        Api.useIdentity(id) { api.bridgeHost }
        // At home: the bridge's address; away: the public name (remote access). Last working one first.
        val home = api.homeHost?.let { Triple("home", it, prefs.securePort) }
        val away = prefs.remoteHost.takeIf { it.isNotBlank() }?.let {
            Triple("away", it, if (prefs.remotePort > 0) prefs.remotePort else prefs.securePort)
        }
        val routes = listOfNotNull(home, away).sortedBy { if (it.first == prefs.lastRoute) 0 else 1 }
        var lastError: String? = null
        for ((name, host, port) in routes) {
            prefs.activeHost = host; prefs.activePort = port; prefs.secureOn = true
            val ok = runCatching { api.health(timeoutSec = 6) }
            if (ok.isSuccess) {
                prefs.lastRoute = name
                ok.getOrNull()?.let { learnRemote(prefs, it) }
                return SecureResult("on", name)
            }
            lastError = "$host:$port didn't answer (${ok.exceptionOrNull()?.message})"
        }
        prefs.secureOn = false; prefs.activeHost = null; prefs.activePort = 0
        // The bridge's secure port may have moved (its Control): ask on the plain address at home, then try again.
        if (again && home != null) {
            Api.useIdentity(null) { api.bridgeHost }
            val h = runCatching { api.health(timeoutSec = 6) }.getOrNull()
            if (h != null && learnRemote(prefs, h)) return connect(api, prefs, deviceName, again = false)
            Api.useIdentity(id) { api.bridgeHost }
        }
        return SecureResult("plain", error = if (away == null) "Secure port didn't answer: $lastError"
            else "Couldn't reach your bridge at home or at ${away.second}: $lastError")
    }

    /** Remember the public name the bridge advertises (set up on its setup page), for when you're away. */
    fun learnRemote(prefs: Prefs, h: JsonObject): Boolean {
        val sec = h["secure"] as? JsonObject
        // The secure port at home, as the bridge says now (it can change on the bridge: Control → Ports).
        val home = (sec?.get("port") as? JsonPrimitive)?.content?.toIntOrNull() ?: 0
        val moved = prefs.deviceCert.isNotBlank() && home > 0 && home != prefs.securePort
        if (moved) prefs.securePort = home
        val r = sec?.get("remote") as? JsonObject
        val host = (r?.get("host") as? JsonPrimitive)?.content.orEmpty()
        val port = (r?.get("port") as? JsonPrimitive)?.content?.toIntOrNull() ?: 0
        if (host != prefs.remoteHost) prefs.remoteHost = host
        if (port != prefs.remotePort) prefs.remotePort = port
        // The household's preferred audio language (bridge setup page, e.g. "ru" for Russian dubbed).
        val audio = ((h["features"] as? JsonObject)?.get("audioLanguage") as? JsonPrimitive)?.content.orEmpty()
        if (audio != prefs.householdAudio) prefs.householdAudio = audio
        // Streaming quality (Control): kbit/s at home / away, 0 = the original file
        val tc = h["transcode"] as? JsonObject
        prefs.transcodeHome = (tc?.get("home") as? JsonPrimitive)?.content?.toIntOrNull() ?: 0
        prefs.transcodeAway = (tc?.get("away") as? JsonPrimitive)?.content?.toIntOrNull() ?: 0
        return moved
    }

    fun features(h: JsonObject): Features {
        val f = h["features"] as? JsonObject
        fun flag(k: String) = (f?.get(k) as? JsonPrimitive)?.content
        return Features(
            liveTv = flag("liveTv") == "true",
            music = flag("music") == "true",
            musicRequests = flag("musicRequests") == "true",
            requests = flag("requests") != "false",
            burn = flag("burn") == "true",
            who = (h["user"] as? JsonObject)?.let {
                runCatching { Api.json.decodeFromJsonElement(WhoAmI.serializer(), it) }.getOrNull()
            }?.takeIf { !it.owner },
        )
    }
}

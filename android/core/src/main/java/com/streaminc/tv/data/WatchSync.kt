package com.streaminc.tv.data

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.Serializable

@Serializable
data class WatchMark(val w: Boolean, val at: Long)

@Serializable
data class ProgressEntry(val p: WatchProgress? = null, val at: Long)

@Serializable
data class WatchDoc(val marks: Map<String, WatchMark> = emptyMap(), val progress: Map<String, ProgressEntry> = emptyMap())

/**
 * Watched ✓ and Continue watching, the same on the TV, the phone and Windows: every local change goes to the
 * bridge (a moment later, grouped), and [pull] brings in what other devices did. Newest change wins, per title.
 */
class WatchSync(private val api: Api, private val prefs: Prefs) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex()
    private val pendingMarks = HashMap<String, WatchMark>()
    private val pendingProgress = HashMap<String, ProgressEntry>()
    private var flushJob: Job? = null

    private fun keyOf(p: WatchProgress) = prefs.key(p.target)

    fun install() {
        prefs.onWatchedChange = { keys, w ->
            val at = System.currentTimeMillis()
            val times = prefs.markTimes()
            synchronized(pendingMarks) { keys.forEach { pendingMarks[it] = WatchMark(w, at); times[it] = at } }
            prefs.saveMarkTimes(times)
            schedule()
        }
        prefs.onProgressChange = { old, new ->
            val now = System.currentTimeMillis()
            val newByKey = new.associateBy(::keyOf)
            synchronized(pendingMarks) {
                for (p in new) {
                    val before = old.firstOrNull { keyOf(it) == keyOf(p) }
                    if (before != p) pendingProgress[keyOf(p)] = ProgressEntry(p, p.updatedAt)
                }
                for (p in old) if (keyOf(p) !in newByKey) pendingProgress[keyOf(p)] = ProgressEntry(null, now)
            }
            schedule()
        }
    }

    private fun schedule() {
        flushJob?.cancel()
        flushJob = scope.launch { delay(1500); runCatching { flush() } }
    }

    /** Send what changed here (kept for the next try if the bridge can't be reached). */
    /** Switch this device to another profile: send what's pending, then show that profile's history. */
    suspend fun switchProfile(profile: Profile) {
        runCatching { flush() }
        lock.withLock {
            prefs.profileId = profile.id
            prefs.profileName = profile.name
            prefs.profileKids = profile.kids
            prefs.clearWatchLocal()
            prefs.watchUploaded = true   // the new profile's history comes from the bridge, nothing to upload
        }
        runCatching { lock.withLock { apply(api.getWatch()) } }
    }

    suspend fun flush() = lock.withLock {
        val doc = synchronized(pendingMarks) {
            WatchDoc(HashMap(pendingMarks), HashMap(pendingProgress)).also { pendingMarks.clear(); pendingProgress.clear() }
        }
        if (doc.marks.isEmpty() && doc.progress.isEmpty()) return@withLock
        try { apply(api.putWatch(doc)) } catch (e: Exception) {
            synchronized(pendingMarks) { doc.marks.forEach { (k, v) -> pendingMarks.putIfAbsent(k, v) }
                doc.progress.forEach { (k, v) -> pendingProgress.putIfAbsent(k, v) } }
            throw e
        }
    }

    /** Catch up with the other devices (and, the first time, upload this device's history). */
    suspend fun pull() {
        if (!prefs.watchUploaded) {
            val times = prefs.markTimes()
            synchronized(pendingMarks) {
                prefs.watchedKeys().forEach { pendingMarks.putIfAbsent(it, WatchMark(true, times[it] ?: 1L)) }
                prefs.progressList().forEach { pendingProgress.putIfAbsent(keyOf(it), ProgressEntry(it, it.updatedAt)) }
            }
            flush()
            prefs.watchUploaded = true
        } else {
            runCatching { flush() }
        }
        lock.withLock { apply(api.getWatch()) }
    }

    /** Take the bridge's newer changes (without sending them back). */
    private fun apply(doc: WatchDoc) {
        val times = prefs.markTimes()
        var marksChanged = false
        for ((key, m) in doc.marks) {
            if (m.at > (times[key] ?: 0L)) {
                prefs.setWatchedSilently(key, m.w)
                times[key] = m.at; marksChanged = true
            }
        }
        if (marksChanged) prefs.saveMarkTimes(times)
        val local = prefs.progressList().associateBy(::keyOf).toMutableMap()
        var progressChanged = false
        for ((key, e) in doc.progress) {
            val mine = local[key]
            if (e.at > (mine?.updatedAt ?: 0L)) {
                if (e.p == null) { if (local.remove(key) != null) progressChanged = true }
                else if (e.p != mine) { local[key] = e.p; progressChanged = true }
            }
        }
        if (progressChanged) prefs.replaceProgressSilently(local.values.sortedByDescending { it.updatedAt })
    }
}

package com.streaminc.desktop

import com.streaminc.tv.data.Api
import com.streaminc.tv.data.SettingsStore
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import java.io.File
import java.util.Properties

/**
 * Settings on Windows: %APPDATA%\Streaminc\settings.properties (your user account only).
 * Holds the same things as on the TV/phone, including this PC's device key for the secure connection.
 */
class DesktopStore(private val file: File = defaultFile()) : SettingsStore {
    private val props = Properties()
    private val lock = Any()

    init {
        if (file.isFile) runCatching { file.inputStream().use { props.load(it) } }
    }

    override fun getString(key: String, def: String?): String? = synchronized(lock) { props.getProperty(key) ?: def }
    override fun getInt(key: String, def: Int) = getString(key, null)?.toIntOrNull() ?: def
    override fun getLong(key: String, def: Long) = getString(key, null)?.toLongOrNull() ?: def
    override fun getBoolean(key: String, def: Boolean) = getString(key, null)?.toBooleanStrictOrNull() ?: def
    override fun getStringSet(key: String, def: Set<String>?): Set<String>? = getString(key, null)?.let {
        runCatching { Api.json.decodeFromString(ListSerializer(String.serializer()), it).toSet() }.getOrNull()
    } ?: def

    override fun edit(): SettingsStore.Editor = object : SettingsStore.Editor {
        private val changes = LinkedHashMap<String, String?>()
        override fun putString(key: String, value: String?) = apply { changes[key] = value }
        override fun putInt(key: String, value: Int) = apply { changes[key] = value.toString() }
        override fun putLong(key: String, value: Long) = apply { changes[key] = value.toString() }
        override fun putBoolean(key: String, value: Boolean) = apply { changes[key] = value.toString() }
        override fun putStringSet(key: String, value: Set<String>?) = apply {
            changes[key] = value?.let { Api.json.encodeToString(ListSerializer(String.serializer()), it.toList()) }
        }
        override fun remove(key: String) = apply { changes[key] = null }
        override fun apply() = synchronized(lock) {
            changes.forEach { (k, v) -> if (v == null) props.remove(k) else props.setProperty(k, v) }
            save()
        }
    }

    private fun save() {
        file.parentFile?.mkdirs()
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.outputStream().use { props.store(it, "Streaminc for Windows") }
        // Only this user may read it (it holds the device key).
        tmp.setReadable(false, false); tmp.setReadable(true, true)
        tmp.setWritable(false, false); tmp.setWritable(true, true)
        if (!tmp.renameTo(file)) { file.delete(); tmp.renameTo(file) }
    }

    companion object {
        fun defaultFile(): File {
            val base = System.getenv("APPDATA")?.let { File(it, "Streaminc") } ?: File(System.getProperty("user.home"), ".streaminc")
            return File(base, "settings.properties")
        }
    }
}

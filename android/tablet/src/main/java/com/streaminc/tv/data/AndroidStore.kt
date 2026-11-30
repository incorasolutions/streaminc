package com.streaminc.tv.data

import android.content.Context
import android.content.SharedPreferences

/** Android storage for the shared [Prefs]: the app's private SharedPreferences. */
class AndroidStore(private val sp: SharedPreferences) : SettingsStore {
    override fun getString(key: String, def: String?) = sp.getString(key, def)
    override fun getInt(key: String, def: Int) = sp.getInt(key, def)
    override fun getLong(key: String, def: Long) = sp.getLong(key, def)
    override fun getBoolean(key: String, def: Boolean) = sp.getBoolean(key, def)
    override fun getStringSet(key: String, def: Set<String>?): Set<String>? = sp.getStringSet(key, def)
    override fun edit(): SettingsStore.Editor = object : SettingsStore.Editor {
        private val e = sp.edit()
        override fun putString(key: String, value: String?) = apply { e.putString(key, value) }
        override fun putInt(key: String, value: Int) = apply { e.putInt(key, value) }
        override fun putLong(key: String, value: Long) = apply { e.putLong(key, value) }
        override fun putBoolean(key: String, value: Boolean) = apply { e.putBoolean(key, value) }
        override fun putStringSet(key: String, value: Set<String>?) = apply { e.putStringSet(key, value) }
        override fun remove(key: String) = apply { e.remove(key) }
        override fun apply() = e.apply()
    }
}

/** `Prefs(context)` on Android, as before. */
fun Prefs(context: Context): Prefs {
    // Android 6 has no per-address TLS hook; 7.0+ pins the bridge's CA for its address only.
    Secure.extendedTrust = android.os.Build.VERSION.SDK_INT >= 24
    return Prefs(AndroidStore(context.getSharedPreferences("streaminc", Context.MODE_PRIVATE)))
}

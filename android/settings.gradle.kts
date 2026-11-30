pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "Streaminc"
// The Android apps need the Android SDK; on a Windows PC that only builds the Windows app it can be missing.
val hasAndroidSdk = System.getenv("ANDROID_HOME") != null || System.getenv("ANDROID_SDK_ROOT") != null ||
    file("local.properties").let { it.isFile && it.readText().contains("sdk.dir") }
if (hasAndroidSdk) include(":app")
include(":core")   // shared by the TV and phone apps: bridge client, models, settings, secure connection
if (hasAndroidSdk) include(":phone")
if (hasAndroidSdk) include(":tablet")  // Streaminc for tablets (the phone app laid out for big screens)
include(":desktop") // Streaminc for Windows (Compose for Desktop + VLC)

// streaminc for Windows and Linux: Compose for Desktop on the shared :core (same pairing and secure connection as the
// TV and phone apps). Video plays with VLC (libVLC, via vlcj): MKV, HEVC, Dolby/DTS audio, subtitles.
import org.jetbrains.compose.desktop.application.dsl.TargetFormat

plugins {
    id("org.jetbrains.kotlin.jvm")
    id("org.jetbrains.compose")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
}

val appVersion = "1.0.46"

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

// The graphics library per system, resolved like the app's runtime (Kotlin/JVM, runtime variants).
fun nativesConfig(name: String) = configurations.create(name) {
    isCanBeConsumed = false
    attributes {
        attribute(Usage.USAGE_ATTRIBUTE, objects.named(Usage.JAVA_RUNTIME))
        attribute(org.jetbrains.kotlin.gradle.plugin.KotlinPlatformType.attribute, org.jetbrains.kotlin.gradle.plugin.KotlinPlatformType.jvm)
    }
}
val windowsNatives = nativesConfig("windowsNatives")
val linuxNatives = nativesConfig("linuxNatives")

dependencies {
    implementation(project(":core"))
    implementation(compose.desktop.common)               // the same app for Windows and Linux; the graphics library per system:
    windowsNatives(compose.desktop.windows_x64)
    linuxNatives(compose.desktop.linux_x64)
    implementation(compose.material3)
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-swing:1.9.0")
    implementation("uk.co.caprica:vlcj:4.8.3")
    implementation("io.coil-kt.coil3:coil-compose:3.0.4")
    implementation("io.coil-kt.coil3:coil-network-okhttp:3.0.4")

    // Tests run here on Linux, headless.
    testImplementation(compose.desktop.linux_x64)
    testImplementation(compose.desktop.uiTestJUnit4)
    testImplementation("junit:junit:4.13.2")
    testImplementation("com.squareup.okhttp3:mockwebserver:4.12.0")
}

tasks.test { systemProperty("skiko.renderApi", "SOFTWARE") }

compose.desktop {
    application {
        mainClass = "com.streaminc.desktop.MainKt"
        nativeDistributions {
            // On a Windows PC with JDK 17+:  gradlew.bat :desktop:packageMsi  (Java included in the installer)
            targetFormats(TargetFormat.Msi, TargetFormat.Exe)
            packageName = "Streaminc"
            packageVersion = appVersion
            description = "Streaminc for Windows"
            vendor = "Streaminc"
            modules("java.naming", "jdk.httpserver", "jdk.crypto.ec")
            windows {
                menuGroup = "Streaminc"
                shortcut = true
                dirChooser = true
                perUserInstall = true
                upgradeUuid = "6f2c6a9e-2a6e-4f7a-9a1c-5b1e8d7c0f25"
            }
        }
    }
}

/** One self-contained jar (the app + its libraries + the graphics library for [natives]). */
fun fatJar(name: String, dir: String, natives: Configuration) = tasks.register<Jar>(name) {
    group = "distribution"
    archiveFileName.set("Streaminc.jar")
    destinationDirectory.set(layout.buildDirectory.dir(dir))
    manifest { attributes("Main-Class" to "com.streaminc.desktop.MainKt", "Implementation-Version" to appVersion) }
    duplicatesStrategy = DuplicatesStrategy.EXCLUDE
    from(sourceSets.main.get().output)
    dependsOn(configurations.runtimeClasspath, natives)
    from({ (configurations.runtimeClasspath.get() + natives).filter { it.name.endsWith(".jar") }.map { zipTree(it) } }) {
        exclude("META-INF/*.SF", "META-INF/*.DSA", "META-INF/*.RSA", "META-INF/*.EC", "META-INF/versions/9/module-info.class")
    }
}

/** Windows (needs Java 17+ and VLC): build/windows/Streaminc.jar */
fatJar("windowsJar", "windows", windowsNatives)
/** Linux (Zorin OS, Ubuntu, Debian…): build/linux/Streaminc.jar */
fatJar("linuxJar", "linux", linuxNatives)

/** The Linux package: build/linux/Streaminc-linux.deb (installs with Zorin's Software Install; pulls in Java and VLC). */
tasks.register<Exec>("linuxDeb") {
    group = "distribution"
    dependsOn("linuxJar")
    val jar = layout.buildDirectory.file("linux/Streaminc.jar")
    val out = layout.buildDirectory.file("linux/Streaminc-linux.deb")
    inputs.file(jar); inputs.dir("linux"); outputs.file(out)
    commandLine("bash", file("linux/build-deb.sh").path, jar.get().asFile.path, appVersion, out.get().asFile.path,
        file("windows/installer/make_icon.py").path)
}

/** The portable Windows download: build/windows/Streaminc-windows.zip (jar + launcher + read me). */
tasks.register<Zip>("windowsZip") {
    group = "distribution"
    dependsOn("windowsJar")
    archiveFileName.set("Streaminc-windows.zip")
    destinationDirectory.set(layout.buildDirectory.dir("windows"))
    from(layout.buildDirectory.file("windows/Streaminc.jar"))
    from("windows") { include("Streaminc.bat", "README.txt") }
    into("Streaminc")
}

/** The Windows installer: build/windows/Streaminc-Setup.exe (Streaminc.exe + its own Java; built on Linux with
 *  NSIS + MinGW, see windows/installer/build-installer.sh). */
tasks.register<Exec>("windowsInstaller") {
    group = "distribution"
    dependsOn("windowsJar")
    val jar = layout.buildDirectory.file("windows/Streaminc.jar")
    val out = layout.buildDirectory.file("windows/Streaminc-Setup.exe")
    inputs.file(jar); inputs.dir("windows/installer"); outputs.file(out)
    commandLine("bash", file("windows/installer/build-installer.sh").path, jar.get().asFile.path, appVersion, out.get().asFile.path)
}

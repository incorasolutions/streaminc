import QtQuick

// This box: the bridge, the profile, the audio language for this box, and unpairing.
FocusScope {
    id: page
    readonly property var languages: ["", "ro", "ru", "en", "uk", "fr", "de", "es", "it", "hu"]
    readonly property var languageNames: ({ "": "The household's (from the bridge)", ro: "Romanian", ru: "Russian", en: "English", uk: "Ukrainian", fr: "French", de: "German", es: "Spanish", it: "Italian", hu: "Hungarian" })
    property string audio: api.setting("audioLanguage")
    property string subs: api.setting("subtitleLanguages") || "en"
    property bool confirmForget: false
    property var update: null
    property bool updating: false
    Component.onCompleted: app.handle(api.checkUpdate(), function (u) { page.update = u }, function () {})
    TopBar { id: top; current: "settings"; Keys.onDownPressed: col.focusFirst() }
    Column {
        id: col
        x: Theme.edge; y: 160; spacing: 22
        function items() { var o = []; for (var i = 0; i < children.length; i++) if (children[i].visible && children[i].hasOwnProperty("clicked")) o.push(children[i]); return o }
        function focusFirst() { var it = items(); if (it.length) it[0].forceActiveFocus() }
        function move(d) { var it = items(); for (var i = 0; i < it.length; i++) if (it[i].activeFocus) { if (i + d >= 0 && i + d < it.length) { it[i + d].forceActiveFocus(); return true } else return false } return false }
        Keys.onDownPressed: (e) => { e.accepted = move(1) }
        Keys.onUpPressed: (e) => { if (!move(-1)) top.focusIt() }
        Component.onCompleted: focusFirst()

        Text { text: "Bridge: " + api.bridgeAddress + "   ·   " + ({ home: "secure, at home", away: "secure, from outside", plain: "plain, at home" }[api.route] || "not connected"); color: Theme.textBody; font.pixelSize: 28 }
        Text { text: "This box: " + api.deviceName + "   ·   streaminc " + api.version; color: Theme.muted; font.pixelSize: 26 }
        Btn { text: "Profile: " + (api.profileName || "main") + "  ·  switch"; onClicked: app.get("/api/profiles", function (p) { app.push("ProfilesPage.qml", { list: p }) }) }
        Btn {
            text: "Audio language: " + page.languageNames[page.audio] + (page.audio === "" && app.features.audioLanguage ? " (" + app.features.audioLanguage + ")" : "")
            onClicked: { page.audio = page.languages[(page.languages.indexOf(page.audio) + 1) % page.languages.length]; api.setSetting("audioLanguage", page.audio) }
        }
        Btn {
            text: "Subtitles to look for: " + page.subs
            onClicked: { var o = ["en", "ro", "ru", "en,ro", "en,ru"]; page.subs = o[(o.indexOf(page.subs) + 1) % o.length]; api.setSetting("subtitleLanguages", page.subs) }
        }
        Btn {
            visible: !!(page.update && page.update.available)
            primary: true
            text: page.updating ? "Installing… streaminc restarts by itself" : "Update to " + (page.update ? page.update.version : "")
            onClicked: if (!page.updating) { page.updating = true; app.handle(api.installUpdate(), function () {}, function (m) { page.updating = false; app.toast(m) }) }
        }
        Btn {
            property bool on: api.setting("hwdec") !== "no"
            text: "Hardware video decoding (HEVC): " + (on ? "on" : "off") + "  ·  applies after restart"
            onClicked: { api.setSetting("hwdec", on ? "no" : "auto"); on = !on }
        }
        Btn { text: "Reconnect"; onClicked: app.start() }
        Btn {
            text: page.confirmForget ? "Press OK again to unpair this box" : "Unpair this box"
            onClicked: { if (!page.confirmForget) { page.confirmForget = true; return } api.forget(); app.start() }
            onActiveFocusChanged: if (!activeFocus) page.confirmForget = false
        }
        Text { width: 1500; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 22
               text: "Unpairing only forgets the bridge on this box; nothing on the server is touched. The owner can also remove this box from the bridge's device list." }
    }
}

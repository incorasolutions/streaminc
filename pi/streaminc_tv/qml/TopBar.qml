import QtQuick

// The menu at the top: Home, Search, What to watch, Live TV and Music (when the bridge has them), Settings; the profile on the right.
FocusScope {
    id: bar
    property string current: "home"
    width: 1920; height: 120
    z: 10                                  // the box menu opens over the page below
    Keys.onRightPressed: chip.forceActiveFocus()   // → past the last button: the profile / box menu
    function focusIt() { var it = buttons.items(); for (var i = 0; i < it.length; i++) if (it[i].key === current) { it[i].forceActiveFocus(); return } buttons.focusFirst() }
    Wordmark { x: Theme.edge; anchors.verticalCenter: parent.verticalCenter; size: 44 }
    BtnRow {
        id: buttons
        anchors.centerIn: parent
        focus: true
        Btn { property string key: "home"; text: "Home"; small: true; primary: bar.current === key; onClicked: if (bar.current !== key) app.home() }
        Btn { property string key: "search"; text: "Search"; small: true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("SearchPage.qml") }
        Btn { property string key: "explore"; text: "What to watch"; small: true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("ExplorePage.qml") }
        Btn { property string key: "live"; text: "Live TV"; small: true; visible: app.features.liveTv === true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("LivePage.qml") }
        Btn { property string key: "music"; text: app.musicOn ? "♪ Music" : "Music"; small: true; visible: app.features.music === true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("MusicPage.qml") }
        Btn { property string key: "youtube"; text: "YouTube"; small: true; visible: !api.profileKids && api.setting("youtubeHidden") !== "1"; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("YouTubePage.qml") }
        Btn { property string key: "downloads"; text: "Downloads"; small: true; visible: app.canDownload && (app.features.requests === true); primary: bar.current === key; onClicked: if (bar.current !== key) app.push("DownloadsPage.qml") }
        Btn { property string key: "settings"; text: "Settings"; small: true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("SettingsPage.qml") }
    }
    // The profile on the right is a button: Switch profile, Restart streaminc, Update the system, Restart / Turn off
    // the box.
    Rectangle {
        id: chip
        anchors { right: parent.right; rightMargin: Theme.edge - 14; verticalCenter: parent.verticalCenter }
        width: chipRow.width + 28; height: 68; radius: 34
        color: activeFocus ? Theme.textHi : "transparent"
        Row {
            id: chipRow
            anchors.centerIn: parent
            spacing: 14
            Text { text: api.profileName || "Menu"; color: chip.activeFocus ? Theme.navy950 : Theme.muted; font.pixelSize: 26; anchors.verticalCenter: parent.verticalCenter }
            Rectangle {
                width: 52; height: 52; radius: 12; color: api.profileKids ? Theme.gold : Theme.accentDeep
                Text { anchors.centerIn: parent; text: api.profileName ? api.profileName.charAt(0).toUpperCase() : "☰"; color: "white"; font.pixelSize: 28; font.weight: Font.Bold }
            }
        }
        Keys.onLeftPressed: buttons.items()[buttons.items().length - 1].forceActiveFocus()
        Keys.onPressed: (e) => { if (Theme.isOk(e.key)) { bar.openPower(); e.accepted = true } }
        MouseArea { anchors.fill: parent; onClicked: bar.openPower() }
    }
    function openPower() { power.confirm = ""; power.visible = true; powerList.currentIndex = 0; powerList.forceActiveFocus() }
    function closePower() { power.visible = false; chip.forceActiveFocus() }
    Keys.onPressed: (e) => { if (Theme.isMenu(e.key) && !power.visible) { openPower(); e.accepted = true } }
    Rectangle {
        id: power
        visible: false
        z: 50
        property string confirm: ""
        readonly property var actions: [
            { key: "profile", label: "Switch profile" },
            { key: "app", label: "Restart streaminc" }
        ].concat(api.canOsUpdate ? [{ key: "osupdate", label: "Update the system" }] : [])
         .concat(api.canPower ? [{ key: "reboot", label: "Restart the box" }, { key: "poweroff", label: "Turn off the box" }] : [])
        anchors { right: parent.right; rightMargin: Theme.edge - 14; top: chip.bottom; topMargin: 10 }
        width: 560; height: powerList.contentHeight + 40; radius: 20
        color: Theme.navy850; border.color: Theme.navy600
        ListView {
            id: powerList
            anchors.fill: parent; anchors.margins: 20
            interactive: false; keyNavigationEnabled: true; spacing: 6
            model: power.actions
            delegate: Rectangle {
                property bool on: ListView.isCurrentItem && powerList.activeFocus
                width: powerList.width; height: 68; radius: 14
                color: on ? Theme.textHi : "transparent"
                Text {
                    x: 22; anchors.verticalCenter: parent.verticalCenter
                    text: power.confirm === modelData.key ? "Press OK again: " + modelData.label.toLowerCase() : modelData.label
                    color: parent.on ? Theme.navy950 : (power.confirm === modelData.key ? Theme.gold : Theme.textHi); font.pixelSize: 28
                }
            }
            onCurrentIndexChanged: power.confirm = ""
            Keys.onPressed: (e) => {
                if (Theme.isOk(e.key)) {
                    var a = power.actions[currentIndex].key
                    if (a === "profile") { bar.closePower(); app.get("/api/profiles", function (p) { app.push("ProfilesPage.qml", { list: p }) }) }
                    else if (a === "app") api.restartApp()
                    else if (a === "osupdate") { bar.closePower(); app.push("SystemUpdatePage.qml") }
                    else if (power.confirm !== a) power.confirm = a          // reboot / off: OK twice
                    else api.power(a)
                } else if (Theme.isBack(e.key) || Theme.isMenu(e.key) || e.key === Qt.Key_Left) bar.closePower()
                else if (e.key === Qt.Key_Down) { if (currentIndex < count - 1) currentIndex++ }      // ↑/↓ stay in the menu
                else if (e.key === Qt.Key_Up) { if (currentIndex > 0) currentIndex-- }
                else if (e.key === Qt.Key_Right) {}
                else return
                e.accepted = true
            }
        }
    }
}

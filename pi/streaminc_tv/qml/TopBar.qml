import QtQuick

// The menu at the top: Home, Search, Live TV (when the bridge has it), Settings; the profile on the right.
FocusScope {
    id: bar
    property string current: "home"
    width: 1920; height: 120
    function focusIt() { var it = buttons.items(); for (var i = 0; i < it.length; i++) if (it[i].key === current) { it[i].forceActiveFocus(); return } buttons.focusFirst() }
    Wordmark { x: Theme.edge; anchors.verticalCenter: parent.verticalCenter; size: 44 }
    BtnRow {
        id: buttons
        anchors.centerIn: parent
        focus: true
        Btn { property string key: "home"; text: "Home"; small: true; primary: bar.current === key; onClicked: if (bar.current !== key) app.home() }
        Btn { property string key: "search"; text: "Search"; small: true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("SearchPage.qml") }
        Btn { property string key: "live"; text: "Live TV"; small: true; visible: app.features.liveTv === true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("LivePage.qml") }
        Btn { property string key: "settings"; text: "Settings"; small: true; primary: bar.current === key; onClicked: if (bar.current !== key) app.push("SettingsPage.qml") }
    }
    Row {
        anchors { right: parent.right; rightMargin: Theme.edge; verticalCenter: parent.verticalCenter }
        spacing: 14
        Text { text: api.profileName || ""; color: Theme.muted; font.pixelSize: 26; anchors.verticalCenter: parent.verticalCenter }
        Rectangle {
            visible: api.profileName !== ""
            width: 52; height: 52; radius: 12; color: api.profileKids ? Theme.gold : Theme.accentDeep
            Text { anchors.centerIn: parent; text: (api.profileName || "?").charAt(0).toUpperCase(); color: "white"; font.pixelSize: 28; font.weight: Font.Bold }
        }
    }
}

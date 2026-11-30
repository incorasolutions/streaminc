import QtQuick

// Who's watching? Leaving a Kids profile for a grown-up one asks for the PIN (when one is set).
FocusScope {
    id: page
    property var list: ({ profiles: [] })
    property var pending: null
    function choose(p) {
        if (api.profileKids && !p.kids && list.pinSet && p.id !== api.profileId) { pending = p; pad.reset(); pad.error = ""; pad.forceActiveFocus(); return }
        use(p)
    }
    function use(p) { app.useProfile(p) }
    Column {
        anchors.centerIn: parent; spacing: 60
        visible: page.pending === null
        Text { text: "Who's watching?"; color: Theme.textHi; font.pixelSize: 56; font.weight: Font.Bold; anchors.horizontalCenter: parent.horizontalCenter }
        ListView {
            id: grid
            focus: page.pending === null
            orientation: ListView.Horizontal; spacing: 48
            width: Math.min(1700, count * 248); height: 300
            anchors.horizontalCenter: parent.horizontalCenter
            model: page.list.profiles
            currentIndex: { for (var i = 0; i < page.list.profiles.length; i++) if (page.list.profiles[i].id === api.profileId) return i; return 0 }
            delegate: Column {
                spacing: 20
                property bool on: ListView.isCurrentItem && grid.activeFocus
                Rectangle {
                    width: 200; height: 200; radius: 28
                    color: Theme.profileColors[(modelData.color || 0) % 8]
                    border.width: parent.on ? 6 : 0; border.color: Theme.textHi
                    scale: parent.on ? 1.08 : 1
                    Text { anchors.centerIn: parent; text: (modelData.name || "?").charAt(0).toUpperCase(); color: "white"; font.pixelSize: 96; font.weight: Font.Bold }
                    Text { visible: !!modelData.kids; anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter; bottomMargin: 10 } text: "Kids"; color: "white"; font.pixelSize: 24; font.weight: Font.Bold }
                    MouseArea { anchors.fill: parent; onClicked: page.choose(modelData) }
                }
                Text { text: modelData.name; color: parent.on ? Theme.textHi : Theme.muted; font.pixelSize: 30; anchors.horizontalCenter: parent.horizontalCenter }
            }
            Keys.onPressed: (e) => { if (Theme.isOk(e.key)) { page.choose(page.list.profiles[currentIndex]); e.accepted = true } }
        }
    }
    PinPad {
        id: pad
        visible: page.pending !== null
        anchors.centerIn: parent
        title: page.pending ? "PIN for " + page.pending.name : ""
        onEntered: (pin) => {
            app.send("POST", "/api/profiles/unlock", { pin: pin }, function () { var p = page.pending; page.pending = null; page.use(p) },
                     function (msg) { pad.reset(); pad.error = msg })
        }
        onCancelled: { page.pending = null; grid.forceActiveFocus() }
    }
}

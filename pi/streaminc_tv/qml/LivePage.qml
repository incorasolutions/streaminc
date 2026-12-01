import QtQuick

// Live TV: the channels with what's on now and next (Tvheadend through the bridge).
FocusScope {
    id: page
    property var channels: []
    property bool loading: true
    function load() {
        app.get("/api/live/channels", function (d) {
            loading = false; channels = d.channels || []
            var last = api.setting("liveChannel")
            for (var i = 0; i < channels.length; i++) if (channels[i].id === last) { list.currentIndex = i; break }
        }, function (m) { loading = false; app.toast(m) })
    }
    Component.onCompleted: { load(); top.focusIt() }     // the top bar keeps the remote; ↓ the channels
    Timer { interval: 60000; repeat: true; running: true; onTriggered: page.load() }
    TopBar { id: top; current: "live"; Keys.onDownPressed: list.forceActiveFocus() }
    Text { visible: !page.loading && page.channels.length === 0; anchors.centerIn: parent; text: "No channels on Tvheadend."; color: Theme.muted; font.pixelSize: 30 }
    ListView {
        id: list
        anchors { left: parent.left; right: parent.right; top: top.bottom; topMargin: 20; bottom: parent.bottom }
        leftMargin: Theme.edge; rightMargin: Theme.edge
        clip: true; spacing: 8
        model: page.channels
        highlightMoveDuration: 120
        preferredHighlightBegin: 200; preferredHighlightEnd: 700; highlightRangeMode: ListView.ApplyRange
        delegate: Rectangle {
            property bool on: ListView.isCurrentItem && list.activeFocus
            width: list.width - 2 * Theme.edge; height: 120; radius: 14
            color: on ? Theme.navy700 : Theme.navy850
            border.width: on ? 3 : 0; border.color: Theme.textHi
            Rectangle {
                id: logo; x: 16; y: 12; width: 136; height: 96; radius: 10; color: Theme.navy800
                Text { anchors.centerIn: parent; text: modelData.number || ""; color: Theme.muted; font.pixelSize: 26 }
                Image { anchors.fill: parent; anchors.margins: 8; fillMode: Image.PreserveAspectFit; asynchronous: true; source: modelData.logo ? api.asset(modelData.logo) : "" }
            }
            Column {
                anchors { left: logo.right; leftMargin: 26; right: parent.right; rightMargin: 26; verticalCenter: parent.verticalCenter }
                spacing: 6
                Text { text: (modelData.number ? modelData.number + "  " : "") + modelData.name; color: Theme.textHi; font.pixelSize: 30; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                Text { visible: !!modelData.now; text: modelData.now ? Theme.clock(modelData.now.start) + "  " + modelData.now.title : ""; color: Theme.textBody; font.pixelSize: 24; elide: Text.ElideRight; width: parent.width }
                Text { visible: !!modelData.next; text: modelData.next ? Theme.clock(modelData.next.start) + "  " + modelData.next.title : ""; color: Theme.muted; font.pixelSize: 22; elide: Text.ElideRight; width: parent.width }
            }
        }
        Keys.onPressed: (e) => { if (Theme.isOk(e.key)) { app.push("LivePlayerPage.qml", { channels: page.channels, index: currentIndex }); e.accepted = true } }
        Keys.onUpPressed: (e) => { if (currentIndex <= 0) top.focusIt(); else currentIndex-- }
    }
}

import QtQuick

// v2.0 Downloads & seeding: what's downloading now, your requests (OK opens the title) and what the server shares back.
FocusScope {
    id: page
    property var downloading: []
    property var seeding: []
    property var requests: []
    property bool loaded: false
    function load() {
        app.get("/api/activity", function (a) { page.downloading = (a && a.downloading) || []; page.seeding = (a && a.seeding) || []; page.loaded = true }, function (m) { page.loaded = true; app.toast(m) })
        if (app.on("dreq")) app.get("/api/requests", function (r) { page.requests = (r && r.requests) || [] }, function () {})
    }
    Component.onCompleted: { load(); top.focusIt() }
    Timer { interval: 5000; repeat: true; running: page.visible; onTriggered: page.load() }
    function size(b) { return b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : Math.round((b || 0) / 1e6) + " MB" }

    TopBar { id: top; current: "downloads"; Keys.onDownPressed: (reqRow.visible ? reqRow : top).forceActiveFocus() }
    Flickable {
        anchors { left: parent.left; right: parent.right; top: top.bottom; bottom: parent.bottom }
        contentHeight: col.height + 120; clip: true; interactive: false
        Column {
            id: col
            width: parent.width; spacing: 26
            Text { x: Theme.edge; text: page.downloading.length ? "Downloading now" : (page.loaded ? "Nothing downloading right now" : "Loading…"); color: Theme.textHi; font.pixelSize: 34; font.weight: Font.DemiBold }
            Repeater {
                model: page.downloading.slice(0, 8)
                Rectangle {
                    objectName: "downloadItem"
                    x: Theme.edge; width: 1920 - 2 * Theme.edge; height: 92; radius: 14; color: Theme.navy850
                    Column {
                        x: 26; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 52; spacing: 10
                        Row {
                            width: parent.width
                            Text { width: parent.width - 420; text: modelData.title || modelData.release || ""; color: Theme.textHi; font.pixelSize: 28; elide: Text.ElideRight }
                            Text { width: 420; horizontalAlignment: Text.AlignRight; color: Theme.muted; font.pixelSize: 24
                                   text: Theme.pct(modelData.progress) + (modelData.timeLeft ? "  ·  " + modelData.timeLeft + " left" : "") + (modelData.status && modelData.status !== "downloading" ? "  ·  " + modelData.status : "") }
                        }
                        Rectangle { width: parent.width; height: 8; radius: 4; color: Theme.navy700
                            Rectangle { width: parent.width * Math.min(1, modelData.progress || 0); height: 8; radius: 4; color: Theme.accent } }
                    }
                }
            }
            MediaRow {
                id: reqRow
                objectName: "requestsRow"
                visible: app.on("dreq") && page.requests.length > 0
                title: "Your requests"
                items: page.requests
                captionOf: function (it) { return it.status || "" }
                progressOf: function (it) { return it.state === "ready" ? -1 : (it.progress || 0) }
                onActivated: (item) => app.openItem(item)
                Keys.onUpPressed: top.focusIt()
            }
            Text { x: Theme.edge; visible: app.on("dstat") && page.seeding.length > 0; text: "Sharing back (seeding)"; color: Theme.textHi; font.pixelSize: 34; font.weight: Font.DemiBold }
            Repeater {
                model: app.on("dstat") ? page.seeding.slice(0, 10) : []
                Row {
                    x: Theme.edge; spacing: 30
                    Text { width: 1100; text: modelData.name || ""; color: Theme.textBody; font.pixelSize: 24; elide: Text.ElideMiddle }
                    Text { width: 160; text: page.size(modelData.size); color: Theme.muted; font.pixelSize: 24 }
                    Text { width: 160; text: "ratio " + (modelData.ratio || 0); color: Theme.muted; font.pixelSize: 24 }
                    Text { width: 200; text: modelData.uploadSpeed > 0 ? "↑ " + Math.round(modelData.uploadSpeed / 1000) + " kB/s" : ""; color: Theme.accent; font.pixelSize: 24 }
                }
            }
        }
    }
}

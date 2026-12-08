import QtQuick

// A collection (Mission: Impossible, The Lord of the Rings…): its films in order, which are on your server, and
// "Get the N missing" in one go (each is added to Radarr and searched for).
FocusScope {
    id: page
    property int collectionId: 0
    property var c: null
    property bool busy: false
    function load() {
        app.get("/api/collection/" + collectionId, function (d) {
            c = d
            if (getBtn.visible) getBtn.forceActiveFocus(); else row.forceActiveFocus()
        }, function (m) { app.toast(m) })
    }
    Component.onCompleted: load()
    Image {
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 700; fillMode: Image.PreserveAspectCrop; asynchronous: true; opacity: 0.45
        source: page.c && page.c.fanart ? api.asset(page.c.fanart) : ""
    }
    Rectangle {
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 700
        gradient: Gradient {
            GradientStop { position: 0.3; color: "transparent" }
            GradientStop { position: 1; color: Theme.navy950 }
        }
    }
    Column {
        x: Theme.edge; y: 80; width: 1300; spacing: 16
        Text { text: page.c ? page.c.title : "Loading…"; color: Theme.textHi; font.pixelSize: 60; font.weight: Font.Bold; width: parent.width; elide: Text.ElideRight }
        Text { text: page.c ? page.c.caption : ""; color: Theme.gold; font.pixelSize: 28 }
        Text { text: page.c ? page.c.overview || "" : ""; color: Theme.textBody; font.pixelSize: 25; wrapMode: Text.Wrap; width: parent.width; maximumLineCount: 4; elide: Text.ElideRight }
        Btn {
            id: getBtn
            visible: !!(page.c && page.c.missing && page.c.missing.length && app.canDownload)
            primary: true
            text: page.busy ? "Asking…" : "↓  Get the " + (page.c ? page.c.missing.length : 0) + " missing"
            onClicked: {
                if (page.busy) return
                page.busy = true
                app.send("POST", "/api/collection/" + page.collectionId + "/get", null, function (r) {
                    page.busy = false
                    app.toast(r.requested && r.requested.length ? "Getting " + r.requested.join(", ") : "Nothing to get")
                    page.load()
                }, function (m) { page.busy = false; app.toast(m) })
            }
            Keys.onDownPressed: row.forceActiveFocus()
        }
    }
    MediaRow {
        id: row
        y: 470
        title: "Films"
        items: page.c ? page.c.items || [] : []
        captionOf: function (it) { return it.caption || [it.year || "", it.hasFile ? "● on your server" : ""].filter(function (x) { return x !== "" }).join(" · ") }
        onActivated: (item) => app.openItem(item)
        Keys.onUpPressed: if (getBtn.visible) getBtn.forceActiveFocus()
    }
}

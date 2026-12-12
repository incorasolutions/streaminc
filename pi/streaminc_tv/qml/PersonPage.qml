import QtQuick

// An actor / director: photo, a few lines, and what they're known for.
FocusScope {
    id: page
    property int personId: 0
    property var p: null
    Component.onCompleted: app.get("/api/person/" + personId, function (d) { p = d; row.forceActiveFocus() })
    Row {
        x: Theme.edge; y: 90; spacing: 50
        Image { width: 300; height: 420; fillMode: Image.PreserveAspectCrop; asynchronous: true; source: page.p && page.p.photo ? api.asset(page.p.photo) : "" }
        Column {
            width: 1300; spacing: 18
            Text { text: page.p ? page.p.name || "" : "Loading…"; color: Theme.textHi; font.pixelSize: 60; font.weight: Font.Bold }
            Text { text: page.p ? [page.p.department || "", page.p.birthday || "", page.p.placeOfBirth || ""].filter(function (x) { return x }).join("   ·   ") : ""; color: Theme.gold; font.pixelSize: 26 }
            Text {     // v2.0: how many of theirs you've seen
                visible: text !== ""; color: Theme.accent; font.pixelSize: 26
                text: { if (!page.p || !app.on("pseen")) return ""
                        var n = (page.p.knownFor || []).filter(function (it) { return app.watched(it.type === "series" ? "series" : "movie", it.type === "series" ? it.tvdbId : it.tmdbId) }).length
                        return n ? "You've seen " + n + " of these" : "" }
            }
            Text { text: page.p ? page.p.biography || "" : ""; color: Theme.textBody; font.pixelSize: 25; wrapMode: Text.Wrap; width: parent.width; maximumLineCount: 8; elide: Text.ElideRight }
        }
    }
    MediaRow {
        id: row
        y: 560
        title: "Known for"
        // v2.0: what's on your server first (the rest keeps its order)
        items: { var l = page.p ? (page.p.knownFor || []).slice() : []
                 if (app.on("pown")) l = l.filter(function (it) { return it.hasFile }).concat(l.filter(function (it) { return !it.hasFile }))
                 return l }
        captionOf: function (it) { return [it.year || "", it.role || ""].filter(function (x) { return x !== "" }).join(" · ") }
        onActivated: (item) => app.openItem(item)
    }
}

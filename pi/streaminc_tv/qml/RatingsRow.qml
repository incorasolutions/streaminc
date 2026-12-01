import QtQuick

// The ratings as badges: IMDb, Rotten Tomatoes, Metacritic, Letterboxd… (the bridge's MDBList key) and TMDB.
Row {
    id: row
    property var meta: null                     // the bridge's /api/meta: ratings [{label, display}], tmdbRating, voteCount
    spacing: 14
    visible: badges().length > 0
    function badges() {
        var m = meta; if (!m) return []
        var out = (m.ratings || []).filter(function (r) { return r && r.display }).map(function (r) { return { label: r.label || r.source, value: r.display } })
        if (m.tmdbRating && !out.some(function (b) { return /tmdb/i.test(b.label) }))
            out.push({ label: "TMDB", value: Number(m.tmdbRating).toFixed(1) + (m.voteCount ? "  (" + (m.voteCount >= 1000 ? Math.round(m.voteCount / 1000) + "k" : m.voteCount) + ")" : "") })
        return out
    }
    Repeater {
        model: row.badges()
        Rectangle {
            height: 44; radius: 10; width: label.implicitWidth + value.implicitWidth + 40
            color: "#B0101A33"; border.width: 1; border.color: Theme.navy600
            Text { id: label; x: 14; anchors.verticalCenter: parent.verticalCenter; text: modelData.label; color: Theme.muted; font.pixelSize: 21 }
            Text { id: value; anchors { left: label.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
                   text: modelData.value; color: Theme.gold; font.pixelSize: 23; font.weight: Font.DemiBold }
        }
    }
}

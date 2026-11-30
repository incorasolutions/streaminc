import QtQuick

// One review, all of it (↑/↓ scroll, Back closes).
FocusScope {
    id: page
    property var review: ({})
    property string title: ""
    focus: true
    Flickable {
        id: f
        x: Theme.edge; y: 70; width: 1920 - 2 * Theme.edge; height: 1080 - 140
        contentHeight: col.height; clip: true; interactive: false
        Behavior on contentY { NumberAnimation { duration: 150 } }
        Column {
            id: col; width: parent.width; spacing: 18
            Text { text: "Review · " + page.title; color: Theme.muted; font.pixelSize: 28 }
            Text { text: (page.review.author || "") + (page.review.rating ? "   ★ " + Math.round(page.review.rating) + "/10" : ""); color: Theme.textHi; font.pixelSize: 44; font.weight: Font.Bold }
            Text { visible: !!page.review.date; text: page.review.date ? String(page.review.date).slice(0, 10) : ""; color: Theme.muted; font.pixelSize: 24 }
            Text { width: parent.width; text: page.review.content || ""; color: Theme.textBody; font.pixelSize: 30; wrapMode: Text.Wrap; lineHeight: 1.2 }
        }
    }
    Keys.onDownPressed: f.contentY = Math.max(0, Math.min(f.contentHeight - f.height, f.contentY + 300))
    Keys.onUpPressed: f.contentY = Math.max(0, f.contentY - 300)
}

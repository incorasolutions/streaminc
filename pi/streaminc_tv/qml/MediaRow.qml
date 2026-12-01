import QtQuick

// One home/search row: a title and posters going right.
FocusScope {
    id: row
    property string title
    property var items: []
    property bool wide: false
    property var progressOf: null     // function(item) -> 0..1 or -1
    property var captionOf: null
    signal activated(var item)
    width: parent ? parent.width : 1800
    height: titleText.height + 18 + (wide ? 225 : 330) + 84 + 30
    Text {
        id: titleText
        x: Theme.edge
        text: row.title; color: row.activeFocus ? Theme.textHi : Theme.textBody
        font.pixelSize: 32; font.weight: Font.DemiBold
    }
    ListView {
        id: list
        objectName: "rowList"
        focus: true
        anchors { top: titleText.bottom; topMargin: 18; left: parent.left; right: parent.right; bottom: parent.bottom }
        orientation: ListView.Horizontal
        spacing: 26
        leftMargin: Theme.edge; rightMargin: Theme.edge
        model: row.items
        clip: false
        highlightMoveDuration: 180
        preferredHighlightBegin: Theme.edge; preferredHighlightEnd: width - Theme.edge - (row.wide ? 400 : 220)
        highlightRangeMode: ListView.ApplyRange
        delegate: Poster {
            item: modelData
            wide: row.wide
            focused: ListView.isCurrentItem && list.activeFocus
            progress: row.progressOf ? row.progressOf(modelData) : -1
            caption: row.captionOf ? row.captionOf(modelData) : ""
            MouseArea { anchors.fill: parent; onClicked: { list.currentIndex = index; list.forceActiveFocus(); row.activated(modelData) } }
        }
        Keys.onPressed: (e) => {
            if (Theme.isOk(e.key) && currentIndex >= 0) { row.activated(row.items[currentIndex]); e.accepted = true }
        }
    }
}

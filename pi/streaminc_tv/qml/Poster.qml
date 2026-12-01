import QtQuick

// A poster card. `item` is a bridge MediaItem (or a Continue watching entry).
Item {
    id: card
    property var item
    property bool focused: false
    property real progress: -1
    property string caption: ""
    property bool wide: false
    width: wide ? 400 : 220
    height: (wide ? 225 : 330) + 84
    z: focused ? 2 : 1
    Rectangle {
        id: frame
        width: parent.width; height: parent.height - 52
        radius: 12
        color: Theme.navy800
        clip: true
        scale: card.focused ? 1.08 : 1
        Behavior on scale { NumberAnimation { duration: 130 } }
        border.width: card.focused ? 4 : 0
        border.color: Theme.textHi
        Text {
            anchors.centerIn: parent; width: parent.width - 24
            text: card.item ? (card.item.title || card.item.name || "") : ""
            color: Theme.muted; font.pixelSize: 24; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter
            visible: img.status !== Image.Ready
        }
        Image {
            id: img
            anchors.fill: parent; anchors.margins: card.focused ? 4 : 0
            fillMode: Image.PreserveAspectCrop
            asynchronous: true; cache: true
            sourceSize.width: card.width
            source: card.item ? api.asset(card.wide ? (card.item.fanart || card.item.still || card.item.poster || "") : (card.item.poster || card.item.photo || "")) : ""
        }
        Rectangle {
            visible: card.progress >= 0
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: 8; color: "#80000000"
            Rectangle { width: parent.width * Math.min(1, Math.max(0, card.progress)); height: parent.height; color: Theme.accent }
        }
        Rectangle {
            visible: !!(card.item && card.item.hasFile)
            anchors { right: parent.right; top: parent.top; margins: 10 }
            width: 18; height: 18; radius: 9; color: Theme.accent
        }
    }
    // the name, then the year / role / details underneath (like Plex)
    Text {
        id: nameLine
        anchors { top: frame.bottom; topMargin: 12; left: parent.left; right: parent.right }
        text: card.item ? (card.item.title || card.item.name || "") : ""
        color: card.focused ? Theme.textHi : Theme.textBody
        font.pixelSize: 23; font.weight: Font.DemiBold; elide: Text.ElideRight
    }
    Text {
        anchors { top: nameLine.bottom; topMargin: 4; left: parent.left; right: parent.right }
        text: card.caption !== "" ? card.caption : (card.item && card.item.year ? String(card.item.year) : "")
        color: Theme.muted
        font.pixelSize: 20; elide: Text.ElideRight
    }
}

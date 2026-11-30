import QtQuick

Rectangle {
    id: b
    property string text
    property bool primary: false
    property bool small: false
    signal clicked()
    implicitWidth: label.implicitWidth + (small ? 40 : 60)
    implicitHeight: small ? 52 : 68
    radius: height / 2
    color: activeFocus ? Theme.textHi : (primary ? Theme.accentDeep : Theme.navy700)
    border.width: activeFocus ? 0 : 1
    border.color: Theme.navy600
    scale: activeFocus ? 1.06 : 1
    Behavior on scale { NumberAnimation { duration: 120 } }
    Text {
        id: label
        anchors.centerIn: parent
        text: b.text
        font.pixelSize: b.small ? 24 : 28
        font.weight: Font.DemiBold
        color: b.activeFocus ? Theme.navy950 : Theme.textHi
    }
    Keys.onPressed: (e) => { if (Theme.isOk(e.key)) { b.clicked(); e.accepted = true } }
    MouseArea { anchors.fill: parent; onClicked: { b.forceActiveFocus(); b.clicked() } }
}

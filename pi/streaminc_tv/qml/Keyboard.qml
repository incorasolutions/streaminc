import QtQuick

// The on-screen keyboard (the remote's arrows + OK). A USB/Bluetooth keyboard types straight in too.
FocusScope {
    id: kb
    property string text: ""
    property bool numbers: false
    property string doneText: "Done"
    signal done()
    // At an edge the arrow leaves the keyboard: the page decides where to (results, top bar…). Pages use these, never
    // Keys.onRightPressed & co. on the keyboard (those run before the keyboard's own arrows and swallow them).
    signal exitLeft()
    signal exitRight()
    signal exitUp()
    readonly property var letters: ["a","b","c","d","e","f","g","h","i","j","k","l","m","n","o","p","q","r","s","t","u","v","w","x","y","z",
        "1","2","3","4","5","6","7","8","9","0",".",":","/","-","_","@"]
    readonly property var digits: ["1","2","3","4","5","6","7","8","9","0"]
    readonly property var keys: numbers ? digits.concat(["⌫", doneText]) : letters.concat(["space", "⌫", "clear", doneText])
    readonly property int cols: numbers ? 5 : 8
    property int current: 0
    width: cols * 96
    height: Math.ceil(keys.length / cols) * 96
    function press(k) {
        if (k === "space") text += " "
        else if (k === "⌫") text = text.slice(0, -1)
        else if (k === "clear") text = ""
        else if (k === doneText) done()
        else text += k
    }
    Grid {
        columns: kb.cols; spacing: 8
        Repeater {
            model: kb.keys
            Rectangle {
                width: modelData.length > 1 ? 88 : 88; height: 88; radius: 14
                color: index === kb.current && kb.activeFocus ? Theme.textHi : (modelData === kb.doneText ? Theme.accentDeep : Theme.navy800)
                Text {
                    anchors.centerIn: parent; text: modelData === "space" ? "␣" : modelData
                    font.pixelSize: modelData.length > 2 ? 20 : 32
                    color: index === kb.current && kb.activeFocus ? Theme.navy950 : Theme.textHi
                }
                MouseArea { anchors.fill: parent; onClicked: { kb.current = index; kb.forceActiveFocus(); kb.press(modelData) } }
            }
        }
    }
    Keys.onPressed: (e) => {
        var n = keys.length
        if (e.key === Qt.Key_Left) { if (current % cols > 0) current--; else exitLeft() }
        else if (e.key === Qt.Key_Right) { if (current % cols < cols - 1 && current + 1 < n) current++; else exitRight() }
        else if (e.key === Qt.Key_Up) { if (current - cols >= 0) current -= cols; else exitUp() }
        else if (e.key === Qt.Key_Down) { if (current + cols < n) current += cols; else if (Math.floor(current / cols) < Math.floor((n - 1) / cols)) current = n - 1 }
        else if (Theme.isOk(e.key) && e.key !== Qt.Key_Space) press(keys[current])
        else if (e.key === Qt.Key_Backspace && text.length > 0) text = text.slice(0, -1)
        else if (e.key >= Qt.Key_0 && e.key <= Qt.Key_9 && e.text) text += e.text
        else if (e.text && e.text.length === 1 && e.text >= " " && !numbers) text += e.text
        else { e.accepted = false; return }
        e.accepted = true
    }
}

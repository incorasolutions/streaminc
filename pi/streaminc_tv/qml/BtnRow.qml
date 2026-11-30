import QtQuick

// A row of buttons: left / right moves between them.
Row {
    id: row
    spacing: 20
    function items() {
        var out = []
        for (var i = 0; i < children.length; i++)
            if (children[i].visible && children[i].hasOwnProperty("clicked")) out.push(children[i])
        return out
    }
    function focusFirst() { var it = items(); if (it.length) it[0].forceActiveFocus() }
    function move(d) {
        var it = items()
        for (var i = 0; i < it.length; i++)
            if (it[i].activeFocus) { var j = i + d; if (j >= 0 && j < it.length) { it[j].forceActiveFocus(); return true } return false }
        return false
    }
    Keys.onLeftPressed: (e) => { e.accepted = move(-1) }
    Keys.onRightPressed: (e) => { e.accepted = move(1) }
}

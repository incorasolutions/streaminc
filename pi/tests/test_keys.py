"""The TV remote's OK over HDMI-CEC arrives as a key Qt doesn't know (KEY_OK): it must still work as OK."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent  # noqa: E402

from streaminc_tv.keys import install, translate  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(["test", "-platform", "offscreen"])   # only this process
_filter = install(app)


def test_translate():
    assert translate(0, 352) == Qt.Key_Return            # KEY_OK through evdev
    assert translate(0, 360) == Qt.Key_Return            # KEY_OK through libinput (+8)
    assert translate(int(Qt.Key_unknown), 361) == Qt.Key_Return   # KEY_SELECT
    assert translate(int(Qt.Key_Select), 0) == Qt.Key_Return
    assert translate(int(Qt.Key_Back), 166) == Qt.Key_Escape
    assert translate(0, 410) == Qt.Key_PageUp and translate(0, 411) == Qt.Key_PageDown   # CH+ / CH-
    assert translate(0, 512 + 8 + 5) == Qt.Key_5
    assert translate(int(Qt.Key_Up), 111) is None and translate(int(Qt.Key_Return), 36) is None   # ordinary keys untouched


def test_ok_button_reaches_the_screen():
    from PySide6.QtCore import QUrl
    from PySide6.QtQuick import QQuickView
    v = QQuickView()
    from PySide6.QtQml import QQmlComponent
    comp = QQmlComponent(v.engine())
    comp.setData(b"import QtQuick\nItem { width: 100; height: 100; focus: true; property int oks: 0; property int backs: 0\n"
                 b"Keys.onReturnPressed: oks++\nKeys.onEscapePressed: backs++ }", QUrl())
    item = comp.create()
    item.setParentItem(v.contentItem())
    v.show()
    item.forceActiveFocus()
    for scan in (360, 352):
        QCoreApplication.sendEvent(v, QKeyEvent(QEvent.KeyPress, Qt.Key(0), Qt.NoModifier, scan, 0, 0, ""))
    QCoreApplication.sendEvent(v, QKeyEvent(QEvent.KeyPress, Qt.Key_Back, Qt.NoModifier, 166, 0, 0, ""))
    assert item.property("oks") == 2 and item.property("backs") == 1

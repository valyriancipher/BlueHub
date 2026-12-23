"""
ui_components.py
Windows 11 Fluent Dark Mode QSS stylesheet and custom reusable Qt6 widgets.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from models import BluetoothDeviceInfo, ConnectionStatus, DeviceType

FLUENT_DARK_QSS = """
QMainWindow, QWidget {
    background-color: #111318;
    color: #F3F4F6;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
}

#NavRail {
    background-color: #161920;
    border-right: 1px solid #232834;
}

QPushButton.nav-btn {
    background-color: transparent;
    color: #9CA3AF;
    text-align: left;
    padding: 11px 16px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 500;
    border: none;
}

QPushButton.nav-btn:hover {
    background-color: #1F2430;
    color: #F9FAFB;
}

QPushButton.nav-btn[active="true"] {
    background-color: #232B3B;
    color: #60CDFF;
    font-weight: 600;
    border-left: 3px solid #60CDFF;
}

QFrame.card {
    background-color: #1A1E27;
    border: 1px solid #262C3A;
    border-radius: 12px;
}

QFrame.card:hover {
    border: 1px solid #353E52;
}

QFrame.card-disabled {
    background-color: #151820;
    border: 1px dashed #2A3040;
    border-radius: 12px;
}

QPushButton.primary {
    background-color: #60CDFF;
    color: #0B0F17;
    font-weight: 600;
    border: none;
    border-radius: 7px;
    padding: 8px 16px;
}

QPushButton.primary:hover {
    background-color: #7AD6FF;
}

QPushButton.primary:disabled {
    background-color: #2A3240;
    color: #6B7280;
}

QPushButton.secondary {
    background-color: #242A36;
    color: #E5E7EB;
    border: 1px solid #343C4E;
    border-radius: 7px;
    padding: 8px 14px;
    font-weight: 500;
}

QPushButton.secondary:hover {
    background-color: #2D3545;
    border-color: #4A556E;
}

QPushButton.secondary[selected="true"] {
    background-color: #1E3A52;
    color: #60CDFF;
    border: 1px solid #60CDFF;
    font-weight: 600;
}

QPushButton.danger {
    background-color: #3A1F24;
    color: #F87171;
    border: 1px solid #5C2B33;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton.danger:hover {
    background-color: #4D272E;
}

QLineEdit, QComboBox {
    background-color: #161A22;
    color: #F3F4F6;
    border: 1px solid #2E3545;
    border-radius: 7px;
    padding: 7px 12px;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #60CDFF;
}

QComboBox QAbstractItemView {
    background-color: #1A1E27;
    color: #F3F4F6;
    selection-background-color: #253447;
    border: 1px solid #2E3545;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #2A303E;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #60CDFF;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #F9FAFB;
    border: 2px solid #60CDFF;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}

QSlider::groove:vertical {
    width: 6px;
    background: #2A303E;
    border-radius: 3px;
}

QSlider::add-page:vertical {
    background: #60CDFF;
    border-radius: 3px;
}

QSlider::handle:vertical {
    background: #F9FAFB;
    border: 2px solid #60CDFF;
    width: 14px;
    height: 14px;
    margin: 0 -5px;
    border-radius: 8px;
}

QTreeWidget {
    background-color: #151820;
    border: 1px solid #262C3A;
    border-radius: 10px;
    padding: 6px;
    alternate-background-color: #191D26;
}

QHeaderView::section {
    background-color: #1C212C;
    color: #9CA3AF;
    padding: 6px 10px;
    border: none;
    border-bottom: 1px solid #2A3140;
    font-weight: 600;
}

QScrollArea {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    background: #111318;
    width: 8px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #2E3545;
    border-radius: 4px;
    min-height: 28px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

DEVICE_ICONS = {
    DeviceType.EARBUDS: "🎧",
    DeviceType.HEADPHONES: "🎧",
    DeviceType.MOUSE: "🖱️",
    DeviceType.KEYBOARD: "⌨️",
    DeviceType.CONTROLLER: "🎮",
    DeviceType.GENERIC: "ᛒ",
}


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(3)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("font-size: 22px; font-weight: 700; color: #F9FAFB;")
        layout.addWidget(title_lbl)

        if subtitle:
            sub_lbl = QLabel(subtitle)
            sub_lbl.setStyleSheet("font-size: 13px; color: #9CA3AF;")
            sub_lbl.setWordWrap(True)
            layout.addWidget(sub_lbl)


class BatteryRingWidget(QWidget):
    def __init__(self, label: str, size: int = 110, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._label = label
        self._level: Optional[int] = None
        self._subtitle = ""
        self._size = size
        self.setFixedSize(size, size + 36)

    def set_battery(self, level: Optional[int], subtitle: str = "") -> None:
        self._level = max(0, min(100, level)) if level is not None else None
        self._subtitle = subtitle
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        margin = 10
        arc_rect = QRectF(margin, margin, self._size - 2 * margin, self._size - 2 * margin)

        track_pen = QPen(QColor("#262C3A"), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(arc_rect, 0, 360 * 16)

        if self._level is not None:
            if self._level < 20:
                color = QColor("#EF4444")
            elif self._level < 40:
                color = QColor("#F59E0B")
            else:
                color = QColor("#22C55E")

            prog_pen = QPen(color, 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(prog_pen)
            span_angle = -int((self._level / 100.0) * 360 * 16)
            painter.drawArc(arc_rect, 90 * 16, span_angle)
            pct_text = f"{self._level}%"
        else:
            pct_text = "--"

        painter.setPen(QColor("#F9FAFB"))
        painter.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        painter.drawText(arc_rect, Qt.AlignmentFlag.AlignCenter, pct_text)

        label_rect = QRectF(0, self._size - 2, self._size, 20)
        painter.setPen(QColor("#D1D5DB"))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, self._label)

        if self._subtitle:
            sub_rect = QRectF(0, self._size + 16, self._size, 18)
            painter.setPen(QColor("#6B7280"))
            painter.setFont(QFont("Segoe UI", 8))
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, self._subtitle)


class DeviceCard(QFrame):
    connect_clicked = Signal(object)
    disconnect_clicked = Signal(object)
    open_panel_clicked = Signal(object)

    def __init__(self, device: BluetoothDeviceInfo, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.device = device
        self.setProperty("class", "card")
        self.setMinimumWidth(290)
        self.setMaximumHeight(175)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(12)

        icon_lbl = QLabel(DEVICE_ICONS.get(device.device_type, "ᛒ"))
        icon_lbl.setFixedSize(42, 42)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet(
            "background-color: #232A38; border-radius: 10px; font-size: 20px;"
        )
        top.addWidget(icon_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        name_lbl = QLabel(device.name)
        name_lbl.setStyleSheet("font-size: 14px; font-weight: 600; color: #F9FAFB;")
        proto = "BLE" if device.is_ble else "Classic"
        meta_lbl = QLabel(f"{device.device_type.value} • {proto} • {device.address}")
        meta_lbl.setStyleSheet("font-size: 11px; color: #9CA3AF;")
        info_col.addWidget(name_lbl)
        info_col.addWidget(meta_lbl)
        top.addLayout(info_col, 1)

        status_lbl = QLabel(device.status.value)
        if device.status == ConnectionStatus.CONNECTED:
            status_lbl.setStyleSheet(
                "background-color: #143325; color: #4ADE80; border-radius: 10px; "
                "padding: 3px 10px; font-size: 11px; font-weight: 600;"
            )
        else:
            status_lbl.setStyleSheet(
                "background-color: #252A36; color: #9CA3AF; border-radius: 10px; "
                "padding: 3px 10px; font-size: 11px; font-weight: 600;"
            )
        top.addWidget(status_lbl, alignment=Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)

        batt_row = QHBoxLayout()
        level = device.battery.primary_level
        if level is not None:
            color = "#EF4444" if level < 20 else ("#F59E0B" if level < 40 else "#4ADE80")
            batt_lbl = QLabel(f"🔋 {level}%  ({device.battery.source})")
            batt_lbl.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        else:
            batt_lbl = QLabel("🔋 Battery level unavailable")
            batt_lbl.setStyleSheet("color: #6B7280; font-size: 12px;")
        batt_row.addWidget(batt_lbl)
        batt_row.addStretch()
        root.addLayout(batt_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        if device.status == ConnectionStatus.CONNECTED:
            action_btn = QPushButton("Disconnect")
            action_btn.setProperty("class", "danger")
            action_btn.clicked.connect(lambda: self.disconnect_clicked.emit(self.device))
        else:
            action_btn = QPushButton("Connect")
            action_btn.setProperty("class", "primary")
            action_btn.clicked.connect(lambda: self.connect_clicked.emit(self.device))
        btn_row.addWidget(action_btn)

        if device.is_oneplus_buds or device.is_asus_mouse or device.is_ble:
            label = (
                "Buds Panel"
                if device.is_oneplus_buds
                else ("Mouse Panel" if device.is_asus_mouse else "Inspect GATT")
            )
            open_btn = QPushButton(label)
            open_btn.setProperty("class", "secondary")
            open_btn.clicked.connect(lambda: self.open_panel_clicked.emit(self.device))
            btn_row.addWidget(open_btn)

        btn_row.addStretch()
        root.addLayout(btn_row)

"""
main.py
Entry point for BlueHub — Modern Windows 11 Bluetooth Control Center.
"""

from __future__ import annotations

import asyncio
import ctypes
import sys
from pathlib import Path
from typing import Dict, List, Set

import qasync
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from audio_controller import AudioController
from bluetooth_manager import BluetoothManager
from models import BluetoothDeviceInfo, ConnectionStatus
from mouse_controller import MouseController
from panels import AsusMousePanel, DashboardView, GattInspectorPanel, OnePlusBudsPanel
from ui_components import FLUENT_DARK_QSS

try:
    from winotify import Notification, audio as toast_audio
    WINOTIFY_AVAILABLE = True
except ImportError:
    WINOTIFY_AVAILABLE = False

LOW_BATTERY_THRESHOLD = 20
POLL_INTERVAL_MS = 30_000


def build_app_icon() -> QIcon:
    ico_path = Path(__file__).resolve().parent / "bluehub.ico"
    if ico_path.exists():
        return QIcon(str(ico_path))
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#1D4ED8"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(4, 4, 56, 56, 16, 16)
    painter.setPen(QColor("#FFFFFF"))
    painter.setFont(QFont("Segoe UI Symbol", 30, QFont.Weight.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "ᛒ")
    painter.end()
    return QIcon(pixmap)


class BlueHubWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BlueHub — Windows Bluetooth Control Center")
        self.resize(1120, 740)
        self.setMinimumSize(920, 620)
        self.app_icon = build_app_icon()
        self.setWindowIcon(self.app_icon)

        self.bt_manager = BluetoothManager()
        self.audio_ctrl = AudioController()
        self.mouse_ctrl = MouseController()

        self._devices: List[BluetoothDeviceInfo] = []
        self._low_battery_alerted: Set[str] = set()
        self._is_polling = False
        self._force_quit = False

        self._build_ui()
        self._build_tray()

        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(POLL_INTERVAL_MS)
        self.poll_timer.timeout.connect(self.trigger_refresh)
        self.poll_timer.start()

        QTimer.singleShot(250, self.trigger_refresh)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        nav = QFrame()
        nav.setObjectName("NavRail")
        nav.setFixedWidth(235)
        nav_layout = QVBoxLayout(nav)
        nav_layout.setContentsMargins(14, 18, 14, 16)
        nav_layout.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 2, 6, 14)
        brand_row.setSpacing(10)

        logo_path = Path(__file__).resolve().parent / "bluehub_logo.png"
        if logo_path.exists():
            logo_lbl = QLabel()
            pm = QPixmap(str(logo_path)).scaled(
                36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            logo_lbl.setPixmap(pm)
            logo_lbl.setFixedSize(36, 36)
            logo_lbl.setStyleSheet("background: transparent;")
            brand_row.addWidget(logo_lbl)

        brand = QLabel("BlueHub")
        brand.setStyleSheet("font-size: 20px; font-weight: 700; color: #F9FAFB; background: transparent;")
        brand_row.addWidget(brand)
        brand_row.addStretch()
        nav_layout.addLayout(brand_row)

        self.nav_buttons: Dict[int, QPushButton] = {}
        nav_items = [
            (0, "🏠  Dashboard"),
            (1, "🎧  OnePlus Nord Buds 2r"),
            (2, "🖱️  Asus MD100 Mouse"),
            (3, "🔬  GATT Inspector"),
        ]
        for idx, label in nav_items:
            btn = QPushButton(label)
            btn.setProperty("class", "nav-btn")
            btn.clicked.connect(lambda checked=False, i=idx: self._switch_page(i))
            self.nav_buttons[idx] = btn
            nav_layout.addWidget(btn)

        nav_layout.addStretch()

        self.poll_status_lbl = QLabel("Ready")
        self.poll_status_lbl.setStyleSheet("color: #6B7280; font-size: 11px; padding: 4px 8px;")
        nav_layout.addWidget(self.poll_status_lbl)

        self.refresh_btn = QPushButton("↻  Refresh Devices")
        self.refresh_btn.setProperty("class", "secondary")
        self.refresh_btn.clicked.connect(self.trigger_refresh)
        nav_layout.addWidget(self.refresh_btn)

        main_layout.addWidget(nav)

        self.stack = QStackedWidget()
        self.dashboard = DashboardView()
        self.oneplus_panel = OnePlusBudsPanel(self.audio_ctrl)
        self.asus_panel = AsusMousePanel(self.mouse_ctrl)
        self.gatt_panel = GattInspectorPanel()

        self.stack.addWidget(self.dashboard)
        self.stack.addWidget(self.oneplus_panel)
        self.stack.addWidget(self.asus_panel)
        self.stack.addWidget(self.gatt_panel)
        main_layout.addWidget(self.stack, 1)

        self.dashboard.connect_requested.connect(self._handle_connect)
        self.dashboard.disconnect_requested.connect(self._handle_disconnect)
        self.dashboard.open_device_panel.connect(self._handle_open_panel)
        self.oneplus_panel.open_gatt_inspector.connect(self._open_gatt_for_mac)
        self.gatt_panel.scan_gatt_requested.connect(self._handle_gatt_scan)

        self._switch_page(0)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.app_icon, self)
        self.tray.setToolTip("BlueHub — Bluetooth Control Center")
        self.tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu()
        self.tray.show()

    def _rebuild_tray_menu(self) -> None:
        menu = QMenu()
        connected = [d for d in self._devices if d.status == ConnectionStatus.CONNECTED]

        if connected:
            header = QAction("Connected Accessories", menu)
            header.setEnabled(False)
            menu.addAction(header)
            for dev in connected:
                lvl = dev.battery.primary_level
                batt_str = f"{lvl}%" if lvl is not None else "N/A"
                item = QAction(f"• {dev.name} — 🔋 {batt_str}", menu)
                item.triggered.connect(lambda checked=False, d=dev: self._open_from_tray(d))
                menu.addAction(item)
        else:
            empty = QAction("No connected Bluetooth devices", menu)
            empty.setEnabled(False)
            menu.addAction(empty)

        menu.addSeparator()
        open_action = QAction("Open BlueHub", menu)
        open_action.triggered.connect(self._restore_window)
        menu.addAction(open_action)

        refresh_action = QAction("Refresh Now", menu)
        refresh_action.triggered.connect(self.trigger_refresh)
        menu.addAction(refresh_action)

        menu.addSeparator()
        quit_action = QAction("Quit BlueHub", menu)
        quit_action.triggered.connect(self._quit_app)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for idx, btn in self.nav_buttons.items():
            btn.setProperty("active", idx == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def trigger_refresh(self) -> None:
        if not self._is_polling:
            asyncio.ensure_future(self._refresh_devices_async())

    async def _refresh_devices_async(self) -> None:
        self._is_polling = True
        self.refresh_btn.setEnabled(False)
        self.poll_status_lbl.setText("Scanning Bluetooth...")

        try:
            devices = await self.bt_manager.scan_devices()
            self._devices = devices
            self.dashboard.update_devices(devices)
            self.gatt_panel.populate_devices(devices)

            oneplus = next((d for d in devices if d.is_oneplus_buds), None)
            asus = next((d for d in devices if d.is_asus_mouse), None)
            self.oneplus_panel.update_device(oneplus)
            self.asus_panel.update_device(asus)

            self._rebuild_tray_menu()
            self._check_low_battery_alerts(devices)
            self.poll_status_lbl.setText(f"Auto-refresh active ({len(devices)} devices)")
        except Exception as exc:
            self.poll_status_lbl.setText(f"Scan error: {exc}")
        finally:
            self._is_polling = False
            self.refresh_btn.setEnabled(True)

    def _check_low_battery_alerts(self, devices: List[BluetoothDeviceInfo]) -> None:
        for dev in devices:
            if dev.status != ConnectionStatus.CONNECTED:
                continue
            level = dev.battery.primary_level
            if level is None:
                continue

            if level < LOW_BATTERY_THRESHOLD and dev.address not in self._low_battery_alerted:
                self._low_battery_alerted.add(dev.address)
                self._send_windows_toast(
                    title=f"Low Battery: {dev.name}",
                    message=f"{dev.name} is down to {level}% battery. Time to charge!",
                )
            elif level >= LOW_BATTERY_THRESHOLD + 5 and dev.address in self._low_battery_alerted:
                self._low_battery_alerted.discard(dev.address)

    def _send_windows_toast(self, title: str, message: str) -> None:
        if WINOTIFY_AVAILABLE:
            try:
                toast = Notification(app_id="BlueHub", title=title, msg=message, duration="short")
                toast.set_audio(toast_audio.Default, loop=False)
                toast.show()
                return
            except Exception:
                pass
        self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Warning, 5000)

    def _handle_connect(self, device: BluetoothDeviceInfo) -> None:
        asyncio.ensure_future(self._connect_async(device))

    async def _connect_async(self, device: BluetoothDeviceInfo) -> None:
        self.poll_status_lbl.setText(f"Connecting to {device.name}...")
        _, msg = await self.bt_manager.connect_device(device)
        self.poll_status_lbl.setText(msg)
        await asyncio.sleep(1.0)
        await self._refresh_devices_async()

    def _handle_disconnect(self, device: BluetoothDeviceInfo) -> None:
        asyncio.ensure_future(self._disconnect_async(device))

    async def _disconnect_async(self, device: BluetoothDeviceInfo) -> None:
        self.poll_status_lbl.setText(f"Disconnecting {device.name}...")
        _, msg = await self.bt_manager.disconnect_device(device)
        self.poll_status_lbl.setText(msg)
        await asyncio.sleep(1.0)
        await self._refresh_devices_async()

    def _handle_open_panel(self, device: BluetoothDeviceInfo) -> None:
        if device.is_oneplus_buds:
            self._switch_page(1)
        elif device.is_asus_mouse:
            self._switch_page(2)
        else:
            self._open_gatt_for_mac(device.address)

    def _open_gatt_for_mac(self, address: str) -> None:
        self.gatt_panel.select_address(address)
        self._switch_page(3)

    def _handle_gatt_scan(self, address: str) -> None:
        asyncio.ensure_future(self._gatt_scan_async(address))

    async def _gatt_scan_async(self, address: str) -> None:
        try:
            services = await self.bt_manager.inspect_gatt_services(address)
            self.gatt_panel.display_services(services)
        except Exception as exc:
            self.gatt_panel.display_services([], error=str(exc))

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._restore_window()

    def _open_from_tray(self, device: BluetoothDeviceInfo) -> None:
        self._restore_window()
        self._handle_open_panel(device)

    def _restore_window(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _quit_app(self) -> None:
        self._force_quit = True
        self.tray.hide()
        QApplication.instance().quit()

    def closeEvent(self, event) -> None:
        if not self._force_quit and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.tray.showMessage(
                "BlueHub is running in the background",
                "Right-click the tray icon for live battery levels or to quit.",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )
        else:
            event.accept()


def main() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BlueHub.ControlCenter.1")
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("BlueHub")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(FLUENT_DARK_QSS)

    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    window = BlueHubWindow()
    window.show()

    with loop:
        loop.run_forever()


if __name__ == "__main__":
    main()

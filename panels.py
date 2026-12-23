"""
panels.py
The four main views inside BlueHub's navigation stack:
1. DashboardView
2. OnePlusBudsPanel
3. AsusMousePanel
4. GattInspectorPanel
"""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from audio_controller import AudioController, EQ_FREQUENCIES, EQ_PRESETS
from models import BluetoothDeviceInfo, ConnectionStatus, GattServiceInfo
from mouse_controller import MOUSE_PRESETS, MouseController
from ui_components import BatteryRingWidget, DeviceCard, SectionHeader


class DashboardView(QWidget):
    connect_requested = Signal(object)
    disconnect_requested = Signal(object)
    open_device_panel = Signal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._devices: List[BluetoothDeviceInfo] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        layout.addWidget(
            SectionHeader(
                "Bluetooth Dashboard",
                "Real-time overview of your paired and connected Windows Bluetooth accessories.",
            )
        )

        top_bar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter devices by name or MAC address...")
        self.search_input.textChanged.connect(self._render_cards)
        top_bar.addWidget(self.search_input, 1)

        self.stats_lbl = QLabel("0 Connected • 0 Paired")
        self.stats_lbl.setStyleSheet(
            "background-color: #1A1E27; border: 1px solid #262C3A; border-radius: 8px; "
            "padding: 7px 14px; color: #9CA3AF; font-weight: 600;"
        )
        top_bar.addWidget(self.stats_lbl)
        layout.addLayout(top_bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setSpacing(14)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.scroll.setWidget(self.grid_container)
        layout.addWidget(self.scroll, 1)

    def update_devices(self, devices: List[BluetoothDeviceInfo]) -> None:
        self._devices = devices
        connected = sum(1 for d in devices if d.status == ConnectionStatus.CONNECTED)
        self.stats_lbl.setText(f"{connected} Connected • {len(devices)} Total")
        self._render_cards()

    def _render_cards(self) -> None:
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        query = self.search_input.text().strip().lower()
        filtered = [
            d for d in self._devices
            if not query or query in d.name.lower() or query in d.address.lower()
        ]

        if not filtered:
            empty = QLabel("No Bluetooth devices found. Click Refresh or pair a device in Windows Settings.")
            empty.setStyleSheet("color: #6B7280; font-size: 14px; padding: 32px;")
            self.grid_layout.addWidget(empty, 0, 0)
            return

        for idx, dev in enumerate(filtered):
            card = DeviceCard(dev)
            card.connect_clicked.connect(self.connect_requested.emit)
            card.disconnect_clicked.connect(self.disconnect_requested.emit)
            card.open_panel_clicked.connect(self.open_device_panel.emit)
            self.grid_layout.addWidget(card, idx // 2, idx % 2)


class OnePlusBudsPanel(QWidget):
    open_gatt_inspector = Signal(str)

    def __init__(self, audio_ctrl: AudioController, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.audio_ctrl = audio_ctrl
        self._device: Optional[BluetoothDeviceInfo] = None
        self._eq_sliders: List[QSlider] = []
        self._preset_buttons: dict[str, QPushButton] = {}
        self._current_preset = "Balanced"

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)

        layout.addWidget(
            SectionHeader(
                "OnePlus Nord Buds 2r",
                "Battery monitoring, A2DP/HFP audio profile switcher, Equalizer APO presets & hardware notes.",
            )
        )

        batt_card = QFrame()
        batt_card.setProperty("class", "card")
        batt_layout = QVBoxLayout(batt_card)
        batt_layout.setContentsMargins(18, 16, 18, 16)

        self.status_header = QLabel("Status: Waiting for OnePlus Nord Buds 2r...")
        self.status_header.setStyleSheet("font-size: 14px; font-weight: 600; color: #60CDFF;")
        batt_layout.addWidget(self.status_header)

        rings_row = QHBoxLayout()
        rings_row.setSpacing(28)
        self.left_ring = BatteryRingWidget("Left Earbud")
        self.right_ring = BatteryRingWidget("Right Earbud")
        self.case_ring = BatteryRingWidget("Charging Case")
        rings_row.addStretch()
        rings_row.addWidget(self.left_ring)
        rings_row.addWidget(self.right_ring)
        rings_row.addWidget(self.case_ring)
        rings_row.addStretch()
        batt_layout.addLayout(rings_row)

        self.batt_note = QLabel(
            "Windows reports a combined Hands-Free (HFP) battery level by default. "
            "Individual L/R/Case telemetry is locked behind OnePlus's proprietary protocol on Windows."
        )
        self.batt_note.setStyleSheet("color: #9CA3AF; font-size: 11px;")
        self.batt_note.setWordWrap(True)
        batt_layout.addWidget(self.batt_note)
        layout.addWidget(batt_card)

        audio_card = QFrame()
        audio_card.setProperty("class", "card")
        audio_layout = QVBoxLayout(audio_card)
        audio_layout.setContentsMargins(18, 16, 18, 16)
        audio_layout.setSpacing(12)

        audio_title = QLabel("Audio Profile & Microphone Switcher")
        audio_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        audio_layout.addWidget(audio_title)

        profile_row = QHBoxLayout()
        self.a2dp_btn = QPushButton("🎵 High-Quality Stereo (A2DP)")
        self.a2dp_btn.setProperty("class", "secondary")
        self.a2dp_btn.clicked.connect(lambda: self._switch_profile("A2DP"))

        self.hfp_btn = QPushButton("🎙️ Hands-Free Call Mode (HFP)")
        self.hfp_btn.setProperty("class", "secondary")
        self.hfp_btn.clicked.connect(lambda: self._switch_profile("HFP"))

        profile_row.addWidget(self.a2dp_btn)
        profile_row.addWidget(self.hfp_btn)
        audio_layout.addLayout(profile_row)

        selectors = QGridLayout()
        selectors.addWidget(QLabel("Default Output:"), 0, 0)
        self.output_combo = QComboBox()
        selectors.addWidget(self.output_combo, 0, 1)
        apply_out_btn = QPushButton("Set Output")
        apply_out_btn.setProperty("class", "secondary")
        apply_out_btn.clicked.connect(self._apply_selected_output)
        selectors.addWidget(apply_out_btn, 0, 2)

        selectors.addWidget(QLabel("Default Microphone:"), 1, 0)
        self.input_combo = QComboBox()
        selectors.addWidget(self.input_combo, 1, 1)
        apply_in_btn = QPushButton("Set Mic")
        apply_in_btn.setProperty("class", "secondary")
        apply_in_btn.clicked.connect(self._apply_selected_input)
        selectors.addWidget(apply_in_btn, 1, 2)

        refresh_audio_btn = QPushButton("↻ Refresh Audio Devices")
        refresh_audio_btn.setProperty("class", "secondary")
        refresh_audio_btn.clicked.connect(self.refresh_audio_endpoints)
        selectors.addWidget(refresh_audio_btn, 2, 1)
        audio_layout.addLayout(selectors)

        self.audio_feedback = QLabel("")
        self.audio_feedback.setStyleSheet("color: #60CDFF; font-size: 12px;")
        audio_layout.addWidget(self.audio_feedback)
        layout.addWidget(audio_card)

        eq_card = QFrame()
        eq_card.setProperty("class", "card")
        eq_layout = QVBoxLayout(eq_card)
        eq_layout.setContentsMargins(18, 16, 18, 16)
        eq_layout.setSpacing(12)

        eq_title = QLabel("Sound Master Equalizer (Equalizer APO Bridge)")
        eq_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        eq_layout.addWidget(eq_title)

        preset_row = QHBoxLayout()
        for name in EQ_PRESETS:
            btn = QPushButton(name)
            btn.setProperty("class", "secondary")
            btn.clicked.connect(lambda checked=False, n=name: self._select_eq_preset(n))
            self._preset_buttons[name] = btn
            preset_row.addWidget(btn)
        eq_layout.addLayout(preset_row)

        self.eq_desc = QLabel(EQ_PRESETS["Balanced"]["description"])
        self.eq_desc.setStyleSheet("color: #9CA3AF; font-size: 12px;")
        eq_layout.addWidget(self.eq_desc)

        sliders_row = QHBoxLayout()
        sliders_row.setSpacing(10)
        for freq in EQ_FREQUENCIES:
            col = QVBoxLayout()
            col.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            slider = QSlider(Qt.Orientation.Vertical)
            slider.setRange(-120, 120)
            slider.setValue(0)
            slider.setFixedHeight(110)
            self._eq_sliders.append(slider)
            freq_text = f"{freq // 1000}k" if freq >= 1000 else str(freq)
            lbl = QLabel(freq_text)
            lbl.setStyleSheet("font-size: 10px; color: #9CA3AF;")
            col.addWidget(slider, alignment=Qt.AlignmentFlag.AlignHCenter)
            col.addWidget(lbl, alignment=Qt.AlignmentFlag.AlignHCenter)
            sliders_row.addLayout(col)
        eq_layout.addLayout(sliders_row)

        apply_eq_btn = QPushButton("Apply EQ to Windows (Equalizer APO)")
        apply_eq_btn.setProperty("class", "primary")
        apply_eq_btn.clicked.connect(self._apply_eq_to_apo)
        eq_layout.addWidget(apply_eq_btn)

        self.eq_feedback = QLabel("")
        self.eq_feedback.setStyleSheet("color: #4ADE80; font-size: 11px;")
        self.eq_feedback.setWordWrap(True)
        eq_layout.addWidget(self.eq_feedback)
        layout.addWidget(eq_card)

        prop_card = QFrame()
        prop_card.setProperty("class", "card-disabled")
        prop_layout = QVBoxLayout(prop_card)
        prop_layout.setContentsMargins(18, 14, 18, 14)
        prop_layout.setSpacing(8)

        prop_title = QLabel("🔒 Proprietary OnePlus Controls (Hardware Restricted on Windows)")
        prop_title.setStyleSheet("font-size: 14px; font-weight: 600; color: #9CA3AF;")
        prop_layout.addWidget(prop_title)

        prop_desc = QLabel(
            "Touch-control remapping (double/triple-tap) and OTA firmware updates use OnePlus's "
            "proprietary HeyMelody protocol, which is not exposed through standard Windows Bluetooth APIs."
        )
        prop_desc.setStyleSheet("color: #6B7280; font-size: 12px;")
        prop_desc.setWordWrap(True)
        prop_layout.addWidget(prop_desc)

        prop_btns = QHBoxLayout()
        touch_btn = QPushButton("Touch Remapping (Unavailable on Windows)")
        touch_btn.setProperty("class", "secondary")
        touch_btn.setEnabled(False)

        fw_btn = QPushButton("Firmware Update (Use HeyMelody App)")
        fw_btn.setProperty("class", "secondary")
        fw_btn.setEnabled(False)

        inspect_btn = QPushButton("🔬 Open in GATT Inspector")
        inspect_btn.setProperty("class", "secondary")
        inspect_btn.clicked.connect(self._jump_to_gatt)

        prop_btns.addWidget(touch_btn)
        prop_btns.addWidget(fw_btn)
        prop_btns.addWidget(inspect_btn)
        prop_layout.addLayout(prop_btns)
        layout.addWidget(prop_card)

        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self._select_eq_preset("Balanced")
        self.refresh_audio_endpoints()

    def update_device(self, device: Optional[BluetoothDeviceInfo]) -> None:
        self._device = device
        if not device:
            self.status_header.setText("Status: OnePlus Nord Buds 2r not detected yet")
            self.left_ring.set_battery(None, "Not connected")
            self.right_ring.set_battery(None, "Not connected")
            self.case_ring.set_battery(None, "Not connected")
            return

        self.status_header.setText(
            f"{device.name}  •  {device.status.value}  •  {device.address}"
        )
        b = device.battery
        if b.left is not None or b.right is not None:
            self.left_ring.set_battery(b.left, "BLE Split")
            self.right_ring.set_battery(b.right, "BLE Split")
            self.case_ring.set_battery(b.case, "Case")
        elif b.overall is not None:
            self.left_ring.set_battery(b.overall, "Combined HFP")
            self.right_ring.set_battery(b.overall, "Combined HFP")
            self.case_ring.set_battery(None, "Proprietary")
        else:
            self.left_ring.set_battery(None, "No telemetry")
            self.right_ring.set_battery(None, "No telemetry")
            self.case_ring.set_battery(None, "No telemetry")

    def refresh_audio_endpoints(self) -> None:
        outputs, inputs = self.audio_ctrl.list_endpoints()
        self.output_combo.clear()
        for ep in outputs:
            prefix = "★ " if ep.is_default else ""
            self.output_combo.addItem(f"{prefix}{ep.name} [{ep.profile_hint}]", ep.endpoint_id)
            if ep.is_default:
                self.output_combo.setCurrentIndex(self.output_combo.count() - 1)

        self.input_combo.clear()
        for ep in inputs:
            prefix = "★ " if ep.is_default else ""
            self.input_combo.addItem(f"{prefix}{ep.name}", ep.endpoint_id)
            if ep.is_default:
                self.input_combo.setCurrentIndex(self.input_combo.count() - 1)

    def _switch_profile(self, mode: str) -> None:
        keyword = self._device.name if self._device else "Nord Buds"
        ok, msg = self.audio_ctrl.switch_bluetooth_profile(keyword, mode)
        self.audio_feedback.setStyleSheet(
            "color: #4ADE80; font-size: 12px;" if ok else "color: #F59E0B; font-size: 12px;"
        )
        self.audio_feedback.setText(msg)
        self.refresh_audio_endpoints()

    def _apply_selected_output(self) -> None:
        ep_id = self.output_combo.currentData()
        if ep_id and self.audio_ctrl.set_default_endpoint(ep_id):
            self.audio_feedback.setStyleSheet("color: #4ADE80; font-size: 12px;")
            self.audio_feedback.setText("Updated default Windows playback device.")
            self.refresh_audio_endpoints()

    def _apply_selected_input(self) -> None:
        ep_id = self.input_combo.currentData()
        if ep_id and self.audio_ctrl.set_default_endpoint(ep_id):
            self.audio_feedback.setStyleSheet("color: #4ADE80; font-size: 12px;")
            self.audio_feedback.setText("Updated default Windows microphone.")
            self.refresh_audio_endpoints()

    def _select_eq_preset(self, preset_name: str) -> None:
        self._current_preset = preset_name
        preset = EQ_PRESETS[preset_name]
        self.eq_desc.setText(preset["description"])
        for slider, gain in zip(self._eq_sliders, preset["gains"]):
            slider.setValue(int(gain * 10))
        for name, btn in self._preset_buttons.items():
            btn.setProperty("selected", name == preset_name)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _apply_eq_to_apo(self) -> None:
        gains = [s.value() / 10.0 for s in self._eq_sliders]
        _, msg = self.audio_ctrl.apply_eq_preset(self._current_preset, gains)
        self.eq_feedback.setText(msg)

    def _jump_to_gatt(self) -> None:
        self.open_gatt_inspector.emit(self._device.address if self._device else "")


class AsusMousePanel(QWidget):
    def __init__(self, mouse_ctrl: MouseController, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.mouse_ctrl = mouse_ctrl

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)

        layout.addWidget(
            SectionHeader(
                "Asus Marshmallow Mouse (MD100)",
                "BLE GATT battery level (0x180F) and instant Windows pointer & scroll controls.",
            )
        )

        batt_card = QFrame()
        batt_card.setProperty("class", "card")
        batt_row = QHBoxLayout(batt_card)
        batt_row.setContentsMargins(20, 16, 20, 16)
        batt_row.setSpacing(20)

        self.mouse_ring = BatteryRingWidget("MD100 Battery", size=115)
        batt_row.addWidget(self.mouse_ring)

        info_col = QVBoxLayout()
        self.mouse_status_lbl = QLabel("Asus Marshmallow Mouse (MD100) — Waiting for connection...")
        self.mouse_status_lbl.setStyleSheet("font-size: 15px; font-weight: 600; color: #F9FAFB;")
        self.mouse_proto_lbl = QLabel("Protocol: BLE HID / GATT Battery Service (0x180F)")
        self.mouse_proto_lbl.setStyleSheet("color: #9CA3AF; font-size: 12px;")
        info_col.addWidget(self.mouse_status_lbl)
        info_col.addWidget(self.mouse_proto_lbl)
        info_col.addStretch()
        batt_row.addLayout(info_col, 1)
        layout.addWidget(batt_card)

        ctrl_card = QFrame()
        ctrl_card.setProperty("class", "card")
        ctrl_layout = QVBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(20, 18, 20, 18)
        ctrl_layout.setSpacing(14)

        ctrl_title = QLabel("Pointer Speed, Scroll & Button Configuration")
        ctrl_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        ctrl_layout.addWidget(ctrl_title)

        preset_row = QHBoxLayout()
        for preset_name in MOUSE_PRESETS:
            btn = QPushButton(preset_name)
            btn.setProperty("class", "secondary")
            btn.clicked.connect(lambda checked=False, p=preset_name: self._apply_preset(p))
            preset_row.addWidget(btn)
        ctrl_layout.addLayout(preset_row)

        speed_row = QHBoxLayout()
        self.speed_lbl = QLabel("Cursor Speed (Windows Sensitivity): 10 / 20")
        self.speed_lbl.setMinimumWidth(260)
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(1, 20)
        self.speed_slider.valueChanged.connect(self._on_speed_changed)
        speed_row.addWidget(self.speed_lbl)
        speed_row.addWidget(self.speed_slider, 1)
        ctrl_layout.addLayout(speed_row)

        scroll_row = QHBoxLayout()
        self.scroll_lbl = QLabel("Scroll Wheel Lines per Notch: 3")
        self.scroll_lbl.setMinimumWidth(260)
        self.scroll_slider = QSlider(Qt.Orientation.Horizontal)
        self.scroll_slider.setRange(1, 10)
        self.scroll_slider.valueChanged.connect(self._on_scroll_changed)
        scroll_row.addWidget(self.scroll_lbl)
        scroll_row.addWidget(self.scroll_slider, 1)
        ctrl_layout.addLayout(scroll_row)

        self.swap_chk = QCheckBox("Swap Left & Right Primary Mouse Buttons (Left-Handed Mode)")
        self.swap_chk.toggled.connect(self._on_swap_toggled)
        ctrl_layout.addWidget(self.swap_chk)

        self.accel_chk = QCheckBox("Enhance Pointer Precision (Windows Mouse Acceleration)")
        self.accel_chk.toggled.connect(self._on_accel_toggled)
        ctrl_layout.addWidget(self.accel_chk)

        footer = QHBoxLayout()
        self.mouse_feedback = QLabel("Changes apply immediately via Windows User32 API.")
        self.mouse_feedback.setStyleSheet("color: #9CA3AF; font-size: 12px;")
        reset_btn = QPushButton("Reset to Windows Defaults")
        reset_btn.setProperty("class", "secondary")
        reset_btn.clicked.connect(self._reset_defaults)
        footer.addWidget(self.mouse_feedback)
        footer.addStretch()
        footer.addWidget(reset_btn)
        ctrl_layout.addLayout(footer)

        layout.addWidget(ctrl_card)
        layout.addStretch()

        self.sync_from_windows()

    def update_device(self, device: Optional[BluetoothDeviceInfo]) -> None:
        if not device:
            self.mouse_status_lbl.setText("Asus Marshmallow Mouse (MD100) — Not detected")
            self.mouse_ring.set_battery(None, "Offline")
            return
        self.mouse_status_lbl.setText(f"{device.name}  •  {device.status.value}")
        self.mouse_proto_lbl.setText(
            f"Address: {device.address}  •  Source: {device.battery.source}"
        )
        self.mouse_ring.set_battery(device.battery.primary_level, "BLE 0x180F")

    def sync_from_windows(self) -> None:
        s = self.mouse_ctrl.get_settings()
        self.speed_slider.blockSignals(True)
        self.scroll_slider.blockSignals(True)
        self.swap_chk.blockSignals(True)
        self.accel_chk.blockSignals(True)

        self.speed_slider.setValue(s.speed)
        self.speed_lbl.setText(f"Cursor Speed (Windows Sensitivity): {s.speed} / 20")
        self.scroll_slider.setValue(min(10, s.scroll_lines))
        self.scroll_lbl.setText(f"Scroll Wheel Lines per Notch: {s.scroll_lines}")
        self.swap_chk.setChecked(s.buttons_swapped)
        self.accel_chk.setChecked(s.enhance_precision)

        self.speed_slider.blockSignals(False)
        self.scroll_slider.blockSignals(False)
        self.swap_chk.blockSignals(False)
        self.accel_chk.blockSignals(False)

    def _on_speed_changed(self, value: int) -> None:
        self.speed_lbl.setText(f"Cursor Speed (Windows Sensitivity): {value} / 20")
        self.mouse_ctrl.set_mouse_speed(value)
        self.mouse_feedback.setText(f"Cursor speed set to {value}.")

    def _on_scroll_changed(self, value: int) -> None:
        self.scroll_lbl.setText(f"Scroll Wheel Lines per Notch: {value}")
        self.mouse_ctrl.set_scroll_lines(value)
        self.mouse_feedback.setText(f"Scroll speed set to {value} lines.")

    def _on_swap_toggled(self, checked: bool) -> None:
        self.mouse_ctrl.set_buttons_swapped(checked)
        self.mouse_feedback.setText(
            "Primary button switched to Right." if checked else "Primary button set to Left."
        )

    def _on_accel_toggled(self, checked: bool) -> None:
        self.mouse_ctrl.set_enhance_precision(checked)
        self.mouse_feedback.setText(
            "Mouse acceleration enabled." if checked else "Raw 1:1 pointer precision enabled."
        )

    def _apply_preset(self, preset_name: str) -> None:
        self.mouse_ctrl.apply_preset(preset_name)
        self.sync_from_windows()
        self.mouse_feedback.setText(f"Applied '{preset_name}' pointer preset.")

    def _reset_defaults(self) -> None:
        self.mouse_ctrl.reset_defaults()
        self.sync_from_windows()
        self.mouse_feedback.setText("Restored Windows default mouse settings.")


class GattInspectorPanel(QWidget):
    scan_gatt_requested = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        layout.addWidget(
            SectionHeader(
                "BLE GATT Inspector",
                "Inspect standard & vendor-specific GATT services, characteristics, and raw hex payloads.",
            )
        )

        bar = QHBoxLayout()
        self.device_combo = QComboBox()
        self.device_combo.setEditable(True)
        self.device_combo.setPlaceholderText("Select a BLE device or enter MAC (AA:BB:CC:DD:EE:FF)")
        bar.addWidget(self.device_combo, 1)

        self.scan_btn = QPushButton("Scan GATT Services")
        self.scan_btn.setProperty("class", "primary")
        self.scan_btn.clicked.connect(self._emit_scan)
        bar.addWidget(self.scan_btn)
        layout.addLayout(bar)

        self.status_lbl = QLabel("Select a BLE device and click 'Scan GATT Services' to inspect UUIDs.")
        self.status_lbl.setStyleSheet("color: #9CA3AF; font-size: 12px;")
        layout.addWidget(self.status_lbl)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["UUID / Service", "Description", "Properties", "Raw Hex / UTF-8"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setColumnWidth(0, 280)
        self.tree.setColumnWidth(1, 210)
        self.tree.setColumnWidth(2, 130)
        layout.addWidget(self.tree, 1)

    def populate_devices(self, devices: List[BluetoothDeviceInfo]) -> None:
        current_text = self.device_combo.currentText()
        self.device_combo.clear()
        for d in devices:
            self.device_combo.addItem(f"{d.name} ({d.address})", d.address)
        if current_text:
            self.device_combo.setCurrentText(current_text)

    def select_address(self, address: str) -> None:
        if not address:
            return
        for i in range(self.device_combo.count()):
            if self.device_combo.itemData(i) == address:
                self.device_combo.setCurrentIndex(i)
                return
        self.device_combo.setCurrentText(address)

    def _emit_scan(self) -> None:
        data = self.device_combo.currentData()
        address = data if data else self.device_combo.currentText().strip()
        if not address:
            self.status_lbl.setText("Please select or enter a valid Bluetooth MAC address.")
            return
        self.scan_btn.setEnabled(False)
        self.status_lbl.setText(f"Connecting to {address} and reading GATT table...")
        self.scan_gatt_requested.emit(address)

    def display_services(self, services: List[GattServiceInfo], error: str = "") -> None:
        self.scan_btn.setEnabled(True)
        self.tree.clear()
        if error:
            self.status_lbl.setText(f"GATT scan failed: {error}")
            return

        self.status_lbl.setText(f"Discovered {len(services)} GATT service(s).")
        for svc in services:
            svc_item = QTreeWidgetItem([svc.uuid, svc.description, "Service", ""])
            for ch in svc.characteristics:
                val = ch.value_hex
                if ch.value_utf8:
                    val = f"{val}  (\"{ch.value_utf8}\")"
                ch_item = QTreeWidgetItem([ch.uuid, ch.description, ", ".join(ch.properties), val])
                svc_item.addChild(ch_item)
            self.tree.addTopLevelItem(svc_item)
            svc_item.setExpanded(True)

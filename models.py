"""
models.py
Shared data structures and enums used across BlueHub's backend controllers and Qt6 UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class DeviceType(Enum):
    EARBUDS = "Earbuds"
    HEADPHONES = "Headphones"
    MOUSE = "Mouse"
    KEYBOARD = "Keyboard"
    CONTROLLER = "Controller"
    GENERIC = "Bluetooth Device"


class ConnectionStatus(Enum):
    CONNECTED = "Connected"
    PAIRED = "Paired"
    DISCONNECTED = "Disconnected"


@dataclass
class BatteryInfo:
    """
    Stores battery percentages.
    - `overall`: Standard Windows HFP / BLE GATT (0x2A19) battery reading.
    - `left`, `right`, `case`: Ready for split-battery protocols (e.g., OnePlus earbuds).
      When Windows only exposes a single HFP value, `overall` is populated and the UI
      gracefully indicates the single-channel reporting limitation.
    """
    overall: Optional[int] = None
    left: Optional[int] = None
    right: Optional[int] = None
    case: Optional[int] = None
    source: str = "Unavailable"

    @property
    def primary_level(self) -> Optional[int]:
        if self.overall is not None:
            return self.overall
        levels = [v for v in (self.left, self.right) if v is not None]
        return min(levels) if levels else None


@dataclass
class BluetoothDeviceInfo:
    device_id: str
    name: str
    address: str
    device_type: DeviceType = DeviceType.GENERIC
    status: ConnectionStatus = ConnectionStatus.PAIRED
    is_ble: bool = False
    battery: BatteryInfo = field(default_factory=BatteryInfo)

    @property
    def is_oneplus_buds(self) -> bool:
        n = self.name.lower()
        return "nord buds" in n or ("oneplus" in n and "buds" in n)

    @property
    def is_asus_mouse(self) -> bool:
        n = self.name.lower()
        return any(k in n for k in ("md100", "mw105", "marshmallow")) or ("asus" in n and "mouse" in n)


@dataclass
class GattCharacteristicInfo:
    uuid: str
    description: str
    properties: List[str]
    value_hex: str = ""
    value_utf8: str = ""


@dataclass
class GattServiceInfo:
    uuid: str
    description: str
    characteristics: List[GattCharacteristicInfo] = field(default_factory=list)


@dataclass
class AudioEndpoint:
    endpoint_id: str
    name: str
    is_input: bool
    is_default: bool = False
    profile_hint: str = "Other"  # "A2DP", "HFP", or "Other"

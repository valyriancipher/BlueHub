"""
bluetooth_manager.py
Asynchronous Windows Bluetooth manager combining WinRT, Windows PnP battery properties,
Bleak BLE GATT Battery Service (0x180F -> 0x2A19), and Windows Bluetooth Classic APIs.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import subprocess
from typing import Dict, List, Optional, Tuple

from bleak import BleakClient, BleakScanner

from models import (
    BatteryInfo,
    BluetoothDeviceInfo,
    ConnectionStatus,
    DeviceType,
    GattCharacteristicInfo,
    GattServiceInfo,
)

GATT_BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"

WINRT_AVAILABLE = False
try:
    from winrt.system import unbox_boolean, unbox_string, unbox_uint8
    from winrt.windows.devices.bluetooth import BluetoothDevice, BluetoothLEDevice
    from winrt.windows.devices.enumeration import DeviceInformation, DeviceInformationKind
    WINRT_AVAILABLE = True
except ImportError:
    try:
        from winsdk.windows.devices.bluetooth import BluetoothDevice, BluetoothLEDevice
        from winsdk.windows.devices.enumeration import DeviceInformation, DeviceInformationKind
        unbox_string = str
        unbox_boolean = bool
        unbox_uint8 = int
        WINRT_AVAILABLE = True
    except ImportError:
        WINRT_AVAILABLE = False


def format_mac(address_int: int) -> str:
    hex_str = f"{address_int:012X}"
    return ":".join(hex_str[i : i + 2] for i in range(0, 12, 2))


def classify_device_type(name: str) -> DeviceType:
    lower = name.lower()
    if any(k in lower for k in ("buds", "airpods", "earbud", "pods", "tws")):
        return DeviceType.EARBUDS
    if any(k in lower for k in ("headphone", "headset", "wh-1000", "bose", "jbl", "sony")):
        return DeviceType.HEADPHONES
    if any(k in lower for k in ("mouse", "md100", "mw105", "marshmallow", "mx master", "logi")):
        return DeviceType.MOUSE
    if any(k in lower for k in ("keyboard", "keychron", "k380")):
        return DeviceType.KEYBOARD
    if any(k in lower for k in ("controller", "xbox", "dualsense", "gamepad")):
        return DeviceType.CONTROLLER
    return DeviceType.GENERIC


class BluetoothManager:
    """Async manager for Windows Bluetooth Classic & BLE accessories."""

    PNP_BATTERY_KEY = "{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2"

    def __init__(self) -> None:
        self._active_ble_clients: Dict[str, BleakClient] = {}

    async def _query_pnp_bluetooth_batteries(self) -> Dict[str, int]:
        """
        Queries Windows PnP natively via WinRT DeviceInformationKind.DEVICE for
        DEVPKEY_Bluetooth_Battery ({104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2).
        Works instantaneously for both HFP earbuds (OnePlus Nord Buds 2r) and BLE mice (ASUS).
        """
        batteries: Dict[str, int] = {}
        if not WINRT_AVAILABLE:
            return batteries
        try:
            aqs = "System.Devices.Present:=System.StructuredQueryType.Boolean#True"
            infos = await DeviceInformation.find_all_async_with_kind_aqs_filter_and_additional_properties(
                aqs, [self.PNP_BATTERY_KEY], DeviceInformationKind.DEVICE
            )
            for info in infos:
                raw_val = info.properties.get(self.PNP_BATTERY_KEY)
                if raw_val is None:
                    continue
                try:
                    level = int(unbox_uint8(raw_val))
                except Exception:
                    try:
                        level = int(raw_val)
                    except Exception:
                        continue
                name = (info.name or "").strip().lower()
                if name and 0 <= level <= 100:
                    batteries[name] = level
        except Exception:
            pass
        return batteries

    async def read_ble_battery(self, address: str) -> Optional[int]:
        """Directly reads BLE GATT Battery Service (0x180F) -> Battery Level (0x2A19)."""
        try:
            async with BleakClient(address, timeout=5.0) as client:
                if not client.is_connected:
                    return None
                data = await client.read_gatt_char(GATT_BATTERY_LEVEL_UUID)
                if data and len(data) >= 1:
                    return int(data[0])
        except Exception:
            return None
        return None

    async def _discover_winrt_devices(self) -> List[BluetoothDeviceInfo]:
        """Enumerates all paired Bluetooth Classic and BLE devices via Windows Runtime."""
        devices_by_mac: Dict[str, BluetoothDeviceInfo] = {}
        if not WINRT_AVAILABLE:
            return []

        extra_props = [
            "System.Devices.Aep.DeviceAddress",
            "System.Devices.Aep.IsConnected",
        ]

        async def _collect(selector: str, is_ble: bool) -> None:
            try:
                infos = await DeviceInformation.find_all_async_aqs_filter_and_additional_properties(
                    selector, extra_props
                )
            except Exception:
                infos = await DeviceInformation.find_all_async_aqs_filter(selector)

            for info in infos:
                try:
                    name = info.name or ("Unknown BLE Device" if is_ble else "Unknown Bluetooth Device")
                    props = info.properties
                    raw_mac = props.get("System.Devices.Aep.DeviceAddress") if props else None
                    raw_conn = props.get("System.Devices.Aep.IsConnected") if props else None
                    try:
                        mac = unbox_string(raw_mac).upper() if raw_mac is not None else ""
                    except Exception:
                        mac = str(raw_mac).upper() if isinstance(raw_mac, str) else ""
                    try:
                        is_conn = bool(unbox_boolean(raw_conn)) if raw_conn is not None else False
                    except Exception:
                        is_conn = bool(raw_conn) if isinstance(raw_conn, bool) else False

                    # Enrich via BluetoothDevice / BluetoothLEDevice when available
                    if not mac:
                        try:
                            bt_obj = (
                                await BluetoothLEDevice.from_id_async(info.id)
                                if is_ble
                                else await BluetoothDevice.from_id_async(info.id)
                            )
                            if bt_obj:
                                mac = format_mac(bt_obj.bluetooth_address)
                                is_conn = is_conn or (int(bt_obj.connection_status) == 1)
                                name = bt_obj.name or name
                        except Exception:
                            pass

                    key = mac or info.id
                    existing = devices_by_mac.get(key)
                    if existing:
                        if is_ble:
                            existing.is_ble = True
                        if is_conn:
                            existing.status = ConnectionStatus.CONNECTED
                    else:
                        devices_by_mac[key] = BluetoothDeviceInfo(
                            device_id=info.id,
                            name=name,
                            address=mac or "Unknown",
                            device_type=classify_device_type(name),
                            status=ConnectionStatus.CONNECTED if is_conn else ConnectionStatus.PAIRED,
                            is_ble=is_ble,
                        )
                except Exception:
                    continue

        await _collect(BluetoothDevice.get_device_selector_from_pairing_state(True), is_ble=False)
        await _collect(BluetoothLEDevice.get_device_selector_from_pairing_state(True), is_ble=True)
        return list(devices_by_mac.values())

    async def scan_devices(self) -> List[BluetoothDeviceInfo]:
        """Full async discovery and battery refresh."""
        winrt_task = asyncio.create_task(self._discover_winrt_devices())
        pnp_batt_task = asyncio.create_task(self._query_pnp_bluetooth_batteries())
        devices, pnp_batteries = await asyncio.gather(winrt_task, pnp_batt_task)

        if not devices:
            try:
                found = await BleakScanner.discover(timeout=3.0)
                for d in found:
                    if not d.name:
                        continue
                    devices.append(
                        BluetoothDeviceInfo(
                            device_id=d.address,
                            name=d.name,
                            address=d.address,
                            device_type=classify_device_type(d.name),
                            status=ConnectionStatus.DISCONNECTED,
                            is_ble=True,
                        )
                    )
            except Exception:
                pass

        ble_read_tasks: List[Tuple[BluetoothDeviceInfo, asyncio.Task]] = []
        for dev in devices:
            dev_lower = dev.name.lower()
            matched_level: Optional[int] = None
            for pnp_name, level in pnp_batteries.items():
                if dev_lower in pnp_name or pnp_name in dev_lower:
                    matched_level = level
                    break

            if matched_level is not None:
                dev.battery = BatteryInfo(overall=matched_level, source="Windows PnP / HFP")
            elif dev.is_ble and dev.status == ConnectionStatus.CONNECTED:
                ble_read_tasks.append((dev, asyncio.create_task(self.read_ble_battery(dev.address))))

        for dev, task in ble_read_tasks:
            try:
                level = await task
                if level is not None:
                    dev.battery = BatteryInfo(overall=level, source="BLE GATT (0x180F)")
            except Exception:
                pass

        devices.sort(
            key=lambda d: (
                0 if d.status == ConnectionStatus.CONNECTED else 1,
                0 if (d.is_oneplus_buds or d.is_asus_mouse) else 1,
                d.name.lower(),
            )
        )
        return devices

    async def inspect_gatt_services(self, address: str) -> List[GattServiceInfo]:
        """Enumerates all GATT services & characteristics of a BLE device."""
        results: List[GattServiceInfo] = []
        async with BleakClient(address, timeout=10.0) as client:
            for service in client.services:
                chars: List[GattCharacteristicInfo] = []
                for char in service.characteristics:
                    val_hex = ""
                    val_utf8 = ""
                    if "read" in char.properties:
                        try:
                            raw = await client.read_gatt_char(char.uuid)
                            val_hex = raw.hex(" ").upper()
                            decoded = raw.decode("utf-8", errors="ignore").strip("\x00 ")
                            val_utf8 = decoded if decoded.isprintable() else ""
                        except Exception as exc:
                            val_hex = f"<read error: {exc}>"
                    chars.append(
                        GattCharacteristicInfo(
                            uuid=char.uuid,
                            description=char.description or "Vendor / Custom Characteristic",
                            properties=list(char.properties),
                            value_hex=val_hex,
                            value_utf8=val_utf8,
                        )
                    )
                results.append(
                    GattServiceInfo(
                        uuid=service.uuid,
                        description=service.description or "Vendor / Custom Service",
                        characteristics=chars,
                    )
                )
        return results

    async def connect_device(self, device: BluetoothDeviceInfo) -> Tuple[bool, str]:
        if device.is_ble:
            try:
                client = BleakClient(device.address, timeout=8.0)
                await client.connect()
                if client.is_connected:
                    self._active_ble_clients[device.address] = client
                    return True, f"Connected to {device.name} via BLE."
                return False, f"Could not establish BLE link to {device.name}."
            except Exception as exc:
                return False, f"BLE connect failed for {device.name}: {exc}"

        ok = await asyncio.to_thread(self._toggle_classic_audio_service, device.address, True)
        if ok:
            return True, f"Connection requested for {device.name}."
        return (
            False,
            f"Windows restricted direct Classic reconnect for {device.name}. "
            "Ensure the earbuds are out of the case or use Windows Quick Settings (Win+K).",
        )

    async def disconnect_device(self, device: BluetoothDeviceInfo) -> Tuple[bool, str]:
        if device.address in self._active_ble_clients:
            try:
                client = self._active_ble_clients.pop(device.address)
                await client.disconnect()
                return True, f"Disconnected BLE session for {device.name}."
            except Exception as exc:
                return False, f"BLE disconnect error: {exc}"

        ok = await asyncio.to_thread(self._toggle_classic_audio_service, device.address, False)
        if ok:
            return True, f"Disconnected {device.name}."
        return (
            False,
            f"Windows requires elevated or Settings-level disconnect for {device.name}.",
        )

    @staticmethod
    def _toggle_classic_audio_service(mac_str: str, enable: bool) -> bool:
        try:
            bth = ctypes.WinDLL("bthprops.cpl")

            class SYSTEMTIME(ctypes.Structure):
                _fields_ = [
                    ("wYear", ctypes.c_uint16), ("wMonth", ctypes.c_uint16),
                    ("wDayOfWeek", ctypes.c_uint16), ("wDay", ctypes.c_uint16),
                    ("wHour", ctypes.c_uint16), ("wMinute", ctypes.c_uint16),
                    ("wSecond", ctypes.c_uint16), ("wMilliseconds", ctypes.c_uint16),
                ]

            class BLUETOOTH_DEVICE_INFO(ctypes.Structure):
                _fields_ = [
                    ("dwSize", ctypes.c_uint32),
                    ("Address", ctypes.c_uint64),
                    ("ulClassofDevice", ctypes.c_uint32),
                    ("fConnected", ctypes.c_int),
                    ("fRemembered", ctypes.c_int),
                    ("fAuthenticated", ctypes.c_int),
                    ("stLastSeen", SYSTEMTIME),
                    ("stLastUsed", SYSTEMTIME),
                    ("szName", ctypes.c_wchar * 248),
                ]

            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", ctypes.c_uint32),
                    ("Data2", ctypes.c_uint16),
                    ("Data3", ctypes.c_uint16),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            def make_bt_guid(short_uuid: int) -> GUID:
                tail = (ctypes.c_ubyte * 8)(0x80, 0x00, 0x00, 0x80, 0x5F, 0x9B, 0x34, 0xFB)
                return GUID(short_uuid, 0x0000, 0x1000, tail)

            mac_int = int(mac_str.replace(":", ""), 16)
            dev_info = BLUETOOTH_DEVICE_INFO()
            dev_info.dwSize = ctypes.sizeof(BLUETOOTH_DEVICE_INFO)
            dev_info.Address = mac_int

            flag = 0x01 if enable else 0x00
            any_success = False
            for short_uuid in (0x110B, 0x111E):
                guid = make_bt_guid(short_uuid)
                res = bth.BluetoothSetServiceState(
                    None, ctypes.byref(dev_info), ctypes.byref(guid), flag
                )
                if res == 0:
                    any_success = True
            return any_success
        except Exception:
            return False

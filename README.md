<p align="center">
  <img src="bluehub_logo.png" alt="BlueHub Logo" width="96" height="96" />
</p>

<h1 align="center">BlueHub</h1>

<p align="center">
  A modern Windows 11 Bluetooth Control Center built with Python 3.12, PySide6 (Qt6), Windows Runtime (WinRT), and Bleak.
</p>

## Features

- **Unified Bluetooth Dashboard:** Automatically discovers paired and connected Bluetooth Classic & BLE accessories via WinRT, displaying real-time connection status, battery levels, device type badges, and one-click Connect / Disconnect controls.
- **OnePlus Nord Buds 2r Panel:**
  - Live battery monitoring via Windows PnP / HFP telemetry (with UI slots ready for Left, Right, and Charging Case).
  - One-click **High-Quality Stereo (A2DP)** vs **Hands-Free Call Mode (HFP)** switcher and default output/microphone selector using Windows Core Audio (`pycaw` + `IPolicyConfig`).
  - 10-band **Sound Master Equalizer** presets (*Balanced*, *Bold*, *Serenade*, *Bass*) with live Equalizer APO integration.
  - Clear labeling for proprietary OnePlus controls (touch remapping & OTA firmware) plus direct jump to the GATT Inspector.
- **Asus Marshmallow Mouse (MD100 / MW105) Panel:**
  - Live BLE battery monitoring (`0x180F` / Windows PnP).
  - Instant Windows pointer controls via `user32.dll` (`SystemParametersInfoW`): cursor speed (1–20), scroll wheel lines, primary button swap, Enhance Pointer Precision toggle, and sensitivity presets.
- **BLE GATT Inspector:** Scan any BLE accessory's GATT services, characteristics, properties, and raw hex/UTF-8 values to explore vendor UUIDs.
- **Background Quality-of-Life:**
  - Minimizes to the Windows system tray with a live right-click battery menu.
  - Native Windows 11 toast notifications when any connected device drops below 20% battery.
  - Non-blocking asynchronous polling via `qasync`.

## Project Structure

```text
BlueHub/
├── main.py                  # Entry point, qasync event loop, navigation rail, tray & toast alerts
├── models.py                # Shared dataclasses & enums
├── bluetooth_manager.py     # Async WinRT + Bleak Bluetooth discovery, battery & GATT inspector
├── audio_controller.py      # Windows Core Audio endpoint switcher & Equalizer APO bridge
├── mouse_controller.py      # Windows User32 ctypes pointer & scroll controller
├── ui_components.py         # Windows 11 Fluent Dark QSS theme, BatteryRingWidget & DeviceCard
├── panels.py                # Dashboard, OnePlus Buds, Asus Mouse & GATT Inspector panels
├── bluehub_logo.png         # App logo
├── bluehub.ico              # Multi-resolution Windows icon
├── Launch_BlueHub.bat       # One-click launcher
└── requirements.txt         # Python 3.11+ dependencies
```

## Quick Start (Windows 11)

```powershell
# 1. Clone the repository
git clone https://github.com/valyriancipher/BlueHub.git
cd BlueHub

# 2. Create and activate a virtual environment (Python 3.11+)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 4. Launch BlueHub
python main.py
```

### Optional: System-Wide Equalizer (Equalizer APO)
1. Install **Equalizer APO** and enable it for your Bluetooth Stereo device in the Configurator, then reboot.
2. Add `Include: bluehub_eq.txt` to `C:\Program Files\EqualizerAPO\config\config.txt`.
3. Click **Apply EQ to Windows** in BlueHub to update your EQ curve in real time.

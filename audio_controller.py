"""
audio_controller.py
Controls Windows Core Audio endpoints (A2DP Stereo vs HFP Hands-Free switching,
default output/microphone selection) via pycaw + Windows IPolicyConfig COM interface,
and writes real-time Equalizer APO preset configurations.
"""

from __future__ import annotations

import ctypes
from ctypes import POINTER, c_int, c_void_p, wintypes
from pathlib import Path
from typing import List, Optional, Tuple

import comtypes
from comtypes import COMMETHOD, GUID, IUnknown
from pycaw.constants import EDataFlow, ERole
from pycaw.pycaw import AudioUtilities

from models import AudioEndpoint

EQ_FREQUENCIES = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]

EQ_PRESETS: dict[str, dict] = {
    "Balanced": {
        "description": "Neutral, natural tuning across lows, mids, and highs.",
        "gains": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    },
    "Bold": {
        "description": "Punchier sub-bass and crisp treble for energetic pop & rock.",
        "gains": [3.5, 3.0, 1.5, 0.0, -0.5, 0.5, 2.0, 3.0, 3.5, 2.5],
    },
    "Serenade": {
        "description": "Vocal-forward mids with smooth highs for podcasts & acoustics.",
        "gains": [-1.5, -1.0, 0.0, 1.5, 3.0, 3.5, 2.5, 1.0, 0.0, -0.5],
    },
    "Bass": {
        "description": "Deep low-end boost tailored for EDM, hip-hop, and movies.",
        "gains": [6.0, 5.5, 4.0, 2.0, 0.0, -0.5, 0.0, 1.0, 1.5, 1.0],
    },
}

CLSID_POLICY_CONFIG_CLIENT = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")
IID_IPOLICY_CONFIG = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")


class IPolicyConfig(IUnknown):
    """Exact COM vtable definition so SetDefaultEndpoint resolves at the right slot."""

    _iid_ = IID_IPOLICY_CONFIG
    _methods_ = [
        COMMETHOD([], ctypes.HRESULT, "GetMixFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["out"], POINTER(c_void_p), "ppFormat")),
        COMMETHOD([], ctypes.HRESULT, "GetDeviceFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], c_int, "bDefault"), (["out"], POINTER(c_void_p), "ppFormat")),
        COMMETHOD([], ctypes.HRESULT, "ResetDeviceFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId")),
        COMMETHOD([], ctypes.HRESULT, "SetDeviceFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], c_void_p, "pEndpointFormat"), (["in"], c_void_p, "pMixFormat")),
        COMMETHOD([], ctypes.HRESULT, "GetProcessingPeriod", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], c_int, "bDefault"), (["out"], c_void_p, "pmftDefaultPeriod"), (["out"], c_void_p, "pmftMinimumPeriod")),
        COMMETHOD([], ctypes.HRESULT, "SetProcessingPeriod", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], c_void_p, "pmftPeriod")),
        COMMETHOD([], ctypes.HRESULT, "GetShareMode", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["out"], c_void_p, "pMode")),
        COMMETHOD([], ctypes.HRESULT, "SetShareMode", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], c_void_p, "pMode")),
        COMMETHOD([], ctypes.HRESULT, "GetPropertyValue", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], c_void_p, "key"), (["out"], c_void_p, "pv")),
        COMMETHOD([], ctypes.HRESULT, "SetPropertyValue", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], c_void_p, "key"), (["in"], c_void_p, "pv")),
        COMMETHOD([], ctypes.HRESULT, "SetDefaultEndpoint", (["in"], wintypes.LPCWSTR, "wszDeviceId"), (["in"], wintypes.DWORD, "role")),
        COMMETHOD([], ctypes.HRESULT, "SetEndpointVisibility", (["in"], wintypes.LPCWSTR, "wszDeviceId"), (["in"], c_int, "bVisible")),
    ]


class AudioController:
    """Manages Windows playback/recording endpoints and Equalizer APO preset files."""

    EQUALIZER_APO_DIR = Path(r"C:\Program Files\EqualizerAPO\config")
    FALLBACK_EQ_DIR = Path(__file__).resolve().parent / "eq_profiles"

    @staticmethod
    def _infer_profile(name: str) -> str:
        lower = name.lower()
        if "hands-free" in lower or "ag audio" in lower or "headset" in lower:
            return "HFP"
        if "stereo" in lower or "headphones" in lower:
            return "A2DP"
        return "Other"

    def _get_default_id(self, is_input: bool) -> Optional[str]:
        try:
            enumerator = AudioUtilities.GetDeviceEnumerator()
            flow = EDataFlow.eCapture.value if is_input else EDataFlow.eRender.value
            dev = enumerator.GetDefaultAudioEndpoint(flow, ERole.eMultimedia.value)
            return dev.GetId() if dev else None
        except Exception:
            return None

    def list_endpoints(self) -> Tuple[List[AudioEndpoint], List[AudioEndpoint]]:
        """Returns (output_endpoints, input_endpoints) for all active Windows audio devices."""
        outputs: List[AudioEndpoint] = []
        inputs: List[AudioEndpoint] = []
        try:
            comtypes.CoInitialize()
            default_out = self._get_default_id(is_input=False)
            default_in = self._get_default_id(is_input=True)

            all_devices = AudioUtilities.GetAllDevices()
            for dev in all_devices:
                if getattr(dev, "state", None) is None or dev.state.value != 1:
                    continue
                name = dev.FriendlyName or "Unnamed Audio Device"
                dev_id = dev.id
                is_input = dev_id.startswith("{0.0.1.")
                endpoint = AudioEndpoint(
                    endpoint_id=dev_id,
                    name=name,
                    is_input=is_input,
                    is_default=(dev_id == (default_in if is_input else default_out)),
                    profile_hint=self._infer_profile(name),
                )
                if is_input:
                    inputs.append(endpoint)
                else:
                    outputs.append(endpoint)
        except Exception:
            pass
        return outputs, inputs

    def set_default_endpoint(self, endpoint_id: str) -> bool:
        """Switches the Windows default audio endpoint across Console, Multimedia & Communications."""
        try:
            comtypes.CoInitialize()
            policy_config = comtypes.CoCreateInstance(
                CLSID_POLICY_CONFIG_CLIENT, interface=IPolicyConfig
            )
            for role in (0, 1, 2):
                policy_config.SetDefaultEndpoint(endpoint_id, role)
            return True
        except Exception:
            return False

    def switch_bluetooth_profile(self, device_keyword: str, target_mode: str) -> Tuple[bool, str]:
        """Switches a Bluetooth headset/earbuds between A2DP Stereo and HFP Hands-Free."""
        outputs, inputs = self.list_endpoints()
        kw = device_keyword.lower()

        matching_outputs = [e for e in outputs if kw in e.name.lower()]
        if not matching_outputs:
            return False, f"No active audio output found matching '{device_keyword}'."

        target_out = next(
            (e for e in matching_outputs if e.profile_hint == target_mode),
            matching_outputs[0],
        )
        ok_out = self.set_default_endpoint(target_out.endpoint_id)

        if target_mode == "HFP":
            matching_inputs = [e for e in inputs if kw in e.name.lower()]
            if matching_inputs:
                self.set_default_endpoint(matching_inputs[0].endpoint_id)
                return ok_out, f"Switched to Hands-Free (HFP): {target_out.name} + Mic enabled."
            return ok_out, f"Switched output to {target_out.name} (no separate HFP mic found)."

        return ok_out, f"Switched to High-Quality Stereo (A2DP): {target_out.name}."

    def apply_eq_preset(
        self, preset_name: str, custom_gains: Optional[List[float]] = None
    ) -> Tuple[bool, str]:
        """Writes a live Equalizer APO GraphicEQ profile (`bluehub_eq.txt`)."""
        gains = (
            custom_gains
            if custom_gains is not None
            else EQ_PRESETS.get(preset_name, EQ_PRESETS["Balanced"])["gains"]
        )
        pairs = "; ".join(f"{freq} {gain:+.1f}" for freq, gain in zip(EQ_FREQUENCIES, gains))
        max_boost = max(0.0, max(gains))
        preamp = -round(max_boost * 0.7, 1)

        content = (
            f"# Generated automatically by BlueHub — Preset: {preset_name}\n"
            f"Preamp: {preamp:.1f} dB\n"
            f"GraphicEQ: {pairs}\n"
        )

        if self.EQUALIZER_APO_DIR.exists():
            target_file = self.EQUALIZER_APO_DIR / "bluehub_eq.txt"
            try:
                target_file.write_text(content, encoding="utf-8")
                return True, f"Applied '{preset_name}' live to Equalizer APO ({target_file})."
            except PermissionError:
                pass

        self.FALLBACK_EQ_DIR.mkdir(parents=True, exist_ok=True)
        fallback_file = self.FALLBACK_EQ_DIR / "bluehub_eq.txt"
        fallback_file.write_text(content, encoding="utf-8")
        return (
            True,
            f"Saved '{preset_name}' to {fallback_file}. Install Equalizer APO and add "
            f"'Include: {fallback_file}' to config.txt to activate system-wide.",
        )

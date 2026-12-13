"""Enumeracao e selecao de dispositivos via sounddevice/PortAudio."""

from __future__ import annotations


def list_devices() -> dict[str, list[dict]]:
    import sounddevice as sd

    hostapis = sd.query_hostapis()
    result: dict[str, list[dict]] = {"inputs": [], "outputs": []}
    for device in sd.query_devices():
        label = f"{device['name']}, {hostapis[device['hostapi']]['name']}"
        entry = {"id": label, "name": label}
        if device["max_input_channels"] > 0:
            result["inputs"].append(entry)
        if device["max_output_channels"] > 0:
            result["outputs"].append(entry)
    return result

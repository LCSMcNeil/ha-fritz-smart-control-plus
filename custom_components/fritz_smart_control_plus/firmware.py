"""Read-only inventory of physical devices. Return only panel display fields."""

from . import api


def label(value):
    return value.strip() if isinstance(value, str) else ""


def inventory(cfg):
    with api.session(cfg) as call:
        return inventory_from(call)


def inventory_from(call):
    devices = call("overview/devices")
    if not isinstance(devices, list) or any(not isinstance(d, dict) for d in devices):
        raise api.Problem("connection")
    result = []
    for device in devices:
        connected = device.get("isConnected")
        offered = device.get("isUpdateAvailable")
        result.append(
            {
                "name": label(device.get("name")) or "Ohne Namen",
                "model": label(device.get("productName")) or "Unbekanntes Modell",
                "version": label(device.get("firmwareVersion")) or None,
                "connected": connected if type(connected) is bool else None,
                "available": offered if type(offered) is bool else None,
            }
        )
    return sorted(
        result,
        key=lambda d: (
            d["available"] is not True,
            d["model"].casefold(),
            d["name"].casefold(),
        ),
    )

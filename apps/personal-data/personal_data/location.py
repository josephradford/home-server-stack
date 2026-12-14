"""When OwnTracks last reported. Only the fix time is read, never coordinates."""

import json
from urllib.request import urlopen


def latest_fix(url: str, timeout: float = 5) -> float | None:
    """Newest `tst` across the recorder's devices, or None if it cannot be read."""
    if not url:
        return None
    try:
        with urlopen(f"{url}/api/0/last", timeout=timeout) as response:
            devices = json.load(response)
        times = [d["tst"] for d in devices if isinstance(d, dict) and isinstance(d.get("tst"), (int, float))]
    except (OSError, ValueError, TypeError):
        return None
    return max(times, default=None)

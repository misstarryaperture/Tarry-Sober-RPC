import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path


SOBER_LOGS_DIR = Path.home() / ".var" / "app" / "org.vinegarhq.Sober" / "data" / "sober" / "sober_logs"
_GAME_CACHE = {}

JOIN_PATTERNS = [
    re.compile(r"Joining game ['\"][^'\"]+['\"] place (\d+)", re.IGNORECASE),
    re.compile(r"\bplaceid[:=]\s*(\d+)", re.IGNORECASE),
    re.compile(r"\"place_id\"\s*:\s*\"(\d+)\"", re.IGNORECASE),
]

LEAVE_PATTERNS = [
    re.compile(r"nativeAppBridgeV2LeaveGame", re.IGNORECASE),
    re.compile(r"leaveUGCGame", re.IGNORECASE),
    re.compile(r"UgcExperienceController:\s*stop", re.IGNORECASE),
    re.compile(r"Disconnected from server for reason:", re.IGNORECASE),
]


def get_distro_name():
    os_release = Path("/etc/os-release")
    if not os_release.exists():
        return "Linux"

    data = {}
    for line in os_release.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in line:
            key, val = line.split("=", 1)
            data[key.strip()] = val.strip().strip('"').strip("'")

    return data.get("PRETTY_NAME") or data.get("NAME") or "Linux"


def get_kernel_name():
    return os.uname().release


def get_session_name():
    session_type = os.environ.get("XDG_SESSION_TYPE", "").strip()
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").strip() or os.environ.get("DESKTOP_SESSION", "").strip()

    if desktop and session_type:
        return f"{desktop} ({session_type})"
    if session_type:
        return session_type
    if desktop:
        return desktop

    try:
        result = subprocess.run(
            ["loginctl", "show-session", os.environ.get("XDG_SESSION_ID", "auto"), "-p", "Type"],
            capture_output=True,
            text=True,
            check=False,
        )
        for line in result.stdout.splitlines():
            if line.startswith("Type=") and line.split("=", 1)[1].strip():
                return line.split("=", 1)[1].strip()
    except OSError:
        pass

    return "Unknown Session"


def get_mode_value(mode_label):
    if mode_label == "By Distro":
        return get_distro_name()
    if mode_label == "By Kernel":
        return get_kernel_name()
    if mode_label == "By Session":
        return get_session_name()
    return get_distro_name()


def is_sober_running():
    try:
        flatpak_out = subprocess.run(
            ["flatpak", "ps", "--columns=application"],
            capture_output=True,
            text=True,
            check=False,
        )
        if "org.vinegarhq.Sober" in flatpak_out.stdout:
            return True
    except OSError:
        pass

    for pid_dir in Path("/proc").iterdir():
        if not pid_dir.name.isdigit():
            continue
        cmdline_path = pid_dir / "cmdline"
        try:
            cmd = cmdline_path.read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="ignore").strip()
            if "sober" in cmd.lower() and "tarry-sober-rpc" not in cmd.lower():
                return True
        except OSError:
            continue

    return False


def _find_latest_sober_log():
    if not SOBER_LOGS_DIR.exists():
        return None
    logs = list(SOBER_LOGS_DIR.glob("*.log"))
    if not logs:
        return None
    return max(logs, key=lambda p: p.stat().st_mtime)


def get_active_place_id():
    if not is_sober_running():
        return None

    latest_log = _find_latest_sober_log()
    if not latest_log:
        return None

    try:
        lines = latest_log.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return None

    current_place_id = None
    for line in lines:
        for pattern in JOIN_PATTERNS:
            match = pattern.search(line)
            if match:
                pid = match.group(1)
                if pid != "0":
                    current_place_id = pid
                break

        for leave_pat in LEAVE_PATTERNS:
            if leave_pat.search(line):
                current_place_id = None
                break

    return current_place_id


def fetch_experience_info(place_id):
    if place_id in _GAME_CACHE:
        return _GAME_CACHE[place_id]

    info = {
        "place_id": place_id,
        "name": f"Place {place_id}",
        "icon_url": None,
    }

    try:
        uni_url = f"https://apis.roblox.com/universes/v1/places/{place_id}/universe"
        with urllib.request.urlopen(uni_url, timeout=4) as resp:
            uni_data = json.loads(resp.read().decode("utf-8"))
        universe_id = uni_data.get("universeId")

        if universe_id:
            game_url = f"https://games.roblox.com/v1/games?universeIds={universe_id}"
            with urllib.request.urlopen(game_url, timeout=4) as resp:
                game_data = json.loads(resp.read().decode("utf-8"))
            items = game_data.get("data") or []
            if items and items[0].get("name"):
                info["name"] = items[0]["name"]

            thumb_url = (
                f"https://thumbnails.roblox.com/v1/games/icons"
                f"?universeIds={universe_id}&returnPolicy=PlaceHolder&size=512x512&format=Png&isCircular=false"
            )
            with urllib.request.urlopen(thumb_url, timeout=4) as resp:
                thumb_data = json.loads(resp.read().decode("utf-8"))
            thumbs = thumb_data.get("data") or []
            if thumbs and thumbs[0].get("imageUrl"):
                info["icon_url"] = thumbs[0]["imageUrl"]
    except Exception:
        pass

    _GAME_CACHE[place_id] = info
    return info


def get_sober_activity():
    if not is_sober_running():
        return {"in_game": False, "sober_running": False, "place_id": None, "name": None, "icon_url": None}

    place_id = get_active_place_id()
    if not place_id:
        return {"in_game": False, "sober_running": True, "place_id": None, "name": None, "icon_url": None}

    info = fetch_experience_info(place_id)
    return {
        "in_game": True,
        "sober_running": True,
        "place_id": place_id,
        "name": info["name"],
        "icon_url": info["icon_url"],
    }

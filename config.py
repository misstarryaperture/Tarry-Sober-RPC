import json
from pathlib import Path


CONFIG_DIR = Path.home() / ".config" / "tarry-sober-rpc"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULT_CONFIG = {
    "client_id": "",
    "mode_index": 0,
}


def load_config():
    if not CONFIG_FILE.exists():
        return dict(DEFAULT_CONFIG)

    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_CONFIG)

    merged = dict(DEFAULT_CONFIG)
    if isinstance(data, dict):
        if isinstance(data.get("client_id"), str):
            merged["client_id"] = data["client_id"]
        if isinstance(data.get("mode_index"), int) and 0 <= data["mode_index"] <= 2:
            merged["mode_index"] = data["mode_index"]
    return merged


def save_config(client_id, mode_index):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "client_id": client_id.strip(),
        "mode_index": int(mode_index),
    }
    CONFIG_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")

import asyncio
import os
import threading
import time
from pathlib import Path
from pypresence import Presence


def _find_discord_ipc_pipe():
    runtime_dir = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    candidate_dirs = [
        runtime_dir,
        runtime_dir / "app" / "com.discordapp.Discord",
        runtime_dir / "app" / "dev.vencord.Vesktop",
        runtime_dir / "snap.discord",
    ]
    for directory in candidate_dirs:
        if not directory.exists():
            continue
        for index in range(10):
            pipe = directory / f"discord-ipc-{index}"
            if pipe.exists():
                return str(pipe)
    return None


class SoberRPCClient:
    def __init__(self):
        self._rpc = None
        self._client_id = None
        self._connected = False
        self._lock = threading.Lock()
        self._last_signature = None
        self._session_start = int(time.time())

    @property
    def is_connected(self):
        return self._connected

    def connect(self, client_id):
        client_id = (client_id or "").strip()
        if not client_id or not client_id.isdigit():
            return False, "invalid discord application id"

        with self._lock:
            if self._connected and self._client_id == client_id:
                return True, "Connected"

            self._disconnect_locked()
            self._client_id = client_id

            pipe_path = _find_discord_ipc_pipe()
            if not pipe_path:
                return False, "discord is not running mate.."

            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                rpc = Presence(client_id, pipe=0)
                rpc.sock_writer = None
                rpc.ipc_path = pipe_path
                rpc.connect()
                self._rpc = rpc
                self._connected = True
                self._last_signature = None
                return True, "connected to discord.."
            except Exception as exc:
                self._rpc = None
                self._connected = False
                return False, f"failed to connect: {exc}"

    def update_activity(self, client_id, activity, mode_label, mode_value):
        ok, msg = self.connect(client_id)
        if not ok:
            return False, msg

        on_line = f"On {mode_value}" if mode_value else "On.."

        if activity.get("in_game"):
            details = f"Playing {activity['name']}"
            state = on_line
            large_image = activity.get("icon_url") or "sober"
            large_text = activity["name"]
            small_text = on_line
            signature = ("in_game", activity.get("place_id"), mode_label, mode_value)
        else:
            details = "Inactive"
            state = on_line
            large_image = "sober"
            large_text = "Not in a game"
            small_text = on_line
            signature = ("inactive", None, mode_label, mode_value)

        with self._lock:
            if signature != self._last_signature:
                self._session_start = int(time.time())
                self._last_signature = signature

            payload = {
                "details": details[:128],
                "state": state[:128],
                "start": self._session_start,
                "large_image": large_image,
                "large_text": large_text[:128],
                "small_text": small_text[:128],
            }

            try:
                self._rpc.update(**payload)
                return True, details
            except Exception as exc:
                self._disconnect_locked()
                return False, f"an rpc error: {exc}"

    def _disconnect_locked(self):
        if self._rpc is not None:
            try:
                self._rpc.clear()
            except Exception:
                pass
            try:
                self._rpc.close()
            except Exception:
                pass
        self._rpc = None
        self._connected = False
        self._last_signature = None

    def stop(self):
        with self._lock:
            self._disconnect_locked()

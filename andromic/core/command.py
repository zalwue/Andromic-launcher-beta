"""Construction of the Java command line with argument sanitization."""
from __future__ import annotations

import os
import re
import shlex
import sys
from pathlib import Path
from typing import Iterable, List, Optional

from .. import __version__
from .accounts import offline_uuid
from .paths import ASSETS, LIBRARIES
from .rules import expand_args
from .servers import validate_address as servers_validate_address
from .system import CLASSPATH_SEP, OS

_G1_FLAGS = [
    "-XX:+UseG1GC",
    "-XX:+ParallelRefProcEnabled",
    "-XX:MaxGCPauseMillis=200",
    "-XX:+DisableExplicitGC",
    "-XX:+UseStringDeduplication",
]

_FORBIDDEN_JVM_PREFIXES = (
    "-xx:onoutofmemoryerror",
    "-xx:onerror",
    "-xx:onuncaughtexception",
    "-javaagent:",
    "-agentpath:",
    "-agentlib:",
    "-xrun",
)
_SHELL_META_RE = re.compile(r"[\x00\r\n;`]|&&|\|\||\$\(")


def safe_command_path(path) -> str:
    """Normalize a path for argv execution without control chars or null bytes."""
    text = str(path or "")
    if _SHELL_META_RE.search(text):
        raise ValueError("Unsafe characters in path")
    return os.path.abspath(text)


def sanitize_jvm_args(value) -> List[str]:
    """Parse and sanitize user-supplied JVM flags against command/agent injection."""
    if not value:
        return []
    if isinstance(value, str):
        if _SHELL_META_RE.search(value):
            raise ValueError("Unsafe characters in JVM arguments")
        tokens = shlex.split(value, posix=(OS != "windows"))
    else:
        tokens = [str(item) for item in value]
    cleaned: List[str] = []
    for token in tokens:
        text = str(token).strip()
        if not text:
            continue
        if _SHELL_META_RE.search(text):
            raise ValueError(f"Unsafe JVM argument rejected: {text}")
        lower = text.lower()
        if any(lower.startswith(prefix) for prefix in _FORBIDDEN_JVM_PREFIXES):
            raise ValueError(f"Dangerous JVM flag rejected: {text}")
        cleaned.append(text)
    return cleaned


def _dedupe(items: Iterable[str]) -> List[str]:
    result, seen = [], set()
    for item in items:
        text = str(item)
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def build_command(version: dict, version_id: str, java: str, settings: dict, nick: str,
                  game_dir, classpath: List[str], natives_dir, asset_index: str,
                  server: str = "", extra_jvm: List[str] = (),
                  account: Optional[dict] = None, authlib_injector: str = "") -> List[str]:
    classpath_str = CLASSPATH_SEP.join(_dedupe(classpath))
    width = str(settings.get("width", "1280"))
    height = str(settings.get("height", "720"))
    is_ely = bool(account and account.get("type") == "ely")
    profile_uuid = (str(account.get("uuid", "")).replace("-", "") if is_ely
                    else offline_uuid(nick).replace("-", ""))
    mapping = {
        "auth_player_name": str(account.get("nick", nick)) if is_ely else nick,
        "version_name": version_id,
        "game_directory": str(game_dir),
        "assets_root": str(ASSETS),
        "assets_index_name": asset_index,
        "auth_uuid": profile_uuid,
        "auth_access_token": str(account.get("accessToken", "")) if is_ely else "0",
        "auth_session": "0",
        "clientid": "0",
        "auth_xuid": "0",
        "user_type": "mojang" if is_ely else "legacy",
        "version_type": version.get("type", "release"),
        "user_properties": "{}",
        "natives_directory": str(natives_dir),
        "launcher_name": "Andromic",
        "launcher_version": __version__,
        "classpath": classpath_str,
        "library_directory": str(LIBRARIES),
        "classpath_separator": CLASSPATH_SEP,
        "game_assets": str(ASSETS / "virtual" / "legacy"),
        "resolution_width": width,
        "resolution_height": height,
        "quickPlayMultiplayer": server,
        "quickPlayPath": "", "quickPlaySingleplayer": "", "quickPlayRealms": "",
        "path": "",
    }
    supports_quick_play = "is_quick_play_multiplayer" in str(version.get("arguments", {}))
    features = {
        "has_custom_resolution": False,
        "is_quick_play_multiplayer": bool(server) and supports_quick_play,
    }

    if "arguments" in version:
        jvm = expand_args(version["arguments"].get("jvm", []), features, mapping)
        game = expand_args(version["arguments"].get("game", []), features, mapping)
        if not any(arg == "-cp" or arg == "-classpath" for arg in jvm):
            jvm.extend(["-cp", classpath_str])
        if not any(arg.startswith("-Djava.library.path=") for arg in jvm):
            jvm.insert(0, f"-Djava.library.path={natives_dir}")
    else:
        jvm = [f"-Djava.library.path={natives_dir}", "-cp", classpath_str]
        game = expand_args(version.get("minecraftArguments", "").split(), features, mapping)

    if is_ely:
        if not authlib_injector:
            raise ValueError("Для аккаунта Ely.by не указан authlib-injector.")
        jvm.insert(0, f"-javaagent:{safe_command_path(authlib_injector)}=ely.by")

    if settings.get("fullscreen"):
        game.append("--fullscreen")
    else:
        game += ["--width", width, "--height", height]
    if server and not supports_quick_play:
        try:
            host, port = servers_validate_address(server)
        except ValueError:
            if _SHELL_META_RE.search(str(server)):
                raise ValueError("Unsafe characters in server address")
            host, port = server, 25565
        game += ["--server", host, "--port", str(port or 25565)]

    memory = [f"-Xmx{settings.get('ram', 4096)}M",
              f"-Xms{min(int(settings.get('ram', 4096)), 1024)}M"]
    tuning = list(_G1_FLAGS) if settings.get("optimize_jvm") else []
    user_args = sanitize_jvm_args(settings.get("jvm_args", ""))
    trusted_extra = [str(a) for a in (extra_jvm or ()) if str(a)]
    platform_args: List[str] = ["-Dfile.encoding=UTF-8"]
    if OS == "osx":
        if "-XstartOnFirstThread" not in user_args and "-XstartOnFirstThread" not in jvm:
            platform_args.append("-XstartOnFirstThread")
        platform_args.append("-Xdock:name=Minecraft")
        resource_root = Path(getattr(
            sys, "_MEIPASS", Path(__file__).resolve().parents[2]
        ))
        dock_icon = resource_root / "assets" / "icon.png"
        if dock_icon.is_file():
            platform_args.append(f"-Xdock:icon={dock_icon}")
    return [str(java), *memory, *tuning, *user_args, *trusted_extra, *platform_args,
            *jvm, version["mainClass"], *game]

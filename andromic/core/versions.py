"""Version manifest handling, channel filtering and version metadata merging."""
import json
import re
from typing import List, Optional

from .constants import CUSTOM_TEST_VERSIONS, MANIFEST_URL, MIN_VERSION, VERSION_CHANNELS
from .libraries import lib_key
from .net import download, get_json
from .paths import MANIFEST_CACHE, VERSIONS
from .reporter import Reporter

_PRE_RE = re.compile(r"-(?:pre|rc)\d*$", re.IGNORECASE)
_EXP_RE = re.compile(r"(?:experimental|combat|deep_dark)", re.IGNORECASE)


def fetch_manifest() -> List[dict]:
    try:
        data = get_json(MANIFEST_URL)
        MANIFEST_CACHE.write_text(json.dumps(data), "utf-8")
    except Exception:
        data = json.loads(MANIFEST_CACHE.read_text("utf-8"))
    return data["versions"]


def classify_version(entry: dict) -> str:
    """Classify a Mojang manifest entry into stable/snapshot/pre_release/experimental."""
    vtype = str(entry.get("type") or "").strip().lower()
    vid = str(entry.get("id") or "").strip()
    if vtype == "release":
        return "release"
    if vtype in ("pre-release", "pre_release", "release_candidate"):
        return "pre_release"
    if vtype in ("old_beta", "old_alpha", "experimental"):
        return "experimental"
    if _EXP_RE.search(vid):
        return "experimental"
    if vtype == "snapshot" and _PRE_RE.search(vid):
        return "pre_release"
    if vtype == "snapshot":
        return "snapshot"
    return "experimental"


def is_official_version(mc: str, manifest: List[dict]) -> bool:
    """Return True if ``mc`` exists in the official Mojang manifest."""
    return any(v.get("id") == mc for v in manifest)


def is_custom_test_version(mc: str, manifest: List[dict]) -> bool:
    """Return True when ``mc`` is a non-official user test configuration."""
    return bool(mc) and not is_official_version(mc, manifest) and mc in CUSTOM_TEST_VERSIONS


def selectable_ids(manifest: List[dict], snapshots: bool = False,
                   channel: Optional[str] = None) -> List[str]:
    """Version ids filtered by channel, newest first, down to MIN_VERSION.

    When ``channel`` is omitted, preserves legacy ``snapshots`` boolean semantics:
    ``snapshots=False`` returns stable releases, ``snapshots=True`` returns
    releases + snapshots + pre-releases.
    """
    if channel is None:
        allowed = {"release", "snapshot", "pre_release"} if snapshots else {"release"}
    else:
        ch = channel if channel in VERSION_CHANNELS else "stable"
        if ch == "stable":
            allowed = {"release"}
        elif ch == "snapshots":
            allowed = {"snapshot"}
        elif ch == "pre_release":
            allowed = {"pre_release"}
        elif ch == "experimental":
            allowed = {"experimental"}
        else:  # "all"
            allowed = {"release", "snapshot", "pre_release", "experimental"}

    ids: List[str] = []
    reached_min = False
    for entry in manifest:
        vid = entry.get("id", "")
        kind = classify_version(entry)
        if reached_min:
            # Below MIN_VERSION (1.8.9), only include experimental/old_beta/old_alpha
            # when the user explicitly requests experimental or all versions.
            if kind == "experimental" and kind in allowed:
                ids.append(vid)
            continue
        if kind in allowed:
            ids.append(vid)
        if vid == MIN_VERSION:
            reached_min = True
            if channel not in ("experimental", "all"):
                break
    return ids


def ensure_vanilla(manifest: List[dict], mc: str, rep: Reporter) -> dict:
    meta = VERSIONS / mc / f"{mc}.json"
    entry = next((v for v in manifest if v["id"] == mc), None)
    if entry is None:
        if mc in CUSTOM_TEST_VERSIONS:
            raise RuntimeError(
                f"Version {mc} is a local user test configuration and is not present "
                f"in the official Minecraft manifest."
            )
        raise RuntimeError(f"Version {mc} was not found in the manifest")
    download(entry["url"], meta, entry.get("sha1"), entry.get("size"))
    version = json.loads(meta.read_text("utf-8"))
    client = version["downloads"]["client"]
    rep.status(f"Client {mc}")
    download(client["url"], VERSIONS / mc / f"{mc}.jar", client.get("sha1"), client.get("size"))
    return version


def load_version(version_id: str) -> dict:
    """Load a version json, resolving `inheritsFrom` chains (1.8.9+ compatible)."""
    data = json.loads((VERSIONS / version_id / f"{version_id}.json").read_text("utf-8"))
    parent_id = data.get("inheritsFrom")
    if not parent_id:
        data["_root"] = version_id
        return data
    parent = load_version(parent_id)
    merged = dict(parent)
    for key, value in data.items():
        if key == "libraries":
            continue
        if key == "arguments":
            if "arguments" in parent:
                parent_args = parent.get("arguments", {})
                merged["arguments"] = {
                    k: list(parent_args.get(k, [])) + list(value.get(k, []))
                    for k in ("game", "jvm")
                }
            else:
                # Parent is 1.8.9-1.12.2 (uses minecraftArguments, no arguments dict).
                # Promote parent's minecraftArguments + legacy JVM flags so child
                # arguments (e.g. OptiFine/Fabric tweakers) merge without dropping
                # --username, --uuid, --gameDir, -cp, or natives_directory.
                base_game = parent.get("minecraftArguments", "").split()
                base_jvm = ["-Djava.library.path=${natives_directory}", "-cp", "${classpath}"]
                merged["arguments"] = {
                    "game": base_game + list(value.get("game", [])),
                    "jvm": base_jvm + list(value.get("jvm", [])),
                }
                merged.pop("minecraftArguments", None)
        else:
            merged[key] = value
    seen, libs = set(), []
    for lib in data.get("libraries", []) + parent.get("libraries", []):
        key = lib_key(lib["name"])
        if key not in seen:
            seen.add(key)
            libs.append(lib)
    merged["libraries"] = libs
    merged["id"] = version_id
    merged["_root"] = parent["_root"]
    return merged

"""Asset index, asset objects, legacy virtual/resources mapping and client logging."""
import json
import re
import shutil
from pathlib import Path
from typing import Optional

from .constants import OFFICIAL_DOMAINS, RESOURCES_URL
from .net import download, download_many
from .paths import ASSETS, safe_path
from .reporter import Reporter

_SHA1_RE = re.compile(r"^[0-9a-fA-F]{40}$")


def _require_sha1(value: Optional[str], context: str) -> str:
    digest = str(value or "").strip().lower()
    if not _SHA1_RE.match(digest):
        raise ValueError(f"Missing or invalid SHA-1 hash for {context}")
    return digest


def _materialize_legacy_assets(data: dict, index_id: str, game_dir: Optional[Path]) -> None:
    """Populate virtual or resources directories for legacy / 1.8.9-era asset indexes."""
    objects = data.get("objects", {})
    if not objects:
        return
    targets = []
    if data.get("virtual"):
        targets.append(safe_path(ASSETS / "virtual", index_id))
    if data.get("map_to_resources") and game_dir is not None:
        targets.append(safe_path(Path(game_dir), "resources"))
    for base in targets:
        for rel, obj in objects.items():
            sha1 = _require_sha1(obj.get("hash"), f"legacy asset {rel}")
            src = safe_path(ASSETS / "objects", f"{sha1[:2]}/{sha1}")
            dst = safe_path(base, rel)
            if src.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)


def install_assets(version: dict, rep: Reporter, game_dir: Optional[Path] = None) -> str:
    index = version["assetIndex"]
    index_id = str(index["id"])
    index_path = safe_path(ASSETS / "indexes", f"{index_id}.json")
    index_sha1 = index.get("sha1")
    if index_sha1 is not None:
        index_sha1 = _require_sha1(index_sha1, f"asset index {index_id}")
    download(
        index["url"], index_path, index_sha1, index.get("size"),
        allowed_domains=OFFICIAL_DOMAINS,
    )
    data = json.loads(index_path.read_text("utf-8"))
    items = []
    for rel, obj in data["objects"].items():
        sha1 = _require_sha1(obj.get("hash"), f"asset {rel}")
        dest = safe_path(ASSETS / "objects", f"{sha1[:2]}/{sha1}")
        items.append((f"{RESOURCES_URL}/{sha1[:2]}/{sha1}", dest, sha1, obj.get("size")))
    download_many(items, rep, "Assets")
    _materialize_legacy_assets(data, index_id, game_dir)
    return index_id


def logging_argument(version: dict) -> Optional[str]:
    client = version.get("logging", {}).get("client")
    if not client or not client.get("file"):
        return None
    file = client["file"]
    path = safe_path(ASSETS / "log_configs", file["id"])
    sha1 = _require_sha1(file.get("sha1"), f"log config {file['id']}") if file.get("sha1") else None
    download(file["url"], path, sha1, file.get("size"), allowed_domains=OFFICIAL_DOMAINS)
    return client["argument"].replace("${path}", str(path))

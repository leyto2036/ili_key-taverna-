from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
from pathlib import Path


SOURCE = Path("/mnt/c/Users/lucas/OneDrive/Desktop/Все проекты на таверну/Таверна фото видио")
PROJECT = Path(__file__).resolve().parents[1]
STATIC = PROJECT / "static"

FOLDER_MAP = {
    "Вид бара": "spaces/bar_view",
    "Вид с улицы": "spaces/street_terrace",
    "Интерэр бар": "spaces/bar_interior",
    "Интерэр внутри таверны": "spaces/taverna_interior",
    "Логотип Таверны": "logo",
    "Режим роботы бар": "schedule/bar",
    "Режим роботы таверна": "schedule/taverna_delivery",
    "фото блюд в наличии": "dishes/available",
    "Фото блюд которых возможно нет": "dishes/maybe_available",
}

WEB_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v", ".mkv", ".avi"}
OTHER_MEDIA_EXTENSIONS = {".heic", ".heif", ".tif", ".tiff"}


def prefix_folder(relative_name: str) -> str:
    for prefix in sorted(FOLDER_MAP, key=len, reverse=True):
        if relative_name == prefix or relative_name.startswith(prefix):
            return prefix
    return ""


def ascii_slug(value: str) -> str:
    translit = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    result = "".join(translit.get(ch.lower(), ch.lower()) for ch in value)
    result = re.sub(r"[^a-z0-9]+", "-", result).strip("-")
    return result[:48] or "media"


def main() -> None:
    manifest = []
    audit = {
        "source": str(SOURCE),
        "folders": {},
        "skipped": [],
        "excluded": [],
    }
    counts = {}

    if not SOURCE.is_dir():
        audit["skipped"].append({"path": str(SOURCE), "reason": "source root unavailable"})
        (PROJECT / "media_import_report.json").write_text(
            json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        raise SystemExit("Source media root is unavailable")

    for source_folder in sorted(SOURCE.iterdir(), key=lambda p: p.name):
        if source_folder.name == "Фото меню":
            for path in source_folder.rglob("*"):
                if path.is_file():
                    audit["excluded"].append(str(path.relative_to(SOURCE)))
            continue

        folder_prefix = prefix_folder(source_folder.name)
        if not folder_prefix:
            relative_target = "other"
        else:
            relative_target = FOLDER_MAP[folder_prefix]

        folder_report = counts.setdefault(
            source_folder.name,
            {"found": 0, "copied": 0, "mapped": 0, "section": relative_target, "files": []},
        )

        for path in sorted(source_folder.rglob("*"), key=lambda p: str(p)):
            if not path.is_file():
                continue
            folder_report["found"] += 1
            rel = path.relative_to(SOURCE).as_posix()
            try:
                size = path.stat().st_size
            except OSError as exc:
                audit["skipped"].append({"path": rel, "reason": f"stat error: {exc}"})
                continue
            if size == 0:
                audit["skipped"].append({"path": rel, "reason": "0-byte OneDrive placeholder"})
                continue

            suffix = path.suffix.lower()
            if suffix not in WEB_IMAGE_EXTENSIONS | VIDEO_EXTENSIONS:
                audit["skipped"].append({
                    "path": rel,
                    "reason": "unsupported or not browser-ready format",
                    "extension": suffix,
                })
                continue

            kind = "video" if suffix in VIDEO_EXTENSIONS else "image"
            digest = hashlib.sha256()
            try:
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
            except OSError as exc:
                audit["skipped"].append({"path": rel, "reason": f"unreadable: {exc}"})
                continue

            short_hash = digest.hexdigest()[:8]
            media_root = STATIC / "media"
            destination_folder = media_root / relative_target
            destination_folder.mkdir(parents=True, exist_ok=True)
            stem = ascii_slug(path.stem)
            destination = destination_folder / f"{stem}-{short_hash}{suffix}"

            try:
                shutil.copy2(path, destination)
            except OSError as exc:
                audit["skipped"].append({"path": rel, "reason": f"copy failed: {exc}"})
                continue

            folder_report["copied"] += 1
            folder_report["mapped"] += 1
            folder_report["files"].append(destination.name)
            manifest.append({
                "original": rel,
                "source_folder": source_folder.name,
                "section": relative_target,
                "kind": kind,
                "size": size,
                "sha256": digest.hexdigest(),
                "target": destination.relative_to(PROJECT).as_posix(),
                "url": "/" + destination.relative_to(PROJECT).as_posix(),
            })

    audit["folders"] = counts
    (PROJECT / "media_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (PROJECT / "media_import_report.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    available_urls = [
        item["url"]
        for item in manifest
        if item["section"] == "dishes/available"
    ]
    db_path = PROJECT / "instance" / "taverna.db"
    if available_urls:
        connection = sqlite3.connect(db_path)
        try:
            rows = connection.execute(
                "SELECT id, name FROM menu_item "
                "WHERE is_available = 1 ORDER BY id"
            ).fetchall()
            legacy_names = {
                "Gyros Plate", "Souvlaki Spieße", "Moussaka Classic", "Bifteki Feta",
                "Griechischer Bauernsalat", "Tzatziki & Warme Pita", "Suflaki Special",
                "Keftedakia", "Bifteki Special", "Calamares", "Exklusiver Grillteller",
                "Gyros Special", "Gemista", "Santorini Platte", "Greek Dessert",
            }
            target_rows = [row for row in rows if row[1] in legacy_names]
            if not target_rows:
                target_rows = rows[:len(available_urls)]
            for (item_id, _name), url in zip(target_rows, available_urls):
                connection.execute(
                    "UPDATE menu_item SET image_url = ? WHERE id = ?",
                    (url, item_id),
                )
            connection.commit()
        finally:
            connection.close()


if __name__ == "__main__":
    main()

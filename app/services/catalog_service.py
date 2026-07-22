import csv
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CatalogEntry, CatalogImport, Platform, utcnow

HEADERS = ["barcode", "game_name", "platform", "region", "edition", "language", "publisher", "release_year", "cover_filename", "aliases", "source", "verified", "notes"]
PLATFORMS = {"PS5": Platform.PS5, "PS4": Platform.PS4, "SWITCH": Platform.SWITCH, "NINTENDO SWITCH": Platform.SWITCH, "NS": Platform.SWITCH, "SWITCH2": Platform.SWITCH2, "SWITCH 2": Platform.SWITCH2, "NINTENDO SWITCH 2": Platform.SWITCH2, "NS2": Platform.SWITCH2}


@dataclass
class ImportReport:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    conflicts: int = 0
    errors: list[dict] = field(default_factory=list)


def normalize_name(value: str) -> str:
    return " ".join(value.casefold().split())


def normalize_platform(value: str) -> Platform:
    try:
        return PLATFORMS[value.strip().upper()]
    except KeyError as exc:
        raise ValueError(f"不支持的平台：{value}") from exc


def validate_barcode(value: str) -> str:
    barcode = value.strip()
    if not barcode.isdigit() or not 8 <= len(barcode) <= 14:
        raise ValueError("条码必须为 8～14 位数字")
    return barcode


def parse_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes", "y"}


def import_catalog(db: Session, path: Path, mode: str = "ADD_ONLY") -> ImportReport:
    content = path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    previous = db.scalar(
        select(CatalogImport).where(
            CatalogImport.file_hash == digest,
            CatalogImport.mode == mode,
        )
    )
    if previous:
        return ImportReport(skipped=previous.added + previous.updated + previous.skipped)
    report = ImportReport()
    seen: set[str] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = set(HEADERS[:3]) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV 缺少必填列：{', '.join(sorted(missing))}")
        for row_number, row in enumerate(reader, 2):
            try:
                barcode = validate_barcode(row["barcode"])
                if barcode in seen:
                    report.conflicts += 1
                    report.errors.append({"row": row_number, "error": "文件内条码重复", "barcode": barcode})
                    continue
                seen.add(barcode)
                platform = normalize_platform(row["platform"])
                name = row["game_name"].strip()
                if not name:
                    raise ValueError("游戏名称不能为空")
                entry = db.scalar(select(CatalogEntry).where(CatalogEntry.barcode == barcode))
                values = dict(game_name=name, normalized_name=normalize_name(name), platform=platform, region=(row.get("region") or "UNKNOWN").strip().upper(), edition=(row.get("edition") or "").strip() or None, language=(row.get("language") or "").strip() or None, publisher=(row.get("publisher") or "").strip() or None, release_year=int(row["release_year"]) if (row.get("release_year") or "").strip() else None, cover_filename=(row.get("cover_filename") or "").strip() or None, aliases=(row.get("aliases") or "").strip() or None, source=(row.get("source") or "").strip() or None, verified=parse_bool(row.get("verified") or ""), source_file=str(path), source_row=row_number, updated_at=utcnow())
                if entry and mode == "ADD_ONLY":
                    report.skipped += 1
                elif entry and mode == "UPDATE_UNVERIFIED" and entry.verified:
                    report.skipped += 1
                elif entry:
                    for key, value in values.items():
                        setattr(entry, key, value)
                    report.updated += 1
                else:
                    db.add(CatalogEntry(barcode=barcode, imported_at=utcnow(), **values))
                    report.added += 1
                if row_number % 500 == 0:
                    db.flush()
            except (ValueError, TypeError) as exc:
                report.errors.append({"row": row_number, "error": str(exc)})
    record = CatalogImport(file_hash=digest, mode=mode, added=report.added, updated=report.updated, skipped=report.skipped, conflicts=report.conflicts, errors_json=json.dumps(report.errors, ensure_ascii=False))
    db.add(record)
    db.commit()
    return report

from pathlib import Path

from app.database import SessionLocal
from app.models import CatalogEntry, Platform
from app.services.catalog_service import import_catalog, normalize_platform


def test_platform_aliases():
    assert normalize_platform("Nintendo Switch") == Platform.SWITCH
    assert normalize_platform("NS2") == Platform.SWITCH2


def test_bom_and_single_row_error(tmp_path: Path):
    path = tmp_path / "catalog.csv"
    path.write_text("\ufeffbarcode,game_name,platform\n0000000012345,中文游戏,PS5\nbad,错误行,PS5\n", encoding="utf-8")
    with SessionLocal() as db:
        report = import_catalog(db, path)
        assert report.added == 1
        assert len(report.errors) == 1
        assert db.query(CatalogEntry).one().barcode == "0000000012345"


def test_duplicate_barcode_reported(tmp_path: Path):
    path = tmp_path / "catalog.csv"
    path.write_text("barcode,game_name,platform\n0000000012345,A,PS5\n0000000012345,B,PS4\n", encoding="utf-8")
    with SessionLocal() as db:
        report = import_catalog(db, path)
        assert report.added == 1
        assert report.conflicts == 1


def test_update_unverified_does_not_replace_verified_entry(tmp_path: Path):
    initial = tmp_path / "initial.csv"
    initial.write_text(
        "barcode,game_name,platform,verified\n0000000012345,原名称,PS5,true\n",
        encoding="utf-8",
    )
    changed = tmp_path / "changed.csv"
    changed.write_text(
        "barcode,game_name,platform,verified\n0000000012345,错误覆盖,PS4,false\n",
        encoding="utf-8",
    )
    with SessionLocal() as db:
        import_catalog(db, initial)
        report = import_catalog(db, changed, "UPDATE_UNVERIFIED")
        assert report.skipped == 1
        assert db.query(CatalogEntry).one().game_name == "原名称"

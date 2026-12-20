"""Database schema, constraints, transactions, persistence."""
import sqlite3

import pytest

from database.db import connect, migrate, transaction
from database.repositories.repos import (InspectionRepository, LotRollRepository, SettingsRepository,
                                         UserRepository)
from database.schema import MIGRATIONS
from models.schema import Detection

TABLES = {"users", "inspections", "lots", "rolls", "detection_results", "model_predictions", "defect_measurements",
          "quality_assessments", "reports", "model_versions", "dataset_metadata", "app_settings"}


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    migrate(c)
    yield c
    c.close()


def seed(conn):
    u = UserRepository(conn).create("qa_user", "LongEnoughPass1", "QA")
    lr = LotRollRepository(conn)
    roll = lr.get_or_create_roll(lr.get_or_create_lot("L1"), "R1", "general", None, None, None)
    iid = InspectionRepository(conn).create(inspection_code="FE-X", roll_id=roll, user_id=u, inspector_name="QA",
                                            inspection_date="2026-12-20", image_sha256="a" * 64, original_path="originals/x.jpg",
                                            image_width=10, image_height=10, status="completed")
    return u, roll, iid


def test_migrations_create_all_tables_and_are_idempotent(conn):
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert TABLES <= names
    assert migrate(conn) == len(MIGRATIONS)
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_password_hashed_and_auth(conn):
    UserRepository(conn).create("alice", "a-very-long-password")
    row = conn.execute("SELECT password_hash FROM users WHERE username='alice'").fetchone()[0]
    assert row.startswith("scrypt:") and "a-very-long-password" not in row
    assert UserRepository(conn).authenticate("alice", "a-very-long-password")
    assert UserRepository(conn).authenticate("ALICE", "a-very-long-password")  # case-insensitive username
    assert not UserRepository(conn).authenticate("alice", "wrong")
    with pytest.raises(ValueError):
        UserRepository(conn).create("bob", "short")


def test_duplicate_user_rejected(conn):
    UserRepository(conn).create("dup", "LongEnoughPass1")
    with pytest.raises(sqlite3.IntegrityError):
        UserRepository(conn).create("DUP", "LongEnoughPass1")


def test_lot_roll_dedup_and_conflict(conn):
    lr = LotRollRepository(conn)
    a = lr.get_or_create_lot("L9"); b = lr.get_or_create_lot("L9")
    assert a == b
    r1 = lr.get_or_create_roll(a, "R1", "denim", None, None, None)
    assert lr.get_or_create_roll(a, "R1", "denim", None, None, None) == r1
    with pytest.raises(ValueError, match="already registered"):
        lr.get_or_create_roll(a, "R1", "knit", None, None, None)


def test_duplicate_inspection_image_per_roll_rejected(conn):
    u, roll, iid = seed(conn)
    with pytest.raises(sqlite3.IntegrityError):
        InspectionRepository(conn).create(inspection_code="FE-Y", roll_id=roll, user_id=u, inspector_name="QA",
                                          inspection_date="2026-12-20", image_sha256="a" * 64, original_path="o",
                                          image_width=1, image_height=1)
    assert InspectionRepository(conn).find_duplicate(roll, "a" * 64)["id"] == iid


def test_check_constraints(conn):
    u, roll, iid = seed(conn)
    bad = Detection(0, "hole", 1.5, 0, 0, 1, 1, "yolo", "v", "i")
    with pytest.raises(sqlite3.IntegrityError):
        InspectionRepository(conn).add_detection(iid, "raw", bad)
    inverted = Detection(0, "hole", 0.5, 10, 10, 1, 1, "yolo", "v", "i")
    with pytest.raises(sqlite3.IntegrityError):
        InspectionRepository(conn).add_detection(iid, "raw", inverted)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE inspections SET decision='MAYBE' WHERE id=?", (iid,))


def test_transaction_rollback(conn):
    u, roll, iid = seed(conn)
    d = Detection(0, "hole", 0.5, 0, 0, 1, 1, "yolo", "v", "i")
    with pytest.raises(RuntimeError):
        with transaction(conn):
            InspectionRepository(conn).add_detection(iid, "raw", d)
            raise RuntimeError("simulated failure mid-write")
    assert conn.execute("SELECT COUNT(*) FROM detection_results").fetchone()[0] == 0


def test_cascade_delete_and_restrict(conn):
    u, roll, iid = seed(conn)
    repo = InspectionRepository(conn)
    did = repo.add_detection(iid, "fused", Detection(0, "hole", 0.5, 0, 0, 1, 1, "fused", "v", "i"))
    repo.add_measurement(did, {"width_px": 1, "height_px": 1, "bbox_area_px": 1, "bbox_area_fraction": .01,
                               "aspect_ratio": 1, "region": "top-left", "nearest_defect_px": None})
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM rolls WHERE id=?", (roll,))  # restricted while inspections exist
    repo.delete(iid)
    assert conn.execute("SELECT COUNT(*) FROM detection_results").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM defect_measurements").fetchone()[0] == 0


def test_missing_required_data_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO inspections (inspection_code) VALUES ('x')")


def test_settings_roundtrip_and_persistence(tmp_path):
    p = tmp_path / "p.db"
    c = connect(p); migrate(c)
    SettingsRepository(c).set("fusion_method", "nms")
    c.close()
    c2 = connect(p)
    assert SettingsRepository(c2).get("fusion_method") == "nms"
    assert SettingsRepository(c2).get("missing", 5) == 5


def test_history_filters_parameterised(conn):
    seed(conn)
    repo = InspectionRepository(conn)
    rows, total = repo.history(q="L1")
    assert total == 1
    rows, total = repo.history(q="' OR 1=1 --")
    assert total == 0
    rows, total = repo.history(decision="DROP TABLE users")
    assert total == 1  # invalid decision ignored, not interpolated
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1

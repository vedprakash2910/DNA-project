"""Database part: connection/env config, lifecycle, repository queries
(by user / sequence / analysis), missing records and transactions.

Run from the backend folder:   python -m pytest tests/test_database_layer.py -v
"""
import json
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

import config
from main import app
from repositories import record_repository, sequence_repository
from services import mutation_store, record_service
from tests.conftest import auth, token_for
from utils import database
from utils.database import get_connection, init_db
from utils.exceptions import RecordNotFoundError

pytestmark = pytest.mark.real_auth

RECORD = {"reference": "ATGCATGCAA", "sample": "ATGTATGAA", "title": "demo"}


@pytest.fixture()
def alice(client):
    return token_for(client, "alice@example.com")


@pytest.fixture()
def bob(client):
    return token_for(client, "bob@example.com")


def save_seq(client, token, name, seq, kind="reference"):
    r = client.post("/api/sequences", json={"name": name, "kind": kind, "sequence": seq},
                    headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()["sequence"]["id"]


def save_record(client, token, **extra):
    return client.post("/api/records", json={**RECORD, **extra}, headers=auth(token))


# ------------------------------------------------- connection string / env vars
def test_url_relative_and_absolute():
    assert config.database_path_from_url("sqlite:///data/x.db") == os.path.join(config.BASE_DIR, "data/x.db")
    assert config.database_path_from_url("sqlite:////tmp/x.db") == "/tmp/x.db"


@pytest.mark.parametrize("bad", ["postgres://u:p@h/db", "data/app.db", "sqlite://", "sqlite:///", "sqlite:///:memory:"])
def test_bad_database_url_fails_fast(bad):
    with pytest.raises(ValueError):
        config.database_path_from_url(bad)


def test_database_url_wins_over_database_path(monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", "/tmp/from_path.db")
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/from_url.db")
    assert config._resolve_database_path() == "/tmp/from_url.db"
    monkeypatch.delenv("DATABASE_URL")
    assert config._resolve_database_path() == "/tmp/from_path.db"
    monkeypatch.delenv("DATABASE_PATH")
    assert config._resolve_database_path() == config.DEFAULT_DATABASE_PATH


# ------------------------------------------------------------ connection lifecycle
def test_connection_is_closed_after_the_with_block(client):
    with get_connection() as conn:
        conn.execute("SELECT 1")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


def test_foreign_keys_are_enforced_and_wal_enabled(client):
    with get_connection() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"


def test_commit_on_success_and_rollback_on_error(client):
    with get_connection() as conn:
        conn.execute("INSERT INTO users VALUES ('u1', 'a@x.com', 'h', 'user', 'now')")
    with pytest.raises(RuntimeError):
        with get_connection() as conn:
            conn.execute("INSERT INTO users VALUES ('u2', 'b@x.com', 'h', 'user', 'now')")
            raise RuntimeError("boom")
    with get_connection() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM users")]
    assert ids == ["u1"]


def test_init_db_is_repeatable_and_creates_missing_folder(tmp_path, monkeypatch):
    path = str(tmp_path / "nested" / "dir" / "app.db")
    monkeypatch.setattr(config, "DATABASE_PATH", path)
    assert init_db() == path
    init_db()  # second call must not fail or wipe anything
    with get_connection() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "records", "sequences", "mutations"} <= tables


def test_database_is_recreated_if_the_file_disappears(client, tmp_path):
    with get_connection():
        pass
    os.remove(config.DATABASE_PATH)
    with get_connection() as conn:  # must not raise "no such table"
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_app_startup_creates_the_database_file():
    assert not os.path.exists(config.DATABASE_PATH)
    with TestClient(app):  # entering the context runs the lifespan start-up
        assert os.path.exists(config.DATABASE_PATH)


def test_old_database_without_sequence_links_is_migrated(tmp_path, monkeypatch):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.executescript(
        "CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,"
        " role TEXT NOT NULL DEFAULT 'user', created_at TEXT NOT NULL);"
        "CREATE TABLE records (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,"
        " title TEXT NOT NULL, total_mutations INTEGER NOT NULL, overall_classification TEXT NOT NULL,"
        " report_json TEXT NOT NULL, created_at TEXT NOT NULL);"
        "INSERT INTO users VALUES ('u1','a@x.com','h','user','now');"
        "INSERT INTO records VALUES ('r1','u1','old',0,'Low','{}','now');"
    )
    old.commit()
    old.close()
    monkeypatch.setattr(config, "DATABASE_PATH", path)
    with get_connection() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(records)")}
        row = conn.execute("SELECT * FROM records WHERE id = 'r1'").fetchone()
    assert {"reference_sequence_id", "sample_sequence_id"} <= cols
    assert row["title"] == "old" and row["reference_sequence_id"] is None  # old data kept


# --------------------------------------------------------------- safe queries
def test_sql_injection_text_is_stored_as_plain_text(client, alice):
    evil = "x'); DROP TABLE users;--"
    sid = save_seq(client, alice, evil, "ATGCATGC")
    got = client.get(f"/api/sequences/{sid}", headers=auth(alice)).json()["sequence"]
    assert got["name"] == evil
    assert client.get("/api/sequences", headers=auth(alice)).status_code == 200  # users table still there
    assert client.get(f"/api/sequences/{sid}' OR '1'='1", headers=auth(alice)).status_code == 404
    assert client.get("/api/records?x=1' OR '1'='1", headers=auth(alice)).status_code == 200


# ------------------------------------------------------------ query by user
def test_records_are_queried_by_user(client, alice, bob):
    save_record(client, alice)
    save_record(client, alice, title="second")
    save_record(client, bob)
    mine = client.get("/api/records", headers=auth(alice)).json()["records"]
    assert len(mine) == 2 and {r["title"] for r in mine} == {"demo", "second"}
    owner = mine[0]["owner_id"]
    with get_connection() as conn:
        assert len(record_repository.list_by_user(conn, owner)) == 2
        assert len(record_repository.list_by_user(conn, None)) == 3  # None = every user
        assert record_repository.list_by_user(conn, "nobody") == []


def test_sequences_are_queried_by_user(client, alice, bob):
    save_seq(client, alice, "a1", "ATGC")
    save_seq(client, bob, "b1", "TTGC")
    with get_connection() as conn:
        owner = conn.execute("SELECT id FROM users WHERE email='alice@example.com'").fetchone()[0]
        total, rows = sequence_repository.list_page(conn, owner)
        assert total == 1 and rows[0]["name"] == "a1"
        assert sequence_repository.list_page(conn)[0] == 2


# ---------------------------------------------------------- query by sequence
def test_record_stores_links_and_sequence_lists_its_analyses(client, alice, bob):
    ref = save_seq(client, alice, "ref", "ATGCATGCAA")
    smp = save_seq(client, alice, "smp", "ATGTATGAA", kind="sample")
    r = save_record(client, alice, reference_sequence_id=ref, sample_sequence_id=smp)
    assert r.status_code == 201
    rec = r.json()["record"]
    assert rec["reference_sequence_id"] == ref and rec["sample_sequence_id"] == smp
    save_record(client, alice, title="unlinked")

    for sid in (ref, smp):
        body = client.get(f"/api/sequences/{sid}/records", headers=auth(alice))
        assert body.status_code == 200
        assert [x["id"] for x in body.json()["records"]] == [rec["id"]]
    # nobody else may ask about my sequence, and unknown sequences are 404
    assert client.get(f"/api/sequences/{ref}/records", headers=auth(bob)).status_code == 403
    assert client.get("/api/sequences/nope/records", headers=auth(alice)).status_code == 404


def test_deleting_a_sequence_keeps_the_analysis(client, alice):
    ref = save_seq(client, alice, "ref", "ATGCATGCAA")
    rid = save_record(client, alice, reference_sequence_id=ref).json()["record"]["id"]
    assert client.delete(f"/api/sequences/{ref}", headers=auth(alice)).status_code == 204
    kept = client.get(f"/api/records/{rid}", headers=auth(alice))
    assert kept.status_code == 200 and kept.json()["record"]["reference_sequence_id"] is None


def test_linking_a_missing_or_foreign_sequence_is_rejected_and_nothing_saved(client, alice, bob):
    bobs = save_seq(client, bob, "bobs", "ATGC")
    assert save_record(client, alice, reference_sequence_id="nope").status_code == 404
    assert save_record(client, alice, sample_sequence_id=bobs).status_code == 403
    assert client.get("/api/records", headers=auth(alice)).json()["records"] == []


def test_service_maps_foreign_key_failure_to_sequence_not_found(client, alice):
    from utils.exceptions import SequenceNotFoundError
    report = {"summary": {"total_mutations": 0, "overall_classification": "Low"}, "mutations": []}
    owner = save_seq(client, alice, "x", "ATGC") and sqlite3.connect(config.DATABASE_PATH).execute(
        "SELECT owner_id FROM sequences").fetchone()[0]
    with pytest.raises(SequenceNotFoundError):
        record_service.create_record(owner, "t", report, reference_sequence_id="ghost")


# --------------------------------------------------------- query by analysis
def test_mutations_are_queried_by_analysis_and_one_mutation_can_be_fetched(client, alice):
    rid = save_record(client, alice).json()["record"]["id"]
    total, rows = mutation_store.list_mutations(rid)
    assert total == 2 and [m["position"] for m in rows] == [4, 8]
    one = client.get(f"/api/records/{rid}/mutations/{rows[0]['id']}", headers=auth(alice))
    assert one.status_code == 200 and one.json()["mutation"]["id"] == rows[0]["id"]


# ----------------------------------------------------------- missing records
def test_missing_things_return_404_with_clear_error_codes(client, alice):
    rid = save_record(client, alice).json()["record"]["id"]
    h = auth(alice)
    for url, code in [
        ("/api/records/nope", "record_not_found"),
        ("/api/records/nope/mutations", "record_not_found"),
        (f"/api/records/{rid}/mutations/nope", "mutation_not_found"),
        ("/api/sequences/nope", "sequence_not_found"),
    ]:
        r = client.get(url, headers=h)
        assert r.status_code == 404 and r.json()["error"] == code, url
    assert client.delete("/api/records/nope", headers=h).status_code == 404
    assert client.delete("/api/sequences/nope", headers=h).status_code == 404
    assert client.patch("/api/sequences/nope", json={"name": "x"}, headers=h).status_code == 404


def test_mutation_of_another_record_is_not_reachable(client, alice):
    r1 = save_record(client, alice).json()["record"]["id"]
    r2 = save_record(client, alice, title="two").json()["record"]["id"]
    m1 = mutation_store.list_mutations(r1)[1][0]["id"]
    assert client.get(f"/api/records/{r2}/mutations/{m1}", headers=auth(alice)).status_code == 404


def test_repository_returns_none_or_zero_for_missing_rows(client):
    with get_connection() as conn:
        assert record_repository.get_by_id(conn, "nope") is None
        assert record_repository.delete(conn, "nope") == 0
        assert sequence_repository.update_name(conn, "nope", "x") == 0
        assert sequence_repository.delete(conn, "nope") == 0
    assert mutation_store.get_mutation("nope", "nope") is None


def test_row_deleted_between_check_and_delete_is_reported_as_404(client, alice, monkeypatch):
    rid = save_record(client, alice).json()["record"]["id"]
    user = {"id": "x", "role": "admin"}
    monkeypatch.setattr(record_repository, "delete", lambda conn, record_id: 0)
    with pytest.raises(RecordNotFoundError):
        record_service.delete_record(rid, user)


# ------------------------------------------------------------- transactions
def test_record_and_mutations_are_saved_together_or_not_at_all(client, alice):
    owner = save_seq(client, alice, "x", "ATGC") and sqlite3.connect(config.DATABASE_PATH).execute(
        "SELECT owner_id FROM sequences").fetchone()[0]
    good = {"type": "Substitution", "position": 1, "original": "A", "mutated": "T"}
    bad = {"type": "Explosion", "position": 2, "original": "A", "mutated": "T"}  # CHECK fails
    report = {"summary": {"total_mutations": 2, "overall_classification": "Low"}, "mutations": [good, bad]}
    with pytest.raises(sqlite3.IntegrityError):
        record_service.create_record(owner, "broken", report)
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 0   # record rolled back too
        assert conn.execute("SELECT COUNT(*) FROM mutations").fetchone()[0] == 0  # even the good one


def test_write_transaction_takes_the_lock_up_front(client):
    with get_connection(write=True) as conn:
        assert conn.in_transaction
        with pytest.raises(sqlite3.OperationalError):  # a second writer must wait/fail, not interleave
            other = sqlite3.connect(config.DATABASE_PATH, timeout=0.1)
            try:
                other.execute("BEGIN IMMEDIATE")
            finally:
                other.close()


def test_deleting_a_record_removes_its_mutations_in_one_step(client, alice):
    rid = save_record(client, alice).json()["record"]["id"]
    record_service.delete_record(rid, {"id": "x", "role": "admin"})
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM mutations").fetchone()[0] == 0

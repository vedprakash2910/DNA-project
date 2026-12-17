import sqlite3
import uuid

import pytest

from tests.conftest import auth, token_for
from utils.database import get_connection

pytestmark = pytest.mark.real_auth

RECORD = {"reference": "ATGCATGCAA", "sample": "ATGTATGAA", "title": "demo"}
SEQ = {"name": "gene-1", "kind": "reference", "sequence": "ATGCATGC"}


@pytest.fixture()
def alice(client):
    return token_for(client, "alice@example.com")


@pytest.fixture()
def bob(client):
    return token_for(client, "bob@example.com")


def save_sequence(client, token, **extra):
    return client.post("/api/sequences", json={**SEQ, **extra}, headers=auth(token))


def save_record(client, token, **extra):
    return client.post("/api/records", json={**RECORD, **extra}, headers=auth(token))


# ------------------------------------------------------------ tables / schema
def test_tables_exist(client):
    with get_connection() as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "records", "sequences", "mutations"} <= names


def test_expected_indexes_exist(client):
    with get_connection() as conn:
        seq = {r[1] for r in conn.execute("PRAGMA index_list(sequences)")}
        mut = {r[1] for r in conn.execute("PRAGMA index_list(mutations)")}
    assert "idx_sequences_owner" in seq
    assert {"idx_mutations_record_position", "idx_mutations_type"} <= mut


def test_ids_are_uuids(client, alice):
    sid = save_sequence(client, alice).json()["sequence"]["id"]
    rid = save_record(client, alice).json()["record"]["id"]
    assert str(uuid.UUID(sid)) == sid
    assert str(uuid.UUID(rid)) == rid


# --------------------------------------------------------------- sequence CRUD
def test_create_and_read_sequence(client, alice):
    r = save_sequence(client, alice)
    assert r.status_code == 201
    seq = r.json()["sequence"]
    assert seq["sequence"] == "ATGCATGC" and seq["length"] == 8 and seq["gc_content"] == 50.0
    got = client.get(f"/api/sequences/{seq['id']}", headers=auth(alice))
    assert got.status_code == 200 and got.json()["sequence"]["name"] == "gene-1"


def test_fasta_text_is_normalised(client, alice):
    r = save_sequence(client, alice, sequence=">hdr\natgc\nATGC\n")
    assert r.status_code == 201 and r.json()["sequence"]["sequence"] == "ATGCATGC"


def test_list_filter_and_pagination(client, alice):
    save_sequence(client, alice, name="a", sequence="ATGC")
    save_sequence(client, alice, name="b", kind="sample", sequence="TTGC")
    save_sequence(client, alice, name="c", kind="sample", sequence="GGGC")
    body = client.get("/api/sequences?kind=sample&limit=1", headers=auth(alice)).json()
    assert body["total"] == 2 and len(body["sequences"]) == 1
    assert "sequence" not in body["sequences"][0]  # list = summaries only


def test_rename_sequence(client, alice):
    sid = save_sequence(client, alice).json()["sequence"]["id"]
    r = client.patch(f"/api/sequences/{sid}", json={"name": "  renamed  "}, headers=auth(alice))
    assert r.status_code == 200 and r.json()["sequence"]["name"] == "renamed"
    assert r.json()["sequence"]["sequence"] == "ATGCATGC"  # bases untouched


def test_delete_sequence(client, alice):
    sid = save_sequence(client, alice).json()["sequence"]["id"]
    assert client.delete(f"/api/sequences/{sid}", headers=auth(alice)).status_code == 204
    assert client.get(f"/api/sequences/{sid}", headers=auth(alice)).status_code == 404


def test_unknown_sequence_is_404(client, alice):
    r = client.get("/api/sequences/nope", headers=auth(alice))
    assert r.status_code == 404 and r.json()["error"] == "sequence_not_found"


def test_sequences_require_login(client):
    assert client.get("/api/sequences").status_code == 401
    assert client.post("/api/sequences", json=SEQ).status_code == 401


def test_other_user_cannot_touch_my_sequence(client, alice, bob):
    sid = save_sequence(client, alice).json()["sequence"]["id"]
    assert client.get(f"/api/sequences/{sid}", headers=auth(bob)).status_code == 403
    assert client.patch(f"/api/sequences/{sid}", json={"name": "x"}, headers=auth(bob)).status_code == 403
    assert client.delete(f"/api/sequences/{sid}", headers=auth(bob)).status_code == 403
    assert client.get("/api/sequences", headers=auth(bob)).json()["total"] == 0


def test_admin_sees_all_sequences(client, alice):
    save_sequence(client, alice)
    admin = token_for(client, "root@example.com")
    with get_connection() as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE email = 'root@example.com'")
    assert client.get("/api/sequences", headers=auth(admin)).json()["total"] == 1


# ------------------------------------------------------ duplicate prevention
def test_same_user_cannot_save_same_sequence_twice(client, alice):
    assert save_sequence(client, alice).status_code == 201
    dup = save_sequence(client, alice, name="other-name", sequence="atgc atgc")  # same bases
    assert dup.status_code == 409 and dup.json()["error"] == "duplicate_sequence"
    assert client.get("/api/sequences", headers=auth(alice)).json()["total"] == 1


def test_same_sequence_allowed_for_different_kind_or_user(client, alice, bob):
    assert save_sequence(client, alice).status_code == 201
    assert save_sequence(client, alice, kind="sample").status_code == 201
    assert save_sequence(client, bob).status_code == 201


def test_unique_constraint_exists_in_database_itself(client, alice):
    """Even code that skips the service cannot insert a duplicate."""
    sid = save_sequence(client, alice).json()["sequence"]
    with pytest.raises(sqlite3.IntegrityError):
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO sequences (id, owner_id, name, kind, sequence, length, gc_content, "
                "checksum, created_at) VALUES (?, ?, 'x', 'reference', 'ATGCATGC', 8, 50, ?, 'now')",
                (str(uuid.uuid4()), sid["owner_id"], sid["checksum"]),
            )

@pytest.mark.parametrize("body, status", [
    ({"sequence": "ATGX"}, 400),         
    ({"sequence": "   "}, 400),            
    ({"name": "   "}, 400),                 
    ({"name": ""}, 422),                    
    ({"name": "n" * 101}, 422),             
    ({"kind": "other"}, 422),               
])
def test_invalid_input_is_rejected_and_nothing_saved(client, alice, body, status):
    assert save_sequence(client, alice, **body).status_code == status
    assert client.get("/api/sequences", headers=auth(alice)).json()["total"] == 0


def test_database_check_constraints(client, alice):
    owner = save_sequence(client, alice).json()["sequence"]["owner_id"]
    for kind, seq, length in [("weird", "ATGC", 4), ("sample", "", 0), ("sample", "ATGC", 0)]:
        with pytest.raises(sqlite3.IntegrityError):
            with get_connection() as conn:
                conn.execute(
                    "INSERT INTO sequences (id, owner_id, name, kind, sequence, length, gc_content, "
                    "checksum, created_at) VALUES (?, ?, 'x', ?, ?, ?, 50, ?, 'now')",
                    (str(uuid.uuid4()), owner, kind, seq, length, uuid.uuid4().hex),
                )



def test_saving_a_record_stores_its_mutations(client, alice):
    record = save_record(client, alice).json()["record"]
    r = client.get(f"/api/records/{record['id']}/mutations", headers=auth(alice))
    body = r.json()
    assert r.status_code == 200 and body["total"] == record["total_mutations"] == 2
    assert [m["position"] for m in body["mutations"]] == [4, 8]
    assert {m["record_id"] for m in body["mutations"]} == {record["id"]}
    assert body["mutations"][0]["original"] == "C" and body["mutations"][0]["mutated"] == "T"


def test_one_record_many_mutations_in_database(client, alice):
    record = save_record(client, alice).json()["record"]
    with get_connection() as conn:
        n = conn.execute("SELECT COUNT(*) FROM mutations WHERE record_id = ?", (record["id"],)).fetchone()[0]
    assert n == 2


def test_filter_mutations_by_type_and_page(client, alice):
    rid = save_record(client, alice).json()["record"]["id"]
    only_del = client.get(f"/api/records/{rid}/mutations?type=Deletion", headers=auth(alice)).json()
    assert only_del["total"] == 1 and only_del["mutations"][0]["type"] == "Deletion"
    page = client.get(f"/api/records/{rid}/mutations?limit=1&offset=1", headers=auth(alice)).json()
    assert page["total"] == 2 and len(page["mutations"]) == 1
    assert client.get(f"/api/records/{rid}/mutations?type=Bogus", headers=auth(alice)).status_code == 422


def test_deleting_record_cascades_to_mutations(client, alice):
    rid = save_record(client, alice).json()["record"]["id"]
    assert client.delete(f"/api/records/{rid}", headers=auth(alice)).status_code == 204
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM mutations").fetchone()[0] == 0


def test_mutations_follow_record_authorization(client, alice, bob):
    rid = save_record(client, alice).json()["record"]["id"]
    assert client.get(f"/api/records/{rid}/mutations", headers=auth(bob)).status_code == 403
    assert client.get("/api/records/none/mutations", headers=auth(alice)).status_code == 404


def test_mutation_unique_per_record_and_valid_type(client, alice):
    rid = save_record(client, alice).json()["record"]["id"]
    row = (str(uuid.uuid4()), rid, "M1", "Substitution", None, None, 1, "A", "T", "now")
    with pytest.raises(sqlite3.IntegrityError):  # (record_id, "M1") already stored
        with get_connection() as conn:
            conn.execute("INSERT INTO mutations VALUES (?,?,?,?,?,?,?,?,?,?)", row)
    bad = (str(uuid.uuid4()), rid, "M99", "Explosion", None, None, 1, "A", "T", "now")
    with pytest.raises(sqlite3.IntegrityError):  # CHECK on type
        with get_connection() as conn:
            conn.execute("INSERT INTO mutations VALUES (?,?,?,?,?,?,?,?,?,?)", bad)


def test_deleting_user_cascades_to_sequences_records_and_mutations(client, alice):
    save_sequence(client, alice)
    save_record(client, alice)
    with get_connection() as conn:
        conn.execute("DELETE FROM users WHERE email = 'alice@example.com'")
        counts = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("sequences", "records", "mutations")]
    assert counts == [0, 0, 0]
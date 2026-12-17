# Database design

SQLite file: `backend/data/app.db` (created automatically). Schema: `backend/utils/database.py`.
All queries use `?` placeholders (no string formatting), and `PRAGMA foreign_keys = ON` is set on every connection.

## Entity-relationship overview

```
users 1 ───< sequences          (a user owns many saved sequences)
users 1 ───< records 1 ───< mutations
              (a user owns many analyses; an analysis contains many mutations)
```

`>` side = "many". Every foreign key uses `ON DELETE CASCADE`: deleting a user removes their
sequences and records; deleting a record removes its mutations.

## Tables, fields and IDs

IDs are random UUID4 strings (`TEXT PRIMARY KEY`), generated in Python, so they are unguessable and
need no central counter. Timestamps are ISO-8601 UTC text.

### users (existing)

| Field         | Type    | Rules                                    |
| ------------- | ------- | ---------------------------------------- |
| id            | TEXT PK | UUID                                     |
| email         | TEXT    | NOT NULL, **UNIQUE** (lower-cased) |
| password_hash | TEXT    | scrypt hash, never plain text            |
| role          | TEXT    | `user` or `admin` (CHECK)            |
| created_at    | TEXT    |                                          |

### records (existing) = one saved analysis

id, owner_id -> users.id, title, total_mutations, overall_classification, report_json, created_at.

### sequences (new) = sequence entity

| Field      | Type    | Rules                                     |
| ---------- | ------- | ----------------------------------------- |
| id         | TEXT PK | UUID                                      |
| owner_id   | TEXT    | FK -> users.id, CASCADE                   |
| name       | TEXT    | 1-100 characters (CHECK)                  |
| kind       | TEXT    | `reference` or `sample` (CHECK)       |
| sequence   | TEXT    | normalized bases, A/T/G/C only, not empty |
| length     | INTEGER | > 0 (CHECK)                               |
| gc_content | REAL    | 0-100 (CHECK)                             |
| checksum   | TEXT    | SHA-256 of the normalized sequence        |
| created_at | TEXT    |                                           |

### mutations (new) = mutation entity

| Field             | Type    | Rules                                                   |
| ----------------- | ------- | ------------------------------------------------------- |
| id                | TEXT PK | UUID                                                    |
| record_id         | TEXT    | FK -> records.id, CASCADE                               |
| mutation_no       | TEXT    | `M1`, `M2`... as in the report                      |
| type              | TEXT    | `Substitution`, `Insertion` or `Deletion` (CHECK) |
| category, subtype | TEXT    | e.g. `SNP` / `Transition` (nullable)                |
| position          | INTEGER | >= 0 (CHECK)                                            |
| original, mutated | TEXT    | bases, `-` for a gap                                  |
| created_at        | TEXT    |                                                         |

## One-to-many relationships

- One **record** has many **mutations**: when `POST /api/records` saves a report, every mutation in it is
  inserted in the SAME transaction as the record (both saved or neither).
- One **user** has many **sequences** (and many records).

## CRUD

| Entity   | Create                           | Read                                                     | Update                                      | Delete                         |
| -------- | -------------------------------- | -------------------------------------------------------- | ------------------------------------------- | ------------------------------ |
| sequence | `POST /api/sequences`          | `GET /api/sequences`, `GET /api/sequences/{id}`      | `PATCH /api/sequences/{id}` (rename only) | `DELETE /api/sequences/{id}` |
| record   | `POST /api/records`            | `GET /api/records`, `GET /api/records/{id}`          | - (reports are immutable)                   | `DELETE /api/records/{id}`   |
| mutation | automatic when a record is saved | `GET /api/records/{id}/mutations?type=&limit=&offset=` | - (derived data: re-run the analysis)       | automatic (cascade)            |

Bases of a sequence cannot be edited: different bases mean a different checksum, so save a new sequence.
Access rule everywhere: owner or admin (403 for others, 404 if missing).

## Indexes

| Index                                                            | Why                                                                                  |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `idx_records_owner` records(owner_id)                          | list "my records"                                                                    |
| `idx_sequences_owner` sequences(owner_id, created_at)          | list "my sequences", newest first                                                    |
| `idx_mutations_record_position` mutations(record_id, position) | list a record's mutations in order                                                   |
| `idx_mutations_type` mutations(type)                           | filter by mutation type                                                              |
| automatic unique indexes                                         | users(email), sequences(owner_id, kind, checksum), mutations(record_id, mutation_no) |

## Duplicate prevention

| What                                                   | How                                                                                                                                                                                                                                      |
| ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Same email twice                                       | `UNIQUE(email)` -> 409 `email_already_registered`                                                                                                                                                                                    |
| Same sequence saved twice by one user in the same role | `UNIQUE(owner_id, kind, checksum)` -> 409 `duplicate_sequence`. Case, spaces and FASTA headers are ignored because the checksum is of the normalized bases. Another user, or the same bases saved as the other `kind`, is allowed. |
| Same mutation number twice in one record               | `UNIQUE(record_id, mutation_no)`                                                                                                                                                                                                       |

The database constraint is the real guard (a "check then insert" can race); the service just turns the
error into a clear message that includes the existing sequence's id.

## Validation (two layers)

1. API layer (Pydantic): name 1-100 characters, `kind` must be `reference`/`sample` -> 422 `validation_error`.
2. Service layer: FASTA header/whitespace removed, upper-cased, A/T/G/C only (error names the bad character
   and its position), not empty, at most `MAX_SEQUENCE_LENGTH` -> 400.
3. Database layer: CHECK constraints (kind, length, GC range, mutation type, position) and NOT NULL, so bad
   data is rejected even if some code skips the layers above.

## Tests

`backend/tests/test_database.py` (29 tests): tables and indexes exist, UUID ids, CRUD, authorization,
duplicates (API and database level), validation, mutations stored with records, cascade deletes.

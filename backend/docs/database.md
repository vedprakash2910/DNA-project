# Database design

SQLite file: `backend/data/app.db` (created automatically). Schema: `backend/utils/database.py`.
All queries use `?` placeholders (no string formatting), and `PRAGMA foreign_keys = ON` is set on every connection.

## Configuration (connection string / environment variables)

| Variable            | Example                                              | Meaning                                                                         |
| ------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------- |
| `DATABASE_URL`      | `sqlite:///data/app.db`, `sqlite:////var/lib/app.db` | Preferred. 3 slashes = relative to `backend/`, 4 slashes = absolute path.       |
| `DATABASE_PATH`     | `/tmp/test.db`                                       | Older plain-path setting. Ignored when `DATABASE_URL` is set.                   |
| `DATABASE_TIMEOUT`  | `10`                                                 | Seconds to wait on a busy database before "database is locked".                 |

Neither set -> `backend/data/app.db`. A bad `DATABASE_URL` (wrong scheme, `:memory:`) stops start-up with a
clear message instead of silently using another file. See `backend/.env.example`.

## Connection lifecycle

1. **Start-up**: `main.py` lifespan calls `init_db()` -> creates the folder, tables, indexes, turns on WAL mode and
   migrates older files (adds the two `records.*_sequence_id` columns). Safe to run repeatedly.
2. **Per unit of work**: `with get_connection() as conn:` opens ONE short connection (foreign keys ON), **commits** if the
   block finishes, **rolls back** if it raises, and **always closes** it. Nothing is shared between requests.
3. `get_connection(write=True)` takes the write lock first (`BEGIN IMMEDIATE`). Used whenever the code reads and then
   writes (authorize + delete, rename), so nobody can change the row in between.

## Layers

```
routes/ (HTTP)  ->  services/ (rules, authorization, errors)  ->  repositories/ (SQL only)  ->  utils/database.py
```

`repositories/` = `user_`, `sequence_`, `record_`, `mutation_repository.py`. They take a `conn`, run one parameterized
query and return rows / row counts. Services decide 404 / 403 / 409 and pass the same `conn` to several repository calls
when they must be one transaction.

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

id, owner_id -> users.id, title, total_mutations, overall_classification, report_json, created_at,
`reference_sequence_id` and `sample_sequence_id` (both optional, -> sequences.id, `ON DELETE SET NULL`: deleting a
sequence keeps the analysis and clears the link).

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
- One **sequence** can be used by many **records** (as reference or sample) through the optional link columns.

## CRUD

| Entity   | Create                           | Read                                                     | Update                                      | Delete                         |
| -------- | -------------------------------- | -------------------------------------------------------- | ------------------------------------------- | ------------------------------ |
| sequence | `POST /api/sequences`          | `GET /api/sequences`, `GET /api/sequences/{id}`      | `PATCH /api/sequences/{id}` (rename only) | `DELETE /api/sequences/{id}` |
| record   | `POST /api/records`            | `GET /api/records`, `GET /api/records/{id}`          | - (reports are immutable)                   | `DELETE /api/records/{id}`   |
| mutation | automatic when a record is saved | `GET /api/records/{id}/mutations?type=&limit=&offset=` | - (derived data: re-run the analysis)       | automatic (cascade)            |

Extra read endpoints: `GET /api/records/{id}/mutations/{mutation_id}` (one mutation) and
`GET /api/sequences/{id}/records` (analyses that used a sequence). `POST /api/records` accepts optional
`reference_sequence_id` / `sample_sequence_id`.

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

## Queries

| Question                                   | Repository function                              | Endpoint                                   |
| ------------------------------------------ | ------------------------------------------------ | ------------------------------------------ |
| Records of a user (admin: everyone's)      | `record_repository.list_by_user(conn, owner_id)` | `GET /api/records`                         |
| Sequences of a user (filter kind, paging)  | `sequence_repository.list_page(conn, owner_id, kind, limit, offset)` | `GET /api/sequences`   |
| Analyses that used a sequence              | `record_repository.list_by_sequence(conn, sequence_id, owner_id)` | `GET /api/sequences/{id}/records` |
| Mutations of an analysis (type filter, paging) | `mutation_repository.list_by_record(conn, record_id, type, limit, offset)` | `GET /api/records/{id}/mutations` |

Values always travel as `?` parameters. The only text put into SQL by f-string is a `WHERE` clause assembled from
fixed constants in the repository itself, never from user input.

## Missing records

Repositories return `None` (one row) or `0` (rows changed) - they never raise "not found". Services turn that into
errors: `record_not_found`, `sequence_not_found`, `mutation_not_found` (all 404); somebody else's row is 403.
A row that vanishes between the check and the delete (two requests at once) is also reported as 404, not a crash.

## Transactions

| Operation                          | Guarantee                                                                                       |
| ---------------------------------- | ----------------------------------------------------------------------------------------------- |
| Save a record                      | record + all its mutations in one transaction; one bad mutation rolls everything back          |
| Delete record / sequence, rename   | authorize + change under one write lock (`write=True`)                                          |
| Delete a record                    | its mutations are removed by `ON DELETE CASCADE` in the same statement                         |
| Any error inside `get_connection`  | automatic rollback, connection closed                                                           |

## Validation (two layers)

1. API layer (Pydantic): name 1-100 characters, `kind` must be `reference`/`sample` -> 422 `validation_error`.
2. Service layer: FASTA header/whitespace removed, upper-cased, A/T/G/C only (error names the bad character
   and its position), not empty, at most `MAX_SEQUENCE_LENGTH` -> 400.
3. Database layer: CHECK constraints (kind, length, GC range, mutation type, position) and NOT NULL, so bad
   data is rejected even if some code skips the layers above.

## Tests

`backend/tests/test_database.py` (29 tests): tables and indexes exist, UUID ids, CRUD, authorization,
duplicates (API and database level), validation, mutations stored with records, cascade deletes.

`backend/tests/test_database_layer.py` (29 tests): `DATABASE_URL` parsing and priority, connection lifecycle (closed,
commit/rollback, WAL, foreign keys, migration of an old file, start-up), SQL-injection text, queries by user / sequence /
analysis, 404 for missing rows, atomic record + mutations, write lock.

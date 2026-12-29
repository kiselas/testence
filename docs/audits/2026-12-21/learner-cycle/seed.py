"""CORE-248. Run the actual seed and history query in a disposable in-memory SQL engine."""

import asyncio
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter
from uuid import UUID

from app.models import METADATA
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import AddConstraint, CreateTable
from stand import learner_seed

OWNER = UUID(int=1)
STAFF = UUID(int=2)
TABLES = """user user_modules modules establishments training_workspaces training_workspace_establishments
employee_training_profiles learning_programs learning_program_versions program_items training_assignments
training_assignment_audiences training_enrollments enrollment_items training_acknowledgements""".split()


def check(ok: bool, label: str) -> None:
    if not ok:
        raise ValueError(label)


class Local:
    def __init__(self, process):
        self.process = process
        self.calls = 0

    def query(self, sql, *values):
        self.calls += 1
        self.process.stdin.write(json.dumps({"sql": sql, "values": values}, default=str) + "\n")
        self.process.stdin.flush()
        result = json.loads(self.process.stdout.readline())
        if "error" in result:
            raise ValueError(result["code"], result["error"], self.calls)
        return result

    async def execute(self, sql, *values):
        return "UPDATE " + str(self.query(sql, *values)["count"])

    async def fetch(self, sql, *values):
        rows = self.query(sql, *values)["rows"]
        for row in rows:
            for key in ("completed", "due", "finished", "course_finished", "lesson_finished"):
                if row.get(key) is not None:
                    row[key] = datetime.fromisoformat(row[key])
        return rows

    async def fetchrow(self, sql, *values):
        (row,) = await self.fetch(sql, *values)
        return row


def schema(db):
    keys = []
    for name in TABLES:
        table = METADATA.tables[name]
        stmt = CreateTable(table, include_foreign_key_constraints=[])
        ddl = str(stmt.compile(dialect=dialect()))
        if name != "user":
            ddl = ddl.replace("\tid BIGINT NOT NULL,", "\tid BIGSERIAL NOT NULL,", 1)
            check("\tid BIGSERIAL" in ddl, name)
        db.query(ddl)
        keys.extend(fk for fk in table.foreign_key_constraints if fk.referred_table.name in TABLES)
    # Distinct ranges catch swapped foreign keys that a fresh all-ones seed would miss.
    db.query(
        "SELECT setval(pg_get_serial_sequence(name,'id'),n*100) "
        "FROM unnest($1::text[]) WITH ORDINALITY AS t(name,n)",
        TABLES[6:],
    )
    for fk in keys:
        db.query(str(AddConstraint(fk).compile(dialect=dialect())))
    db.query(
        """INSERT INTO "user"(id,email,is_active,is_verified,is_superuser,created_at,updated_at,hashed_password,expires_at)
              VALUES ($1,'owner@example.com',true,true,false,now(),now(),'fixture-only',now()+interval '1 month'),
              ($2,$3,true,true,false,now(),now(),null,null)""",
        OWNER,
        STAFF,
        f"nd058-staff-{OWNER.hex}@example.com",
    )
    db.query("""INSERT INTO modules(id,name,slug,price,created_at,updated_at)
              VALUES (1,'Training','training',1,now(),now())""")
    db.query(
        """INSERT INTO user_modules(id,user_id,module_id,activated_at,expires_at,created_at,updated_at)
              VALUES (1,$1,1,now()-interval '7 days',now()-interval '1 day',now(),now())""",
        OWNER,
    )
    db.query(
        """INSERT INTO establishments(id,user_id,slug,name,created_at,updated_at)
              VALUES (71,$1,$2,'Cafe',now(),now())""",
        OWNER,
        OWNER.hex,
    )
    db.query(
        """INSERT INTO training_workspaces(id,owner_id,name,timezone,default_language,status,created_at,updated_at)
              VALUES (91,$1,'School','UTC','ru','active',now(),now())""",
        OWNER,
    )
    db.query("""INSERT INTO training_workspace_establishments(id,workspace_id,establishment_id,status,created_at,updated_at)
              VALUES (1,91,71,'active',now(),now())""")
    return len(keys)


MUTATIONS = {
    "future": "UPDATE user_modules SET expires_at=now()+interval '1 day'",
    "late": "UPDATE user_modules SET expires_at=now()-interval '4 days'",
    "staff": "UPDATE employee_training_profiles SET state='archived'",
    "statement": "UPDATE training_acknowledgements SET statement='changed'",
    "missing": "DELETE FROM training_acknowledgements",
    "status": "UPDATE enrollment_items SET status='available'",
    "clock": "UPDATE training_acknowledgements SET accepted_at=accepted_at+interval '1 second'",
    "extra": """INSERT INTO training_assignments(workspace_id,program_version_id,title,status,created_by,activated_at,
                    created_at,updated_at)
                SELECT workspace_id,program_version_id,'extra','active',created_by,now(),now(),now()
                FROM training_assignments""",
}


async def exercise(db, label):
    initial = db.calls
    receipt = await learner_seed.seed(
        db, OWNER, {"workspace": 91, "venue": 71, "staff": str(STAFF)}
    )
    calls = db.calls - initial
    result = await learner_seed.facts(db, OWNER, receipt)
    (row,) = result["rows"]
    check(row["intact"] and row["prior"] and row["completed"] == receipt["completed"], "initial")
    check(row["tasks"] == row["enrollments"] == 1, "counts")
    names = (
        "workspace venue program profile version step task enrollment item acknowledgement".split()
    )
    check(len({receipt[key] for key in names}) == len(names), "identity overlap")
    check(all(row[key] == receipt[key] for key in names), "identity mismatch")
    check(calls == 3, "unexpected seed calls")
    db.query("SAVEPOINT prior")
    db.query(MUTATIONS[label])
    altered = await learner_seed.facts(db, OWNER, receipt)
    if label in {"missing", "staff"}:
        check(not altered["rows"], label)
    else:
        (bad,) = altered["rows"]
        if label == "extra":
            check(bad["tasks"] == 2 and bad["enrollments"] == 1, label)
        elif label in {"late", "future"}:
            check(not bad["prior"] and bad["intact"], label)
        else:
            check(not bad["intact"], label)
    db.query("ROLLBACK TO SAVEPOINT prior")
    check(await learner_seed.facts(db, OWNER, receipt) == result, "recovery")
    return receipt["enrollment"]


async def compare(db):
    db.query("BEGIN")
    schema(db)
    await exercise(db, "extra")
    db.query("ROLLBACK")
    for shared in (False, True, True, False):
        start = perf_counter()
        db.query("BEGIN")
        if shared:
            keys = schema(db)
        ids = set()
        for label in MUTATIONS:
            db.query("SAVEPOINT trial")
            if not shared:
                keys = schema(db)
            ids.add(await exercise(db, label))
            db.query("ROLLBACK TO SAVEPOINT trial")
            db.query("RELEASE SAVEPOINT trial")
            if shared:
                check(db.query("SELECT id FROM training_enrollments")["rows"] == [], "residue")
        db.query("ROLLBACK")
        check(len(ids) == (len(MUTATIONS) if shared else 1), "sequence lifetime")
        print(  # noqa: T201
            "shared" if shared else "fresh",
            len(TABLES),
            "tables",
            keys,
            "FKs",
            len(MUTATIONS),
            "controls",
            len(ids),
            "distinct sequence IDs",
            round(perf_counter() - start, 4),
            "s",
        )


def main(experiment=compare):
    node = shutil.which("node")
    check(node is not None, "Node missing")
    with subprocess.Popen(  # noqa: S603 - local in-memory driver
        [node, str(Path(__file__).with_name("memory.mjs")), sys.argv[1]],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as process:
        try:
            asyncio.run(experiment(Local(process)))
        finally:
            process.stdin.close()
            process.wait(timeout=10)
        check(process.returncode == 0, "engine exit")


if __name__ == "__main__":
    main()

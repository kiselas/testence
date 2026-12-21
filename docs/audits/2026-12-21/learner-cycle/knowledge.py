"""CORE-285. Run repository SQL against a disposable PGlite database and project real service views."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import seed
from app.repositories.training.learner import TrainingLearnerRepository
from app.services.training.learner import TrainingLearnerService, TrainingNotFoundError
from seed import OWNER, STAFF, check
from sqlalchemy import LABEL_STYLE_TABLENAME_PLUS_COL
from sqlalchemy.dialects.postgresql import dialect
from stand import knowledge_seed, learner_seed
from stand.knowledge_samples import NEEDLES, TITLES


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def first(self):
        return self.rows[0] if self.rows else None

    def all(self):
        return self.rows

    def scalar_one(self):
        ((value,),) = self.rows
        return value

    def scalars(self):
        return Rows([row[0] for row in self.rows])


class Session:
    """Only adapt parameter binding, client timestamp defaults and hydration for this local slice."""

    def __init__(self, db):
        self.db = db
        self.calls = 0

    async def execute(self, stmt):
        self.calls += 1
        if stmt.is_select:
            stmt = stmt.set_label_style(LABEL_STYLE_TABLENAME_PLUS_COL)
        compiled = stmt.compile(
            dialect=dialect(paramstyle="numeric_dollar"),
            compile_kwargs={"render_postcompile": True},
        )
        values = compiled.params
        for key in ("created_at", "updated_at"):
            if key in values and values[key] is None:
                values[key] = datetime.now(UTC)
        rows = self.db.query(str(compiled), *[values[k] for k in compiled.positiontup])["rows"]
        if not stmt.is_select:
            return Rows([])
        cols = stmt.column_descriptions
        if len(cols) == 1 and not hasattr(cols[0]["expr"], "__table__"):
            return Rows([tuple(row.values()) for row in rows])

        def record(entry, row):
            table = entry["expr"].__table__
            return SimpleNamespace(**{c.name: row[table.name + "_" + c.name] for c in table.c})

        return Rows([tuple(record(col, row) for col in cols) for row in rows])


def view(record):
    return record.model_dump(mode="json")


async def knowledge(db):
    seed.TABLES.extend(
        """training_positions employee_training_positions training_materials training_material_versions
               training_source_chunks training_learner_bookmarks training_learner_recent_views""".split()
    )
    db.query("BEGIN")
    keys = seed.schema(db)
    db.query("UPDATE user_modules SET expires_at=now()+interval '1 month'")
    base = await learner_seed.seed(db, OWNER, {"workspace": 91, "venue": 71, "staff": str(STAFF)})
    receipt = await knowledge_seed.extend(db, OWNER, base)
    session = Session(db)
    service = TrainingLearnerService(TrainingLearnerRepository(session), AsyncMock(), AsyncMock())
    user = SimpleNamespace(id=STAFF)
    books = receipt["knowledge"]

    async def snapshot():
        return await knowledge_seed.facts(db, OWNER, receipt)

    initial = await snapshot()
    check(
        initial
        == {"materials": 4, "public": 2, "drafts": 1, "restricted": 1, "recent": [], "saved": []},
        "audience seed",
    )
    output = {"books": books, "listing": {}, "documents": {}, "denied": {}}
    for name in ("all", *TITLES):
        data = await service.knowledge_base(user, search=NEEDLES.get(name), limit=100)
        output["listing"][name] = view(data)
    for name in ("cash", "safe"):
        version = books[name]["version"]
        doc = await service.get_knowledge_document(user, version)
        check(
            doc.title == TITLES[name] and [c.id for c in doc.chunks] == books[name]["chunks"],
            "document",
        )
        output["documents"][name] = view(doc)
        if name == "cash":
            for _ in range(2):
                response = await service.set_bookmark(user, version, bookmarked=True)
                check(response.is_bookmarked, "idempotent bookmark")
            output["mark"] = view(response)
        else:
            await service.get_knowledge_document(user, version)
    output["saved"] = view(await service.bookmarks(user))
    output["recent"] = view(await service.recent(user))
    output["saved_doc"] = view(await service.get_knowledge_document(user, books["cash"]["version"]))
    state = await snapshot()
    check(
        state["saved"] == [books["cash"]["version"]]
        and state["recent"] == [books[n]["version"] for n in ("cash", "safe")],
        "saved state",
    )
    for name in ("draft", "position"):
        try:
            denied = await service.get_knowledge_document(user, books[name]["version"])
        except TrainingNotFoundError as exc:
            output["denied"][name] = {"status": 404, "data": {"detail": str(exc)}}
        else:
            output["denied"][name] = {"status": 200, "data": view(denied)}
    output["after_recent"] = view(await service.recent(user))
    output["after"] = await snapshot()
    print(len(seed.TABLES), "tables", keys, "FKs", session.calls, "repository statements")  # noqa: T201
    print(
        "Totals",
        {k: v["total"] for k, v in output["listing"].items()},
        "document outcomes",
        {k: v["status"] for k, v in output["denied"].items()},
    )  # noqa: T201
    db.query("ROLLBACK")
    Path(sys.argv[2]).write_text(json.dumps(output), encoding="utf-8")
    check(
        output["listing"]["all"]["total"] == 2
        and all(
            output["listing"][k]["total"] == 0 and output["denied"][k]["status"] == 404
            for k in ("draft", "position")
        )
        and output["after"] == state
        and [row["resource_id"] for row in output["after_recent"]["items"]] == state["recent"],
        "knowledge scope",
    )


if __name__ == "__main__":
    seed.main(knowledge)

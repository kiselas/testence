"""CORE-284. Exercise the practice fixture and production service without a running stand."""

import json
from uuid import uuid4

import practice_evidence as rules
import seed
from app.models import METADATA
from seed import OWNER, STAFF, check
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateTable
from stand import learner_seed, practice_seed


async def archive(db, r):
    sent = []

    def event(name, aggregate):
        db.query(
            """INSERT INTO training_outbox_events(event_id,workspace_id,event_type,aggregate_type,
            aggregate_id,request_id,idempotency_key,payload,occurred_at,created_at,updated_at)
            VALUES ($1,$2,$3,'practical_submission',$4,'audit',$5,'{}',now(),now(),now())""",
            str(uuid4()),
            r["workspace"],
            "training." + name,
            str(aggregate),
            str(uuid4()),
        )

    async def verify(reviewed):
        db_state = await practice_seed.facts(db, OWNER, r)
        check(rules.state(r, db_state, sent, reviewed), "attempts and outbox")

    db.query("UPDATE enrollment_items SET status='in_progress' WHERE id=$1", r["practical_item"])
    await verify(0)
    for i, decision in enumerate(rules.DECISIONS):
        row = await db.fetchrow(
            """WITH work AS (
           INSERT INTO training_practical_submissions(workspace_id,enrollment_item_id,profile_id,
              practical_task_version_id,attempt_number,status,employee_comment,checklist,submitted_at,created_at,updated_at)
           VALUES ($1,$2,$3,$4,$5,'submitted',$6,'[true]',now(),now(),now()) RETURNING id
        ), proof AS (
           INSERT INTO training_practical_evidence(submission_id,object_key,file_name,content_type,size_bytes,
              checksum,scan_status,created_at,updated_at)
           SELECT id,$7,$7,'text/plain',$8,'sample','clean',now(),now() FROM work RETURNING id
        )
        SELECT work.id,proof.id AS file FROM work,proof""",
            r["workspace"],
            r["practical_item"],
            r["profile"],
            r["practical_version"],
            i + 1,
            rules.COMMENTS[i],
            rules.FILES[i],
            len(rules.BODIES[i]),
        )
        event("practice.submitted", row["id"])
        sent.append(
            dict(
                id=row["id"],
                workspace_id=r["workspace"],
                enrollment_item_id=r["practical_item"],
                profile_id=r["profile"],
                practical_task_version_id=r["practical_version"],
                attempt_number=i + 1,
                task_title=rules.TITLE,
                employee_comment=rules.COMMENTS[i],
                checklist=[True],
                status="submitted",
                submitted_at="t",
                resolved_at=None,
                reviews=[],
                evidence=[
                    dict(
                        id=row["file"],
                        file_name=rules.FILES[i],
                        content_type="text/plain",
                        size_bytes=len(rules.BODIES[i]),
                        scan_status="clean",
                    )
                ],
            )
        )
        await verify(i)
        db.query(
            """INSERT INTO training_practical_reviews(submission_id,reviewer_id,decision,total_score,comment,created_at,updated_at)
           VALUES ($1,$2,$3,$4,$5,now(),now())""",
            row["id"],
            r["mentor"]["id"],
            decision,
            i * 100,
            rules.REVIEWS[i],
        )
        db.query(
            "UPDATE training_practical_submissions SET status=$2,resolved_at=now() WHERE id=$1",
            row["id"],
            decision,
        )
        event("practice." + decision, row["id"])
        if i:
            db.query(
                "UPDATE enrollment_items SET status='completed',completed_at=now() WHERE id=$1",
                r["practical_item"],
            )
            db.query(
                "UPDATE training_enrollments SET status='completed',completed_at=now() WHERE id=$1",
                r["enrollment"],
            )
            event("program.completed", r["enrollment"])
        await verify(i + 1)
    db.query("SAVEPOINT change")
    event("practice.approved", sent[-1]["id"])
    check(not rules.state(r, await practice_seed.facts(db, OWNER, r), sent, 2), "missed duplicate")
    db.query("ROLLBACK TO change")
    db.query("DELETE FROM training_practical_reviews WHERE submission_id=$1", sent[0]["id"])
    check(
        not rules.state(r, await practice_seed.facts(db, OWNER, r), sent, 2), "missed lost decision"
    )
    db.query("ROLLBACK TO change")
    await verify(2)
    print("Both attempts, files and decisions, duplicate and missing controls, recovery ok")  # noqa: T201


async def practice(db):
    seed.TABLES.extend(
        """roles permissions user_permissions user_establishment_roles training_mentor_assignments
        training_practical_tasks training_practical_task_versions training_practical_submissions
        training_practical_evidence training_practical_reviews training_outbox_events""".split()
    )
    db.query("BEGIN")
    keys = seed.schema(db)
    links = METADATA.tables["role_permission_v2"]
    db.query(str(CreateTable(links).compile(dialect=dialect())))
    db.query(
        """INSERT INTO permissions(name,slug,resource_type,is_global,created_at,updated_at)
       SELECT slug,slug,'establishment',false,now(),now() FROM unnest($1::text[]) AS slug""",
        [
            "analytics:read",
            "establishment:read",
            "menu:read",
            "training:learn",
            "training:team:read",
            "training:content:read",
            "training:practice:approve",
        ],
    )
    db.query("UPDATE user_modules SET expires_at=now()+interval '1 month'")
    base = await learner_seed.seed(db, OWNER, {"workspace": 91, "venue": 71, "staff": str(STAFF)})
    receipt = await practice_seed.extend(db, OWNER, base)
    state = await practice_seed.facts(db, OWNER, receipt)
    json.dumps([receipt, state])
    check(
        state["attempts"] == []
        and state["completions"] == state["approvals"] == 0
        and state["item"] == "available",
        "initial state",
    )
    check(
        len({receipt["peer"]["profile"], receipt["profile"], receipt["mentor"]["profile"]}) == 3,
        "distinct staff",
    )
    await archive(db, receipt)
    await practice_seed.retire(db, OWNER, receipt)
    check(
        db.query(
            """SELECT count(*)::int AS n FROM "user" WHERE NOT is_active AND hashed_password IS NULL"""
        )["rows"][0]["n"]
        == 2,
        "cleanup",
    )
    print(
        len(seed.TABLES) + 1,
        "tables",
        keys + len(links.foreign_key_constraints),
        "FKs, distinct staff, empty attempts and cleanup ok",
    )  # noqa: T201
    db.query("ROLLBACK")


if __name__ == "__main__":
    seed.main(practice)

"""CORE-283. Exercise fixture SQL against the application's metadata in memory."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import seed
from app import models
from app.schemas.training.learner import AttemptAnswersWrite
from app.services.training.learner import (
    TrainingAssessmentSettings,
    TrainingConflictError,
    TrainingLearnerService,
)
from seed import OWNER, STAFF, check
from stand import assessment_seed, learner_seed


async def service(db, receipt, name, row):
    repo = AsyncMock()
    events = AsyncMock()
    learner = TrainingLearnerService(repo, events, AsyncMock())
    actor = SimpleNamespace(id=STAFF)
    repo.list_profiles.return_value = [SimpleNamespace(id=receipt["profile"])]
    record = models.TrainingEnrollment(
        id=receipt["enrollment"],
        profile_id=receipt["profile"],
        program_version_id=receipt["version"],
        status="in_progress",
    )
    item = models.EnrollmentItem(
        id=row["item"], program_item_id=801, enrollment_id=record.id, status="available"
    )
    repo.get_item.return_value = item, record
    repo.list_items.return_value = [item]
    repo.list_dependencies.return_value = []
    repo.workspace_id_for_enrollment.return_value = receipt["workspace"]
    repo.get_program_item.return_value = SimpleNamespace(
        required=True, item_type="assessment", assessment_version_id=row["version"]
    )

    def select(table, where, value):
        return [
            SimpleNamespace(**entry)
            for entry in db.query(
                "SELECT * FROM " + table + " WHERE " + where + "=$1 ORDER BY id", value
            )["rows"]
        ]

    (version,) = select("training_assessment_versions", "id", row["version"])
    repo.get_assessment_version.return_value = version
    questions = select("training_question_versions", "assessment_version_id", version.id)
    repo.list_questions.return_value = questions
    repo.options_by_question.return_value = {
        q.id: select("training_question_options", "question_version_id", q.id) for q in questions
    }
    repo.active_attempt.return_value = None
    repo.list_attempts.return_value = []
    repo.list_answers.return_value = []
    repo.get_answer.side_effect = lambda _, qid: next(
        (a for a in repo.list_answers.return_value if a.question_version_id == qid), None
    )

    def save(obj):
        if isinstance(obj, models.TrainingAttempt) and obj.id is None:
            obj.id = 403
            repo.get_attempt.return_value = obj
            repo.list_attempts.return_value.append(obj)
        if isinstance(obj, models.TrainingAttemptAnswer) and obj.id is None:
            obj.id = 601 + len(repo.list_answers.return_value)
            repo.list_answers.return_value.append(obj)

    repo.save.side_effect = save
    first = await learner.start_attempt(actor, item.id)
    attempt = repo.get_attempt.return_value
    check(sorted(attempt.question_order) == row["questions"], "issued")
    check(
        all("is_correct" not in o for q in first.model_dump()["questions"] for o in q["options"]),
        "hidden keys",
    )
    answers = {"pass": "aa", "limit": "ba", "wait": "bb", "timeout": "aa"}[name]

    async def send(pos):
        payload = AttemptAnswersWrite.model_validate(
            {
                "answers": [
                    {"question_version_id": attempt.question_order[pos], "response": answers[pos]}
                ]
            }
        )
        return await learner.save_answers(actor, first.id, payload)

    if name == "timeout":
        check(attempt.expires_at - attempt.started_at == timedelta(minutes=1), "duration")
        attempt.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        try:
            await send(0)
        except TrainingConflictError as exc:
            check("истекло" in str(exc) and not repo.list_answers.return_value, "late write")
            return
        raise ValueError("late write accepted")
    await send(0)
    fresh = await learner.get_attempt(actor, first.id)
    check([q.response for q in fresh.questions] == [answers[0], None], "resume")
    await send(1)
    result = await learner.submit_attempt(actor, first.id)
    check(
        result.passed == (name == "pass") and result.critical_failed == (name == "limit"), "grade"
    )
    check(result.score_percent == 50 * answers.count("a"), "percent")
    writes = repo.save.await_count
    check(
        await learner.submit_attempt(actor, first.id) == result and repo.save.await_count == writes,
        "duplicate",
    )
    check(not any(q.explanation for q in result.questions), "explanation")
    print(
        name,
        result.score_percent,
        "per-question correctness",
        sum(q.is_correct is not None for q in result.questions),
        "rows",
        len(result.questions),
    )  # noqa: T201
    if name != "pass":
        try:
            await learner.start_attempt(actor, item.id)
        except TrainingConflictError as exc:
            check(("позже" if name == "wait" else "Исчерпаны") in str(exc), "reason")
            return
        raise ValueError("invalid restart")


async def assessment(db):
    seed.TABLES.extend(
        """training_assessments training_assessment_versions training_questions training_question_versions
        training_question_options training_attempts training_attempt_answers""".split()
    )
    db.query("BEGIN")
    keys = seed.schema(db)
    db.query("UPDATE user_modules SET expires_at=now()+interval '1 month'")
    base = await learner_seed.seed(db, OWNER, {"workspace": 91, "venue": 71, "staff": str(STAFF)})
    receipt = await assessment_seed.extend(db, OWNER, base)
    state = await assessment_seed.facts(db, OWNER, receipt)
    json.dumps([receipt, state])
    (expired,) = state["attempts"]
    check(expired["expired"] and expired["answers"] == [], "expired")
    check(expired["id"] == receipt["assessments"]["timeout"]["expired"], "identity")
    check(expired["sequence"] == receipt["assessments"]["timeout"]["questions"], "order")
    for name, row in receipt["assessments"].items():
        (version,) = db.query(
            "SELECT settings FROM training_assessment_versions WHERE id=$1", row["version"]
        )["rows"]
        settings = TrainingAssessmentSettings.model_validate(version["settings"])
        check(
            settings.attempts == (2 if name == "wait" else 1)
            and settings.answer_visibility == "never",
            "settings",
        )
        choices = db.query(
            """SELECT o.is_correct,q.required_critical,q.prompt FROM training_question_options o
           JOIN training_question_versions q ON q.id=o.question_version_id
           WHERE q.assessment_version_id=$1 ORDER BY q.ordinal,o.ordinal""",
            row["version"],
        )["rows"]
        check([c["is_correct"] for c in choices] == [True, False] * 2, "keys")
        check(
            sum(c["required_critical"] for c in choices) == (2 if name == "limit" else 0),
            "critical",
        )
        await service(db, receipt, name, row)
    print(len(seed.TABLES), "tables", keys, "FKs, four assessments and timed-out attempt ok")  # noqa: T201
    db.query("ROLLBACK")


if __name__ == "__main__":
    seed.main(assessment)

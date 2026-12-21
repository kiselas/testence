"""CORE-282. Exercise the course seed, production projection and block rules offline."""

import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import seed
from app import models
from app.schemas.training.learner import LessonProgressWrite
from app.services.training.learner import TrainingLearnerService, TrainingValidationError
from seed import OWNER, STAFF, check
from stand import learner_seed, resume_seed


async def progress(receipt, blocks):
    repo = AsyncMock()
    events = AsyncMock()
    service = TrainingLearnerService(repo, events, AsyncMock())
    actor = SimpleNamespace(id=STAFF)
    repo.list_profiles.return_value = [SimpleNamespace(id=receipt["profile"])]
    record = models.TrainingEnrollment(
        id=receipt["enrollment"],
        profile_id=receipt["profile"],
        program_version_id=receipt["version"],
        status="in_progress",
        due_at=datetime.fromisoformat(receipt["due"]),
    )
    course_item = models.EnrollmentItem(
        id=receipt["course_item"],
        enrollment_id=record.id,
        program_item_id=receipt["course_step"],
        status="in_progress",
    )
    previous = models.EnrollmentItem(
        id=receipt["item"],
        enrollment_id=record.id,
        program_item_id=receipt["step"],
        status="completed",
    )
    items = {
        receipt["course_step"]: SimpleNamespace(
            required=True, item_type="course", course_version_id=receipt["course_version"]
        ),
        receipt["step"]: SimpleNamespace(required=True),
    }
    repo.get_item.return_value = course_item, record
    repo.get_program_item.side_effect = items.__getitem__
    repo.list_items.return_value = [previous, course_item]
    repo.list_dependencies.return_value = []
    repo.workspace_id_for_enrollment.return_value = receipt["workspace"]
    repo.lesson_belongs_to_course_version.return_value = True
    repo.list_lesson_blocks.return_value = blocks
    repo.count_course_lessons.return_value = 2
    prior = SimpleNamespace(status="completed")
    repo.list_lesson_progress_for_course.return_value = [prior]
    repo.get_lesson_progress.return_value = None

    def save(row):
        if isinstance(row, models.TrainingLessonProgress) and row.id is None:
            row.id = 701
            row.status = row.status or "in_progress"
            repo.get_lesson_progress.return_value = row
            repo.list_lesson_progress_for_course.return_value.append(row)

    repo.save.side_effect = save

    async def send(index=None, action=None, response=None, *, percent=0):
        entry = (
            []
            if index is None
            else [{"block_id": blocks[index].id, "action": action, "response": response}]
        )
        data = LessonProgressWrite.model_validate(
            {
                "lesson_version_id": receipt["lesson"],
                "block_completions": entry,
                "completed": index is None,
                "progress_percent": percent,
            }
        )
        return await service.save_lesson_progress(actor, course_item.id, data)

    await send(0, "viewed")
    partial = await send(1, "checked", [0, 1])
    for args in ((3, "answered", [0]), ()):
        try:
            await send(*args, percent=100)
        except TrainingValidationError:
            check(
                repo.get_lesson_progress.return_value.completed_block_ids
                == partial.completed_block_ids,
                "partial lost",
            )
            check(
                record.status == "in_progress" and events.publish.await_count == 0,
                "early completion",
            )
        else:
            raise ValueError("premature completion or wrong answer accepted")
    accepted = await send(3, "answered", [1])
    check(
        accepted.completed_block_ids == sorted(blocks[i].id for i in [0, 1, 3]), "optional credited"
    )
    check(
        record.status == "in_progress" and events.publish.await_count == 0, "automatic completion"
    )
    final = await send(percent=100)
    times = (record.completed_at, course_item.completed_at)
    again = await send(percent=0)
    check(again == final and final.status == "completed", "replay")
    check(
        all(times) and times == (record.completed_at, course_item.completed_at), "completion times"
    )
    seen = sorted(call.args[0].event_type.value for call in events.publish.await_args_list)
    check(seen == ["training.lesson.completed", "training.program.completed"], "duplicate event")
    print("Service: rejected wrong and early; preserved progress; one lesson and one program event")  # noqa: T201


async def course(db):
    seed.TABLES.extend(
        """training_courses training_course_versions training_section_versions
        training_lesson_versions training_content_blocks training_lesson_progress training_outbox_events""".split()
    )
    db.query("BEGIN")
    keys = seed.schema(db)
    db.query("UPDATE user_modules SET expires_at=now()+interval '1 month'")
    base = await learner_seed.seed(db, OWNER, {"workspace": 91, "venue": 71, "staff": str(STAFF)})
    receipt = await resume_seed.extend(db, OWNER, base)
    state = await resume_seed.facts(db, OWNER, receipt)
    check(
        state["course"] == state["enrollment"] == "in_progress" and state["prior"] == "completed",
        "start",
    )
    check(
        state["intro"] == "completed" and json.loads(state["previous"]) == [receipt["intro_block"]],
        "first lesson",
    )
    check(state["lesson"] is None and state["lessons"] == 1 and state["items"] == 2, "no credit")
    blocks = [
        SimpleNamespace(**row)
        for row in db.query(
            "SELECT id,block_type,required,payload FROM training_content_blocks WHERE lesson_version_id=$1 ORDER BY ordinal",
            receipt["lesson"],
        )["rows"]
    ]
    check([b.id for b in blocks] == receipt["blocks"], "order")
    question = blocks[-1]
    public = TrainingLearnerService._learner_block_payload(question)
    check("correct_indices" not in public and "explanation" not in public, "projection")
    check(
        question.payload["correct_indices"] == [1] and "explanation" in question.payload,
        "source preserved",
    )
    trials = [
        (0, "viewed", None, True),
        (1, "checked", [0, 1], True),
        (3, "answered", [1], True),
        (0, "checked", [0], False),
        (1, "viewed", None, False),
        (1, "checked", [0], False),
        (1, "checked", [0, True], False),
        (3, "answered", [0], False),
        (3, "answered", [0, 1], False),
    ]
    for index, action, response, valid in trials:
        payload = LessonProgressWrite.model_validate(
            {
                "lesson_version_id": receipt["lesson"],
                "progress_percent": 100,
                "block_completions": [
                    {"block_id": blocks[index].id, "action": action, "response": response}
                ],
            }
        )
        check("progress_percent" not in payload.model_dump(), "percentage")
        try:
            actual = TrainingLearnerService._validated_completion_ids(
                blocks, payload.block_completions
            )
        except TrainingValidationError:
            check(not valid, "unexpected rejection")
        else:
            check(valid and actual == {blocks[index].id}, "unexpected approval")
    print(len(seed.TABLES), "tables", keys, "FKs", len(trials), "actions and projection ok")  # noqa: T201
    await progress(receipt, blocks)
    db.query("ROLLBACK")


if __name__ == "__main__":
    seed.main(course)

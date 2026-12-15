from __future__ import annotations

from typing import Annotated, Any

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from ddf.domain.exceptions import InvalidStateError
from ddf.domain.models import Entity
from typing_extensions import Doc

from src.courses.domain.assessment.enums import (
    AssignmentSource,
    AssignmentStatus,
    AssignmentType,
    AttemptStatus,
    EvaluationResult,
    EvaluationStatus,
    ExaminerType,
    UnitType,
)
from src.courses.domain.assessment.events import AiEvaluationCreated, AttemptSubmitted


@dataclass(kw_only=True, slots=True)
class Assignment(Entity):
    course_version_id: UUID
    type: Annotated[AssignmentType, Doc("Тип задания: практика или тест.")]
    source: Annotated[AssignmentSource, Doc("Кем создано задание: ИИ или преподавателем.")]
    status: Annotated[AssignmentStatus, Doc("Текущее состояние задания.")]

    unit_type: Annotated[UnitType, Doc("К чему привязано задание: к курсу, модулю или уроку.")]
    unit_id: Annotated[UUID, Doc("Идентификатор курса, модуля или урока, указанного в unit_type.")]

    def change_status(self, status: AssignmentStatus) -> None:
        self.status = status


@dataclass(kw_only=True, slots=True)
class AssignmentVersion(Entity):
    assignment_id: Annotated[UUID, Doc("Идентификатор задания, которому принадлежит версия.")]

    version: Annotated[int, Doc("Номер версии в рамках задания.")]

    title: Annotated[str, Doc("Название задания в этой версии.")]
    description: Annotated[str, Doc("Описание задания в этой версии.")]

    content: Annotated[dict[str, Any], Doc("Структурированное содержимое этой версии задания.")]
    rules: Annotated[dict[str, Any], Doc("Правила, действующие для этой версии задания.")]


@dataclass(kw_only=True, slots=True)
class AssignmentAttempt(Entity):
    assignment_id: Annotated[UUID, Doc("Идентификатор выполняемого задания.")]
    version_id: Annotated[UUID, Doc("Идентификатор версии задания, которую выполняет участник.")]
    member_id: Annotated[UUID, Doc("Идентификатор участника курса, которому принадлежит попытка.")]

    attempt: Annotated[int, Doc("Порядковый номер попытки участника по этому заданию.")]
    status: Annotated[AttemptStatus, Doc("Текущее состояние попытки.")]

    answers: Annotated[dict[str, Any], Doc("Ответы участника в этой попытке.")] = field(
        default_factory=dict
    )

    expires_at: Annotated[
        datetime | None,
        Doc(
            "Момент, начиная с которого попытку нельзя сдать. None — у попытки нет собственного срока."
        ),
    ] = None

    def deadline_reached(self, *, at: datetime, due_at: datetime | None = None) -> bool:
        return any(
            at >= deadline for deadline in (self.expires_at, due_at) if deadline is not None
        )

    def submit(
        self,
        *,
        at: datetime,
        due_at: datetime | None = None,
        answers: dict[str, Any],
    ) -> None:
        if self.status != AttemptStatus.IN_PROGRESS:
            raise InvalidStateError("Attempt is not in progress")

        if self.deadline_reached(at=at, due_at=due_at):
            self.expire()
            return

        self.answers = answers
        self.status = AttemptStatus.SUBMITTED

        self.register_event(
            AttemptSubmitted(
                attempt_id=self.id,
                assignment_id=self.assignment_id,
                version_id=self.version_id,
                member_id=self.member_id,
            )
        )

    def expire(self) -> None:
        self.status = AttemptStatus.EXPIRED


@dataclass(kw_only=True, slots=True)
class AssignmentEvaluation(Entity):
    attempt_id: Annotated[UUID, Doc("Идентификатор попытки, к которой относится оценка.")]
    examiner_type: Annotated[ExaminerType, Doc("Способ проверки: ИИ, преподаватель или оба.")]
    examiner_id: Annotated[UUID | None, Doc("Идентификатор проверяющего.")]
    status: Annotated[EvaluationStatus, Doc("Текущее состояние процесса проверки.")]
    result: Annotated[
        EvaluationResult, Doc("Вывод по попытке: зачтена, не зачтена или требует доработки.")
    ]
    score: Annotated[float, Doc("Количество баллов, выставленных за попытку.")]
    feedback: Annotated[str, Doc("Текстовый комментарий проверяющего к попытке.")]
    completed_at: Annotated[
        datetime | None,
        Doc("Момент завершения проверки. None — время завершения не указано."),
    ] = None

    def edit(
        self,
        *,
        result: EvaluationResult | None = None,
        score: float | None = None,
        feedback: str | None = None,
    ) -> None:
        if result is not None:
            self.result = result

        if score is not None:
            self.score = score

        if feedback is not None:
            self.feedback = feedback

    def change_status(self, status: EvaluationStatus) -> None:
        self.status = status

    def register_ai_evaluation_created(self, attempt: AssignmentAttempt) -> None:
        if self.attempt_id != attempt.id:
            raise InvalidStateError("Evaluation belongs to another attempt")

        self.register_event(
            AiEvaluationCreated(
                evaluation_id=self.id,
                attempt_id=self.attempt_id,
                assignment_id=attempt.assignment_id,
                version_id=attempt.version_id,
                member_id=attempt.member_id,
            )
        )

    def is_final_evaluation(self) -> bool:
        return (
            self.status == EvaluationStatus.COMPLETED
            and self.result == EvaluationResult.PASSED
            and self.completed_at is not None
        )

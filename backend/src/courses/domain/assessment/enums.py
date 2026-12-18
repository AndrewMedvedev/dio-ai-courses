from enum import StrEnum, auto


class PracticeStatus(StrEnum):
    NOT_STARTED = auto()
    FAILED = auto()
    COMPLETED = auto()


class UnitType(StrEnum):
    COURSE_VERSION = auto()
    MODULE = auto()
    LESSON = auto()


class AttemptStatus(StrEnum):
    IN_PROGRESS = auto()
    SUBMITTED = auto()
    CANCELLED = auto()
    EXPIRED = auto()


class AssignmentStatus(StrEnum):
    DRAFT = auto()
    PUBLISHED = auto()
    ARCHIVED = auto()


class AssignmentType(StrEnum):
    PRACTICE = auto()
    TEST = auto()


class TestType(StrEnum):
    """Тип тестирования"""

    MULTIPLE_CHOICE = auto()
    DETAILED_ANSWER = auto()


class AssignmentSource(StrEnum):
    AI = auto()
    TEACHER = auto()


class ExaminerType(StrEnum):
    AI = auto()
    TEACHER = auto()
    HYBRID = auto()


class EvaluationStatus(StrEnum):
    PENDING = auto()
    PROCESSING = auto()
    COMPLETED = auto()
    ERROR = auto()


class EvaluationResult(StrEnum):
    PASSED = auto()
    FAILED = auto()
    NEEDS_REVISION = auto()

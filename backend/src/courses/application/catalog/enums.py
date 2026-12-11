from enum import StrEnum, auto


class CourseVisibility(StrEnum):
    PUBLIC = auto()
    PRIVATE = auto()
    UNLISTED = auto()


class NavigationPolicy(StrEnum):
    FREE = auto()
    SEQUENTIAL = auto()
    REQUIRE_COMPLETION = auto()


class CourseCompletionPolicy(StrEnum):
    ALL_LESSONS = auto()
    ALL_ASSIGNMENTS = auto()
    ALL_REQUIRED = auto()
    CUSTOM = auto()


class AssignmentCreationPolicy(StrEnum):
    AI_ONLY = auto()
    TEACHER_ONLY = auto()
    HYBRID = auto()


class AssignmentEvaluationPolicy(StrEnum):
    AI_ONLY = auto()
    TEACHER_ONLY = auto()
    HYBRID = auto()

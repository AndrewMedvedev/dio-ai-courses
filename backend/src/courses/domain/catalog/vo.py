# pyright: reportAssignmentType=false
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass, field
from enum import StrEnum, auto


class TestType(StrEnum):
    """Тип тестирования"""

    MULTIPLE_CHOICE = auto()
    DETAILED_ANSWER = auto()


class AssignmentType(StrEnum):
    """Тип практического задания."""

    FILE_UPLOAD = "file_upload"  # Загрузка файла
    GITHUB = "github"  # Работа с GitHub-репозиторием


@dataclass(kw_only=True, slots=True)
class Assignment(ABC):
    """Базовая модель задания.

    Attributes:
        assignment_type: Тип задания (загрузка файла или GitHub).
        title: Заголовок задания.
        description: Описание задания.
        evaluation_criteria: Критерии оценки (список строк).
        passing_score: Минимальный балл для зачёта (от 0 до 100, по умолчанию 61).
    """

    assignment_type: AssignmentType
    title: str
    description: str
    evaluation_criteria: list[str]
    passing_score: int = 61


@dataclass(kw_only=True, slots=True)
class FileUploadAssignment(Assignment):
    """Задание с загрузкой файла.

    Attributes:
        assignment_type: Тип задания (всегда FILE_UPLOAD).
        title: Заголовок.
        description: Описание.
        evaluation_criteria: Критерии оценки.
        passing_score: Проходной балл.
        allowed_extensions: Список разрешённых расширений файлов (по умолчанию "*" – любые).
        submission_instructions: Инструкция по отправке работы.
    """

    assignment_type: AssignmentType = AssignmentType.FILE_UPLOAD
    allowed_extensions: list[str] = field(default_factory=lambda: ["*"])
    submission_instructions: str


@dataclass(kw_only=True, slots=True)
class GitHubAssignment(Assignment):
    """Задание с GitHub-репозиторием.

    Attributes:
        assignment_type: Тип задания (всегда GITHUB).
        title: Заголовок.
        description: Описание.
        evaluation_criteria: Критерии оценки.
        passing_score: Проходной балл.
        repository_rules: Правила работы с репозиторием (структура, коммиты, оформление).
        required_branch: Ветка, которую должен использовать студент (по умолчанию "main").
    """

    assignment_type: AssignmentType = AssignmentType.GITHUB
    repository_rules: str
    required_branch: str = "main"


AnyAssignment = FileUploadAssignment | GitHubAssignment

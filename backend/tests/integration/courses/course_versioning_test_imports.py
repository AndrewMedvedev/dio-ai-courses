"""Shared test-only DI stubs for course integration tests without app startup."""

from typing import Any

import sys
from pathlib import Path
from types import ModuleType

_SOURCE_ROOT = Path(__file__).resolve().parents[3] / "src"


def install_course_test_di_stubs() -> None:
    for package_name, package_path in (
        ("src.courses.api", "courses/api"),
        ("src.courses.api.dependencies", "courses/api/dependencies"),
    ):
        package = sys.modules.get(package_name)
        if package is None:
            package = ModuleType(package_name)
            package.__path__ = [str(_SOURCE_ROOT / package_path)]
            package.__package__ = package_name
            sys.modules[package_name] = package

    repos_name = "src.courses.api.dependencies.repos"
    repos = sys.modules.get(repos_name)
    if repos is None:
        repos = ModuleType(repos_name)
        sys.modules[repos_name] = repos
    for attribute in (
        "CourseProgressRepoDep",
        "CourseRepoDep",
        "CourseVersionRepoDep",
        "LessonProgressRepoDep",
        "LessonRepoDep",
        "MemberRepoDep",
        "get_member_repo",
        "get_module_repo",
    ):
        if not hasattr(repos, attribute):
            setattr(repos, attribute, Any)

    iam_name = "src.iam.dependencies"
    iam_dependencies = sys.modules.get(iam_name)
    if iam_dependencies is None:
        iam_dependencies = ModuleType(iam_name)
        sys.modules[iam_name] = iam_dependencies
    if not hasattr(iam_dependencies, "CurrentIdentity"):
        iam_dependencies.CurrentIdentity = Any

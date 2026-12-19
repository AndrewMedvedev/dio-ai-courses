"""Real course policy registration and role semantics regression tests."""

import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from src.courses.application.assessment import policies as assessment_policy_module
from src.courses.application.catalog.policies import ManageCourseOptions
from src.courses.domain.enrollment.vo import MemberRole
from src.courses.domain.permissions.assessment import READ_REVIEW, REVIEW
from src.iam.application.dtos import Identity, IdentityType
from src.iam.application.policies import authorize
from src.iam.application.policies.registry import get_permission_policies
from src.iam.domain.exceptions import PermissionDeniedError
from src.iam.domain.vo import PermissionScope


def _identity(*, org_id, permissions, identity_id=None):
    return Identity(
        id=identity_id or uuid4(),
        type=IdentityType.USER,
        organization_id=org_id,
        permissions=frozenset(permission.code for permission in permissions),
    )


def _resource(*, creator_id, org_id, role):
    return ManageCourseOptions(
        creator_id=creator_id,
        organization_id=org_id,
        member_role=role,
    )


def test_catalog_and_assessment_policy_modules_import_without_duplicate_registration():
    project_root = Path(__file__).resolve().parents[3]
    script = """
import importlib
import sys
from pathlib import Path
from types import ModuleType
root = ModuleType("src")
root.__path__ = [str(Path("src").resolve())]
root.__package__ = "src"
sys.modules["src"] = root
catalog = importlib.import_module("src.courses.application.catalog.policies")
assessment = importlib.import_module("src.courses.application.assessment.policies")
from src.courses.domain.permissions.assessment import READ_REVIEW, REVIEW
from src.iam.application.policies.registry import get_permission_policies
from src.iam.domain.vo import PermissionScope
assert catalog.__name__ == "src.courses.application.catalog.policies"
assert assessment.__name__ == "src.courses.application.assessment.policies"
assert get_permission_policies(READ_REVIEW) == ((PermissionScope.COURSE, assessment.can_read_practice),)
assert get_permission_policies(REVIEW) == ((PermissionScope.COURSE, assessment.can_review_practice),)
"""
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=project_root, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert assessment_policy_module.__name__ == "src.courses.application.assessment.policies"


@pytest.mark.parametrize(
    "role,owner,read_allowed,review_allowed",
    [
        (None, True, True, True),
        (MemberRole.TEACHER, False, True, True),
        (MemberRole.MODERATOR, False, True, False),
        (MemberRole.STUDENT, False, False, False),
        (None, False, False, False),
    ],
)
def test_read_review_and_review_keep_distinct_role_semantics(
    role, owner, read_allowed, review_allowed
):
    org_id = uuid4()
    creator_id = uuid4()
    identity = _identity(
        org_id=org_id,
        permissions=(READ_REVIEW, REVIEW),
        identity_id=creator_id if owner else uuid4(),
    )
    resource = _resource(creator_id=creator_id, org_id=org_id, role=role)

    for permission, allowed in ((READ_REVIEW, read_allowed), (REVIEW, review_allowed)):
        if allowed:
            authorize(identity, permission, resource)
        else:
            with pytest.raises(PermissionDeniedError):
                authorize(identity, permission, resource)


@pytest.mark.parametrize("permission", [READ_REVIEW, REVIEW])
@pytest.mark.parametrize("failure", ["missing_permission", "foreign_organization"])
def test_each_review_policy_denies_missing_permission_and_foreign_organization(
    permission, failure
):
    org_id = uuid4()
    other_org = uuid4()
    identity = _identity(
        org_id=other_org if failure == "foreign_organization" else org_id,
        permissions=() if failure == "missing_permission" else (permission,),
    )
    resource = _resource(creator_id=uuid4(), org_id=org_id, role=MemberRole.TEACHER)

    with pytest.raises(PermissionDeniedError):
        authorize(identity, permission, resource)

# pyright: reportReturnType=false

from typing import Annotated

from fastapi import Depends
from fastembed.sparse import SparseTextEmbedding
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.core.qdrant import qdrant_client
from src.courses.application.assessment.repos.assignment import AssignmentRepository
from src.courses.application.assessment.repos.attempt import AttemptRepository
from src.courses.application.assessment.repos.evaluation import EvaluationRepository
from src.courses.application.assessment.repos.version import VersionRepository
from src.courses.application.catalog.repos import (
    BasicCourseRepository,
    CourseRepository,
    CourseVersionRepository,
    LessonRepository,
    ModuleRepository,
)
from src.courses.application.conversations.repos import ChatRepository
from src.courses.application.enrollment.repos import InvitationRepository, MemberRepository
from src.courses.application.generation.repos import GenerationSessionRepository
from src.courses.application.knowledge.repos import DocumentRepository
from src.courses.application.learning.repos import (
    CourseProgressRepository,
    LessonProgressRepository,
    LessonTheorySessionRepository,
    ModuleProgressRepository,
)
from src.courses.domain.assessment.enums import UnitType
from src.courses.infra.assessment.database.repos.assignment import SqlAssignmentRepository
from src.courses.infra.assessment.database.repos.attempt import SqlAssignmentAttemptRepository
from src.courses.infra.assessment.database.repos.evaluation import (
    SqlAssignmentEvaluationRepository,
)
from src.courses.infra.assessment.database.repos.version import SqlAssignmentVersionRepository
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.conversations.database.repos.chat import SqlChatRepository
from src.courses.infra.enrollment.database.repos.invitation import SqlInvitationRepository
from src.courses.infra.enrollment.database.repos.member import SqlMemberRepository
from src.courses.infra.generation.database.repos.generation_session import (
    SqlGenerationSessionRepository,
)
from src.courses.infra.knowledge.database.repos.document import SqlDocumentRepository
from src.courses.infra.knowledge.database.repos.vector_repo import QdrantRepository
from src.courses.infra.learning.database.repos.course_progress import SqlCourseProgressRepository
from src.courses.infra.learning.database.repos.lesson_progress import SqlLessonProgressRepository
from src.courses.infra.learning.database.repos.module_progress import SqlModuleProgressRepository
from src.courses.infra.learning.database.repos.theory_session import (
    SqlLessonTheorySessionRepository,
)
from src.shared.dependencies.database import DBSession

splitter = RecursiveCharacterTextSplitter(chunk_size=3072, chunk_overlap=150, length_function=len)

sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")


def get_lesson_repo(session: DBSession) -> LessonRepository:
    return SqlLessonRepository(session)


def get_lesson_progress_repo(session: DBSession) -> LessonProgressRepository:
    return SqlLessonProgressRepository(session)


def get_module_progress_repo(session: DBSession) -> ModuleProgressRepository:
    return SqlModuleProgressRepository(session)


def get_course_progress_repo(session: DBSession) -> CourseProgressRepository:
    return SqlCourseProgressRepository(session)


def get_module_repo(session: DBSession) -> ModuleRepository:
    return SqlModuleRepository(session)


def get_course_repo(session: DBSession) -> CourseRepository:
    return SqlCourseRepository(session)


def get_course_version_repo(session: DBSession) -> CourseVersionRepository:
    return SqlCourseVersionRepository(session)


def get_chat_repo(session: DBSession) -> ChatRepository:
    return SqlChatRepository(session)


def get_document_repo(session: DBSession) -> DocumentRepository:
    return SqlDocumentRepository(session)


def get_theory_session_repo(session: DBSession) -> LessonTheorySessionRepository:
    return SqlLessonTheorySessionRepository(session)


def get_member_repo(session: DBSession) -> MemberRepository:
    return SqlMemberRepository(session)


def get_invitation_repo(session: DBSession) -> InvitationRepository:
    return SqlInvitationRepository(session)


def get_generation_session_repo(session: DBSession) -> GenerationSessionRepository:
    return SqlGenerationSessionRepository(session)


def get_vector_repo() -> QdrantRepository:
    return QdrantRepository(qdrant_client, splitter, sparse_model=sparse_model)


def get_assignment_repo(session: DBSession) -> AssignmentRepository:
    return SqlAssignmentRepository(session)


def get_assignment_version_repo(session: DBSession) -> VersionRepository:
    return SqlAssignmentVersionRepository(session)


def get_assignment_attempt_repo(session: DBSession) -> AttemptRepository:
    return SqlAssignmentAttemptRepository(session)


def get_assignment_evaluation_repo(session: DBSession) -> EvaluationRepository:
    return SqlAssignmentEvaluationRepository(session)


def get_unit_repo(
    unit_type: UnitType,
    course_version_repo: CourseVersionRepoDep,
    module_repo: ModuleRepoDep,
    lesson_repo: LessonRepoDep,
) -> BasicCourseRepository:
    return {
        UnitType.COURSE_VERSION: course_version_repo,
        UnitType.MODULE: module_repo,
        UnitType.LESSON: lesson_repo,
    }[unit_type]


UnitRepoDep = Annotated[BasicCourseRepository, Depends(get_unit_repo)]


LessonRepoDep = Annotated[LessonRepository, Depends(get_lesson_repo)]
LessonProgressRepoDep = Annotated[LessonProgressRepository, Depends(get_lesson_progress_repo)]
ModuleProgressRepoDep = Annotated[ModuleProgressRepository, Depends(get_module_progress_repo)]
CourseProgressRepoDep = Annotated[CourseProgressRepository, Depends(get_course_progress_repo)]
ModuleRepoDep = Annotated[ModuleRepository, Depends(get_module_repo)]
CourseRepoDep = Annotated[CourseRepository, Depends(get_course_repo)]
CourseVersionRepoDep = Annotated[CourseVersionRepository, Depends(get_course_version_repo)]

ChatRepoDep = Annotated[ChatRepository, Depends(get_chat_repo)]
DocumentRepoDep = Annotated[DocumentRepository, Depends(get_document_repo)]
TheorySessionRepoDep = Annotated[LessonTheorySessionRepository, Depends(get_theory_session_repo)]
MemberRepoDep = Annotated[MemberRepository, Depends(get_member_repo)]
InvitationRepoDep = Annotated[InvitationRepository, Depends(get_invitation_repo)]
GenerationSessionRepoDep = Annotated[
    GenerationSessionRepository, Depends(get_generation_session_repo)
]
VectorRepoDep = Annotated[QdrantRepository, Depends(get_vector_repo)]
AssignmentRepoDep = Annotated[AssignmentRepository, Depends(get_assignment_repo)]
VersionRepoDep = Annotated[VersionRepository, Depends(get_assignment_version_repo)]
AttemptRepoDep = Annotated[AttemptRepository, Depends(get_assignment_attempt_repo)]

EvaluationRepoDep = Annotated[EvaluationRepository, Depends(get_assignment_evaluation_repo)]

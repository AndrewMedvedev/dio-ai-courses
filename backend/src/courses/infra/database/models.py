"""Import course ORM models so the shared Base metadata sees every course table."""

from src.courses.infra.assessment.database import models as assessment_models
from src.courses.infra.catalog.database import models as catalog_models
from src.courses.infra.enrollment.database import models as enrollment_models
from src.courses.infra.learning.database import models as learning_models

__all__ = (
    "assessment_models",
    "catalog_models",
    "enrollment_models",
    "learning_models",
)

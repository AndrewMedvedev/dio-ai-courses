"""Keep course PostgreSQL integration tests independent of the application router graph."""

import sys
from pathlib import Path
from types import ModuleType

from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import event

_SOURCE_ROOT = Path(__file__).resolve().parents[3] / "src"
_PREEXISTING_SRC_MODULES = {
    name: module
    for name, module in sys.modules.items()
    if (name == "src" or name.startswith("src.")) and getattr(module, "__file__", None)
}

if "src" not in sys.modules:
    source_package = ModuleType("src")
    source_package.__path__ = [str(_SOURCE_ROOT)]
    source_package.__package__ = "src"
    sys.modules["src"] = source_package

from postgresql_helpers import install_uuidv7_helper_before_create

from src.courses.infra.catalog.database import models as _catalog_models
from src.courses.infra.enrollment.database import models as _enrollment_models
from src.courses.infra.learning.database import models as _learning_models

event.listen(
    Base.metadata,
    "before_create",
    install_uuidv7_helper_before_create,
)


def pytest_collection_finish(session) -> None:
    for name in tuple(sys.modules):
        if name == "src" or name.startswith("src."):
            sys.modules.pop(name, None)
    sys.modules.update(_PREEXISTING_SRC_MODULES)

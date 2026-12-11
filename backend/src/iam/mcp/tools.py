# from typing import Annotated

# from fastmcp.tools import tool
# from pydantic import Field

# from src.iam.dependencies import CurrentIdentity
# from src.iam.dependencies.repos import UserRepositoryDep
# from src.mcp.annotations import READ_ONLY
# from src.shared.domain.repos import get_or_raise_404

# from ..domain.entities import User
# from .presenters import to_user_brief
# from .schemas import UserBrief

# ResultLimit = Annotated[
#     int,
#     Field(
#         ge=1,
#         le=50,
#         description="Максимальное количество пользователей",
#     ),
# ]


# @tool(annotations=READ_ONLY, tags={"users"})
# async def get_current_user(
#     subject: CurrentIdentity,
#     user_repo: UserRepositoryDep,
# ) -> UserBrief:
#     """Текущий пользователь, от имени которого работает агент."""

#     user = await get_or_raise_404(user_repo.read, subject.id, User)
#     return to_user_brief(user)


# TOOLS = (get_current_user,)

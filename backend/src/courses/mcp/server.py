from fastmcp import FastMCP


def create_server() -> FastMCP:
    """MCP-компонент для работы с пользователями."""

    return FastMCP(
        name="courses",
        mask_error_details=True,
    )

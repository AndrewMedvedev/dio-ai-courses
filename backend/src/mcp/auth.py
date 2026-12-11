from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.utilities.authorization import AuthContext

from src.iam.application.dtos import IdentityType
from src.iam.application.services.blacklist import is_revoked
from src.iam.dependencies.identity import _build_identity_from_payload
from src.iam.domain.exceptions import UnauthorizedError
from src.iam.security import decode_token
from src.shared.infra.cache import Cache


def require_staff(context: AuthContext) -> bool:
    if context.token is None or not context.token.claims:
        return False

    try:
        identity = _build_identity_from_payload(context.token.claims)
    except UnauthorizedError, KeyError, TypeError, ValueError:
        return False

    return identity.type is IdentityType.USER and "admin" in identity.roles


class JwtTokenVerifier(TokenVerifier):
    """Validate DioDesk access tokens received in the Bearer header."""

    def __init__(
        self,
        cache: Cache[bool],
    ) -> None:
        super().__init__()
        self._cache = cache

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims = decode_token(token)
            subject = claims.get("sub")
            jti = claims.get("jti")
            expires_at = claims.get("exp")
            if claims.get("typ") != "access" or not subject or not jti or expires_at is None:
                return None

            if await is_revoked(jti=jti, cache=self._cache):
                return None
        except UnauthorizedError, TypeError, ValueError:
            return None

        return AccessToken(
            token=token,
            client_id=subject,
            subject=subject,
            scopes=list(claims.get("scopes", [])),
            expires_at=int(expires_at),
            claims=claims,
        )

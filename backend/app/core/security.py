from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from jose import jwt, JWTError
from jose.exceptions import ExpiredSignatureError, JWTClaimsError

ALGORITHM = "HS256"


class TokenValidationError(Exception):
    """Raised when a JWT fails structural or claims validation."""
    pass


def decode_token(
    token: str,
    secret: str,
    *,
    issuer: str | None = None,
    audience: str | None = None,
    require_type: str | None = None,
) -> Dict[str, Any]:
    """Decode and verify a JWT token with optional claims validation.

    Parameters
    ----------
    token
        The JWT string.
    secret
        The JWT signing secret.
    issuer
        If provided, the ``iss`` claim must match this value.
    audience
        If provided, the ``aud`` claim must match this value.
    require_type
        If provided, the ``token_type`` claim must equal this value.
        Use ``"access"`` to reject refresh tokens used as access tokens.

    Raises
    ------
    TokenValidationError
        If the token is expired, structurally invalid, or fails claims checks.
    """
    try:
        # Build options — issuer/audience are added conditionally
        options: Dict[str, Any] = {}
        if issuer is not None:
            options["issuer"] = issuer
        if audience is not None:
            options["audience"] = audience

        # jose decodes even without options; if options are set, it validates
        kwargs: dict[str, Any] = {"algorithms": [ALGORITHM], "options": options} if options else {"algorithms": [ALGORITHM]}
        payload = jwt.decode(token, secret, **kwargs)

    except ExpiredSignatureError:
        raise TokenValidationError("Token has expired")
    except JWTClaimsError as e:
        msg = str(e)
        raise TokenValidationError(f"Token claims invalid: {msg}")
    except JWTError as e:
        msg = str(e)
        raise TokenValidationError(f"Token decode failed: {msg}")

    # Token type check (e.g. reject refresh tokens as access tokens)
    if require_type is not None:
        token_type = payload.get("token_type")
        if token_type != require_type:
            raise TokenValidationError(
                f"Token type mismatch: expected {require_type!r}, got {token_type!r}"
            )

    return payload


def decode_access_token(token: str, secret: str) -> Dict[str, Any]:
    """Decode a legacy Supabase-style access token.

    Deprecated: user-facing routes now use ``app.modules.auth.security`` and
    require self-hosted user JWTs with ``token_type='user'``. This helper stays
    for compatibility with older tests or migration utilities.
    """
    return decode_token(token, secret, require_type="access")


def create_access_token(
    data: Dict[str, Any],
    secret: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a JWT access token (for internal use only)."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=24))
    to_encode.update({"exp": expire, "token_type": "access"})
    return jwt.encode(to_encode, secret, algorithm=ALGORITHM)

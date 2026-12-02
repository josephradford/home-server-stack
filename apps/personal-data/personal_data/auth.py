"""Bearer-token scopes. A token that is not configured never matches."""

import hmac

from fastapi import HTTPException, Request, status


def require_token(*scopes: str):
    """Dependency factory: pass if the bearer token matches any listed scope.

    Scopes are "ingest", "summary" and "read", configured on app.state.settings
    as `<scope>_token`. Returns the scope that matched.
    """

    def dependency(request: Request) -> str:
        settings = request.app.state.settings
        scheme, _, value = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() == "bearer" and value:
            for scope in scopes:
                expected = getattr(settings, f"{scope}_token")
                if expected and hmac.compare_digest(value.encode(), expected.encode()):
                    return scope
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return dependency

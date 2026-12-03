from fastapi import APIRouter, Request, Response, status

from app.config import get_settings
from app.modules.identity import service
from app.modules.identity.dependencies import DbSession, LoggedIn
from app.modules.identity.schemas import LoginRequest, RegisterRequest, SessionOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
def register(data: RegisterRequest, db: DbSession):
    """Create a student account."""
    return service.register(db, data)


@router.post("/login", response_model=SessionOut)
def login(data: LoginRequest, request: Request, response: Response, db: DbSession):
    """Log in and receive the session cookie."""
    client_ip = request.client.host if request.client else "unknown"
    result = service.login(db, data, client_ip)
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=result.session_token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,  # JavaScript in the page cannot read it
        secure=settings.cookie_secure,  # only sent over HTTPS
        samesite="lax",  # not sent with requests started by other sites
    )
    return SessionOut(user=result.user, csrf_token=result.csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(current: LoggedIn, response: Response, db: DbSession):
    """Log out: end the session and remove the cookie."""
    service.logout(db, current.session)
    response.delete_cookie(get_settings().session_cookie_name)


@router.get("/me", response_model=SessionOut)
def me(current: LoggedIn):
    """Who is logged in."""
    return SessionOut(user=current.user, csrf_token=current.session.csrf_token)

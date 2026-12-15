from fastapi import APIRouter, HTTPException, Response, status

from app import rate_limit
from app.api.deps import CurrentUser, SessionDep, Visitor
from app.schemas.auth import DemoIn, LoginIn, RefreshIn, RegisterIn, TokenPair, UserOut
from app.services import auth as auth_service
from app.services import demo as demo_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterIn, session: SessionDep, visitor: Visitor):
    rate_limit.sign_ups.take(visitor)
    try:
        return await auth_service.register_user(session, data)
    except auth_service.EmailTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered") from None


@router.post("/login", response_model=TokenPair)
async def login(data: LoginIn, session: SessionDep, visitor: Visitor):
    account = f"{visitor} {data.email.strip().lower()}"
    rate_limit.logins.take(visitor)
    rate_limit.wrong_passwords.take(account)  # taken back below if the password is right
    try:
        user = await auth_service.authenticate(session, data.email, data.password)
    except auth_service.InvalidCredentialsError:
        # One message for unknown email, wrong password and disabled account.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password") from None
    rate_limit.wrong_passwords.forget(account)
    return await auth_service.issue_tokens(session, user)


@router.post("/demo", response_model=TokenPair)
async def demo(data: DemoIn, session: SessionDep, visitor: Visitor):
    """Try the app as one of the demo's two people, without an account."""
    rate_limit.demo_sign_ins.take(visitor)
    return await demo_service.sign_in(session, data.role)


@router.post("/refresh", response_model=TokenPair)
async def refresh(data: RefreshIn, session: SessionDep):
    try:
        return await auth_service.rotate_refresh_token(session, data.refresh_token)
    except auth_service.InvalidRefreshTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token") from None


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshIn, session: SessionDep) -> Response:
    await auth_service.logout(session, data.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(user: CurrentUser, session: SessionDep) -> Response:
    """Sign out on every device (e.g. after a lost phone): revokes all refresh tokens.
    Access tokens already issued stay valid for at most 15 minutes."""
    await auth_service.logout_all(session, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    return user

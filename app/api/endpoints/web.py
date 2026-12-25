"""Everything the website calls: accounts, search, saved jobs, saved searches."""


import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_app_settings, get_db
from app.core.config import Settings
from app.core.limiter import limiter
from app.infrastructure.models.job import FeedState, Job
from app.infrastructure.models.user import ApplicationKit, Resume, SavedJob, SavedSearch, User
from app.schemas.web import (
    Block,
    Credentials,
    GoogleIn,
    GoogleToken,
    KitIn,
    LetterIn,
    NewAccount,
    ResetIn,
    ResumeIn,
    SavedOut,
    SavedSearchIn,
    SavedSearchOut,
    SearchIn,
    SearchOut,
    StatusIn,
    Token,
    WriteIn,
)
from app.services import auth_service as auth
from app.services.company_boards import refresh
from app.services.resume_service import ResumeService, job_facts
from app.services.search_service import SearchService, to_out
from app.services.writer_service import WriterService, WriterUnavailable

router = APIRouter()
bearer = HTTPBearer(auto_error=False)

Db = Annotated[AsyncSession, Depends(get_db)]
Conf = Annotated[Settings, Depends(get_app_settings)]


async def current_user(
    db: Db,
    settings: Conf,
    creds: Annotated[Optional[HTTPAuthorizationCredentials], Depends(bearer)],
) -> User:
    user = await auth.user_from_token(creds.credentials, db, settings) if creds else None
    if user is None:
        raise HTTPException(401, "Please sign in")
    return user


Me = Annotated[User, Depends(current_user)]


def get_search(request: Request) -> SearchService:
    return request.app.state.search_service


Search = Annotated[SearchService, Depends(get_search)]


# ---- accounts -------------------------------------------------------------


@router.post("/auth/register", response_model=NewAccount, status_code=201, tags=["accounts"])
@limiter.limit("5/minute")
async def register(request: Request, body: Credentials, db: Db, settings: Conf) -> NewAccount:
    code = auth.new_reset_code()
    user = User(
        email=body.email.lower(),
        password_hash=auth.hash_password(body.password),
        reset_code_hash=auth.hash_reset_code(code),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "That email already has an account") from None
    return NewAccount(access_token=auth.create_token(user, settings), email=user.email, reset_code=code)


@router.post("/auth/reset", response_model=NewAccount, tags=["accounts"])
@limiter.limit("5/minute")
async def reset_password(request: Request, body: ResetIn, db: Db, settings: Conf) -> NewAccount:
    """Swaps a reset code for a new password. Each code works once, so a new one comes back."""

    user = await db.scalar(select(User).where(User.email == body.email.lower()).with_for_update())
    if user is None or not auth.check_reset_code(body.code, user.reset_code_hash):
        raise HTTPException(400, "That email and reset code don't match")
    code = auth.new_reset_code()
    user.password_hash = auth.hash_password(body.password)
    user.reset_code_hash = auth.hash_reset_code(code)
    await db.commit()
    return NewAccount(access_token=auth.create_token(user, settings), email=user.email, reset_code=code)


@router.post("/auth/login", response_model=Token, tags=["accounts"])
@limiter.limit("10/minute")
async def login(request: Request, body: Credentials, db: Db, settings: Conf) -> Token:
    user = await db.scalar(select(User).where(User.email == body.email.lower()))
    if not auth.verify_password(body.password, user.password_hash if user else None):
        raise HTTPException(401, "Wrong email or password")
    assert user is not None
    return Token(access_token=auth.create_token(user, settings), email=user.email)


@router.post("/auth/google", response_model=GoogleToken, tags=["accounts"])
@limiter.limit("10/minute")
async def google_login(request: Request, body: GoogleIn, db: Db, settings: Conf) -> GoogleToken:
    if not settings.google_client_id:
        raise HTTPException(404, "Google sign-in isn't set up")
    try:
        claims = await auth.read_google(body.credential, settings.google_client_id)
        user, linked = await auth.google_user(db, claims)
    except auth.GoogleRefused as exc:
        raise HTTPException(400, str(exc)) from None
    except IntegrityError:  # two first sign-ins at the same moment
        await db.rollback()
        raise HTTPException(409, "Please try again") from None
    return GoogleToken(access_token=auth.create_token(user, settings), email=user.email, linked=linked)


@router.get("/me", tags=["accounts"])
async def me(user: Me) -> dict[str, str]:
    return {"email": user.email}


@router.delete("/me", status_code=204, tags=["accounts"])
async def delete_me(user: Me, db: Db) -> Response:
    """Deletes the account and, through the foreign keys, everything saved in it."""

    await db.execute(delete(User).where(User.id == user.id))
    await db.commit()
    return Response(status_code=204)


# ---- search ---------------------------------------------------------------


@router.get("/stats", tags=["search"])
async def stats(db: Db, conf: Conf) -> dict[str, Any]:
    count = await db.scalar(select(func.count(Job.id)).where(Job.active.is_(True)))
    newest = await db.scalar(select(FeedState.started_at).where(FeedState.id == 1))
    return {"jobs": count, "updated": newest, "writer": bool(conf.anthropic_api_key), "google": conf.google_client_id}


@router.post("/search", response_model=SearchOut, tags=["search"])
@limiter.limit("30/minute")
async def search(request: Request, body: SearchIn, db: Db, service: Search) -> SearchOut:
    return await service.search(
        db, body.query, hide_citizens_only=body.hide_citizens_only, limit=body.limit, posted_within_days=body.posted_within_days,
        include_unstated=body.include_unstated,
    )


# ---- saved jobs -----------------------------------------------------------


@router.get("/saved", response_model=list[SavedOut], tags=["saved"])
async def list_saved(user: Me, db: Db) -> list[SavedOut]:
    rows = await db.scalars(
        select(SavedJob).where(SavedJob.user_id == user.id).order_by(SavedJob.updated_at.desc())
    )
    return [SavedOut(job=to_out(r.job), status=r.status) for r in rows]


@router.put("/saved/{job_id}", status_code=204, tags=["saved"])
async def save(job_id: uuid.UUID, body: StatusIn, user: Me, db: Db) -> Response:
    if await db.get(Job, job_id) is None:
        raise HTTPException(404, "Job not found")
    stmt = insert(SavedJob).values(user_id=user.id, job_id=job_id, status=body.status)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["user_id", "job_id"],
            set_={"status": body.status, "updated_at": func.now()},
        )
    )
    await db.commit()
    return Response(status_code=204)


@router.delete("/saved/{job_id}", status_code=204, tags=["saved"])
async def unsave(job_id: uuid.UUID, user: Me, db: Db) -> Response:
    await db.execute(
        delete(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id == job_id)
    )
    await db.commit()
    return Response(status_code=204)


# ---- saved searches -------------------------------------------------------


@router.get("/searches", response_model=list[SavedSearchOut], tags=["saved"])
async def list_searches(user: Me, db: Db, service: Search) -> list[SavedSearchOut]:
    rows = (await db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id))).all()
    out = []
    for s in rows:
        found = await service.search(db, s.query, added_after=s.last_checked_at, limit=50)
        out.append(SavedSearchOut(id=s.id, query=s.query, new_count=found.total))
    return out


@router.post("/searches", status_code=201, response_model=SavedSearchOut, tags=["saved"])
async def add_search(body: SavedSearchIn, user: Me, db: Db) -> SavedSearchOut:
    held = await db.scalar(
        select(func.count()).select_from(SavedSearch).where(SavedSearch.user_id == user.id)
    )
    if held >= 20:
        raise HTTPException(409, "You can keep up to 20 searches")
    row = SavedSearch(user_id=user.id, query=body.query, last_checked_at=datetime.now(timezone.utc))
    db.add(row)
    await db.commit()
    return SavedSearchOut(id=row.id, query=row.query, new_count=0)


async def _own_search(search_id: uuid.UUID, user: User, db: AsyncSession) -> SavedSearch:
    row = await db.get(SavedSearch, search_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Search not found")
    return row


@router.post("/searches/{search_id}/seen", status_code=204, tags=["saved"])
async def mark_seen(search_id: uuid.UUID, user: Me, db: Db) -> Response:
    (await _own_search(search_id, user, db)).last_checked_at = datetime.now(timezone.utc)
    await db.commit()
    return Response(status_code=204)


@router.delete("/searches/{search_id}", status_code=204, tags=["saved"])
async def remove_search(search_id: uuid.UUID, user: Me, db: Db) -> Response:
    await db.delete(await _own_search(search_id, user, db))
    await db.commit()
    return Response(status_code=204)


# ---- resume ---------------------------------------------------------------


@router.put("/resume", status_code=204, tags=["resume"])
async def put_resume(body: ResumeIn, user: Me, db: Db) -> Response:
    await db.merge(Resume(user_id=user.id, filename=body.filename, text=body.text))
    await db.commit()
    return Response(status_code=204)


@router.delete("/resume", status_code=204, tags=["resume"])
async def delete_resume(user: Me, db: Db) -> Response:
    """Removes the resume and everything written from it."""

    await db.execute(delete(Resume).where(Resume.user_id == user.id))
    await db.execute(delete(ApplicationKit).where(ApplicationKit.user_id == user.id))
    await db.commit()
    return Response(status_code=204)


@router.get("/resume/report", tags=["resume"])
@limiter.limit("20/minute")
async def resume_report(request: Request, user: Me, db: Db, level: Optional[str] = None) -> Optional[dict[str, Any]]:
    row = await db.get(Resume, user.id)
    if row is None:
        return None
    service: ResumeService = request.app.state.resume_service
    return await service.report(db, row.filename, row.text, level)


@router.get("/kits/{job_id}", tags=["resume"])
async def get_kit(job_id: uuid.UUID, user: Me, db: Db) -> Optional[dict[str, Any]]:
    row = await db.get(ApplicationKit, (user.id, job_id))
    return row.content if row else None


@router.put("/kits/{job_id}", status_code=204, tags=["resume"])
async def put_kit(job_id: uuid.UUID, body: KitIn, user: Me, db: Db) -> Response:
    if await db.get(Job, job_id) is None:
        raise HTTPException(404, "Job not found")
    await db.merge(ApplicationKit(user_id=user.id, job_id=job_id, content=body.model_dump()))
    await db.commit()
    return Response(status_code=204)


async def _job_for_writing(job_id: uuid.UUID, db: AsyncSession) -> dict[str, Any]:
    job = await db.scalar(select(Job).options(selectinload(Job.requirements)).where(Job.id == job_id))
    if job is None:
        raise HTTPException(404, "Job not found")
    return job_facts(job)


def _plain(blocks: list[Block]) -> list[dict[str, Any]]:
    return [b.model_dump() for b in blocks]


@router.post("/write/tailor/{job_id}", tags=["resume"])
@limiter.limit("6/minute")
async def write_tailor(request: Request, job_id: uuid.UUID, body: WriteIn, user: Me, db: Db) -> list[dict[str, str]]:
    writer: WriterService = request.app.state.writer_service
    try:
        return await writer.tailor(await _job_for_writing(job_id, db), _plain(body.blocks))
    except WriterUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


@router.post("/write/letter/{job_id}", tags=["resume"])
@limiter.limit("6/minute")
async def write_letter(request: Request, job_id: uuid.UUID, body: LetterIn, user: Me, db: Db) -> dict[str, str]:
    writer: WriterService = request.app.state.writer_service
    try:
        return {"letter": await writer.letter(await _job_for_writing(job_id, db), _plain(body.blocks), body.note)}
    except WriterUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


# ---- daily job refresh ----------------------------------------------------


@router.get("/cron/refresh", tags=["jobs"])
async def refresh_jobs(request: Request, db: Db, settings: Conf) -> dict[str, Any]:
    """Called once a day by the host. Safe to be public: it does nothing if it ran recently."""

    keys = (settings.adzuna_app_id, settings.adzuna_app_key)
    return await refresh(
        db, request.app.state.embedding_service, settings.feed_min_hours, adzuna=keys if all(keys) else None
    )

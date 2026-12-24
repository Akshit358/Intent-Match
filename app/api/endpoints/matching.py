"""Intent analysis and job matching API."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_db,
    get_intent_service,
    get_job_repository,
    get_matching_service,
)
from app.core.limiter import limiter
from app.repositories.job_repository import JobRepository
from app.schemas.matching import AnalyzeIntentRequest, AnalyzeIntentResponse
from app.services.intent_extraction_service import IntentExtractionService
from app.services.matching_service import MatchingService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/matching", tags=["matching"])


@router.post(
    "/analyze-intent",
    response_model=AnalyzeIntentResponse,
    summary="Extract intent and return ranked job matches",
)
@limiter.limit("30/minute")
async def analyze_intent(
    request: Request,
    body: AnalyzeIntentRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    intent_service: Annotated[IntentExtractionService, Depends(get_intent_service)],
    matching_service: Annotated[MatchingService, Depends(get_matching_service)],
    repo: Annotated[JobRepository, Depends(get_job_repository)],
) -> AnalyzeIntentResponse:
    """Run intent extraction, embedding, hybrid matching, and optional Redis cache."""

    _ = request
    try:
        intent = await intent_service.extract(body.query)
        if body.prefer_remote is True and intent.remote_preference in (None, "onsite"):
            intent = intent.model_copy(update={"remote_preference": "remote"})
        elif body.prefer_remote is False and intent.remote_preference == "remote":
            intent = intent.model_copy(update={"remote_preference": "hybrid"})

        return await matching_service.analyze(repo, body.query, intent, body.max_results)
    except SQLAlchemyError as exc:
        logger.exception("Database error during analyze-intent")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable",
        ) from exc
    except RuntimeError as exc:
        logger.exception("Runtime error during analyze-intent")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unexpected server error",
        ) from exc

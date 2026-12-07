from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.database import get_database
from backend.routes.apply import _serialize_application
from backend.services.notification_service import (
    record_confirmed_submission,
    retry_application_notification,
)
from backend.services.security import get_current_user

router = APIRouter(prefix="/api", tags=["notifications"])


class ManualSubmissionConfirmation(BaseModel):
    confirm: bool = Field(alias="confirm")

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


@router.post("/applications/{application_id}/manual-confirmation")
async def confirm_manual_submission(
    application_id: str,
    payload: ManualSubmissionConfirmation,
    current_user: dict = Depends(get_current_user),
) -> dict:
    if not payload.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirm that you completed the application on the employer website.",
        )
    db = get_database()
    user_id = str(current_user["_id"])
    application = await db.applications.find_one({"_id": application_id, "userId": user_id})
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application was not found.")
    if application.get("status") == "SUBMITTED" and application.get("submissionMethod") == "manual_confirmed":
        return {"application": _serialize_application(application)}
    if application.get("status") != "MANUAL_REQUIRED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only applications continued on the employer website can be manually confirmed.",
        )

    updated = await record_confirmed_submission(db, current_user, application, manual=True)
    return {"application": _serialize_application(updated)}


@router.post("/notifications/{application_id}/retry")
async def retry_confirmation_email(
    application_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    user_id = str(current_user["_id"])
    application = await db.applications.find_one({"_id": application_id, "userId": user_id})
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application was not found.")
    try:
        updated = await retry_application_notification(db, current_user, application)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return {"application": _serialize_application(updated)}

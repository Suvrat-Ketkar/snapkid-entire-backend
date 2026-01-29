"""Admin endpoints for system maintenance and reconciliation."""

from typing import Dict, Any
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.models.user import UserRole
from app.services.reconciliation_service import run_full_reconciliation

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/reconciliation/run")
async def run_reconciliation(
    dry_run: bool = Query(True, description="If true, only report orphans without deleting"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Run S3-Rekognition-DB reconciliation to find and optionally clean up orphaned resources.
    
    P0 FIX Issue 7.1: This endpoint allows admins to manually trigger reconciliation.
    In production, this should be scheduled to run weekly via cron or task scheduler.
    
    **Permissions:** Global Admin only
    """
    # Only global admins can run reconciliation
    if current_user.get("role") != UserRole.GLOBAL_ADMIN.value:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=403,
            detail="Only Global Admins can run reconciliation"
        )
    
    results = await run_full_reconciliation(dry_run=dry_run)
    
    return {
        "message": "Reconciliation complete" if not dry_run else "Reconciliation dry-run complete",
        "results": results
    }

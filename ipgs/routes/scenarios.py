"""IPGS Scenario Injection and Fault Controls.

Protected endpoint for automated test suites to deterministically simulate:
- Timeouts (before payment, after payment, on verify, on inquiry, on refund)
- Mismatches (amount, currency, merchant, mode, authority, order)
- Temporary server errors (500, 503)
- Refund refusal or uncertainty
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ipgs.db import get_ipgs_db
from ipgs.models import IPGSScenarioSetting, IPGSTransaction, PaymentRequestKey
from ipgs.schemas import ScenarioControlInput, ScenarioStatusResponse
from ipgs.security import verify_admin_auth

router = APIRouter(prefix="/api/v1/scenarios", tags=["scenarios"])


@router.get("", response_model=ScenarioStatusResponse)
async def list_active_scenarios(
    db: AsyncSession = Depends(get_ipgs_db),
    _auth: None = Depends(verify_admin_auth),
) -> ScenarioStatusResponse:
    """List all currently active injected scenarios."""
    stmt = select(IPGSScenarioSetting).where(IPGSScenarioSetting.is_active == 1)
    res = await db.execute(stmt)
    scenarios = res.scalars().all()
    names = [s.scenario_name for s in scenarios]
    return ScenarioStatusResponse(
        active_scenarios=names,
        message=f"{len(names)} scenario(s) active.",
    )


@router.post("", response_model=ScenarioStatusResponse)
async def set_scenario(
    payload: ScenarioControlInput,
    db: AsyncSession = Depends(get_ipgs_db),
    _auth: None = Depends(verify_admin_auth),
) -> ScenarioStatusResponse:
    """Activate or deactivate a deterministic fault or mismatch scenario."""
    stmt = select(IPGSScenarioSetting).where(IPGSScenarioSetting.scenario_name == payload.scenario_name)
    res = await db.execute(stmt)
    existing = res.scalar_one_or_none()

    if payload.is_active:
        params_str = json.dumps(payload.params) if payload.params else None
        if existing:
            existing.is_active = 1
            existing.target_authority = payload.target_authority
            existing.params_json = params_str
        else:
            new_s = IPGSScenarioSetting(
                scenario_name=payload.scenario_name,
                is_active=1,
                target_authority=payload.target_authority,
                params_json=params_str,
            )
            db.add(new_s)
    else:
        if existing:
            existing.is_active = 0

    await db.commit()

    # Return refreshed active list
    stmt_active = select(IPGSScenarioSetting.scenario_name).where(IPGSScenarioSetting.is_active == 1)
    active_names = (await db.execute(stmt_active)).scalars().all()
    return ScenarioStatusResponse(
        active_scenarios=list(active_names),
        message=f"Scenario '{payload.scenario_name}' set to is_active={payload.is_active}.",
    )


@router.delete("", response_model=ScenarioStatusResponse)
async def clear_all_scenarios(
    db: AsyncSession = Depends(get_ipgs_db),
    _auth: None = Depends(verify_admin_auth),
) -> ScenarioStatusResponse:
    """Clear all active scenario configurations."""
    await db.execute(delete(IPGSScenarioSetting))
    await db.commit()
    return ScenarioStatusResponse(
        active_scenarios=[],
        message="All scenarios cleared.",
    )


@router.post("/reset", response_model=ScenarioStatusResponse)
async def reset_ipgs_state(
    db: AsyncSession = Depends(get_ipgs_db),
    _auth: None = Depends(verify_admin_auth),
) -> ScenarioStatusResponse:
    """Reset IPGS database state (clears all transactions and scenarios).

    Strictly intended for test teardown/fixtures.
    """
    await db.execute(delete(IPGSScenarioSetting))
    await db.execute(delete(IPGSTransaction))
    await db.execute(delete(PaymentRequestKey))
    await db.commit()
    return ScenarioStatusResponse(
        active_scenarios=[],
        message="IPGS state reset cleanly.",
    )

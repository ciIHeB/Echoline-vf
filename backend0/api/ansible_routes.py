from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from schemas.base import APIResponse
from services.ansible_service import AnsibleService
from services.auto_remediation_service import AutoRemediationService

router = APIRouter(prefix="/maintenance", tags=["maintenance"])


class RepairInterfaceRequest(BaseModel):
    target_host: str = Field(min_length=1, max_length=255)
    interface_name: str = Field(min_length=1, max_length=255)


class AutoRemediationRunRequest(BaseModel):
    execute: bool = False
    include_risk_before_problem: bool | None = None
    min_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    max_actions: int | None = Field(default=None, ge=1, le=50)


class AutoPolicyUpsertRequest(BaseModel):
    host: str = Field(min_length=1, max_length=255)
    category: str = Field(min_length=1, max_length=128)
    mode: str = Field(min_length=1, max_length=32)
    updated_by: str | None = Field(default="api", max_length=128)


@router.get("/ansible-health", response_model=APIResponse)
def ansible_health():
    service = AnsibleService()
    try:
        result = service.healthcheck()
        return APIResponse(result=result)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/repair-interface", response_model=APIResponse)
def repair_interface(payload: RepairInterfaceRequest):
    service = AnsibleService()
    try:
        result = service.repair_interface(
            target_host=payload.target_host,
            interface_name=payload.interface_name,
        )
        return APIResponse(result=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/auto-remediation/settings", response_model=APIResponse)
def auto_remediation_settings():
    service = AutoRemediationService()
    return APIResponse(result=service.settings_snapshot())


@router.get("/auto-remediation/plan", response_model=APIResponse)
def auto_remediation_plan(
    include_risk_before_problem: bool | None = None,
    min_confidence: float | None = None,
):
    service = AutoRemediationService()
    try:
        result = service.plan(
            include_risk_before_problem=include_risk_before_problem,
            min_confidence=min_confidence,
        )
        return APIResponse(
            count=int(result.get("count") or 0),
            result=result,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/auto-remediation/run", response_model=APIResponse)
def auto_remediation_run(payload: AutoRemediationRunRequest):
    service = AutoRemediationService()
    try:
        result = service.run(
            execute=payload.execute,
            include_risk_before_problem=payload.include_risk_before_problem,
            min_confidence=payload.min_confidence,
            max_actions=payload.max_actions,
        )
        return APIResponse(result=result)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/auto-remediation/history", response_model=APIResponse)
def auto_remediation_history(limit: int = 50):
    service = AutoRemediationService()
    safe_limit = max(1, min(500, int(limit)))
    result = service.history(limit=safe_limit)
    return APIResponse(
        count=len(result),
        results=result,
    )


@router.get("/auto-remediation/problem-catalog", response_model=APIResponse)
def auto_remediation_problem_catalog(lookback_days: int = 30):
    service = AutoRemediationService()
    safe_days = max(1, min(365, int(lookback_days)))
    result = service.problem_catalog(lookback_days=safe_days)
    return APIResponse(
        count=len(result.get("categories") or []),
        result=result,
    )


@router.get("/auto-remediation/policies", response_model=APIResponse)
def auto_remediation_policies():
    service = AutoRemediationService()
    result = service.policy_rules()
    return APIResponse(
        count=int(result.get("count") or 0),
        result=result,
    )


@router.put("/auto-remediation/policies", response_model=APIResponse)
def auto_remediation_upsert_policy(payload: AutoPolicyUpsertRequest):
    service = AutoRemediationService()
    try:
        result = service.upsert_policy_rule(
            host=payload.host,
            category=payload.category,
            mode=payload.mode,
            updated_by=payload.updated_by or "api",
        )
        return APIResponse(result=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/auto-remediation/policies", response_model=APIResponse)
def auto_remediation_delete_policy(host: str, category: str):
    service = AutoRemediationService()
    result = service.remove_policy_rule(host=host, category=category)
    return APIResponse(result=result)

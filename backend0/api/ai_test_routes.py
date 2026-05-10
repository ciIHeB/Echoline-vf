from __future__ import annotations

from copy import deepcopy
from threading import Lock
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from schemas.base import APIResponse
from services.ai_test_model_service import AITestModelService
from services.ingestion_service import get_ingestion_filter_debug
from services.raw_query_service import RawQueryService

router = APIRouter(prefix="/ai-test", tags=["ai-test"])

_service = AITestModelService()
_PREDICTIONS_CACHE_TTL_SECONDS = 20.0
_PREDICTIONS_CACHE_LOCK = Lock()
_PREDICTIONS_CACHE: dict[str, Any] = {
    "expires_at": 0.0,
    "ingestion_marker": None,
    "count": 0,
    "results": None,
}


class AITestPredictRequest(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)
    nearest_problem: str | None = None


def _current_ingestion_marker() -> str:
    debug_payload = get_ingestion_filter_debug()
    finished_at = debug_payload.get("finished_at")
    started_at = debug_payload.get("started_at")
    return str(finished_at or started_at or "")


def invalidate_ai_predictions_cache() -> None:
    with _PREDICTIONS_CACHE_LOCK:
        _PREDICTIONS_CACHE["expires_at"] = 0.0
        _PREDICTIONS_CACHE["ingestion_marker"] = None
        _PREDICTIONS_CACHE["count"] = 0
        _PREDICTIONS_CACHE["results"] = None


def _get_cached_predictions(ingestion_marker: str) -> tuple[int, list[dict[str, Any]]] | None:
    now = time.monotonic()
    with _PREDICTIONS_CACHE_LOCK:
        results = _PREDICTIONS_CACHE.get("results")
        if not isinstance(results, list):
            return None
        if _PREDICTIONS_CACHE.get("ingestion_marker") != ingestion_marker:
            return None
        if now >= float(_PREDICTIONS_CACHE.get("expires_at") or 0.0):
            return None
        count = int(_PREDICTIONS_CACHE.get("count") or len(results))
        return count, deepcopy(results)


def _set_cached_predictions(
    *,
    ingestion_marker: str,
    count: int,
    results: list[dict[str, Any]],
) -> None:
    with _PREDICTIONS_CACHE_LOCK:
        _PREDICTIONS_CACHE["expires_at"] = time.monotonic() + _PREDICTIONS_CACHE_TTL_SECONDS
        _PREDICTIONS_CACHE["ingestion_marker"] = ingestion_marker
        _PREDICTIONS_CACHE["count"] = int(count)
        _PREDICTIONS_CACHE["results"] = deepcopy(results)


def _predict_for_host(query: RawQueryService, host_id: int) -> dict[str, Any]:
    host = query.get_host_by_id(host_id)
    if host is None:
        raise HTTPException(status_code=404, detail="Host not found")

    latest_values = query.list_host_latest_values(host_id=host_id)
    history_rows = query.get_host_metric_history(host_id=host_id, limit=1000)

    open_total, open_problems = query.list_problems(
        host_id=host_id,
        status="PROBLEM",
        limit=20,
        offset=0,
        dedup=True,
        dedup_window_seconds=900,
    )
    nearest_problem = None
    raw_problem = None
    open_problem_names: list[str] = []
    if open_problems:
        for row in open_problems:
            problem_name = str(row.get("problem_name") or "").strip()
            if problem_name:
                open_problem_names.append(problem_name)
        latest_problem = open_problem_names[0] if open_problem_names else None
        raw_problem = latest_problem
        nearest_problem = _service.prepare_nearest_problem(latest_problem)

    feature_row = _service.build_feature_row_from_host(
        host=host,
        latest_values=latest_values,
        history_rows=history_rows,
    )
    prediction = _service.predict(
        data=feature_row,
        nearest_problem=nearest_problem,
    )
    final_decision = _service.build_final_decision(
        prediction_result=prediction,
        feature_row=feature_row,
        nearest_problem=nearest_problem,
        raw_problem=raw_problem,
        open_problem_names=open_problem_names,
    )

    return {
        "host": {
            "id": host.get("id"),
            "host": host.get("host"),
            "role": host.get("role"),
        },
        "nearest_problem": nearest_problem,
        "open_problems_count": int(open_total),
        "open_problems": open_problem_names,
        "latest_values_count": len(latest_values),
        "history_rows_count": len(history_rows),
        "input_data": feature_row,
        "prediction_result": prediction,
        "final_decision": final_decision,
    }


@router.get("/status", response_model=APIResponse)
def ai_test_status():
    return APIResponse(result=_service.status())


@router.post("/predict", response_model=APIResponse)
def ai_test_predict(payload: AITestPredictRequest):
    if not payload.data:
        raise HTTPException(status_code=400, detail="data payload is required")

    try:
        nearest_problem = _service.prepare_nearest_problem(payload.nearest_problem)
        result = _service.predict(
            data=payload.data,
            nearest_problem=nearest_problem,
        )
        return APIResponse(result=result)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="AI test prediction failed")


@router.post("/predict-from-host/{host_id}", response_model=APIResponse)
def ai_test_predict_from_host(host_id: int):
    query = RawQueryService()
    try:
        return APIResponse(result=_predict_for_host(query=query, host_id=host_id))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="AI host-based prediction failed")
    finally:
        query.close()


@router.get("/predictions", response_model=APIResponse)
def ai_test_predictions(force_refresh: bool = False):
    ingestion_marker = _current_ingestion_marker()
    if not force_refresh:
        cached = _get_cached_predictions(ingestion_marker=ingestion_marker)
        if cached is not None:
            cached_count, cached_results = cached
            return APIResponse(count=cached_count, results=cached_results)

    query = RawQueryService()
    try:
        hosts = query.list_hosts()
        results: list[dict[str, Any]] = []

        for host_row in hosts:
            host_id_raw = host_row.get("id")
            try:
                host_id = int(host_id_raw)
                host_result = _predict_for_host(query=query, host_id=host_id)
                results.append(
                    {
                        "host": host_result["host"],
                        "nearest_problem": host_result["nearest_problem"],
                        "open_problems_count": host_result.get("open_problems_count"),
                        "open_problems": host_result.get("open_problems"),
                        "prediction_result": host_result["prediction_result"],
                        "final_decision": host_result["final_decision"],
                    }
                )
            except HTTPException as exc:
                results.append(
                    {
                        "host": {
                            "id": host_row.get("id"),
                            "host": host_row.get("host"),
                            "role": host_row.get("role"),
                        },
                        "error": {
                            "status_code": exc.status_code,
                            "message": str(exc.detail),
                        },
                    }
                )
            except Exception as exc:
                results.append(
                    {
                        "host": {
                            "id": host_row.get("id"),
                            "host": host_row.get("host"),
                            "role": host_row.get("role"),
                        },
                        "error": {
                            "message": str(exc),
                        },
                    }
                )

        results_count = len(results)
        _set_cached_predictions(
            ingestion_marker=ingestion_marker,
            count=results_count,
            results=results,
        )
        return APIResponse(count=results_count, results=results)
    except Exception:
        raise HTTPException(status_code=500, detail="AI bulk predictions failed")
    finally:
        query.close()

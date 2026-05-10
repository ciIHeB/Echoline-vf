from fastapi import APIRouter, HTTPException, Query

from schemas.base import APIResponse
from services.raw_query_service import RawQueryService

router = APIRouter(prefix="/db", tags=["database"])


@router.get("/hosts", response_model=APIResponse)
def list_hosts():
    service = RawQueryService()
    try:
        results = service.list_hosts()
        return APIResponse(count=len(results), results=results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/hosts/{host_id}", response_model=APIResponse)
def get_host(host_id: int):
    service = RawQueryService()
    try:
        result = service.get_host_by_id(host_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Host not found")
        return APIResponse(result=result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/hosts/{host_id}/items", response_model=APIResponse)
def list_host_items(host_id: int):
    service = RawQueryService()
    try:
        host = service.get_host_by_id(host_id)
        if host is None:
            raise HTTPException(status_code=404, detail="Host not found")
        items = service.list_host_items(host_id=host_id)
        return APIResponse(
            count=len(items),
            result={
                "host": {
                    "id": host["id"],
                    "host": host["host"],
                    "name": host["name"],
                    "ip_address": host["ip_address"],
                },
                "items": items,
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/hosts/{host_id}/interfaces", response_model=APIResponse)
def list_host_interfaces(host_id: int):
    service = RawQueryService()
    try:
        host = service.get_host_by_id(host_id)
        if host is None:
            raise HTTPException(status_code=404, detail="Host not found")
        interfaces = service.list_host_interfaces(host_id=host_id)
        return APIResponse(
            count=len(interfaces),
            result={
                "host": {
                    "id": host["id"],
                    "host": host["host"],
                    "name": host["name"],
                    "ip_address": host["ip_address"],
                    "role": host.get("role"),
                    "monitor_tier": host.get("monitor_tier"),
                },
                "interfaces": interfaces,
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/hosts/{host_id}/latest-values", response_model=APIResponse)
def list_host_latest_values(host_id: int):
    service = RawQueryService()
    try:
        host = service.get_host_by_id(host_id)
        if host is None:
            raise HTTPException(status_code=404, detail="Host not found")

        latest_values = service.list_host_latest_values(host_id=host_id)
        return APIResponse(
            count=len(latest_values),
            result={
                "host": {
                    "id": host["id"],
                    "host": host["host"],
                    "name": host["name"],
                    "ip_address": host["ip_address"],
                },
                "latest_values": latest_values,
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/hosts/{host_id}/history", response_model=APIResponse)
def get_host_history(
    host_id: int,
    limit: int = Query(default=200, ge=1, le=2000),
    item_id: int | None = Query(default=None),
    key_contains: str | None = Query(default=None),
):
    service = RawQueryService()
    try:
        host = service.get_host_by_id(host_id)
        if host is None:
            raise HTTPException(status_code=404, detail="Host not found")

        history = service.get_host_metric_history(
            host_id=host_id,
            limit=limit,
            item_id=item_id,
            key_contains=key_contains,
        )
        return APIResponse(
            count=len(history),
            result={
                "host": {
                    "id": host["id"],
                    "host": host["host"],
                    "name": host["name"],
                    "ip_address": host["ip_address"],
                },
                "history": history,
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/problems", response_model=APIResponse)
def list_problems(
    host_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    dedup: bool = Query(default=False),
    dedup_window_seconds: int = Query(default=900, ge=60, le=86400),
):
    service = RawQueryService()
    try:
        total, results = service.list_problems(
            host_id=host_id,
            status=status,
            limit=limit,
            offset=offset,
            dedup=dedup,
            dedup_window_seconds=dedup_window_seconds,
        )
        return APIResponse(count=total, results=results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/alerts/summary", response_model=APIResponse)
def alerts_summary(
    host_id: int | None = Query(default=None),
    status: str | None = Query(default="PROBLEM"),
    dedup_window_seconds: int = Query(default=900, ge=60, le=86400),
):
    service = RawQueryService()
    try:
        result = service.get_alerts_summary(
            host_id=host_id,
            status=status,
            dedup_window_seconds=dedup_window_seconds,
        )
        return APIResponse(result=result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/topology-links", response_model=APIResponse)
def list_topology_links(
    active_only: bool = Query(default=True),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
):
    service = RawQueryService()
    try:
        total, results = service.list_topology_links(
            active_only=active_only,
            limit=limit,
            offset=offset,
        )
        return APIResponse(count=total, results=results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()


@router.get("/dashboard/summary", response_model=APIResponse)
def dashboard_summary():
    service = RawQueryService()
    try:
        result = service.dashboard_summary()
        return APIResponse(result=result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        service.close()

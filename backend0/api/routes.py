import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select

from api.ai_test_routes import invalidate_ai_predictions_cache
from config import settings
from models.host import Host
from models.host_group_member import HostGroupMember
from models.host_interface import HostInterface
from models.host_template import HostTemplate
from models.metric_history import MetricHistory
from models.topology_link import TopologyLink
from models.zabbix_item import ZabbixItem
from models.zabbix_problem import ZabbixProblem
from schemas.base import APIResponse
from services.auto_remediation_service import AutoRemediationService
from services.ingestion_service import IngestionService, get_ingestion_filter_debug
from services.scheduler_service import get_scheduler_status
from services.zabbix_client import ZabbixClient
from storage.database import SessionLocal

router = APIRouter()


class ZabbixHostCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    host: str | None = Field(default=None, max_length=255)
    ip_address: str | None = Field(default=None, max_length=64)
    dns: str | None = Field(default=None, max_length=255)
    port: str | None = Field(default=None, max_length=32)
    role: str = Field(default="unknown", max_length=32)
    monitor_via: str = Field(default="auto", max_length=16)
    group_name: str | None = Field(default=None, max_length=255)
    template_name: str | None = Field(default=None, max_length=255)
    snmp_community: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=128)
    sync_after_create: bool = True


class ZabbixHostDeleteRequest(BaseModel):
    local_host_id: int | None = Field(default=None, ge=1)
    zabbix_host_id: str | None = Field(default=None, max_length=64)
    host: str | None = Field(default=None, max_length=255)
    sync_after_delete: bool = True


_HOST_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def _normalize_technical_host(value: str) -> str:
    raw = str(value or "").strip().replace(" ", "_")
    cleaned = _HOST_SANITIZE_RE.sub("-", raw).strip("-_.")
    if cleaned:
        return cleaned[:255]
    return "host-new"


def _cleanup_local_host(db, host_id: int) -> dict[str, int]:
    item_ids = db.execute(
        select(ZabbixItem.id).where(ZabbixItem.host_id == host_id)
    ).scalars().all()

    metric_history_removed = 0
    if item_ids:
        metric_history_removed = int(
            db.execute(
                delete(MetricHistory).where(MetricHistory.item_id.in_(item_ids))
            ).rowcount
            or 0
        )

    topology_links_removed = int(
        db.execute(
            delete(TopologyLink).where(
                or_(
                    TopologyLink.src_host_id == host_id,
                    TopologyLink.dst_host_id == host_id,
                )
            )
        ).rowcount
        or 0
    )
    group_members_removed = int(
        db.execute(
            delete(HostGroupMember).where(HostGroupMember.host_id == host_id)
        ).rowcount
        or 0
    )
    host_templates_removed = int(
        db.execute(
            delete(HostTemplate).where(HostTemplate.host_id == host_id)
        ).rowcount
        or 0
    )
    problems_removed = int(
        db.execute(
            delete(ZabbixProblem).where(ZabbixProblem.host_id == host_id)
        ).rowcount
        or 0
    )
    items_removed = int(
        db.execute(
            delete(ZabbixItem).where(ZabbixItem.host_id == host_id)
        ).rowcount
        or 0
    )
    interfaces_removed = int(
        db.execute(
            delete(HostInterface).where(HostInterface.host_id == host_id)
        ).rowcount
        or 0
    )
    hosts_removed = int(
        db.execute(
            delete(Host).where(Host.id == host_id)
        ).rowcount
        or 0
    )

    return {
        "metric_history_removed": metric_history_removed,
        "topology_links_removed": topology_links_removed,
        "group_members_removed": group_members_removed,
        "host_templates_removed": host_templates_removed,
        "problems_removed": problems_removed,
        "items_removed": items_removed,
        "interfaces_removed": interfaces_removed,
        "hosts_removed": hosts_removed,
    }


def _is_not_found_delete_error(error_text: str | None) -> bool:
    text = str(error_text or "").strip().lower()
    if not text:
        return False
    needles = (
        "unable to resolve host id",
        "host not found",
        "no data",
        "does not exist",
    )
    return any(needle in text for needle in needles)


# ---------------------------
# Health
# ---------------------------

@router.get("/")
def root():
    return {"service": "EchoLine Data Foundation", "status": "running"}


# ---------------------------
# Ingestion (Zabbix -> DB Time-Series)
# ---------------------------

@router.post("/ingestion/run")
def ingestion_run_all():
    """Manually trigger a full Zabbix ingestion cycle (Inventory + Metrics)."""
    try:
        svc = IngestionService()
        svc.run_full_cycle()
        auto_result = None
        if settings.auto_remediation_enabled and settings.auto_remediation_run_after_ingestion:
            auto_result = AutoRemediationService().run(execute=True)
        invalidate_ai_predictions_cache()
        return {
            "status": "success",
            "message": "Ingestion cycle completed",
            "auto_remediation": auto_result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ingestion/status")
def ingestion_status():
    """Return the current scheduler state and next scheduled run times."""
    return get_scheduler_status()


@router.get("/ingestion/filter-debug")
def ingestion_filter_debug():
    """Return role-based filtering report from the latest ingestion cycle."""
    return get_ingestion_filter_debug()


@router.get("/zabbix/hosts/create-options", response_model=APIResponse)
def get_zabbix_host_create_options():
    zabbix = ZabbixClient()
    try:
        zabbix.login()
        groups = zabbix.get_host_groups()
        templates = zabbix.get_templates()

        group_names = sorted(
            {
                str(group.get("name") or "").strip()
                for group in groups
                if str(group.get("name") or "").strip()
            },
            key=lambda value: value.lower(),
        )
        template_names = sorted(
            {
                str(template.get("name") or template.get("host") or "").strip()
                for template in templates
                if str(template.get("name") or template.get("host") or "").strip()
            },
            key=lambda value: value.lower(),
        )

        defaults_by_role = {
            "switch": {
                "monitor_via": "snmp",
                "group_name": "Network/Switchers",
                "template_name": "Cisco IOS by SNMP",
                "port": "161",
            },
            "router": {
                "monitor_via": "snmp",
                "group_name": "Network/Routers",
                "template_name": "Cisco IOS by SNMP",
                "port": "161",
            },
            "server": {
                "monitor_via": "agent",
                "group_name": "Servers/Linux",
                "template_name": "Linux by Zabbix agent",
                "port": "10050",
            },
            "pc": {
                "monitor_via": "agent",
                "group_name": "Clients/PCs",
                "template_name": "Linux by Zabbix agent",
                "port": "10050",
            },
        }

        return APIResponse(
            result={
                "groups": group_names,
                "templates": template_names,
                "defaults_by_role": defaults_by_role,
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/zabbix/hosts/create", response_model=APIResponse)
def create_zabbix_host(payload: ZabbixHostCreateRequest):
    """
    Create a host directly in Zabbix (real host.create), then optionally sync
    local raw inventory so it appears in frontend tables immediately.
    """
    technical_host = _normalize_technical_host(payload.host or payload.name)
    display_name = str(payload.name or technical_host).strip() or technical_host

    ip_address = str(payload.ip_address or "").strip() or None
    dns = str(payload.dns or "").strip() or None
    if not ip_address and not dns:
        raise HTTPException(status_code=400, detail="ip_address or dns is required")

    zabbix = ZabbixClient()
    try:
        zabbix.login()

        existing = zabbix.get_host_by_name(technical_host)
        if existing:
            return APIResponse(
                result={
                    "status": "exists",
                    "host": technical_host,
                    "name": display_name,
                    "zabbix_host_id": str(existing.get("hostid") or ""),
                    "sync": None,
                    "sync_error": None,
                }
            )

        creation_result = zabbix.create_host(
            host=technical_host,
            name=display_name,
            ip_address=ip_address,
            dns=dns,
            port=payload.port,
            role=payload.role,
            monitor_via=payload.monitor_via,
            group_name=payload.group_name,
            template_name=payload.template_name,
            snmp_community=payload.snmp_community,
            location=payload.location,
        )

        host_ids = []
        if isinstance(creation_result, dict):
            host_ids = creation_result.get("hostids") or []
        zabbix_host_id = str(host_ids[0]) if host_ids else None

        sync = None
        sync_error = None
        if payload.sync_after_create:
            db = SessionLocal()
            try:
                ingestion = IngestionService()
                host_reports = ingestion.sync_inventory(db)
                db.commit()
                sync = {
                    "hosts_processed": len(host_reports),
                }
            except Exception as exc:
                db.rollback()
                sync_error = str(exc)
            finally:
                db.close()

        return APIResponse(
            result={
                "status": "created",
                "host": technical_host,
                "name": display_name,
                "zabbix_host_id": zabbix_host_id,
                "sync": sync,
                "sync_error": sync_error,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/zabbix/hosts/delete", response_model=APIResponse)
def delete_zabbix_host(payload: ZabbixHostDeleteRequest):
    if not payload.local_host_id and not payload.zabbix_host_id and not payload.host:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one identifier: local_host_id, zabbix_host_id, or host",
        )

    zabbix = ZabbixClient()
    db = SessionLocal()
    try:
        local_host = None
        if payload.local_host_id:
            local_host = db.execute(
                select(Host).where(Host.id == payload.local_host_id)
            ).scalar_one_or_none()

        resolved_host_name = str(payload.host or "").strip() or (
            local_host.host if local_host else None
        )
        resolved_zabbix_host_id = str(payload.zabbix_host_id or "").strip() or None

        zabbix_deleted = False
        zabbix_delete_error = None
        zabbix_delete_attempted = bool(resolved_zabbix_host_id or resolved_host_name)
        if resolved_zabbix_host_id or resolved_host_name:
            try:
                zabbix.login()
                zabbix_result = zabbix.delete_host(
                    host_id=resolved_zabbix_host_id,
                    host_name=resolved_host_name,
                )
                zabbix_deleted = True
                if not resolved_zabbix_host_id:
                    resolved_zabbix_host_id = str(
                        zabbix_result.get("resolved_host_id") or ""
                    ).strip() or None
            except Exception as exc:
                zabbix_delete_error = str(exc)

        local_cleanup = None
        allow_local_cleanup = True
        if (
            zabbix_delete_attempted
            and not zabbix_deleted
            and not _is_not_found_delete_error(zabbix_delete_error)
        ):
            allow_local_cleanup = False

        if local_host and allow_local_cleanup:
            local_cleanup = _cleanup_local_host(db, local_host.id)

        sync = None
        sync_error = None
        if payload.sync_after_delete:
            try:
                ingestion = IngestionService()
                host_reports = ingestion.sync_inventory(db)
                sync = {"hosts_processed": len(host_reports)}
            except Exception as exc:
                sync_error = str(exc)

        nothing_deleted = (
            not zabbix_deleted
            and (not local_cleanup or local_cleanup.get("hosts_removed", 0) <= 0)
        )
        if nothing_deleted:
            db.rollback()
            if zabbix_delete_attempted and zabbix_delete_error and not _is_not_found_delete_error(zabbix_delete_error):
                raise HTTPException(
                    status_code=502,
                    detail=(
                        "Zabbix deletion failed; local cleanup was skipped to avoid drift. "
                        f"Reason: {zabbix_delete_error}"
                    ),
                )
            raise HTTPException(
                status_code=404,
                detail=zabbix_delete_error or "Host not found for deletion",
            )

        db.commit()
        return APIResponse(
            result={
                "status": "deleted",
                "local_host_id": payload.local_host_id,
                "host": resolved_host_name,
                "zabbix_host_id": resolved_zabbix_host_id,
                "zabbix_deleted": zabbix_deleted,
                "zabbix_delete_error": zabbix_delete_error,
                "local_cleanup": local_cleanup,
                "sync": sync,
                "sync_error": sync_error,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()

import json
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import vulnarena_settings
from app.models import Target, TrainingIntegration, TrainingScenario
from app.repositories.targets import get_target
from app.services.targets import save_target
from app.services.training.base import TrainingEnvironment
from app.services.training.vulnarena import TrainingProviderError

SCENARIO_ID = re.compile(r"^VA-[A-Z0-9]+(?:-[A-Z0-9]+)*$")
RESET_CONFIRMATION = "RESET VULNARENA TRAINING DATA"


def _raise_provider(error: TrainingProviderError):
    raise HTTPException(error.status_code, str(error)) from None


def _checked_catalog(scenarios: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not scenarios:
        raise TrainingProviderError("VulnArena scenario registry is empty.")
    if len(scenarios) > 200:
        raise TrainingProviderError("VulnArena registry exceeds the allowed scenario count.")
    identifiers: set[str] = set()
    for item in scenarios:
        sid = item.get("id") if isinstance(item, dict) else None
        title = item.get("title") if isinstance(item, dict) else None
        mode = item.get("mode") if isinstance(item, dict) else None
        if (not isinstance(sid, str) or not SCENARIO_ID.fullmatch(sid)
                or not isinstance(title, str) or not title.strip() or len(title) > 200
                or mode not in {"baseline", "remediated", "disabled"}
                or len(json.dumps(item, ensure_ascii=True)) > 16_384):
            raise TrainingProviderError("VulnArena returned invalid scenario metadata.")
        if sid in identifiers:
            raise TrainingProviderError("VulnArena returned duplicate scenario identifiers.")
        identifiers.add(sid)
    return scenarios


def _validate_application(info: dict[str, Any], scenario_count: int | None = None):
    reported_count = info.get("scenario_count")
    if (info.get("name") != "VulnArena" or info.get("registry_version") != 1
            or isinstance(reported_count, bool) or not isinstance(reported_count, int) or reported_count < 1
            or (scenario_count is not None and reported_count != scenario_count)
            or not isinstance(info.get("version"), str) or not info.get("version")):
        raise TrainingProviderError("Connected endpoint did not return consistent VulnArena application metadata.")


def _reset_state(status):
    generation = status.get("generation")
    if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
        raise TrainingProviderError("VulnArena returned an invalid reset generation.")
    reset_at = status.get("reset_at")
    if reset_at is not None:
        if not isinstance(reset_at, str):
            raise TrainingProviderError("VulnArena returned an invalid reset timestamp.")
        try:
            reset_at = datetime.fromisoformat(reset_at.replace("Z", "+00:00"))
            if reset_at.tzinfo is None:
                reset_at = reset_at.replace(tzinfo=UTC)
        except ValueError:
            raise TrainingProviderError("VulnArena returned an invalid reset timestamp.") from None
    return generation, reset_at


def _save_catalog(db: Session, integration: TrainingIntegration, scenarios: list[dict[str, Any]]):
    db.execute(delete(TrainingScenario).where(TrainingScenario.integration_id == integration.id))
    for item in scenarios:
        db.add(TrainingScenario(integration_id=integration.id, scenario_id=item["id"],
                                title=item["title"], mode=item["mode"], scenario_data=item))


def _apply_remote_state(db: Session, integration: TrainingIntegration, provider: TrainingEnvironment):
    health = provider.health()
    info = health["application"]
    reset_status = health["reset_status"]
    if reset_status.get("status") != "ready":
        raise TrainingProviderError("Connected endpoint is not a ready VulnArena service.")
    generation, reset_at = _reset_state(reset_status)
    scenarios = _checked_catalog(provider.scenarios())
    _validate_application(info, len(scenarios))
    integration.application_info = info
    integration.status = "ready"
    integration.last_error = None
    integration.last_checked_at = datetime.now(UTC)
    integration.last_synced_at = datetime.now(UTC)
    integration.reset_generation = generation
    integration.reset_at = reset_at
    _save_catalog(db, integration, scenarios)
    db.commit()
    db.refresh(integration)
    return integration


def register(db: Session, owner, body, provider: TrainingEnvironment):
    settings = vulnarena_settings()
    target_input = body.target
    if target_input.environment != "training" or target_input.base_url != settings["target_origin"]:
        raise HTTPException(422, "Register the configured VulnArena origin as an explicitly scoped training target.")
    try:
        health = provider.health()
        info = health["application"]
        scenarios = _checked_catalog(provider.scenarios())
        if health["reset_status"].get("status") != "ready":
            raise TrainingProviderError("Connected endpoint did not identify itself as ready VulnArena.")
        generation, reset_at = _reset_state(health["reset_status"])
        _validate_application(info, len(scenarios))
    except TrainingProviderError as exc:
        _raise_provider(exc)
    existing = db.scalar(select(Target).where(Target.workspace_id == owner.workspace_id,
                                               Target.base_url == target_input.base_url))
    if existing and existing.environment != "training":
        raise HTTPException(409, "The configured VulnArena origin is already registered in another environment")
    if existing and db.scalar(select(TrainingIntegration.id).where(TrainingIntegration.target_id == existing.id)):
        raise HTTPException(409, "VulnArena is already registered for this workspace; synchronize its integration")
    target_input = target_input.model_copy(update={"name": info["name"], "environment": "training"})
    if existing:
        target = save_target(db, owner, target_input, existing.id)
    else:
        target = save_target(db, owner, target_input)
    integration = TrainingIntegration(
        target_id=target.id, registered_by=owner.user_id, provider="vulnarena", status="ready",
        application_info=info, last_checked_at=datetime.now(UTC), last_synced_at=datetime.now(UTC),
        reset_generation=generation, reset_at=reset_at,
    )
    db.add(integration)
    db.flush()
    _save_catalog(db, integration, scenarios)
    db.commit()
    db.refresh(integration)
    return detail(db, integration)


def _integration_for(db: Session, workspace_id: UUID, target_id: UUID):
    target = get_target(db, workspace_id, target_id)
    if target.environment != "training" or target.base_url != vulnarena_settings()["target_origin"]:
        raise HTTPException(422, "The selected target is not a training target.")
    integration = db.scalar(select(TrainingIntegration).where(TrainingIntegration.target_id == target.id))
    if integration is None or integration.provider != "vulnarena":
        raise HTTPException(404, "Training integration is not registered for this target.")
    return target, integration


def sync(db: Session, member, target_id: UUID, provider: TrainingEnvironment):
    target = get_target(db, member.workspace_id, target_id)
    if target.environment != "training" or target.base_url != vulnarena_settings()["target_origin"]:
        raise HTTPException(422, "Only the configured VulnArena training target can be synchronized.")
    integration = db.scalar(select(TrainingIntegration).where(TrainingIntegration.target_id == target.id))
    if integration is None:
        raise HTTPException(404, "Training integration is not registered for this target.")
    try:
        return detail(db, _apply_remote_state(db, integration, provider))
    except TrainingProviderError as exc:
        integration.status = "error"
        integration.last_error = str(exc)[:500]
        integration.last_checked_at = datetime.now(UTC)
        db.commit()
        _raise_provider(exc)


def check(db: Session, member, target_id: UUID, provider: TrainingEnvironment):
    target, integration = _integration_for(db, member.workspace_id, target_id)
    del target
    try:
        health = provider.health()
        info = health["application"]
        status = health["reset_status"]
        if status.get("status") != "ready":
            raise TrainingProviderError("The configured endpoint is not a ready VulnArena service.")
        _validate_application(info)
        generation, reset_at = _reset_state(status)
        integration.status = "ready"
        integration.application_info = info
        integration.reset_generation = generation
        integration.reset_at = reset_at
        integration.last_error = None
    except TrainingProviderError as exc:
        integration.status = "error"
        integration.last_error = str(exc)[:500]
        integration.last_checked_at = datetime.now(UTC)
        db.commit()
        _raise_provider(exc)
    integration.last_checked_at = datetime.now(UTC)
    db.commit()
    return detail(db, integration)


def scenario_detail(db: Session, member, target_id: UUID, scenario_id: str, provider: TrainingEnvironment):
    _, integration = _integration_for(db, member.workspace_id, target_id)
    exists = db.scalar(select(TrainingScenario.id).where(
        TrainingScenario.integration_id == integration.id, TrainingScenario.scenario_id == scenario_id))
    if not exists:
        raise HTTPException(404, "Training scenario not found")
    try:
        result = provider.scenario(scenario_id)
        if result.get("id") != scenario_id or result.get("mode") not in {"baseline", "remediated", "disabled"}:
            raise TrainingProviderError("VulnArena returned invalid scenario detail.")
        return result
    except TrainingProviderError as exc:
        _raise_provider(exc)


def reset(db: Session, owner, target_id: UUID, body, provider: TrainingEnvironment):
    _, integration = _integration_for(db, owner.workspace_id, target_id)
    if body.confirmation != RESET_CONFIRMATION:
        raise HTTPException(422, "Explicit reset confirmation is required.")
    if integration.reset_generation != body.expected_generation:
        raise HTTPException(409, "Reset generation changed; refresh status before retrying.")
    try:
        status = provider.reset(body.expected_generation, body.confirmation)
        if status.get("status") != "ready":
            raise TrainingProviderError("VulnArena reset did not return a ready state.")
        return _apply_remote_state(db, integration, provider)
    except TrainingProviderError as exc:
        integration.status = "error"
        integration.last_error = str(exc)[:500]
        integration.last_checked_at = datetime.now(UTC)
        db.commit()
        _raise_provider(exc)


def detail(db: Session, integration: TrainingIntegration):
    scenarios = db.scalars(select(TrainingScenario).where(
        TrainingScenario.integration_id == integration.id).order_by(TrainingScenario.scenario_id)).all()
    return {
        "target_id": str(integration.target_id),
        "provider": integration.provider,
        "status": integration.status,
        "application": integration.application_info,
        "scenario_count": len(scenarios),
        "scenarios": [{"id": s.scenario_id, "title": s.title, "mode": s.mode, **s.scenario_data} for s in scenarios],
        "last_error": integration.last_error,
        "last_checked_at": integration.last_checked_at,
        "last_synced_at": integration.last_synced_at,
        "reset_generation": integration.reset_generation,
        "reset_at": integration.reset_at,
    }


def list_integrations(db: Session, workspace_id: UUID):
    integrations = db.scalars(
        select(TrainingIntegration).join(Target, TrainingIntegration.target_id == Target.id)
        .where(Target.workspace_id == workspace_id).order_by(TrainingIntegration.created_at.desc())
    ).all()
    return [detail(db, integration) for integration in integrations]

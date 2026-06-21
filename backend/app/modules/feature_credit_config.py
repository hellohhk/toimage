"""Feature credit-cost configuration backed by app_configs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.modules.admin.models import AppConfig

FEATURE_CREDIT_CONFIG_KEY = "feature_credit_configs"

FEATURE_CONFIG_NOT_FOUND = "FEATURE_CONFIG_NOT_FOUND"
FEATURE_CONFIG_INVALID = "FEATURE_CONFIG_INVALID"


@dataclass(frozen=True, slots=True)
class DefaultFeatureCreditConfig:
    feature_key: str
    feature_name: str
    credit_cost: int
    enabled: bool
    sort_order: int


DEFAULT_FEATURE_CREDIT_CONFIGS: tuple[DefaultFeatureCreditConfig, ...] = (
    DefaultFeatureCreditConfig("text_to_image", "文生图", 1, True, 10),
    DefaultFeatureCreditConfig("image_to_image", "图生图", 1, True, 20),
    DefaultFeatureCreditConfig("inpaint", "局部编辑", 1, True, 30),
    DefaultFeatureCreditConfig("reference_image", "参考图生成", 2, True, 40),
    DefaultFeatureCreditConfig("image_fusion", "多图融合", 2, False, 50),
    DefaultFeatureCreditConfig("poster_design", "海报生成", 2, True, 60),
    DefaultFeatureCreditConfig("old_photo_restore", "老照片修复", 2, True, 70),
)

DEFAULT_FEATURE_BY_KEY = {
    item.feature_key: item for item in DEFAULT_FEATURE_CREDIT_CONFIGS
}

JOB_TYPE_TO_FEATURE_KEY = {
    "text_to_image": "text_to_image",
    "image_to_image": "image_to_image",
    "edit_image": "inpaint",
    "multi_image_fusion": "image_fusion",
    "old_photo_restore": "old_photo_restore",
}


class FeatureCreditConfigPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feature_key: str = Field(alias="featureKey")
    feature_name: str = Field(alias="featureName")
    credit_cost: int = Field(alias="creditCost", ge=0)
    enabled: bool
    sort_order: int = Field(alias="sortOrder")


class FeatureCreditConfigUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    credit_cost: int = Field(alias="creditCost", ge=0, strict=True)
    enabled: bool

    @field_validator("credit_cost")
    @classmethod
    def integer_credit_cost(cls, value: int) -> int:
        if not isinstance(value, int):
            raise ValueError("creditCost must be an integer")
        return value


class FeatureCreditConfigService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_configs(self) -> list[FeatureCreditConfigPayload]:
        configs = await self._load_or_create_configs()
        return [self._payload(item) for item in configs]

    async def update_config(
        self,
        feature_key: str,
        data: FeatureCreditConfigUpdateRequest,
    ) -> FeatureCreditConfigPayload:
        if feature_key not in DEFAULT_FEATURE_BY_KEY:
            raise AppException(
                FEATURE_CONFIG_NOT_FOUND,
                "Feature credit config not found",
                status.HTTP_404_NOT_FOUND,
            )

        configs = await self._load_or_create_configs()
        updated = []
        target: dict[str, Any] | None = None
        for item in configs:
            if item["feature_key"] == feature_key:
                item = {
                    **item,
                    "credit_cost": data.credit_cost,
                    "enabled": data.enabled,
                }
                target = item
            updated.append(item)

        config = await self._get_config()
        if config is None:
            config = AppConfig(
                config_key=FEATURE_CREDIT_CONFIG_KEY,
                config_value={"features": updated},
                description="Feature credit cost settings",
            )
            self.session.add(config)
        else:
            config.config_value = {"features": updated}

        await self.session.flush()
        if target is None:
            raise AppException(
                FEATURE_CONFIG_NOT_FOUND,
                "Feature credit config not found",
                status.HTTP_404_NOT_FOUND,
            )
        return self._payload(target)

    async def get_config_for_feature_key(self, feature_key: str) -> dict[str, Any]:
        configs = await self._load_or_create_configs()
        for item in configs:
            if item["feature_key"] == feature_key:
                return item
        raise AppException(
            FEATURE_CONFIG_NOT_FOUND,
            "Feature credit config not found",
            status.HTTP_404_NOT_FOUND,
        )

    async def _get_config(self) -> AppConfig | None:
        result = await self.session.execute(
            select(AppConfig).where(AppConfig.config_key == FEATURE_CREDIT_CONFIG_KEY)
        )
        return result.scalar_one_or_none()

    async def _load_or_create_configs(self) -> list[dict[str, Any]]:
        config = await self._get_config()
        if config is None:
            configs = _default_config_dicts()
            self.session.add(
                AppConfig(
                    config_key=FEATURE_CREDIT_CONFIG_KEY,
                    config_value={"features": configs},
                    description="Feature credit cost settings",
                )
            )
            await self.session.flush()
            return configs

        configs, changed = normalize_feature_credit_configs(config.config_value)
        if changed:
            config.config_value = {"features": configs}
            await self.session.flush()
        return configs

    @staticmethod
    def _payload(item: dict[str, Any]) -> FeatureCreditConfigPayload:
        return FeatureCreditConfigPayload.model_validate(
            {
                "featureKey": item["feature_key"],
                "featureName": item["feature_name"],
                "creditCost": item["credit_cost"],
                "enabled": item["enabled"],
                "sortOrder": item["sort_order"],
            }
        )


def calculate_configured_job_cost(
    feature_credit_cost: int,
    result_count: int = 1,
    quality: str = "high",
) -> int:
    _ = (result_count, quality)
    return max(0, feature_credit_cost)


def feature_key_for_job_type(job_type: str) -> str:
    feature_key = JOB_TYPE_TO_FEATURE_KEY.get(job_type)
    if feature_key is None:
        raise ValueError(f"Unknown job type: {job_type!r}")
    return feature_key


def get_default_feature_config(feature_key: str) -> dict[str, Any]:
    item = DEFAULT_FEATURE_BY_KEY.get(feature_key)
    if item is None:
        raise ValueError(f"Unknown feature key: {feature_key!r}")
    return _default_config_dict(item)


def normalize_feature_credit_configs(value: Any) -> tuple[list[dict[str, Any]], bool]:
    raw_features = value.get("features") if isinstance(value, dict) else None
    raw_by_key = {}
    if isinstance(raw_features, list):
        for raw in raw_features:
            if isinstance(raw, dict):
                key = str(raw.get("feature_key") or raw.get("featureKey") or "")
                if key:
                    raw_by_key[key] = raw

    changed = not isinstance(raw_features, list)
    configs: list[dict[str, Any]] = []
    for default in DEFAULT_FEATURE_CREDIT_CONFIGS:
        raw = raw_by_key.get(default.feature_key, {})
        item = _normalize_one(default, raw)
        configs.append(item)
        if item != raw:
            changed = True

    if set(raw_by_key) - set(DEFAULT_FEATURE_BY_KEY):
        changed = True

    return sorted(configs, key=lambda item: item["sort_order"]), changed


def _normalize_one(
    default: DefaultFeatureCreditConfig,
    raw: dict[str, Any],
) -> dict[str, Any]:
    raw_cost = raw.get("credit_cost", raw.get("creditCost", default.credit_cost))
    try:
        credit_cost = int(raw_cost)
    except (TypeError, ValueError):
        credit_cost = default.credit_cost
    credit_cost = max(0, credit_cost)

    raw_enabled = raw.get("enabled", default.enabled)
    enabled = raw_enabled if isinstance(raw_enabled, bool) else default.enabled

    return {
        "feature_key": default.feature_key,
        "feature_name": default.feature_name,
        "credit_cost": credit_cost,
        "enabled": enabled,
        "sort_order": default.sort_order,
    }


def _default_config_dicts() -> list[dict[str, Any]]:
    return [_default_config_dict(item) for item in DEFAULT_FEATURE_CREDIT_CONFIGS]


def _default_config_dict(item: DefaultFeatureCreditConfig) -> dict[str, Any]:
    return {
        "feature_key": item.feature_key,
        "feature_name": item.feature_name,
        "credit_cost": item.credit_cost,
        "enabled": item.enabled,
        "sort_order": item.sort_order,
    }


def load_sync_feature_config_for_job_type(session: Session, job_type: str) -> dict[str, Any]:
    feature_key = feature_key_for_job_type(job_type)
    result = session.execute(
        select(AppConfig).where(AppConfig.config_key == FEATURE_CREDIT_CONFIG_KEY)
    )
    config = result.scalar_one_or_none()
    if config is None:
        return get_default_feature_config(feature_key)
    configs, _changed = normalize_feature_credit_configs(config.config_value)
    for item in configs:
        if item["feature_key"] == feature_key:
            return item
    return get_default_feature_config(feature_key)

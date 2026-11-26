"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None
    # 报告选区 / 取材流程可能随动作携带的上下文（全部可选，不影响既有模块）
    selection_id: int | None = None
    selection_code: str | None = None
    item_id: int | None = None
    item_ids: list[int] | None = None
    slice_ids: list[int] | None = None
    reason: str | None = None
    decisions: list[dict[str, Any]] | dict[str, Any] | None = None
    expected_version: int | None = None
    force: bool | None = None

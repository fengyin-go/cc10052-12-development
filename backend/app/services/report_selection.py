"""报告选区服务：选区主表与选区条目的通用查询/登记。

真正的资格评估、取材与引用逻辑在 services/studio_core.py，
这里保留标准模块服务骨架，使 /api/report_selection 也能走通用资源接口。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services import studio_core as core
from app.store import store


class ReportSelectionService(BaseModuleService):
    MODULE = "report_selection"
    ENTITY = "报告选区"
    OPERATION_TERM = "编制"
    LIST_FIELDS = ["选区编码", "选区名称", "实验编码", "切片维度", "人群窗口"]
    REQUIRED_FIELDS = ["选区编码", "实验编码", "切片维度"]
    STATUS_ORDER = ["编辑中", "待取材", "已取材"]
    ACTION_RULES = {"提交取材": "待取材", "完成取材": "已取材"}
    NEGATIVE_ACTIONS = []

    def detail(self, selection_id: int) -> dict[str, Any] | None:
        sel = store.find(self.MODULE, selection_id)
        if sel is None:
            return None
        return {
            **sel,
            "items": core.selection_items(str(sel.get("选区编码", ""))),
            "material": core.material_sheet(sel),
        }

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: Any | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        sel = store.find(self.MODULE, entry_id)
        if sel is None:
            return None, f"报告选区 {entry_id} 不存在"
        if action in ("重新筛选", "刷新取材", "刷新"):
            sheet = core.material_sheet(sel)
            return sel, (
                f"已按当前切片重新筛选：取材有效 {sheet['有效数量']} 项，"
                f"已失去资格 {sheet['失格数量']} 项"
            )
        if action in ("查看取材单", "领取取材单"):
            sheet = core.material_sheet(sel)
            return sel, (
                f"取材单：有效 {sheet['有效数量']} 项，失格 {sheet['失格数量']} 项"
                + (f"；{sheet['缺少分组提示']}" if sheet["缺少分组提示"] else "")
            )
        return super().run_action(entry_id, action)


class ReportSelectionItemService(BaseModuleService):
    MODULE = "report_selection_item"
    ENTITY = "选区条目"
    LIST_FIELDS = [
        "选区编码", "实验编码", "切片维度", "人群窗口",
        "人群代号", "切片值", "选择时批次", "实际采用批次", "登记状态",
    ]
    REQUIRED_FIELDS = ["选区编码", "实验编码", "切片维度", "切片值"]
    STATUS_ORDER = ["待比较", "已采用", "已移出"]
    ACTION_RULES = {}
    NEGATIVE_ACTIONS = []


class SliceSampleService(BaseModuleService):
    MODULE = "slice_sample"
    ENTITY = "切片样本明细"
    LIST_FIELDS = ["切片批次", "实验编码", "切片值", "用户标识", "分组名称", "指标值"]
    REQUIRED_FIELDS = ["切片批次", "用户标识"]
    STATUS_ORDER = ["已入库"]
    ACTION_RULES = {}
    NEGATIVE_ACTIONS = []


class ReportCitationService(BaseModuleService):
    """引用关系只读模块；写入由报告生成流程在 studio_core 中完成。"""
    MODULE = "report_citation"
    ENTITY = "报告取材引用"
    LIST_FIELDS = [
        "引用编号", "报告编码", "选区编码", "实验编码", "切片维度",
        "切片值", "选择时批次", "采用批次", "分组差异", "缺少分组",
    ]
    REQUIRED_FIELDS = ["引用编号", "报告编码", "采用批次"]
    STATUS_ORDER = ["已引用"]
    ACTION_RULES = {}
    NEGATIVE_ACTIONS = []

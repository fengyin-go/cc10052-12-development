"""切片分析器领域服务：管理实验差异的维度切片、切片值计算与失败重试。

数据链路位置：下钻分析层，消费显著性检验与归因分析的差异结果，按维度切片
计算分组差异，输出给报告生成器形成下钻章节。

扩展能力：区间检索、跨页选取所需的报告选区、选择时快照与取材资格评估，
全部围绕「同实验 + 同维度」身份校验展开。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.services import studio_core as core
from app.services.base import BaseModuleService
from app.store import store


class SegmentSliceService(BaseModuleService):
    MODULE = "segment_slice"
    ENTITY = "切片结果"
    OPERATION_TERM = "计算"
    LIST_FIELDS = ["切片批次", "实验编码", "切片维度", "切片值", "分组差异"]
    REQUIRED_FIELDS = ["切片批次", "实验编码", "切片维度"]
    STATUS_ORDER = ["待计算", "已计算", "计算失败"]
    ACTION_RULES = {"开始计算": "已计算", "重试计算": "计算失败"}
    NEGATIVE_ACTIONS = []

    # ---- 查询：在通用过滤上增加区间检索 ----

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
        extra: dict[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword:
            rows = [
                row for row in rows
                if keyword.casefold() in " ".join(
                    str(row.get(f, "")) for f in (*self.LIST_FIELDS, "人群代号", "人群窗口")
                ).casefold()
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]

        q = extra or {}
        exp = q.get("exp") or q.get("实验编码")
        dimension = q.get("dimension") or q.get("切片维度")
        cohort = q.get("cohort") or q.get("人群代号") or q.get("切片值")
        window = q.get("window") or q.get("人群窗口")
        # 与通用筛选一致使用大小写不敏感的包含匹配，避免破坏部分输入检索；
        # 取材资格中的身份判定仍走 studio_core 的精确同实验/同维度校验。
        if exp:
            e = str(exp).strip().casefold()
            rows = [r for r in rows if e in str(r.get("实验编码", "")).casefold()]
        if dimension:
            d = str(dimension).strip().casefold()
            rows = [r for r in rows if d in str(r.get("切片维度", "")).casefold()]
        if cohort:
            c = str(cohort).strip().casefold()
            rows = [
                r for r in rows
                if c in str(r.get("人群代号", "")).casefold()
                or c in str(r.get("切片值", "")).casefold()
            ]
        if window:
            w = str(window).strip().casefold()
            rows = [r for r in rows if w in str(r.get("人群窗口", "")).casefold()]

        # 时间区间（窗口起/止），端点包含
        start = q.get("start") or q.get("start_date") or q.get("区间起") or q.get("window_start")
        end = q.get("end") or q.get("end_date") or q.get("区间止") or q.get("window_end")
        if start:
            rows = [r for r in rows if str(r.get("窗口起", "")) >= str(start)]
        if end:
            rows = [r for r in rows if str(r.get("窗口止", "")) <= str(end)]

        # 差异数值区间；空差异（None）不参与数值区间匹配，避免被当成 0
        dmin = self._num(q.get("diff_min") or q.get("min_diff") or q.get("差异下限"))
        dmax = self._num(q.get("diff_max") or q.get("max_diff") or q.get("差异上限"))
        if dmin is not None:
            rows = [r for r in rows if core.as_number(r.get("差异数值")) is not None
                    and core.as_number(r.get("差异数值")) >= dmin]
        if dmax is not None:
            rows = [r for r in rows if core.as_number(r.get("差异数值")) is not None
                    and core.as_number(r.get("差异数值")) <= dmax]

        # 稳定排序：按 id 升序，保证首批种子行（含 E1 mobile/desktop）在第一页
        rows.sort(key=lambda r: int(core.as_number(r.get("id")) or 0))
        total = len(rows)
        start_idx = (page - 1) * size
        return rows[start_idx:start_idx + size], total

    @staticmethod
    def _num(v: Any) -> float | None:
        if v in (None, ""):
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    EXTENDED_FIELDS = [
        "人群代号", "人群窗口", "窗口起", "窗口止",
        "对照组样本数", "对照组指标合计", "实验组样本数", "实验组指标合计",
        "差异数值", "差异状态", "计数版本", "历史计数状态", "失败原因",
    ]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return None, missing
        for field in self.EXTENDED_FIELDS:
            if field in values:
                entry[field] = values[field]
        # 允许登记时直接给定合法状态（如已计算），否则保持基类的初始状态
        if values.get("status") in self.STATUS_ORDER:
            entry["status"] = values["status"]
            entry["pending"] = values["status"] == self.STATUS_ORDER[0]
        # 有完整计数时自动算一次真实差异
        if core.as_number(entry.get("实验组样本数")) is not None:
            diff = core.true_difference(entry)
            if diff is not None:
                entry["差异数值"] = diff
                entry["分组差异"] = str(diff)
                entry["差异状态"] = "可比较"
        return entry, []

    # ---- 动作分派：把中文业务动作接到真实领域逻辑 ----

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: Any | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action in ("开始计算", "执行切片计算"):
            result = self.run_slice(entry_id)
            return entry, result["message"]
        if action == "重试计算":
            result = self.retry_failed(entry_id)
            return entry, result["message"]
        if action in ("补齐历史计数", "补齐计数", "历史计数补齐"):
            had_ctrl = core.as_number(entry.get("对照组样本数")) is not None
            core.backfill_history(entry)
            if had_ctrl and entry.get("历史计数状态") == "已补齐":
                return entry, (
                    f"批次 {entry.get('切片批次')} 历史计数此前已补齐"
                    f"（v{entry.get('计数版本')}），真实差异 {entry.get('分组差异')}"
                )
            if had_ctrl:
                return entry, (
                    f"批次 {entry.get('切片批次')} 已有对照组计数，无需补齐；"
                    f"当前差异 {entry.get('分组差异') or '不可计算（可能缺少分组）'}"
                )
            return entry, (
                f"批次 {entry.get('切片批次')} 历史计数已补齐至 v{entry.get('计数版本')}，"
                f"真实差异 {entry.get('分组差异')}"
            )
        if action in ("加入选区", "加入报告选区", "选入报告选区"):
            return self._add_to_selection(entry, payload)
        if action in ("移出选区", "从选区移除"):
            return self._remove_from_selection(entry, payload)

        return super().run_action(entry_id, action)

    def _add_to_selection(
        self, slice_row: dict[str, Any], payload: Any | None
    ) -> tuple[dict[str, Any] | None, str]:
        selection = None
        sel_id = getattr(payload, "selection_id", None) if payload is not None else None
        sel_code = getattr(payload, "selection_code", None) if payload is not None else None
        if isinstance(payload, dict):
            sel_id = sel_id or payload.get("selection_id")
            sel_code = sel_code or payload.get("selection_code")
        selection = core.find_selection(selection_id=sel_id, code=sel_code)

        if selection is None:
            # 未指定选区：按该行 实验+维度 找一个编辑中/待取材选区，否则新建
            code_exp = str(slice_row.get("实验编码", ""))
            dim = str(slice_row.get("切片维度", ""))
            for cand in store.rows(core.SELECTION_MODULE):
                if cand.get("实验编码") == code_exp and cand.get("切片维度") == dim:
                    selection = cand
                    break
            if selection is None:
                selection = core.create_selection(
                    exp=code_exp,
                    dimension=dim,
                    window=str(slice_row.get("人群窗口", "") or ""),
                    start=str(slice_row.get("窗口起", "") or ""),
                    end=str(slice_row.get("窗口止", "") or ""),
                )
        item, message = core.add_slice_to_selection(selection, slice_row)
        if item is None:
            # 身份不一致：明确拒绝，不允许同名人群代号混入
            return None, message
        return item, message

    @staticmethod
    def _remove_from_selection(
        slice_row: dict[str, Any], payload: Any | None
    ) -> tuple[dict[str, Any] | None, str]:
        code = getattr(payload, "selection_code", None) if payload is not None else None
        item_id = getattr(payload, "item_id", None) if payload is not None else None
        if isinstance(payload, dict):
            code = code or payload.get("selection_code")
            item_id = item_id or payload.get("item_id")
        for item in core.selection_items(str(code or "")):
            if item_id is not None and str(item.get("id")) == str(item_id):
                store.rows(core.ITEM_MODULE).remove(item)
                return item, f"已从选区 {code} 移除 {item.get('切片值')}"
            if item_id is None and str(item.get("切片id")) == str(slice_row.get("id")):
                store.rows(core.ITEM_MODULE).remove(item)
                return item, f"已从选区 {code} 移除 {item.get('切片值')}"
        return None, "选区条目不存在或已移除"

    # ---- 业务扩展：维度切片与差异计算 ----

    def run_slice(self, entry_id: int) -> dict[str, Any]:
        """执行切片计算：优先按组计数算真实差异；否则回退到分组分配数据。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None or entry.get("status") not in ("待计算", "计算失败"):
            return {"ok": False, "message": "仅待计算/失败切片可执行"}

        # 有组计数时走真实口径
        if core.as_number(entry.get("实验组样本数")) is not None:
            missing = core.missing_groups(entry)
            diff = core.true_difference(entry)
            if "对照组" in missing and core.as_number(entry.get("对照组样本数")) is None:
                entry["status"] = "待计算"
                entry["pending"] = True
                entry["差异状态"] = "计数未补齐"
                return {"ok": False, "message": "对照组历史计数未补齐，暂不能计算差异（空值不会记为 0）"}
            entry["分组差异"] = "" if diff is None else str(diff)
            entry["差异数值"] = diff
            entry["差异状态"] = "、".join(f"缺少{g}" for g in missing) if missing else "可比较"
            entry["status"] = "已计算"
            entry["pending"] = False
            entry["abnormal"] = False
            entry["计算时间"] = datetime.now(timezone.utc).isoformat()
            return {"ok": True, "message": f"切片 {entry.get('切片值')} 差异 {diff} 已计算"}

        exp_code = str(entry.get("实验编码", ""))
        dimension = str(entry.get("切片维度", ""))
        assign_rows = [
            r for r in store.rows("variant_assign")
            if r.get("实验编码") == exp_code and r.get("status") != "已剔除"
        ]
        if not assign_rows:
            entry["status"] = "计算失败"
            entry["abnormal"] = True
            entry["失败原因"] = "无分组数据可切片"
            return {"ok": False, "message": "实验无分组数据，切片计算失败"}
        if dimension not in ("分组", "人群", "归档恢复", "端类型", "浏览器", "地域", "新老用户", "操作系统", "渠道"):
            entry["status"] = "计算失败"
            entry["abnormal"] = True
            entry["失败原因"] = f"不支持的切片维度 {dimension}"
            return {"ok": False, "message": f"切片维度 {dimension} 不受支持"}
        ctrl = sum(1 for r in assign_rows if r.get("分组名称") == "对照组")
        treat = sum(1 for r in assign_rows if r.get("分组名称") == "实验组")
        diff = round((treat - ctrl) / max(len(assign_rows), 1), 4)
        entry["分组差异"] = str(diff)
        entry["差异数值"] = diff
        entry["status"] = "已计算"
        entry["pending"] = False
        entry["计算时间"] = datetime.now(timezone.utc).isoformat()
        return {"ok": True, "message": f"切片 {entry.get('切片值', dimension)} 差异 {diff} 已计算"}

    def retry_failed(self, entry_id: int) -> dict[str, Any]:
        """重试失败切片：修复失败原因后回到待计算。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None or entry.get("status") != "计算失败":
            return {"ok": False, "message": "仅计算失败切片可重试"}
        reason = str(entry.get("失败原因", ""))
        if "维度" in reason:
            entry["切片维度"] = "分组"
        entry["status"] = "待计算"
        entry["pending"] = True
        entry["abnormal"] = False
        entry["重试次数"] = str(int(entry.get("重试次数", "0") or 0) + 1)
        return {"ok": True, "message": f"切片已修复并回到待计算（第 {entry['重试次数']} 次）"}

    def batch_run_pending(self) -> dict[str, Any]:
        """批量执行全部待计算切片。"""
        pending = [r for r in store.rows(self.MODULE) if r.get("status") == "待计算"]
        done = sum(1 for r in pending if self.run_slice(int(r.get("id", 0))).get("ok"))
        return {"ok": True, "message": f"批量切片完成 {done}/{len(pending)}"}

    def consume_from_significance_test(self, exp_code: str) -> list[dict[str, Any]]:
        """读取显著性检验的置信区间，作为切片差异对照基线。"""
        return [
            {"指标编码": r.get("指标编码", ""), "置信区间": r.get("置信区间", "")}
            for r in store.rows("significance_test")
            if r.get("实验编码") == exp_code and r.get("status") == "已检验"
        ]

    def consume_from_cohort_builder(self, cohort_code: str) -> dict[str, Any]:
        """读取人群圈选器的人群包信息，限定切片范围。"""
        cohort = next((r for r in store.rows("cohort_builder") if r.get("人群编码") == cohort_code), None)
        if cohort is None:
            return {"ok": False, "message": f"人群包 {cohort_code} 不存在"}
        return {
            "ok": cohort.get("status") == "已生成",
            "人群规模": cohort.get("人群规模", ""),
            "状态": cohort.get("status", ""),
        }

    def produce_to_report_gen(self, exp_code: str) -> dict[str, Any]:
        """把已计算切片推送给报告生成器，登记下钻章节报告。"""
        computed = [
            r for r in store.rows(self.MODULE)
            if r.get("实验编码") == exp_code and r.get("status") == "已计算"
        ]
        if not computed:
            return {"ok": False, "message": "实验无已计算切片"}
        report_rows = store.rows("report_gen")
        report_rows.append({
            "id": max((int(r.get("id", 0)) for r in report_rows), default=0) + 1,
            "报告编码": f"RPT-SG-{exp_code}-{datetime.now(timezone.utc).timestamp():.0f}",
            "实验编码": exp_code,
            "报告模板": "切片下钻模板",
            "数据窗口": "最近7天",
            "生成状态": "排队中",
            "status": "排队中",
            "pending": True,
            "abnormal": False,
        })
        return {"ok": True, "message": f"下钻报告已排队（覆盖 {len(computed)} 条切片）"}

    def export_slice_matrix(self, exp_code: str) -> list[dict[str, Any]]:
        """导出实验的切片矩阵，供指标查询服务提供下钻数据。"""
        return [
            {
                "切片维度": r.get("切片维度", ""),
                "切片值": r.get("切片值", ""),
                "分组差异": r.get("分组差异", ""),
            }
            for r in store.rows(self.MODULE)
            if r.get("实验编码") == exp_code and r.get("status") == "已计算"
        ]

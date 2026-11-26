"""报告生成器领域服务：管理实验分析报告的模板编排、数据窗口聚合与生成重试。

数据链路位置：报告生产层，消费归因分析与显著性检验的结论数据；新增「报告选区 →
取材单 → 引用关系 → 下钻章节」链路，按选区关联的实验领取可用的对照组/实验组
差异，并把切片批次写进样本明细，支持回查。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.services import studio_core as core
from app.services.base import BaseModuleService
from app.store import store


class ReportGenService(BaseModuleService):
    MODULE = "report_gen"
    ENTITY = "分析报告"
    OPERATION_TERM = "校验"
    LIST_FIELDS = ["报告编码", "实验编码", "报告模板", "数据窗口", "生成状态", "报告选区"]
    REQUIRED_FIELDS = ["报告编码", "实验编码", "报告模板"]
    STATUS_ORDER = ["排队中", "生成中", "已完成", "生成失败"]
    ACTION_RULES = {"开始生成": "生成中", "重试生成": "生成失败"}
    NEGATIVE_ACTIONS = []

    # ---- 报告选区 / 取材单 ----

    def material_for_report(self, entry_id: int) -> dict[str, Any]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return {"ok": False, "message": f"报告 {entry_id} 不存在"}
        code = str(entry.get("报告选区", "") or "")
        selection = core.find_selection(code=code) if code else None
        if selection is None:
            return {"ok": False, "message": f"报告 {entry.get('报告编码')} 未关联可用的报告选区"}
        sheet = core.material_sheet(selection)
        sheet["report"] = entry
        return sheet

    def generate_from_selection(
        self,
        *,
        selection: dict[str, Any],
        report: dict[str, Any] | None = None,
        decisions: list[dict[str, Any]] | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """用一个报告选区提交生成：领取取材项、登记引用、写下钻章节。

        - 同一报告重复提交：保留第一次登记的引用关系，直接返回原章节；
        - decisions 可按 item_id 给出 {reason, adopt_batch, force}；
        - 全选区没有任何可领取样本时失败，并显式列出缺少哪一组；
        - 缺对照组/实验组的取材项差异写 None，绝不写 0。
        """
        code = str(selection.get("选区编码", ""))
        exp_code = str(selection.get("实验编码", ""))
        dimension = str(selection.get("切片维度", ""))
        sheet = core.material_sheet(selection)

        if report is None:
            # 同一选区重复提交且未显式指定报告时，复用该选区已登记的报告，
            # 使「重复生成」在选区层面也保持同一次引用关系，而不是另起报告。
            linked = [
                r for r in store.rows(self.MODULE)
                if str(r.get("报告选区", "")) == code
            ]
            report = linked[-1] if linked else self._create_report_for_selection(selection)

        report_id = report.get("id")
        existing = core.citations_for_report(report_id)
        if existing:
            chapter = report.get("下钻章节")
            return {
                "ok": True,
                "message": (
                    f"报告 {report.get('报告编码')} 已保留本次选区的 "
                    f"{len(existing)} 条引用关系，重复生成不改变原取材批次与差异"
                ),
                "report": report,
                "citations": existing,
                "chapter": chapter,
                "idempotent": True,
            }

        decision_map = self._normalize_decisions(decisions)
        views: list[dict[str, Any]] = sheet["items"]

        adopted: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        failures: list[str] = []

        for view in views:
            item_id = view.get("item_id")
            decision = decision_map.get(str(item_id), {})
            item = next(
                (it for it in core.selection_items(code) if str(it.get("id")) == str(item_id)),
                {},
            )

            if not view.get("可生成"):
                excluded.append({
                    "item_id": item_id,
                    "切片值": view.get("切片值"),
                    "资格状态": view.get("资格状态"),
                    "原因": view.get("原因"),
                })
                failures.append(str(view.get("原因") or f"{view.get('切片值')} 无可用样本"))
                continue

            batch = self._resolve_batch(view, decision)
            if batch is None:
                excluded.append({
                    "item_id": item_id,
                    "切片值": view.get("切片值"),
                    "资格状态": core.DISQUALIFIED,
                    "原因": "指定采用的批次不存在",
                })
                failures.append(f"{view.get('切片值')} 指定批次不存在")
                continue

            missing = core.missing_groups(batch)
            diff = core.true_difference(batch)
            reason = str(decision.get("reason") or decision.get("说明") or "").strip()
            conflict_note = ""

            if missing:
                if not reason:
                    reason = (
                        f"该结果缺少{'、'.join(missing)}样本（样本数为空或0），"
                        "仅能按单组结果采用；组间差异不可计算，登记为空值而非 0"
                    )
            if view.get("冲突"):
                conflict_note = str(view.get("冲突说明") or "")
                if not decision.get("keep_snapshot"):
                    conflict_note += "；本次生成按补齐/更新后的当前批次领取真实结果"
                else:
                    # 明确要求保留选择时口径：尝试回找快照批次
                    snap_code = view.get("选择时", {}).get("切片批次")
                    snap = core.find_slice(batch_code=snap_code)
                    if snap is not None:
                        batch = snap
                        missing = core.missing_groups(batch)
                        diff = core.true_difference(batch)
                        conflict_note += "；按操作要求保留选择时批次口径"

            citation = self._write_citation(
                report=report,
                selection=selection,
                item=item,
                batch=batch,
                diff=diff,
                missing=missing,
                reason=reason,
                conflict_note=conflict_note,
            )
            adopted.append(citation)

        if not adopted:
            detail = "；".join(failures) or "选区内没有可领取的切片样本"
            report["status"] = "生成失败"
            report["生成状态"] = "生成失败"
            report["abnormal"] = True
            report["pending"] = False
            report["失败原因"] = f"选区内没有合格样本，未登记任何差异：{detail}"
            return {
                "ok": False,
                "message": f"报告生成失败：{report['失败原因']}",
                "report": report,
                "missing_detail": sheet.get("缺少分组提示") or detail,
                "sheet": sheet,
            }

        chapter = self._write_chapter(report, selection, adopted, excluded)
        report["下钻章节"] = chapter
        report["章节内容"] = chapter["章节文本"]
        report["取材单摘要"] = {
            "取材有效项": sheet["取材有效项"],
            "已失去资格项": sheet["已失去资格项"],
            "本次采用": [c.get("引用编号") for c in adopted],
            "未采用": excluded,
        }
        report["status"] = "已完成"
        report["生成状态"] = "已完成"
        report["pending"] = False
        report["abnormal"] = False
        report["生成时间"] = core.now_iso()
        report["结论条数"] = str(len(adopted))

        # 回写选区条目：实际采用批次在领取这一刻才登记
        cite_by_item = {str(c.get("selection_item_id")): c for c in adopted}
        for item in core.selection_items(code):
            cite = cite_by_item.get(str(item.get("id")))
            if cite:
                item["实际采用批次"] = cite.get("采用批次", "")
                item["资格状态"] = core.ADOPTED
                item["登记状态"] = "已采用"
                item["status"] = "已采用"
                item["pending"] = False
                item["采用记录"] = {
                    "引用编号": cite.get("引用编号"),
                    "采用批次": cite.get("采用批次"),
                    "分组差异": cite.get("分组差异"),
                    "采用说明": cite.get("采用说明"),
                    "采用时间": cite.get("采用时间"),
                }
        selection["status"] = "已取材"
        selection["pending"] = False

        self._ensure_distribution(report)
        return {
            "ok": True,
            "message": f"报告 {report.get('报告编码')} 已生成，下钻章节写入 {len(adopted)} 条取材引用",
            "report": report,
            "citations": adopted,
            "excluded": excluded,
            "chapter": chapter,
        }

    # ---- 既有通用动作接入新链路 ----

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: Any | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action in ("开始生成", "提交报告生成", "生成报告", "按选区生成"):
            code = str(entry.get("报告选区", "") or "")
            selection = core.find_selection(code=code) if code else None
            if code and selection is None:
                return None, f"报告关联的选区 {code} 不存在"
            if selection is not None and not self._selection_compatible(entry, selection):
                return None, (
                    f"报告实验 {entry.get('实验编码')} 与选区实验 "
                    f"{selection.get('实验编码')} 不一致，不能用该选区生成"
                )
            if selection is not None:
                decisions = getattr(payload, "decisions", None) if payload is not None else None
                result = self.generate_from_selection(
                    selection=selection, report=entry, decisions=decisions
                )
                return result.get("report"), result["message"]
            # 没有选区时保留旧的检验结论聚合逻辑
            legacy = self._legacy_generate(entry_id)
            return entry, legacy["message"]

        if action == "重试生成":
            code = str(entry.get("报告选区", "") or "")
            if code and entry.get("status") == "生成失败":
                selection = core.find_selection(code=code)
                if selection is not None:
                    entry["status"] = "排队中"
                    entry["生成状态"] = "排队中"
                    entry["abnormal"] = False
                    result = self.generate_from_selection(selection=selection, report=entry)
                    return result.get("report"), result["message"]
            result = self.retry_failed(entry_id)
            return entry, result["message"]

        if action in ("查看取材单", "领取取材单", "打开取材单"):
            sheet = self.material_for_report(entry_id)
            if not sheet.get("ok"):
                return entry, sheet["message"]
            return entry, f"取材单已领取：有效 {sheet['有效数量']} 项，失格 {sheet['失格数量']} 项"

        return super().run_action(entry_id, action)

    # ---- 以下为原有报告逻辑（无选区的旧报告仍可使用） ----

    def generate_report(self, entry_id: int) -> dict[str, Any]:
        """聚合检验与归因结论生成报告，完成后登记分发批次。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None or entry.get("status") != "排队中":
            return {"ok": False, "message": "仅排队中报告可生成"}
        if entry.get("报告选区"):
            selection = core.find_selection(code=str(entry["报告选区"]))
            if selection is not None and self._selection_compatible(entry, selection):
                return self.generate_from_selection(selection=selection, report=entry)
            if selection is not None:
                return {"ok": False, "message": "报告实验与报告选区实验不一致，禁止跨实验取材"}
        return self._legacy_generate(entry_id)

    def _legacy_generate(self, entry_id: int) -> dict[str, Any]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return {"ok": False, "message": "报告不存在"}
        exp_code = str(entry.get("实验编码", ""))
        significant = [
            r for r in store.rows("significance_test")
            if r.get("实验编码") == exp_code and r.get("status") == "已检验"
        ]
        attributed = [
            r for r in store.rows("attr_analysis")
            if r.get("实验编码") == exp_code and r.get("status") == "已归因"
        ]
        if not significant:
            entry["status"] = "生成失败"
            entry["生成状态"] = "生成失败"
            entry["abnormal"] = True
            entry["失败原因"] = "无已检验结论"
            return {"ok": False, "message": "实验无已检验结论，报告生成失败"}
        entry["status"] = "已完成"
        entry["生成状态"] = "已完成"
        entry["pending"] = False
        entry["结论条数"] = str(len(significant) + len(attributed))
        self._ensure_distribution(entry)
        return {"ok": True, "message": f"报告已生成（结论 {entry['结论条数']} 条）并排队分发"}

    def retry_failed(self, entry_id: int) -> dict[str, Any]:
        """重试生成失败报告，重新校验数据依赖后回到排队。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None or entry.get("status") != "生成失败":
            return {"ok": False, "message": "仅生成失败报告可重试"}
        exp_code = str(entry.get("实验编码", ""))
        has_result = any(
            r.get("实验编码") == exp_code and r.get("status") == "已检验"
            for r in store.rows("significance_test")
        )
        if not has_result and not entry.get("报告选区"):
            return {"ok": False, "message": "依赖的检验结论仍未就绪，暂不能重试"}
        entry["status"] = "排队中"
        entry["生成状态"] = "排队中"
        entry["pending"] = True
        entry["abnormal"] = False
        entry["重试次数"] = str(int(entry.get("重试次数", "0") or 0) + 1)
        return {"ok": True, "message": f"报告已回到排队（第 {entry['重试次数']} 次重试）"}

    def batch_generate(self) -> dict[str, Any]:
        """批量生成全部排队中报告。"""
        queued = [r for r in store.rows(self.MODULE) if r.get("status") == "排队中"]
        done, failed = 0, 0
        for row in queued:
            if self.generate_report(int(row.get("id", 0))).get("ok"):
                done += 1
            else:
                failed += 1
        return {"ok": True, "message": f"批量生成完成：成功 {done}，失败 {failed}"}

    def consume_from_attr_analysis(self, exp_code: str) -> list[dict[str, Any]]:
        """读取归因分析层的因子权重，编排报告归因章节。"""
        return [
            {"贡献因子": r.get("贡献因子", ""), "贡献权重": r.get("贡献权重", "")}
            for r in store.rows("attr_analysis")
            if r.get("实验编码") == exp_code and r.get("status") == "已归因"
        ]

    def consume_from_exp_design(self, exp_code: str) -> dict[str, Any]:
        """读取实验设计层方案信息，写入报告背景章节。"""
        exp = next((r for r in store.rows("exp_design") if r.get("实验编码") == exp_code), None)
        if exp is None:
            return {"ok": False, "message": f"实验方案 {exp_code} 不存在"}
        return {
            "ok": True,
            "实验名称": exp.get("实验名称", ""),
            "分组策略": exp.get("分组策略", ""),
            "状态": exp.get("status", ""),
        }

    def compose_summary(self, entry_id: int) -> dict[str, Any]:
        """合成报告摘要文本，包含显著结论与归因因子数量。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return {"ok": False, "message": "报告不存在"}
        exp_code = str(entry.get("实验编码", ""))
        sig_count = sum(
            1 for r in store.rows("significance_test")
            if r.get("实验编码") == exp_code and r.get("status") == "已检验"
        )
        attr_count = sum(
            1 for r in store.rows("attr_analysis")
            if r.get("实验编码") == exp_code and r.get("status") == "已归因"
        )
        return {
            "ok": True,
            "摘要": f"实验 {exp_code} 共 {sig_count} 条显著结论、{attr_count} 个归因因子",
            "数据窗口": entry.get("数据窗口", ""),
        }

    def archive_finished(self, entry_id: int) -> dict[str, Any]:
        """把完成报告的结论写入实验归档库。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None or entry.get("status") != "已完成":
            return {"ok": False, "message": "仅已完成报告可归档"}
        archive_rows = store.rows("exp_archive")
        archive_rows.append({
            "id": max((int(r.get("id", 0)) for r in archive_rows), default=0) + 1,
            "实验编码": entry.get("实验编码", ""),
            "结束时间": datetime.now(timezone.utc).isoformat(),
            "结论摘要": f"报告 {entry.get('报告编码', '')} 结论 {entry.get('结论条数', '0')} 条",
            "归档位置": f"report/{entry.get('报告编码', '')}",
            "保留等级": "标准",
            "status": "待归档",
            "pending": True,
            "abnormal": False,
        })
        return {"ok": True, "message": "报告结论已写入归档库"}

    # ---- 内部辅助 ----

    def _create_report_for_selection(self, selection: dict[str, Any]) -> dict[str, Any]:
        code = str(selection.get("选区编码", ""))
        exp = str(selection.get("实验编码", ""))
        report_rows = store.rows(self.MODULE)
        seq = core.next_id(self.MODULE)
        report = {
            "id": seq,
            "status": "排队中",
            "pending": True,
            "abnormal": False,
            "报告编码": f"RPT-{exp}-{code.rsplit('-', 1)[-1]}-{seq}",
            "实验编码": exp,
            "报告模板": "切片下钻模板",
            "数据窗口": selection.get("人群窗口", ""),
            "生成状态": "排队中",
            "报告选区": code,
        }
        report_rows.append(report)
        return report

    @staticmethod
    def _selection_compatible(report: dict[str, Any], selection: dict[str, Any]) -> bool:
        """报告只能消费与自身同实验的选区，防止把另一实验同名人群代号并入。"""
        report_exp = str(report.get("实验编码", "")).strip()
        sel_exp = str(selection.get("实验编码", "")).strip()
        return not report_exp or not sel_exp or report_exp == sel_exp

    @staticmethod
    def _normalize_decisions(
        decisions: list[dict[str, Any]] | dict[str, Any] | None,
    ) -> dict[str, dict[str, Any]]:
        if decisions is None:
            return {}
        if isinstance(decisions, dict):
            if "item_id" in decisions or "reason" in decisions:
                key = str(decisions.get("item_id", ""))
                return {key: decisions} if key else {}
            return {str(k): (v if isinstance(v, dict) else {"value": v}) for k, v in decisions.items()}
        return {str(d.get("item_id")): d for d in decisions if isinstance(d, dict) and d.get("item_id") is not None}

    @staticmethod
    def _resolve_batch(view: dict[str, Any], decision: dict[str, Any]) -> dict[str, Any] | None:
        wanted = str(decision.get("adopt_batch") or decision.get("batch") or "").strip()
        if wanted:
            batch = core.find_slice(batch_code=wanted)
            if batch is not None:
                return batch
        current = view.get("当前批次") or {}
        batch_id = current.get("切片id")
        return core.find_slice(slice_id=batch_id) if batch_id is not None else None

    def _write_citation(
        self,
        *,
        report: dict[str, Any],
        selection: dict[str, Any],
        item: dict[str, Any],
        batch: dict[str, Any],
        diff: float | None,
        missing: list[str],
        reason: str,
        conflict_note: str,
    ) -> dict[str, Any]:
        rows = store.rows(core.CITATION_MODULE)
        cid = core.next_id(core.CITATION_MODULE)
        counts = core.group_counts(batch)
        citation = {
            "id": cid,
            "引用编号": f"RC-{report.get('id')}-{item.get('id')}-{cid}",
            "report_id": report.get("id"),
            "报告编码": report.get("报告编码", ""),
            "选区编码": selection.get("选区编码", ""),
            "selection_item_id": item.get("id"),
            "实验编码": item.get("实验编码", selection.get("实验编码", "")),
            "切片维度": item.get("切片维度", ""),
            "切片值": item.get("切片值", ""),
            "人群代号": item.get("人群代号", item.get("切片值", "")),
            "选择时批次": item.get("选择时批次", ""),
            "选择时版本": item.get("选择时版本", 1),
            "采用批次": batch.get("切片批次", ""),
            "采用批次版本": core.as_number(batch.get("计数版本")) or 1,
            "对照组样本数": counts["对照组样本数"],
            "对照组指标合计": counts["对照组指标合计"],
            "实验组样本数": counts["实验组样本数"],
            "实验组指标合计": counts["实验组指标合计"],
            # 关键不变量：不可计算时为 None（JSON null），绝不是 0
            "分组差异": diff,
            "差异可计算": diff is not None,
            "缺少分组": "、".join(missing),
            "采用说明": reason,
            "冲突说明": conflict_note,
            "样本明细锚点": batch.get("切片批次", ""),
            "生成序号": len(core.citations_for_report(report.get("id"))) + 1,
            "采用时间": core.now_iso(),
            "status": "已引用",
        }
        rows.append(citation)
        return citation

    @staticmethod
    def _write_chapter(
        report: dict[str, Any],
        selection: dict[str, Any],
        adopted: list[dict[str, Any]],
        excluded: list[dict[str, Any]],
    ) -> dict[str, Any]:
        exp = selection.get("实验编码", "")
        dimension = selection.get("切片维度", "")
        lines = [
            f"【切片下钻章节】实验 {exp} · 维度 {dimension} · 窗口 {selection.get('人群窗口', '')}",
            f"取材自报告选区 {selection.get('选区编码', '')}，共采用 {len(adopted)} 个切片批次：",
        ]
        samples = []
        for c in adopted:
            if c["差异可计算"]:
                diff_text = f"真实差异 {c['分组差异']}"
            else:
                diff_text = f"差异不可计算（缺少{c['缺少分组']}，登记为空值而非 0）"
            lines.append(
                f"- {c['切片值']}：采用批次 {c['采用批次']}（v{c['采用批次版本']}），{diff_text}"
                + (f"；说明：{c['采用说明']}" if c.get("采用说明") else "")
                + (f"；冲突处理：{c['冲突说明']}" if c.get("冲突说明") else "")
            )
            samples.append({
                "切片值": c["切片值"],
                "切片批次": c["采用批次"],
                "引用编号": c["引用编号"],
                "对照组样本数": c.get("对照组样本数"),
                "实验组样本数": c.get("实验组样本数"),
                "分组差异": c.get("分组差异"),
                "差异可计算": c["差异可计算"],
                "缺少分组": c.get("缺少分组", ""),
            })
        if excluded:
            lines.append("以下选取结果失去资格，未并入报告差异：")
            for e in excluded:
                lines.append(f"- {e.get('切片值')}：{e.get('资格状态')}（{e.get('原因')}）")
        lines.append("样本明细可按各行「切片批次」回查切片批次明细。")
        return {
            "章节编码": f"CH-DRILL-{report.get('id')}",
            "章节名称": f"{dimension}切片下钻",
            "实验编码": exp,
            "切片维度": dimension,
            "选区编码": selection.get("选区编码", ""),
            "条目": samples,
            "未采用": excluded,
            "章节文本": "\n".join(lines),
            "写入时间": core.now_iso(),
        }

    @staticmethod
    def _ensure_distribution(report: dict[str, Any]) -> None:
        dist_rows = store.rows("report_dist")
        code = str(report.get("报告编码", ""))
        if any(str(r.get("报告编码", "")) == code for r in dist_rows):
            return
        dist_rows.append({
            "id": core.next_id("report_dist"),
            "分发批次": f"RD-{report.get('id')}-{datetime.now(timezone.utc).timestamp():.0f}",
            "报告编码": code,
            "接收方": "实验负责人",
            "分发渠道": "站内信",
            "送达状态": "排队中",
            "status": "排队中",
            "pending": True,
            "abnormal": False,
        })

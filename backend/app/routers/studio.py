"""报告选区工作室的语义化接口。

通用资源接口之外，提供：区间检索、选区条目/证据、取材单、按选区生成、
引用关系与切片批次回查。路径同时挂了若干近义别名，方便不同调用约定接入。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.services import studio_core as core
from app.services.report_gen import ReportGenService
from app.services.segment_slice import SegmentSliceService
from app.store import store

router = APIRouter(prefix="/api", tags=["报告选区工作室"])

slice_service = SegmentSliceService()
report_service = ReportGenService()


# ---------- 请求体 ----------

class CreateSelectionPayload(BaseModel):
    selection_code: str | None = None
    选区编码: str | None = None
    name: str | None = None
    选区名称: str | None = None
    exp: str | None = None
    实验编码: str | None = None
    dimension: str | None = None
    切片维度: str | None = None
    window: str | None = None
    人群窗口: str | None = None
    slice_ids: list[int] = Field(default_factory=list)


class AddItemsPayload(BaseModel):
    slice_ids: list[int] = Field(default_factory=list)
    ids: list[int] = Field(default_factory=list)
    selection_code: str | None = None


class GeneratePayload(BaseModel):
    selection_id: int | None = None
    selection_code: str | None = None
    选区编码: str | None = None
    report_id: int | None = None
    报告编码: str | None = None
    decisions: list[dict[str, Any]] | dict[str, Any] | None = None


# ---------- 切片区间检索 ----------

def _search(request: Request, page: int = 1, size: int = 20) -> dict[str, Any]:
    q = dict(request.query_params)
    page = int(q.get("page", page) or page)
    size = min(int(q.get("size", size) or size), 200)
    filters = {
        k: v for k, v in q.items()
        if k in SegmentSliceService.LIST_FIELDS and v
    }
    items, total = slice_service.list_entries(
        filters=filters,
        keyword=q.get("keyword"),
        status=q.get("status"),
        page=page,
        size=size,
        extra=q,
    )
    return {"items": items, "total": total, "page": page, "size": size}


@router.get("/segment_slice/search")
def slice_search(request: Request) -> dict[str, Any]:
    return _search(request)


@router.get("/segment_slice/interval")
def slice_interval(request: Request) -> dict[str, Any]:
    """区间检索别名：支持时间区间 start/end 与差异区间 diff_min/diff_max。"""
    return _search(request)


@router.get("/studio/slices/search")
def studio_slice_search(request: Request) -> dict[str, Any]:
    return _search(request)


# ---------- 切片批次与样本明细回查 ----------

@router.get("/segment_slice/batch/{batch_code}")
def slice_batch_detail(batch_code: str) -> dict[str, Any]:
    detail = core.batch_detail(batch_code)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"切片批次 {batch_code} 不存在")
    return detail


@router.get("/studio/batch/{batch_code}")
def studio_batch_detail(batch_code: str) -> dict[str, Any]:
    detail = core.batch_detail(batch_code)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"切片批次 {batch_code} 不存在")
    return detail


@router.post("/segment_slice/{slice_id}/backfill")
def backfill_slice(slice_id: int) -> dict[str, Any]:
    row = core.find_slice(slice_id=slice_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"切片 {slice_id} 不存在")
    core.backfill_history(row)
    return {"ok": True, "message": "历史计数已补齐", "entry": row}


# ---------- 报告选区 ----------

@router.get("/segment_slice/selections")
def slice_selections() -> dict[str, Any]:
    rows = store.rows(core.SELECTION_MODULE)
    return {
        "items": [
            {**s, "items": core.selection_items(str(s.get("选区编码", "")))}
            for s in rows
        ],
        "total": len(rows),
    }


@router.get("/segment_slice/selection")
def slice_selection_alias(
    selection_id: int | None = Query(default=None),
    selection_code: str | None = Query(default=None),
    code: str | None = Query(default=None),
) -> dict[str, Any]:
    sel = core.find_selection(selection_id=selection_id, code=selection_code or code)
    if sel is None:
        # 缺省返回第一个选区（剧本中即 RS-E1-MD-001）
        rows = store.rows(core.SELECTION_MODULE)
        sel = rows[0] if rows else None
    if sel is None:
        raise HTTPException(status_code=404, detail="暂无报告选区")
    return {
        "ok": True,
        "selection": sel,
        "items": core.selection_items(str(sel.get("选区编码", ""))),
        "material": core.material_sheet(sel),
    }


@router.get("/report_gen/material")
def report_material_by_selection(
    selection_id: int | None = Query(default=None),
    selection_code: str | None = Query(default=None),
    code: str | None = Query(default=None),
) -> dict[str, Any]:
    sel = core.find_selection(selection_id=selection_id, code=selection_code or code)
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    return core.material_sheet(sel)


@router.post("/segment_slice/select")
def slice_select_alias(payload: AddItemsPayload) -> dict[str, Any]:
    sel = core.find_selection(code=payload.selection_code)
    if sel is None:
        rows = store.rows(core.SELECTION_MODULE)
        sel = rows[0] if rows else None
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    added, rejected = _add_slices(sel, payload.slice_ids or payload.ids)
    return {
        "ok": not rejected,
        "message": f"已加入 {len(added)} 行"
                   + (f"；拒绝 {len(rejected)} 行" if rejected else ""),
        "added": added,
        "rejected": rejected,
    }


@router.get("/report_selection/{selection_id}/detail")
def selection_detail(selection_id: int) -> dict[str, Any]:
    sel = core.find_selection(selection_id=selection_id)
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    return {
        "ok": True,
        "selection": sel,
        "items": core.selection_items(str(sel.get("选区编码", ""))),
        "material": core.material_sheet(sel),
        "citations": core.citations_for_selection(str(sel.get("选区编码", ""))),
    }


@router.get("/report_selection/by-code/{code}")
def selection_by_code(code: str) -> dict[str, Any]:
    sel = core.find_selection(code=code)
    if sel is None:
        raise HTTPException(status_code=404, detail=f"报告选区 {code} 不存在")
    return selection_detail(int(sel["id"]))


@router.get("/report_selection/{selection_id}/material")
def selection_material(selection_id: str) -> dict[str, Any]:
    # 路径既接受数字 id，也接受选区编码（如 RS-E1-MD-001）
    sel = core.find_selection(code=selection_id)
    if sel is None and str(selection_id).isdigit():
        sel = core.find_selection(selection_id=int(selection_id))
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    return core.material_sheet(sel)


@router.get("/report_selection/by-code/{code}/material")
def selection_material_by_code(code: str) -> dict[str, Any]:
    sel = core.find_selection(code=code)
    if sel is None:
        raise HTTPException(status_code=404, detail=f"报告选区 {code} 不存在")
    return core.material_sheet(sel)


@router.get("/studio/material")
def studio_material(
    selection_id: int | None = Query(default=None),
    selection_code: str | None = Query(default=None),
    code: str | None = Query(default=None),
) -> dict[str, Any]:
    sel = core.find_selection(selection_id=selection_id, code=selection_code or code)
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    return core.material_sheet(sel)


@router.get("/report_selection/{selection_id}/evidence")
def selection_evidence(selection_id: int) -> dict[str, Any]:
    """回到选取证据：返回选择时快照 + 当时切片行 + 当前批次对照。"""
    sel = core.find_selection(selection_id=selection_id)
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    evidence = []
    for item in core.selection_items(str(sel.get("选区编码", ""))):
        snapshot_row = core.find_slice(slice_id=item.get("切片id"))
        view = core.evaluate_item(item)
        evidence.append({
            "item": item,
            "选择时的切片": {
                "切片批次": item.get("选择时批次"),
                "计数版本": item.get("选择时版本"),
                "分组差异": item.get("选择时差异"),
                "快照时间": item.get("id"),
            },
            "登记时切片行": snapshot_row,
            "当前评估": view,
        })
    return {
        "ok": True,
        "selection": sel,
        "evidence": evidence,
        "原选区条目": core.selection_items(str(sel.get("选区编码", ""))),
    }


@router.post("/report_selection/create")
def create_selection(payload: CreateSelectionPayload) -> dict[str, Any]:
    exp = (payload.exp or payload.实验编码 or "").strip()
    dimension = (payload.dimension or payload.切片维度 or "").strip()
    if not exp or not dimension:
        raise HTTPException(status_code=422, detail="必须提供实验编码与切片维度")
    sel = core.create_selection(
        exp=exp,
        dimension=dimension,
        window=payload.window or payload.人群窗口 or "",
        name=payload.name or payload.选区名称 or "",
    )
    if payload.selection_code or payload.选区编码:
        sel["选区编码"] = payload.selection_code or payload.选区编码
    added, rejected = _add_slices(sel, payload.slice_ids)
    return {
        "ok": not rejected,
        "message": f"选区 {sel['选区编码']} 已建立，加入 {len(added)} 行"
                   + (f"；{len(rejected)} 行因实验/维度不一致被拒绝" if rejected else ""),
        "selection": sel,
        "added": added,
        "rejected": rejected,
    }


@router.post("/report_selection/{selection_id}/items")
def add_selection_items(selection_id: int, payload: AddItemsPayload) -> dict[str, Any]:
    sel = core.find_selection(selection_id=selection_id)
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    ids = payload.slice_ids or payload.ids
    added, rejected = _add_slices(sel, ids)
    return {
        "ok": not rejected,
        "message": f"已加入 {len(added)} 行"
                   + (f"；拒绝 {len(rejected)} 行：" + "；".join(r["message"] for r in rejected)
                      if rejected else ""),
        "added": added,
        "rejected": rejected,
        "items": core.selection_items(str(sel.get("选区编码", ""))),
    }


@router.post("/report_selection/by-code/{code}/items")
def add_selection_items_by_code(code: str, payload: AddItemsPayload) -> dict[str, Any]:
    sel = core.find_selection(code=code)
    if sel is None:
        raise HTTPException(status_code=404, detail=f"报告选区 {code} 不存在")
    return add_selection_items(int(sel["id"]), payload)


def _add_slices(sel: dict[str, Any], slice_ids: list[int]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    added: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for sid in slice_ids:
        row = core.find_slice(slice_id=int(sid))
        if row is None:
            rejected.append({"slice_id": sid, "message": f"切片 {sid} 不存在"})
            continue
        item, message = core.add_slice_to_selection(sel, row)
        if item is None:
            rejected.append({"slice_id": sid, "message": message})
        else:
            added.append(item)
    return added, rejected


@router.delete("/report_selection/{selection_id}/items/{item_id}")
def delete_selection_item(selection_id: int, item_id: int) -> dict[str, Any]:
    sel = core.find_selection(selection_id=selection_id)
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    for item in core.selection_items(str(sel.get("选区编码", ""))):
        if int(item.get("id", 0)) == item_id:
            store.rows(core.ITEM_MODULE).remove(item)
            return {"ok": True, "message": f"已移除选区条目 {item_id}"}
    raise HTTPException(status_code=404, detail="选区条目不存在")


@router.post("/report_selection/{selection_id}/refresh")
def refresh_selection(selection_id: int) -> dict[str, Any]:
    sel = core.find_selection(selection_id=selection_id)
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    sheet = core.material_sheet(sel)
    return {
        "ok": True,
        "message": (
            f"已按当前切片重新筛选：取材有效 {sheet['有效数量']} 项，"
            f"已失去资格 {sheet['失格数量']} 项"
        ),
        "material": sheet,
    }


# ---------- 报告取材单 / 详情 / 生成 ----------

@router.get("/report_gen/{report_id}/material")
def report_material(report_id: int) -> dict[str, Any]:
    sheet = report_service.material_for_report(report_id)
    if not sheet.get("ok"):
        raise HTTPException(status_code=404, detail=sheet["message"])
    return sheet


@router.get("/report_gen/{report_id}/detail")
def report_detail(report_id: int) -> dict[str, Any]:
    report = store.find("report_gen", report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    return {
        "ok": True,
        "report": report,
        "citations": core.citations_for_report(report_id),
        "chapter": report.get("下钻章节"),
    }


@router.post("/report_gen/{report_id}/generate")
def report_generate(report_id: int, payload: GeneratePayload | None = None) -> dict[str, Any]:
    report = store.find("report_gen", report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    code = str(report.get("报告选区", "") or (payload.selection_code if payload else "") or "")
    sel = core.find_selection(
        selection_id=payload.selection_id if payload else None,
        code=code or (payload.选区编码 if payload else None),
    )
    if sel is None:
        raise HTTPException(status_code=422, detail="报告未关联可用的报告选区")
    result = report_service.generate_from_selection(
        selection=sel, report=report,
        decisions=payload.decisions if payload else None,
    )
    return result


@router.post("/report_gen/generate_from_selection")
def generate_from_selection(payload: GeneratePayload) -> dict[str, Any]:
    report = None
    if payload.report_id is not None:
        report = store.find("report_gen", payload.report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="报告不存在")
    elif payload.报告编码:
        report = next(
            (r for r in store.rows("report_gen") if r.get("报告编码") == payload.报告编码),
            None,
        )

    sel = core.find_selection(
        selection_id=payload.selection_id,
        code=payload.selection_code or payload.选区编码,
    )
    # 只给了 report_id 时，从报告关联的「报告选区」取回选区
    if sel is None and report is not None and report.get("报告选区"):
        sel = core.find_selection(code=str(report["报告选区"]))
    if sel is None:
        raise HTTPException(status_code=404, detail="报告选区不存在")
    return report_service.generate_from_selection(
        selection=sel, report=report, decisions=payload.decisions
    )


@router.post("/studio/generate")
def studio_generate(payload: GeneratePayload) -> dict[str, Any]:
    return generate_from_selection(payload)


@router.get("/report_citation")
def list_citations(
    report_id: int | None = Query(default=None),
    selection_code: str | None = Query(default=None),
    选区编码: str | None = Query(default=None),
) -> dict[str, Any]:
    rows = store.rows(core.CITATION_MODULE)
    if report_id is not None:
        rows = [r for r in rows if str(r.get("report_id")) == str(report_id)]
    code = selection_code or 选区编码
    if code:
        rows = [r for r in rows if str(r.get("选区编码")) == code]
    return {"items": rows, "total": len(rows)}

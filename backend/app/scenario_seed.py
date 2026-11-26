"""E1 切片差异 → 报告选区 → 取材引用 的确定性示例数据。

任务剧本：
- E1（端类型维度）的 mobile、desktop 两行已加入报告选区，登记状态为「待比较」，
  尚未登记实际采用批次；
- mobile 批次只有实验组、没有对照组（采用时必须说明缺组，差异保持 null）；
- desktop 批次的对照组历史计数初始缺失，可通过「补齐历史计数」升到 v2，
  补齐后可算出真实差异 0.05；
- E2 实验下存在同名 mobile（同人群代号），但实验编码不同，禁止并入 E1 结果。

这些行在应用启动时写入内存仓库；测试重启服务即可回到同一初始状态。
"""
from __future__ import annotations

from typing import Any

W47_START, W47_END = "2026-11-16", "2026-11-22"
W46_START, W46_END = "2026-11-09", "2026-11-15"
W45_START, W45_END = "2026-11-02", "2026-11-08"
W44_START, W44_END = "2026-10-26", "2026-11-01"


def _slice(
    sid: int,
    batch: str,
    exp: str,
    dimension: str,
    value: str,
    *,
    window: str = "2026-W47",
    start: str = W47_START,
    end: str = W47_END,
    ctrl_n: Any = None,
    ctrl_sum: Any = None,
    treat_n: Any = None,
    treat_sum: Any = None,
    status: str = "已计算",
    version: int = 1,
    count_state: str = "完整",
    diff: Any = None,
    diff_state: str = "可比较",
    abnormal: bool = False,
) -> dict[str, Any]:
    """构造一条切片批次；计数缺失时保留 None，绝不用 0 顶替空值。"""
    complete = ctrl_n not in (None, "") and treat_n not in (None, "")
    if diff is None and complete and ctrl_n and treat_n:
        diff = round((float(treat_sum) / treat_n) - (float(ctrl_sum) / ctrl_n), 4)
    if diff is None and diff_state == "可比较":
        if ctrl_n in (None, 0):
            diff_state = "缺少对照组" if ctrl_n == 0 else "计数未补齐"
        elif treat_n in (None, 0):
            diff_state = "缺少实验组" if treat_n == 0 else "计数未补齐"
        else:
            diff_state = "计数未补齐"
    return {
        "id": sid,
        "status": status,
        "pending": status != "已计算",
        "abnormal": abnormal,
        "切片批次": batch,
        "实验编码": exp,
        "切片维度": dimension,
        "切片值": value,
        "人群代号": value,
        "人群窗口": window,
        "窗口起": start,
        "窗口止": end,
        "对照组样本数": ctrl_n,
        "对照组指标合计": ctrl_sum,
        "实验组样本数": treat_n,
        "实验组指标合计": treat_sum,
        "分组差异": "" if diff is None else str(diff),
        "差异数值": diff,
        "差异状态": diff_state,
        "计数版本": version,
        "历史计数状态": count_state,
    }


def build_scenario_rows() -> dict[str, list[dict[str, Any]]]:
    rows: dict[str, list[dict[str, Any]]] = {}

    rows["exp_design"] = [
        {
            "id": 101, "status": "运行中", "pending": False, "abnormal": False,
            "实验编码": "E1", "实验名称": "E1 端类型与人群窗口下钻实验",
            "分组策略": "对照组/实验组 50:50", "流量比例": "100%",
            "假设指标": "转化率",
        },
        {
            "id": 102, "status": "运行中", "pending": False, "abnormal": False,
            "实验编码": "E2", "实验名称": "E2 同名人群代号对照实验",
            "分组策略": "对照组/实验组 50:50", "流量比例": "50%",
            "假设指标": "转化率",
        },
    ]

    slices: list[dict[str, Any]] = [
        # —— 剧本核心三行 ——
        # E1 mobile：只有实验组，没有对照组（ctrl_n=0 表示该端无对照分流）
        _slice(
            101, "SB-E1-END-MOB", "E1", "端类型", "mobile",
            ctrl_n=0, ctrl_sum=0, treat_n=1280, treat_sum=384,
            diff_state="缺少对照组",
        ),
        # E1 desktop：对照组历史计数尚未补齐，等待「补齐历史计数」
        _slice(
            102, "SB-E1-END-DESK", "E1", "端类型", "desktop",
            ctrl_n=None, ctrl_sum=None, treat_n=1000, treat_sum=300,
            status="待计算", count_state="待补齐", diff_state="计数未补齐",
        ),
        # E2 mobile：另一实验的同名 mobile，差异 -0.03，禁止并入 E1
        _slice(
            103, "SB-E2-END-MOB", "E2", "端类型", "mobile",
            ctrl_n=1000, ctrl_sum=260, treat_n=1000, treat_sum=230,
        ),
        # —— E1/W47 其他维度切片，供区间检索与跨页选取 ——
        _slice(104, "SB-E1-END-TAB", "E1", "端类型", "tablet",
               ctrl_n=600, ctrl_sum=150, treat_n=620, treat_sum=164),
        _slice(105, "SB-E1-BRW-CHR", "E1", "浏览器", "Chrome",
               ctrl_n=2100, ctrl_sum=525, treat_n=2080, treat_sum=541),
        _slice(106, "SB-E1-BRW-SAF", "E1", "浏览器", "Safari",
               ctrl_n=900, ctrl_sum=243, treat_n=910, treat_sum=238),
        _slice(107, "SB-E1-GEO-HD", "E1", "地域", "华东",
               ctrl_n=1500, ctrl_sum=375, treat_n=1490, treat_sum=420),
        _slice(108, "SB-E1-GEO-HN", "E1", "地域", "华南",
               ctrl_n=1100, ctrl_sum=275, treat_n=1120, treat_sum=291),
        _slice(109, "SB-E1-USR-NEW", "E1", "新老用户", "新用户",
               ctrl_n=1300, ctrl_sum=312, treat_n=1290, treat_sum=356),
        _slice(110, "SB-E1-USR-OLD", "E1", "新老用户", "老用户",
               ctrl_n=1700, ctrl_sum=476, treat_n=1710, treat_sum=475),
    ]

    # 历史窗口的同值批次：用于区间检索与「重新筛选取得更新结果」
    history_specs = [
        (111, "SB-E1-END-MOB-W46", "端类型", "mobile", "2026-W46", W46_START, W46_END, 1250, 300, 1260, 315),
        (112, "SB-E1-END-DESK-W46", "端类型", "desktop", "2026-W46", W46_START, W46_END, 940, 235, 950, 266),
        (113, "SB-E1-END-TAB-W46", "端类型", "tablet", "2026-W46", W46_START, W46_END, 560, 134, 570, 143),
        (114, "SB-E1-GEO-HB-W47", "地域", "华北", "2026-W47", W47_START, W47_END, 1200, 300, 1190, 321),
        (115, "SB-E1-GEO-XN-W47", "地域", "西南", "2026-W47", W47_START, W47_END, 760, 190, 770, 193),
        (116, "SB-E1-BRW-EDGE-W47", "浏览器", "Edge", "2026-W47", W47_START, W47_END, 640, 160, 650, 176),
        (117, "SB-E1-BRW-FF-W47", "浏览器", "Firefox", "2026-W47", W47_START, W47_END, 420, 105, 430, 103),
        (118, "SB-E1-DEV-IOS-W47", "操作系统", "iOS", "2026-W47", W47_START, W47_END, 1600, 400, 1610, 435),
        (119, "SB-E1-DEV-AND-W47", "操作系统", "Android", "2026-W47", W47_START, W47_END, 1800, 450, 1790, 501),
        (120, "SB-E1-DEV-WIN-W47", "操作系统", "Windows", "2026-W47", W47_START, W47_END, 1400, 364, 1410, 381),
        (121, "SB-E1-DEV-MAC-W47", "操作系统", "macOS", "2026-W47", W47_START, W47_END, 800, 216, 810, 227),
        (122, "SB-E1-CHAN-APP-W47", "渠道", "应用商店", "2026-W47", W47_START, W47_END, 980, 245, 990, 277),
        (123, "SB-E1-CHAN-WEB-W47", "渠道", "官网", "2026-W47", W47_START, W47_END, 720, 180, 730, 197),
    ]
    for sid, batch, dim, val, win, ws, we, cn, cs, tn, ts in history_specs:
        slices.append(_slice(
            sid, batch, "E1", dim, val, window=win, start=ws, end=we,
            ctrl_n=cn, ctrl_sum=cs, treat_n=tn, treat_sum=ts,
        ))

    # 一条计算失败的批次，供「已失去资格 + 可操作状态」场景使用
    slices.append(_slice(
        124, "SB-E1-END-WEB-FAIL", "E1", "端类型", "web",
        ctrl_n=None, ctrl_sum=None, treat_n=None, treat_sum=None,
        status="计算失败", count_state="缺失", diff_state="无分组数据",
        abnormal=True,
    ))
    rows["segment_slice"] = slices

    rows["report_selection"] = [
        {
            "id": 1,
            "status": "待取材",
            "pending": True,
            "abnormal": False,
            "选区编码": "RS-E1-MD-001",
            "选区名称": "E1 mobile/desktop 差异编制选区",
            "实验编码": "E1",
            "切片维度": "端类型",
            "人群窗口": "2026-W47",
            "窗口起": W47_START,
            "窗口止": W47_END,
            "说明": "剧本初始选区：mobile、desktop 两行待比较，尚未登记实际采用批次",
        },
    ]

    rows["report_selection_item"] = [
        {
            "id": 1,
            "status": "待比较",
            "pending": True,
            "abnormal": False,
            "选区编码": "RS-E1-MD-001",
            "选区名称": "E1 mobile/desktop 差异编制选区",
            "实验编码": "E1",
            "切片维度": "端类型",
            "人群窗口": "2026-W47",
            "切片id": 101,
            "人群代号": "mobile",
            "切片值": "mobile",
            "选择时批次": "SB-E1-END-MOB",
            "选择时版本": 1,
            "选择时差异": None,
            "登记状态": "待比较",
            "实际采用批次": "",
            "资格状态": "待领取",
        },
        {
            "id": 2,
            "status": "待比较",
            "pending": True,
            "abnormal": False,
            "选区编码": "RS-E1-MD-001",
            "选区名称": "E1 mobile/desktop 差异编制选区",
            "实验编码": "E1",
            "切片维度": "端类型",
            "人群窗口": "2026-W47",
            "切片id": 102,
            "人群代号": "desktop",
            "切片值": "desktop",
            "选择时批次": "SB-E1-END-DESK",
            "选择时版本": 1,
            "选择时差异": None,
            "登记状态": "待比较",
            "实际采用批次": "",
            "资格状态": "待领取",
        },
    ]

    rows["report_gen"] = [
        {
            "id": 101,
            "status": "排队中",
            "pending": True,
            "abnormal": False,
            "报告编码": "RPT-E1-DRILL",
            "实验编码": "E1",
            "报告模板": "切片下钻模板",
            "数据窗口": "2026-W47",
            "生成状态": "排队中",
            "报告选区": "RS-E1-MD-001",
        },
    ]

    # 用户级样本明细：报告样本明细可回查到具体切片批次
    sample_specs = [
        ("SB-E1-END-MOB", "E1", "mobile", [
            ("U10001", "实验组", 1), ("U10002", "实验组", 0),
            ("U10003", "实验组", 1), ("U10004", "实验组", 0),
        ]),
        ("SB-E1-END-DESK", "E1", "desktop", [
            ("U20001", "对照组", 0), ("U20002", "对照组", 1),
            ("U20003", "实验组", 1), ("U20004", "实验组", 1),
        ]),
        ("SB-E2-END-MOB", "E2", "mobile", [
            ("U90001", "对照组", 1), ("U90002", "实验组", 0),
        ]),
    ]
    samples: list[dict[str, Any]] = []
    sid = 1
    for batch, exp, val, users in sample_specs:
        for user, group, metric in users:
            samples.append({
                "id": sid,
                "status": "已入库",
                "pending": False,
                "abnormal": False,
                "切片批次": batch,
                "实验编码": exp,
                "切片值": val,
                "用户标识": user,
                "分组名称": group,
                "指标值": metric,
            })
            sid += 1
    rows["slice_sample"] = samples

    rows["report_citation"] = []
    return rows


def augment_seed(seed_rows: dict[str, list[dict[str, Any]]]) -> None:
    """把剧本场景行合并进通用 SEED_ROWS（同 id 时以场景行为准）。"""
    for module, new_rows in build_scenario_rows().items():
        table = seed_rows.setdefault(module, [])
        existing_ids = {int(r.get("id", 0)) for r in table}
        for row in new_rows:
            if int(row.get("id", 0)) in existing_ids:
                for idx, old in enumerate(table):
                    if int(old.get("id", 0)) == int(row["id"]):
                        table[idx] = row
                        break
            else:
                table.append(row)

# -*- coding: utf-8 -*-
"""T1-3: data/fang_source.json と採用格子から data/fang.json を生成する。

- 入力: data/fang_source.json（T1-1 の坊一覧。手編集可）
- 出力: data/fang.json（自動生成。手編集禁止）
- 座標: 朱雀門を原点 (0,0)、x 東、y 南、単位メートル。
- 格子の採用根拠は README.md「Phase 1 採用寸法と根拠」を参照。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "fang_source.json"
OUT = ROOT / "data" / "fang.json"

STEP_M = 1.47          # 1歩 = 1.47m（唐大尺 0.294m × 5尺）
LI_STEPS = 300         # 1里 = 300歩
OUTER_X = (-4860.5, 4860.5)
OUTER_Y = (-3330.7, 5321.0)

# 列（朱雀街に近い順に 1〜5）。西側は東側の鏡像。
COLUMNS = {
    "east": {
        1: (77.5, 639.5),
        2: (696.75, 1396.75),
        3: (1454.0, 2476.0),
        4: (2533.25, 3658.25),
        5: (3715.5, 4830.5),
    },
    "west": {
        1: (-639.5, -77.5),
        2: (-1396.75, -696.75),
        3: (-2476.0, -1454.0),
        4: (-3658.25, -2533.25),
        5: (-4830.5, -3715.5),
    },
}
COL_WIDTHS = [562.0, 700.0, 1022.0, 1125.0, 1115.0]
COL_GAP = 57.25
ZHUQUE_HALF = 77.5
OUTER_MARGIN = 30.0

# 行（北から南へ 1〜13）。行1〜4は列3〜5のみ、行5〜13は全列。
ROWS = {
    1: (-3300.7, -2492.2),
    2: (-2430.3, -1621.8),
    3: (-1559.9, -899.9),
    4: (-838.0, 0.0),
    5: (69.05, 583.55),
    6: (652.6, 1167.1),
    7: (1236.15, 1750.65),
    8: (1819.7, 2334.2),
    9: (2403.25, 2917.75),
    10: (2986.8, 3501.3),
    11: (3570.35, 4084.85),
    12: (4153.9, 4668.4),
    13: (4737.45, 5251.95),
}
ROW_HEIGHTS = {
    "1": 808.5, "2": 808.5, "3": 660.0, "4": 838.0,
    "5": 514.5, "6": 514.5, "7": 514.5, "8": 514.5, "9": 514.5,
    "10": 514.5, "11": 514.5, "12": 514.5, "13": 514.5,
}
NORTH_GAP = 61.9
SOUTH_GAP = 69.05
DANFENG_WIDTH = 176.0
# 丹鳳門街（東西幅176m）で東西に二分される東第三街 行1・2 の x 範囲。
DANFENG_SPLIT_X = {
    "west": (1454.0, 1877.0),
    "east": (2053.0, 2476.0),
}


def rect(x1: float, y1: float, x2: float, y2: float) -> dict:
    return {
        "x": round(x1, 3),
        "y": round(y1, 3),
        "w": round(x2 - x1, 3),
        "h": round(y2 - y1, 3),
    }


def fang_rect(side: str, street: int, row: int, part: str | None) -> dict:
    y1, y2 = ROWS[row]
    if part:
        if not (side == "east" and street == 3 and row in (1, 2) and part in ("west", "east")):
            raise ValueError(f"part は東第三街 行1・2 のみ: {side=} {street=} {row=} {part=}")
        x1, x2 = DANFENG_SPLIT_X[part]
    else:
        x1, x2 = COLUMNS[side][street]
    return rect(x1, y1, x2, y2)


def pct(src: float, adopted: float) -> float:
    return round((adopted - src) / src * 100.0, 2)


def comparison(
    cid: str, item: str, vol: int, line: int, source_text: str,
    source_steps: float | None, source_m: float, adopted_m: float, note: str,
) -> dict:
    return {
        "id": cid,
        "item": item,
        "vol": vol,
        "line": line,
        "source_text": source_text,
        "source_steps": source_steps,
        "source_m": round(source_m, 2),
        "adopted_m": round(adopted_m, 2),
        "difference_m": round(adopted_m - source_m, 2),
        "difference_percent": pct(source_m, adopted_m),
        "note": note,
    }


def build_source_comparison() -> list[dict]:
    rows = []
    add = rows.append

    # 外郭・皇城・宮城
    add(comparison("C1", "外郭 東西", 7, 44, "東西一十八里一百一十五歩", 5515, 5515 * STEP_M, 9721.0,
                   "考古実測の通説値 9,721m を採用。原文の里歩換算より約1.6km大きい。"))
    add(comparison("C2", "外郭 南北", 7, 44, "南北一十五里一百七十五歩", 4675, 4675 * STEP_M, 8651.7,
                   "考古実測の通説値 8,651.7m を採用（明德門〜玄武門偏東）。原文換算より約1.8km大きい。"))
    add(comparison("C3", "皇城 東西", 7, 6, "東西五里一百一十五歩", 1615, 1615 * STEP_M, 2820.0,
                   "考古実測 2,820.3m を 2,820m として採用。"))
    add(comparison("C4", "皇城 南北", 7, 6, "南北三里一百四十歩", 1040, 1040 * STEP_M, 1843.6,
                   "考古実測 1,843.6m を採用。宮城・皇城間の東西横街は皇城矩形の北端に含める。"))
    add(comparison("C5", "宮城 東西", 6, 9, "宫城東西四里", 1200, 1200 * STEP_M, 2820.0,
                   "考古実測 2,820.3m を皇城と同幅 2,820m として採用。"))
    add(comparison("C6", "宮城 南北", 6, 9, "南北二里二百七十歩", 870, 870 * STEP_M, 1487.1,
                   "考古実測 1,492.1〜1,496.1m のうち、外郭北辺 -3,330.7m と皇城北辺 -1,843.6m に合わせて 1,487.1m に5m調整。"))

    # 街路
    add(comparison("C7", "朱雀門街 幅", 7, 50, "朱雀門街，東西廣百歩", 100, 100 * STEP_M, 155.0,
                   "格子では朱雀大街の総幅を 77.5m×2＝155m とした（両側の列1の内縁まで）。"))
    add(comparison("C8", "朱雀門→明德門 南北", 7, 50, "自朱雀門至明徳門九里一百七十五歩", 2875, 2875 * STEP_M, 5321.0,
                   "朱雀門南牆〜明德門外牆の考古実測 5,321m を採用（外郭南辺 y=5,321m）。"))
    add(comparison("C19", "丹鳳門街 幅", 6, 103, "當中開街，廣一百二十歩", 120, 120 * STEP_M, DANFENG_WIDTH,
                   "ほぼ一致。東第三街 行1・2 を 423m＋176m＋423m に二分。"))

    # 坊の東西
    add(comparison("C9", "朱雀街東第一坊 東西（列1）", 7, 51, "朱雀街東第一坊東西三百五十歩", 350, 350 * STEP_M, 562.0,
                   "考古実測（安仁・開化坊 約562m）を採用。街西も同幅。"))
    add(comparison("C10", "朱雀街東第二坊 東西（列2）", 7, 51, "第二坊東西四百五十歩", 450, 450 * STEP_M, 700.0,
                   "考古実測（約700m）を採用。街西も同幅。"))
    add(comparison("C11", "次東第一坊 東西（列3）", 7, 51, "次東三坊東西各六百五十歩", 650, 650 * STEP_M, 1022.0,
                   "考古実測 1,020〜1,022m（崇仁坊 1,022m）を採用。"))
    add(comparison("C12", "次東第二坊 東西（列4）", 7, 51, "次東三坊東西各六百五十歩", 650, 650 * STEP_M, 1125.0,
                   "考古実測 1,020〜1,125m の外側寄り値 1,125m を採用。"))
    add(comparison("C13", "次東第三坊 東西（列5）", 7, 51, "次東三坊東西各六百五十歩", 650, 650 * STEP_M, 1115.0,
                   "考古実測 1,115m（居德坊）を採用。"))

    # 坊の南北
    add(comparison("C14", "皇城之南九坊 南北（行5〜13）", 7, 51, "皇城之南九坊南北各二百五十歩", 250, 250 * STEP_M, 514.5,
                   "四庫本原文は250歩（367.5m）だが、三礼図所引の通説値350歩＝514.5mは考古実測500〜590mと整合するため514.5mを採用。"))
    add(comparison("C15", "皇城左右 從南第一坊 南北（行4）", 7, 51, "皇城左右四坊從南第一、第二坊南北各五百五十歩", 550, 550 * STEP_M, 838.0,
                   "考古実測（崇仁坊 南北838m）を採用。"))
    add(comparison("C16", "皇城左右 從南第二坊 南北（行3）", 7, 51, "皇城左右四坊從南第一、第二坊南北各五百五十歩", 550, 550 * STEP_M, 660.0,
                   "考古実測 660〜838m のうち660mを採用。"))
    add(comparison("C17", "皇城左右 從南第三坊 南北（行2）", 7, 51, "第三坊、第四坊南北各四百歩", 400, 400 * STEP_M, 808.5,
                   "考古実測 660〜838mに合わせ、行1・2を808.5mずつとした。"))
    add(comparison("C18", "皇城左右 從南第四坊 南北（行1）", 7, 51, "第三坊、第四坊南北各四百歩", 400, 400 * STEP_M, 808.5,
                   "考古実測 660〜838mに合わせ、行1・2を808.5mずつとした。"))

    # 市場・宮殿
    add(comparison("C20", "東市 東西", 8, 106, "東西南北各六百歩", 600, 600 * STEP_M, 927.0,
                   "考古実測 約927m を採用。西市も同寸法とした。"))
    add(comparison("C21", "東市 南北", 8, 106, "東西南北各六百歩", 600, 600 * STEP_M, 1025.0,
                   "考古実測 約1,025m を採用。東市は行5・6の二坊地、西市も同様。"))
    add(comparison("C22", "大明宮 南北", 6, 100, "南北五里", 1500, 1500 * STEP_M, 2500.0,
                   "考古実測 約2,500m を採用。南辺は外郭北辺の東側区間に接する。"))
    add(comparison("C23", "大明宮 東西", 6, 100, "東西三里", 900, 900 * STEP_M, 1674.0,
                   "南辺（外郭北辺の東側区間）1,674m を矩形の幅とした。実際は南広北狭の梯形。"))
    return sorted(rows, key=lambda r: int(r["id"][1:]))


def main() -> int:
    src = json.loads(SOURCE.read_text(encoding="utf-8"))
    fangs = []
    for f in src["fangs"]:
        r = dict(f)
        rect_obj = fang_rect(f["side"], f["street"], f["row"], f.get("part"))
        # 出力順: 既存フィールドの後ろに rect を置く
        r["rect"] = rect_obj
        fangs.append(r)

    east = [f for f in fangs if f["side"] == "east"]
    west = [f for f in fangs if f["side"] == "west"]
    counts = {
        "total": len(fangs),
        "east": len(east),
        "west": len(west),
        "east_by_street": [len([f for f in east if f["street"] == s]) for s in range(1, 6)],
        "west_by_street": [len([f for f in west if f["street"] == s]) for s in range(1, 6)],
    }

    out = {
        "_generated": "scripts/generate_fang.py により data/fang_source.json と採用格子から自動生成。手編集禁止。",
        "_note": "T1-3 坊矩形データ。座標は朱雀門を原点とする城内ローカル座標（メートル、x東・y南）。格子の採用根拠は README.md「Phase 1 採用寸法と根拠」、原文寸法との差は source_comparison を参照。",
        "schema_version": "1.0",
        "generated_at": "2026-12-29",
        "coordinate_definition": src["coordinate_definition"],
        "counts": counts,
        "grid": {
            "step_m": STEP_M,
            "li_steps": LI_STEPS,
            "outer_rect": {"x": OUTER_X[0], "y": OUTER_Y[0], "w": round(OUTER_X[1] - OUTER_X[0], 3), "h": round(OUTER_Y[1] - OUTER_Y[0], 3)},
            "zhuque_street_half_width_m": ZHUQUE_HALF,
            "column_widths_m_nearest_to_outer": COL_WIDTHS,
            "column_gap_m": COL_GAP,
            "outer_margin_m": OUTER_MARGIN,
            "columns": {side: {str(k): {"x1": v[0], "x2": v[1], "w": round(v[1] - v[0], 3)} for k, v in cols.items()} for side, cols in COLUMNS.items()},
            "row_heights_m": ROW_HEIGHTS,
            "rows": {str(k): {"y1": v[0], "y2": v[1], "h": round(v[1] - v[0], 3)} for k, v in ROWS.items()},
            "north_band": {
                "top_margin_m": OUTER_MARGIN,
                "internal_gap_m": NORTH_GAP,
                "note": "行1〜4は列3〜5のみ。北端余白30m＋行1(808.5)＋間61.9＋行2(808.5)＋間61.9＋行3(660)＋間61.9＋行4(838)＝3,330.7m。",
            },
            "south_band": {
                "gap_m": SOUTH_GAP,
                "note": "行5〜13は全列。y=0の南側 69.05m の街路帯＋各行514.5m＋行間69.05m×8＋南端余白69.05m＝5,321.0m（10区間×69.05＋9×514.5）。",
            },
            "danfengmen_street": {
                "width_m": DANFENG_WIDTH,
                "split_x": {k: {"x1": v[0], "x2": v[1]} for k, v in DANFENG_SPLIT_X.items()},
                "note": "東第三街 行1・2 の列3（幅1,022m）を、西半423m＋丹鳳門街176m＋東半423mに三分。",
            },
            "notes": [
                "列幅は朱雀街に近い順に 562・700・1,022・1,125・1,115m。列間街路は57.25m、朱雀大街は半幅77.5mずつ、外郭東・西辺の余白は30m。",
                "東西の列は x=0 を軸に鏡像配置。外郭は x∈[-4,860.5, +4,860.5]、y∈[-3,330.7, +5,321.0]。",
                "行1〜4は列3〜5のみ（皇城・宮城の東西）。行5〜13は全列（皇城以南の九坊）。第一街・第二街は行5〜13にのみ存在する。",
                "坊数に含めない区画: 東4街列4 行5・6（東市）、西4街列4 行5・6（西市）、東5街列5 行1（入苑）、同 行5（興慶宮）、同 行13（曲江）。興慶坊（行4）は坊として残し、興慶宮矩形と重畳させている。",
            ],
        },
        "source_comparison": build_source_comparison(),
        "unplaced_entries": src["unplaced_entries"],
        "anomaly_register": src["anomaly_register"],
        "fangs": fangs,
    }

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} : {len(fangs)} fangs (east {len(east)}, west {len(west)})")
    print("by street:", counts["east_by_street"], counts["west_by_street"])
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

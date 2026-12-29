#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""長安志 唐長安ミクロGIS 検証スクリプト（Phase 1 初版: T1-4／Phase 2 拡張: T2-1〜T2-4）

対象:
  data/fang.json   — 坊109・重なりなし・外郭内包・格子位置の過不足なし
  data/areas.json  — 区域10の基本構造・外郭内包（例外: 大明宮・芙蓉園）・区域相互の重なりなし
  data/fang_source.json との一致
  data/places.json — T2-1/T2-2 施設レコードの必須項目・原文照合・相対位置・区域/坊内包・件数整合・未配置
  UI/検索配線     — T2-3/T2-4 の必要ファイル・参照

使い方: python scripts/validate.py
終了コード: 0 = エラーなし / 1 = エラーあり
"""
from __future__ import annotations

import json
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FANG_JSON = ROOT / "data" / "fang.json"
FANG_SOURCE_JSON = ROOT / "data" / "fang_source.json"
AREAS_JSON = ROOT / "data" / "areas.json"
PLACES_JSON = ROOT / "data" / "places.json"
PLACES_SPECS_DIR = ROOT / "data" / "places_specs"
PLACES_GENERATOR = ROOT / "scripts" / "generate_places.py"
PLACES_SPEC_FILES = ["vol7.json", "vol8.json", "vol9.json", "vol10.json", "areas.json", "unplaced.json"]
SOURCE_DIR = ROOT.parent / "原文"
ALLOWED_KINDS = ["宮殿", "官署", "寺", "観", "邸宅", "市場", "祠廟", "池園", "門", "橋", "その他"]

EPS = 1e-6
EXPECTED_TOTAL = 109
EXPECTED_EAST = 54
EXPECTED_WEST = 55
EXPECTED_EAST_BY_STREET = [9, 9, 15, 11, 10]   # 東第一街〜第五街
EXPECTED_WEST_BY_STREET = [9, 9, 13, 11, 13]   # 西第一街〜第五街
EXPECTED_AREA_IDS = [
    "area-outer", "area-palace", "area-imperial", "area-daming", "area-xingqing",
    "area-east-market", "area-west-market", "area-ruyuan", "area-qujiang", "area-furong",
]
# 外郭の外に出る区域（設計上の例外）
OUTSIDE_OUTER_ALLOWED = {"area-daming", "area-furong"}

# 坊が存在しない格子位置（坊に含めない区画）
# (side, street, row, col): reason
NO_FANG_CELLS = {
    ("east", 4, 5, 4): "東市（行5・6）",
    ("east", 4, 6, 4): "東市（行5・6）",
    ("west", 4, 5, 4): "西市（行5・6）",
    ("west", 4, 6, 4): "西市（行5・6）",
    ("east", 5, 1, 5): "入苑（十王宅）",
    ("east", 5, 5, 5): "興慶宮",
    ("east", 5, 13, 5): "曲江",
}


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.checks: list[tuple[str, int, int]] = []  # (label, error_count_before, before_total)
        self._before = 0
        self._before_errors = 0

    def begin(self, label: str) -> None:
        self._label = label
        self._before_errors = len(self.errors)

    def end(self) -> None:
        n = len(self.errors) - self._before_errors
        self.checks.append((self._label, n, len(self.errors)))
        mark = "OK" if n == 0 else f"NG ({n})"
        print(f"[{mark}] {self._label}")

    def err(self, msg: str) -> None:
        self.errors.append(msg)
        if len(self.errors) - self._before_errors <= 20:
            print(f"    - {msg}")


def rects_overlap(a: dict, b: dict, eps: float = EPS) -> bool:
    ax2, ay2 = a["x"] + a["w"], a["y"] + a["h"]
    bx2, by2 = b["x"] + b["w"], b["y"] + b["h"]
    return (a["x"] < bx2 - eps and b["x"] < ax2 - eps
            and a["y"] < by2 - eps and b["y"] < ay2 - eps)


def rect_inside(inner: dict, outer: dict, eps: float = EPS) -> bool:
    return (inner["x"] >= outer["x"] - eps
            and inner["y"] >= outer["y"] - eps
            and inner["x"] + inner["w"] <= outer["x"] + outer["w"] + eps
            and inner["y"] + inner["h"] <= outer["y"] + outer["h"] + eps)


def polygon_bbox(poly: list[list[float]]) -> dict:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return {"x": min(xs), "y": min(ys), "w": max(xs) - min(xs), "h": max(ys) - min(ys)}


def valid_conf(rec: dict) -> bool:
    return rec.get("confidence") in ("高", "中", "低")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def expected_cells() -> set[tuple[str, int, int, int, str]]:
    """坊が存在すべき (side, street, row, col, part) の集合。"""
    cells: set[tuple[str, int, int, int, str]] = set()
    for side in ("east", "west"):
        for street in range(1, 6):
            rows = range(5, 14) if street in (1, 2) else range(1, 14)
            for row in rows:
                if (side, street, row, street) in NO_FANG_CELLS:
                    continue
                if side == "east" and street == 3 and row in (1, 2):
                    cells.add((side, street, row, street, "west"))
                    cells.add((side, street, row, street, "east"))
                else:
                    cells.add((side, street, row, street, ""))
    return cells


def check_fang(v: Validator, fang: dict, areas: dict) -> None:
    fangs = fang.get("fangs", [])
    v.begin("fang.json: 自動生成マーカー・必須フィールド・ID一意")
    if "自動生成" not in fang.get("_generated", "") or "手編集禁止" not in fang.get("_generated", ""):
        v.err("_generated に「自動生成」「手編集禁止」の注記がない")
    required = ("id", "name", "side", "street", "row", "col", "rect", "vol", "source_text", "confidence", "basis")
    seen: set[str] = set()
    for i, f in enumerate(fangs):
        label = f.get("id", f"fangs[{i}]")
        for key in required:
            if key not in f or f[key] in (None, ""):
                v.err(f"{label}: 必須フィールド {key} が欠落")
        if f.get("id") in seen:
            v.err(f"{label}: id が重複")
        seen.add(f.get("id"))
        if not valid_conf(f):
            v.err(f"{label}: confidence が 高/中/低 でない: {f.get('confidence')!r}")
        if not isinstance(f.get("vol"), int):
            v.err(f"{label}: vol が整数でない")
        rect = f.get("rect")
        if not isinstance(rect, dict) or not all(k in rect for k in ("x", "y", "w", "h")):
            v.err(f"{label}: rect が {x,y,w,h} でない")
        elif not (isinstance(rect["w"], (int, float)) and isinstance(rect["h"], (int, float)) and rect["w"] > 0 and rect["h"] > 0):
            v.err(f"{label}: rect の幅・高さが正でない: {rect}")
    v.end()

    v.begin("fang.json: 件数（東54・西55＝109、街別件数）")
    east = [f for f in fangs if f.get("side") == "east"]
    west = [f for f in fangs if f.get("side") == "west"]
    if len(fangs) != EXPECTED_TOTAL:
        v.err(f"坊総数 {len(fangs)} != 期待値 {EXPECTED_TOTAL}")
    if len(east) != EXPECTED_EAST:
        v.err(f"東側 {len(east)} != {EXPECTED_EAST}")
    if len(west) != EXPECTED_WEST:
        v.err(f"西側 {len(west)} != {EXPECTED_WEST}")
    e_by = [len([f for f in east if f.get("street") == s]) for s in range(1, 6)]
    w_by = [len([f for f in west if f.get("street") == s]) for s in range(1, 6)]
    if e_by != EXPECTED_EAST_BY_STREET:
        v.err(f"東の街別件数 {e_by} != {EXPECTED_EAST_BY_STREET}")
    if w_by != EXPECTED_WEST_BY_STREET:
        v.err(f"西の街別件数 {w_by} != {EXPECTED_WEST_BY_STREET}")
    counts = fang.get("counts", {})
    if (counts.get("total"), counts.get("east"), counts.get("west")) != (EXPECTED_TOTAL, EXPECTED_EAST, EXPECTED_WEST):
        v.err(f"counts メタデータが実数と不一致: {counts}")
    if counts.get("east_by_street") != EXPECTED_EAST_BY_STREET or counts.get("west_by_street") != EXPECTED_WEST_BY_STREET:
        v.err(f"counts の街別メタデータが期待値と不一致: {counts}")
    v.end()

    v.begin("fang.json: 格子位置の過不足・重複・part・street=col")
    actual: list[tuple[str, int, int, int, str]] = []
    for f in fangs:
        side, street, row, col, part = f.get("side"), f.get("street"), f.get("row"), f.get("col"), f.get("part", "")
        if side not in ("east", "west"):
            v.err(f"{f.get('id')}: side が不正: {side!r}")
            continue
        if street != col:
            v.err(f"{f.get('id')}: street {street} != col {col}")
        if not (1 <= street <= 5 and 1 <= row <= 13):
            v.err(f"{f.get('id')}: street/row が範囲外: street={street} row={row}")
        actual.append((side, street, row, col, part))
    exp = expected_cells()
    act_set = set(actual)
    if len(actual) != len(act_set):
        dup = [c for c in act_set if actual.count(c) > 1]
        v.err(f"同じ格子位置に複数の坊: {dup}")
    missing = sorted(exp - act_set)
    extra = sorted(act_set - exp)
    if missing:
        v.err(f"坊があるべき格子位置が欠落: {missing[:10]}{' …' if len(missing) > 10 else ''}")
    if extra:
        v.err(f"坊を置かない格子位置に坊がある: {extra[:10]}{' …' if len(extra) > 10 else ''}")
    # part は東第三街 行1・2 のみ
    for f in fangs:
        if f.get("part") and not (f.get("side") == "east" and f.get("street") == 3 and f.get("row") in (1, 2)):
            v.err(f"{f.get('id')}: part が許可された位置以外にある")
    # 行1〜4は列3〜5のみ
    for f in fangs:
        if f.get("row", 99) <= 4 and f.get("col") not in (3, 4, 5):
            v.err(f"{f.get('id')}: 行1〜4に列1・2の坊がある")
    v.end()

    v.begin("fang.json: 坊どうしの重なりなし（全ペア）")
    for a, b in combinations(fangs, 2):
        if isinstance(a.get("rect"), dict) and isinstance(b.get("rect"), dict) and rects_overlap(a["rect"], b["rect"]):
            v.err(f"重なり: {a.get('id')} {a.get('name')} と {b.get('id')} {b.get('name')}")
    v.end()

    v.begin("fang.json: 全坊が外郭矩形の内側")
    outer_area = next((a for a in areas.get("areas", []) if a.get("id") == "area-outer"), None)
    if outer_area is None or "rect" not in outer_area:
        v.err("areas.json に area-outer の rect がない")
    else:
        outer = outer_area["rect"]
        for f in fangs:
            if isinstance(f.get("rect"), dict) and not rect_inside(f["rect"], outer):
                v.err(f"外郭外: {f.get('id')} {f.get('name')} {f['rect']}")
    v.end()

    v.begin("fang.json: 行1〜4の列3〜5と外郭の隙間・行間など格子の基本整合")
    # 行1〜4の北端は外郭北辺+30m、行4南端は y=0、行5〜13の南端は外郭南辺-69.05m
    by_id = {f.get("id"): f for f in fangs}
    expected_edges = {
        "fang-019": (1454.0, -3300.7, 423.0, 808.5),   # 光宅坊（西半）
        "fang-020": (2053.0, -3300.7, 423.0, 808.5),   # 翊善坊（東半）
        "fang-034": (2533.25, -3300.7, 1125.0, 808.5), # 長樂坊 行1
        "fang-001": (77.5, 69.05, 562.0, 514.5),       # 興道坊 行5列1
        "fang-009": (77.5, 4737.45, 562.0, 514.5),     # 安義坊 行13列1
        "fang-109": (-4830.5, 4737.45, 1115.0, 514.5), # 永陽坊 行13列5
    }
    for fid, (x, y, w, h) in expected_edges.items():
        r = by_id.get(fid, {}).get("rect")
        if not r or any(abs(r[k] - val) > 1e-6 for k, val in zip(("x", "y", "w", "h"), (x, y, w, h))):
            v.err(f"{fid}: 代表矩形が採用格子と不一致 {r}")
    # 丹鳳門街の幅（光宅坊の東辺と翊善坊の西辺の間）が176m
    if "fang-019" in by_id and "fang-020" in by_id:
        gap = by_id["fang-020"]["rect"]["x"] - (by_id["fang-019"]["rect"]["x"] + by_id["fang-019"]["rect"]["w"])
        if abs(gap - 176.0) > 1e-6:
            v.err(f"丹鳳門街の間隔 {gap} != 176.0")
    v.end()

    v.begin("fang_source.json と fang.json の対応（ID・名称・配置）")
    source_path = FANG_SOURCE_JSON
    if not source_path.exists():
        v.err("data/fang_source.json がない")
    else:
        src = load_json(source_path)
        sf = src.get("fangs", [])
        if [f.get("id") for f in sf] != [f.get("id") for f in fangs]:
            v.err("fang_source.json と fang.json の ID 順・集合が不一致")
        s_by = {f["id"]: f for f in sf}
        for f in fangs:
            s = s_by.get(f.get("id"))
            if not s:
                continue
            for key in ("name", "side", "street", "row", "col", "vol", "source_text", "confidence", "basis"):
                if f.get(key) != s.get(key):
                    v.err(f"{f.get('id')}: {key} が fang_source.json と不一致")
            if f.get("part", "") != s.get("part", ""):
                v.err(f"{f.get('id')}: part が fang_source.json と不一致")
        if len(sf) != len(fangs):
            v.err(f"fang_source.json の坊数 {len(sf)} != {len(fangs)}")
    v.end()


def check_areas(v: Validator, areas_doc: dict) -> None:
    areas = areas_doc.get("areas", [])
    v.begin("areas.json: 区域10・ID・必須フィールド・形状")
    ids = [a.get("id") for a in areas]
    if ids != EXPECTED_AREA_IDS:
        v.err(f"区域ID/順序が期待値と不一致: {ids}")
    if len(set(ids)) != len(ids):
        v.err("区域IDが重複")
    for a in areas:
        label = a.get("id", "?")
        for key in ("name", "kind", "vol", "source_text", "confidence", "basis"):
            if key not in a or a[key] in (None, ""):
                v.err(f"{label}: 必須フィールド {key} が欠落")
        if not valid_conf(a):
            v.err(f"{label}: confidence が不正: {a.get('confidence')!r}")
        has_rect = isinstance(a.get("rect"), dict) and all(k in a["rect"] for k in ("x", "y", "w", "h"))
        has_poly = isinstance(a.get("polygon"), list) and len(a["polygon"]) >= 3 and all(isinstance(p, list) and len(p) == 2 for p in a["polygon"])
        if not (has_rect or has_poly):
            v.err(f"{label}: rect も polygon も有効でない")
        if has_rect and not (a["rect"]["w"] > 0 and a["rect"]["h"] > 0):
            v.err(f"{label}: rect の幅・高さが正でない")
    if not any("polygon" in a for a in areas):
        v.err("ポリゴン形式の区域がない（芙蓉園は polygon のはず）")
    outer = next((a for a in areas if a.get("id") == "area-outer"), None)
    if outer and outer.get("rect"):
        cs = areas_doc.get("coordinate_system", {})
        r = outer["rect"]
        if abs(r["w"] - cs.get("outer_width_m", -1)) > 1e-6 or abs(r["h"] - cs.get("outer_height_m", -1)) > 1e-6:
            v.err("外郭 rect と coordinate_system の outer_width/height が不一致")
        if abs(r["x"] + r["w"] / 2) > 1e-6:
            v.err("外郭 rect の中心が x=0 でない")
    v.end()

    v.begin("areas.json: 外郭内包（大明宮・芙蓉園は設計上の例外）と例外の位置")
    if outer and outer.get("rect"):
        o = outer["rect"]
        for a in areas:
            if a.get("id") == "area-outer" or "rect" not in a:
                continue
            inside = rect_inside(a["rect"], o)
            if a["id"] in OUTSIDE_OUTER_ALLOWED:
                if inside:
                    v.err(f"{a['id']}: 外郭外を想定した区域が外郭内に収まっている")
            elif not inside:
                v.err(f"{a['id']} {a.get('name')}: 外郭矩形の外にある {a['rect']}")
        # 芙蓉園 bbox は南辺または東辺で外郭の外に出る
        furong = next((a for a in areas if a["id"] == "area-furong"), None)
        if furong and "polygon" in furong:
            bb = furong.get("bbox") or polygon_bbox(furong["polygon"])
            if not (bb["x"] < o["x"] + o["w"] and bb["y"] + bb["h"] > o["y"] + o["h"] and bb["x"] + bb["w"] > o["x"] + o["w"]):
                v.err("芙蓉園が外郭の南東外に張り出していない")
        daming = next((a for a in areas if a["id"] == "area-daming"), None)
        if daming and "rect" in daming:
            r = daming["rect"]
            if abs(r["y"] + r["h"] - o["y"]) > 1e-6:
                v.err("大明宮の南辺が外郭北辺に接していない")
    v.end()

    v.begin("areas.json: 外郭以外の区域どうしの重なりなし")
    non_outer = [a for a in areas if a.get("id") != "area-outer" and "rect" in a]
    for a, b in combinations(non_outer, 2):
        if rects_overlap(a["rect"], b["rect"]):
            v.err(f"区域の重なり: {a['id']} と {b['id']}")
    v.end()


def check_fang_area(v: Validator, fang: dict, areas_doc: dict) -> None:
    v.begin("坊と区域の重なり: 許容は 興慶坊（fang-047）×興慶宮 のみ")
    fangs = fang.get("fangs", [])
    areas = [a for a in areas_doc.get("areas", []) if a.get("id") != "area-outer" and "rect" in a]
    pairs = []
    for f in fangs:
        if not isinstance(f.get("rect"), dict):
            continue
        for a in areas:
            if rects_overlap(f["rect"], a["rect"]):
                pairs.append((f.get("id"), a.get("id")))
    expected = {("fang-047", "area-xingqing")}
    if set(pairs) != expected:
        missing = expected - set(pairs)
        extra = set(pairs) - expected
        if missing:
            v.err(f"許容した重なりがない: {sorted(missing)}")
        for fid, aid in sorted(extra):
            v.err(f"想定外の坊×区域の重なり: {fid} × {aid}")
    v.end()


def point_in_rect(px: float, py: float, rect: dict, eps: float = EPS) -> bool:
    return (rect["x"] - eps <= px <= rect["x"] + rect["w"] + eps
            and rect["y"] - eps <= py <= rect["y"] + rect["h"] + eps)


def is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def source_lines_for(sources: dict, vol: int) -> list[str] | None:
    if vol in sources:
        return sources[vol]
    path = SOURCE_DIR / f"巻{vol}.txt"
    if not path.exists():
        sources[vol] = None
    else:
        sources[vol] = path.read_text(encoding="utf-8").splitlines()
    return sources[vol]


def recompute_places_counts(places: list[dict], areas_doc: dict) -> dict:
    def count(pred):
        return sum(1 for p in places if pred(p))
    by_kind = {k: count(lambda p, k=k: p.get("kind") == k) for k in ALLOWED_KINDS
               if count(lambda p, k=k: p.get("kind") == k)}
    by_vol = {}
    for vol in sorted({p.get("vol") for p in places if isinstance(p.get("vol"), int)}):
        arr = [p for p in places if p.get("vol") == vol]
        by_vol[str(vol)] = {
            "total": len(arr),
            "fang": sum(1 for p in arr if p.get("fang_id")),
            "area": sum(1 for p in arr if p.get("area")),
            "confidence": {c: sum(1 for p in arr if p.get("confidence") == c) for c in ("高", "中", "低")},
            "kind": {k: sum(1 for p in arr if p.get("kind") == k) for k in ALLOWED_KINDS
                     if any(p.get("kind") == k for p in arr)},
        }
    by_area = {}
    for a in areas_doc.get("areas", []):
        aid = a.get("id")
        n = sum(1 for p in places if p.get("area") == aid)
        if n:
            by_area[aid] = n
    return {
        "total": len(places),
        "fang_places": count(lambda p: bool(p.get("fang_id"))),
        "area_places": count(lambda p: bool(p.get("area"))),
        "by_kind": by_kind,
        "by_confidence": {c: count(lambda p, c=c: p.get("confidence") == c) for c in ("高", "中", "低")},
        "by_vol": by_vol,
        "by_area": by_area,
    }


def check_places(v: Validator, doc: dict, fang: dict, areas_doc: dict) -> None:
    places = doc.get("places")
    unplaced = doc.get("unplaced_entries")
    if not isinstance(places, list):
        v.err("places が配列でない")
        places = []
    if not isinstance(unplaced, list):
        v.err("unplaced_entries が配列でない")
        unplaced = []
    fang_by_id = {f.get("id"): f for f in fang.get("fangs", [])}
    area_by_id = {a.get("id"): a for a in areas_doc.get("areas", [])}
    sources: dict = {}

    v.begin("places.json: 生成スクリプト・抽出仕様・自動生成マーカー・スキーマ・選択基準")
    if not PLACES_GENERATOR.exists():
        v.err(f"生成スクリプトがない: {PLACES_GENERATOR.relative_to(ROOT)}")
    for spec_name in PLACES_SPEC_FILES:
        if not (PLACES_SPECS_DIR / spec_name).exists():
            v.err(f"抽出仕様がない: data/places_specs/{spec_name}")
    gen = doc.get("_generated", "")
    if "自動生成" not in gen or "手編集禁止" not in gen:
        v.err("_generated に「自動生成」「手編集禁止」の注記がない")
    if "scripts/generate_places.py" not in gen:
        v.err("_generated に生成スクリプト scripts/generate_places.py の記載がない")
    if doc.get("kind_values") != ALLOWED_KINDS:
        v.err(f"kind_values が期待値と不一致: {doc.get('kind_values')!r}")
    if doc.get("schema_version") != "1.0":
        v.err(f"schema_version が 1.0 でない: {doc.get('schema_version')!r}")
    if not doc.get("coordinate_definition"):
        v.err("coordinate_definition が空")
    crit = doc.get("selection_criteria")
    if not isinstance(crit, list) or len(crit) < 3 or not all(isinstance(s, str) and s.strip() for s in crit):
        v.err("selection_criteria が十分に記述されていない")
    v.end()

    v.begin("places.json: レコード必須項目・ID・種別・確度・rx/ry・並び順")
    seen: set[str] = set()
    prev_key = None
    for i, p in enumerate(places):
        pid = p.get("id", f"places[{i}]")
        for key in ("id", "name", "kind", "vol", "line", "source_text", "rx", "ry", "confidence", "basis"):
            if key not in p or p[key] in (None, ""):
                v.err(f"{pid}: 必須フィールド {key} が欠落")
        if "fang_id" not in p or "area" not in p:
            v.err(f"{pid}: fang_id / area フィールドの両方が存在しない")
        if "pos_in_fang" not in p or "pos_in_area" not in p:
            v.err(f"{pid}: pos_in_fang / pos_in_area フィールドの両方が存在しない")
        if pid in seen:
            v.err(f"{pid}: id が重複")
        seen.add(pid)
        if pid != f"place-{i + 1:04d}":
            v.err(f"{pid}: id が連番（place-{i + 1:04d}）でない")
        if p.get("name") and not str(p["name"]).strip():
            v.err(f"{pid}: name が空")
        if p.get("kind") not in ALLOWED_KINDS:
            v.err(f"{pid}: kind が不正: {p.get('kind')!r}")
        if not valid_conf(p):
            v.err(f"{pid}: confidence が 高/中/低 でない: {p.get('confidence')!r}")
        if not isinstance(p.get("vol"), int) or not (1 <= p["vol"] <= 20):
            v.err(f"{pid}: vol が 1〜20 の整数でない: {p.get('vol')!r}")
        if not isinstance(p.get("line"), int) or p["line"] < 1:
            v.err(f"{pid}: line が正の整数でない: {p.get('line')!r}")
        for axis in ("rx", "ry"):
            val = p.get(axis)
            if not is_number(val) or not (0 <= val <= 1):
                v.err(f"{pid}: {axis} が 0〜1 の数値でない: {val!r}")
        if p.get("basis") is not None and (not isinstance(p.get("basis"), str) or not p["basis"].strip()):
            v.err(f"{pid}: basis が空")
        if isinstance(p.get("vol"), int) and isinstance(p.get("line"), int):
            key = (p["vol"], p["line"])
            if prev_key is not None and key < prev_key:
                v.err(f"{pid}: (vol,line) の昇順で並んでいない: {key} < {prev_key}")
            prev_key = key
        has_fang = p.get("fang_id") not in (None, "")
        has_area = p.get("area") not in (None, "")
        if has_fang == has_area:
            v.err(f"{pid}: fang_id と area はどちらか一方のみ必須")
        if has_fang:
            if p.get("area") is not None:
                v.err(f"{pid}: 坊内施設の area が null でない: {p.get('area')!r}")
            if not isinstance(p.get("pos_in_fang"), str) or p.get("pos_in_fang") == "":
                v.err(f"{pid}: 坊内施設の pos_in_fang が空でない文字列でない")
            if p.get("pos_in_area") is not None:
                v.err(f"{pid}: 坊内施設の pos_in_area が null でない")
            if p.get("pos_in_fang") == "記載なし" and p.get("confidence") != "低":
                v.err(f"{pid}: 位置表現なし（記載なし）の坊内施設は confidence=低 でなければならない")
        if has_area:
            if p.get("fang_id") is not None:
                v.err(f"{pid}: 区域施設の fang_id が null でない: {p.get('fang_id')!r}")
            if not isinstance(p.get("pos_in_area"), str) or p.get("pos_in_area") == "":
                v.err(f"{pid}: 区域施設の pos_in_area が空でない文字列でない")
            if p.get("pos_in_fang") is not None:
                v.err(f"{pid}: 区域施設の pos_in_fang が null でない")
            if p.get("pos_in_area") == "記載なし" and p.get("confidence") != "低":
                v.err(f"{pid}: 位置表現なし（記載なし）の区域施設は confidence=低 でなければならない")
    v.end()

    v.begin("places.json: source_text が原文の該当行に存在（原文照合）")
    for p in places:
        pid = p.get("id", "?")
        vol, line = p.get("vol"), p.get("line")
        src = p.get("source_text")
        if not isinstance(vol, int) or not isinstance(line, int) or not isinstance(src, str):
            continue
        lines = source_lines_for(sources, vol)
        if lines is None:
            v.err(f"{pid}: 原文/巻{vol}.txt が読めない")
            continue
        if not (1 <= line <= len(lines)):
            v.err(f"{pid}: 巻{vol} line{line} が原文行数 {len(lines)} の範囲外")
            continue
        if src not in lines[line - 1]:
            v.err(f"{pid}: source_text が原文 巻{vol} line{line} の部分文字列でない: {src!r}")
    v.end()

    v.begin("places.json: fang_id / area 参照と絶対座標の矩形内包")
    for p in places:
        pid = p.get("id", "?")
        rx, ry = p.get("rx"), p.get("ry")
        if not (is_number(rx) and is_number(ry)):
            continue
        if not (0 <= rx <= 1 and 0 <= ry <= 1):
            continue
        rect = None
        if p.get("fang_id") not in (None, ""):
            f = fang_by_id.get(p.get("fang_id"))
            if not f or not isinstance(f.get("rect"), dict):
                v.err(f"{pid}: fang_id が fang.json に存在しない/矩形なし: {p.get('fang_id')!r}")
                continue
            rect = f["rect"]
        elif p.get("area") not in (None, ""):
            a = area_by_id.get(p.get("area"))
            if not a or not isinstance(a.get("rect"), dict):
                v.err(f"{pid}: area が areas.json に存在しない/矩形なし: {p.get('area')!r}")
                continue
            rect = a["rect"]
        if rect is not None:
            ax = rect["x"] + rx * rect["w"]
            ay = rect["y"] + ry * rect["h"]
            if not point_in_rect(ax, ay, rect):
                v.err(f"{pid}: 絶対座標 ({ax:.3f}, {ay:.3f}) が矩形外")
    v.end()

    v.begin("places.json: 未配置エントリの必須項目・種別・確度・ID・原文照合")
    seen_u: set[str] = set()
    for i, u in enumerate(unplaced):
        uid = u.get("id", f"unplaced_entries[{i}]")
        for key in ("id", "name", "kind", "vol", "line", "source_text", "status", "confidence", "basis"):
            if key not in u or u[key] in (None, ""):
                v.err(f"{uid}: 必須フィールド {key} が欠落")
        if uid in seen_u:
            v.err(f"{uid}: id が重複")
        seen_u.add(uid)
        if uid in seen:
            v.err(f"{uid}: places の id と重複")
        if uid != f"unplaced-{i + 1:04d}":
            v.err(f"{uid}: id が連番（unplaced-{i + 1:04d}）でない")
        if u.get("kind") not in ALLOWED_KINDS:
            v.err(f"{uid}: kind が不正: {u.get('kind')!r}")
        if not valid_conf(u):
            v.err(f"{uid}: confidence が 高/中/低 でない: {u.get('confidence')!r}")
        vol, line, src = u.get("vol"), u.get("line"), u.get("source_text")
        if not isinstance(vol, int) or not isinstance(line, int) or not isinstance(src, str):
            v.err(f"{uid}: vol/line/source_text の型が不正")
            continue
        lines = source_lines_for(sources, vol)
        if lines is None:
            v.err(f"{uid}: 原文/巻{vol}.txt が読めない")
        elif not (1 <= line <= len(lines)):
            v.err(f"{uid}: 巻{vol} line{line} が範囲外")
        elif src not in lines[line - 1]:
            v.err(f"{uid}: source_text が原文 巻{vol} line{line} の部分文字列でない: {src!r}")
    v.end()

    v.begin("places.json: counts メタデータと実数の整合")
    counts = doc.get("counts", {})
    actual = recompute_places_counts(places, areas_doc)
    for key, val in actual.items():
        if counts.get(key) != val:
            v.err(f"counts.{key} が実数と不一致: meta={counts.get(key)!r} actual={val!r}")
    if counts.get("unplaced") != len(unplaced):
        v.err(f"counts.unplaced {counts.get('unplaced')!r} != {len(unplaced)}")
    unp_by_vol: dict[str, int] = {}
    for u in unplaced:
        unp_by_vol[str(u.get("vol"))] = unp_by_vol.get(str(u.get("vol")), 0) + 1
    if counts.get("unplaced_by_vol") != unp_by_vol:
        v.err(f"counts.unplaced_by_vol が実数と不一致: {counts.get('unplaced_by_vol')!r} != {unp_by_vol!r}")
    if counts.get("total") != counts.get("fang_places", 0) + counts.get("area_places", 0):
        v.err("counts.total != fang_places + area_places")
    v.end()


def check_ui_wiring(v: Validator) -> None:
    v.begin("T2-3/T2-4 UI・検索配線（index.html / app.js / search_norm.js）")
    index_path = ROOT / "index.html"
    app_path = ROOT / "js" / "app.js"
    norm_path = ROOT / "js" / "search_norm.js"
    for path in (index_path, app_path, norm_path):
        if not path.exists():
            v.err(f"必要なファイルがない: {path.relative_to(ROOT)}")
    if index_path.exists():
        html = index_path.read_text(encoding="utf-8")
        for needle in ('id="search-input"', 'js/search_norm.js', 'js/app.js', 'data/places.json'):
            if needle not in html:
                v.err(f"index.html に {needle} がない")
    if app_path.exists():
        js = app_path.read_text(encoding="utf-8")
        for needle in ("data/places.json", "../和訳/巻", "showPlaceInfo", "updateMarkerScaleAndVisibility", "search-input"):
            if needle not in js:
                v.err(f"js/app.js に {needle} がない")
    if norm_path.exists():
        norm = norm_path.read_text(encoding="utf-8")
        if "太平寰宇記" not in norm:
            v.err("js/search_norm.js に太平寰宇記方式の出典表記がない")
        for needle in ("CHAR_MAP", "normalize", "NFKC"):
            if needle not in norm:
                v.err(f"js/search_norm.js に {needle} がない")
    v.end()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=== scripts/validate.py — 唐長安ミクロGIS Phase 2 (T1-4 + T2-1〜T2-4) ===")
    v = Validator()
    for path in (FANG_JSON, FANG_SOURCE_JSON, AREAS_JSON, PLACES_JSON):
        if not path.exists():
            print(f"ERROR: 必要なファイルがない: {path}")
            return 1
    fang = load_json(FANG_JSON)
    areas_doc = load_json(AREAS_JSON)
    places_doc = load_json(PLACES_JSON)

    check_areas(v, areas_doc)
    check_fang(v, fang, areas_doc)
    check_fang_area(v, fang, areas_doc)
    check_places(v, places_doc, fang, areas_doc)
    check_ui_wiring(v)

    print()
    print(f"確認したチェック: {len(v.checks)} 項目")
    print(f"坊: {len(fang.get('fangs', []))}（東 {sum(1 for f in fang.get('fangs', []) if f.get('side') == 'east')}・西 {sum(1 for f in fang.get('fangs', []) if f.get('side') == 'west')}）")
    print(f"区域: {len(areas_doc.get('areas', []))}")
    pc = places_doc.get("counts", {})
    print(f"施設: {pc.get('total')}（坊内 {pc.get('fang_places')}・区域 {pc.get('area_places')}）／未配置 {pc.get('unplaced')}")
    if v.errors:
        print(f"RESULT: NG — エラー {len(v.errors)} 件")
        return 1
    print("RESULT: OK — エラー 0 件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

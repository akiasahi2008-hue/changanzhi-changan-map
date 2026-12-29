#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""長安志 唐長安ミクロGIS 検証スクリプト（Phase 1 初版: T1-4／Phase 2: T2-1〜T2-4／Phase 3: T3-1〜T3-3）

対象:
  data/fang.json   — 坊109・重なりなし・外郭内包・格子位置の過不足なし
  data/areas.json  — 区域10の基本構造・外郭内包（例外: 大明宮・芙蓉園）・区域相互の重なりなし
  data/fang_source.json との一致
  data/places.json — T2-1/T2-2 施設レコードの必須項目・原文照合・相対位置・区域/坊内包・件数整合・未配置
  data/streets.json / data/water.json — T3-1 街路5・水系7の必須項目・原文照合・形状・幅・確度・件数
  js/public_data/  — T3-3 公開用ランタイム JSON が data/ とバイト一致
  guide.html / index.html — T3-2 OGP・canonical・noscript・ヘッダーリンク・確定値表示・古い件数なし
  LICENSE          — T3-2 ライセンスと出典表記
  scripts/ftp_upload.py — T3-3 ホワイトリスト方式・dry-run 一覧の範囲
  UI/検索配線     — T2-3/T2-4/T3-1 の必要ファイル・参照

使い方: python -X utf8 scripts/validate.py
終了コード: 0 = エラーなし / 1 = エラーあり
"""
from __future__ import annotations

import importlib.util
import json
import re
import struct
import subprocess
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FANG_JSON = ROOT / "data" / "fang.json"
FANG_SOURCE_JSON = ROOT / "data" / "fang_source.json"
AREAS_JSON = ROOT / "data" / "areas.json"
PLACES_JSON = ROOT / "data" / "places.json"
STREETS_JSON = ROOT / "data" / "streets.json"
WATER_JSON = ROOT / "data" / "water.json"
STREETS_SPEC = ROOT / "data" / "streets_spec.json"
WATER_SPEC = ROOT / "data" / "water_spec.json"
STREETS_GENERATOR = ROOT / "scripts" / "generate_linear.py"
PUBLIC_DATA_DIR = ROOT / "js" / "public_data"
PLACES_SPECS_DIR = ROOT / "data" / "places_specs"
PLACES_GENERATOR = ROOT / "scripts" / "generate_places.py"
PLACES_SPEC_FILES = ["vol7.json", "vol8.json", "vol9.json", "vol10.json", "areas.json", "unplaced.json"]
SOURCE_DIR = ROOT.parent / "原文"
ALLOWED_KINDS = ["宮殿", "官署", "寺", "観", "邸宅", "市場", "祠廟", "池園", "門", "橋", "その他"]
RUNTIME_FILES = ["fang.json", "areas.json", "places.json", "streets.json", "water.json"]

EPS = 1e-6
OUTER_MARGIN = 800.0
EXPECTED_TOTAL = 109
EXPECTED_EAST = 54
EXPECTED_WEST = 55
EXPECTED_EAST_BY_STREET = [9, 9, 15, 11, 10]   # 東第一街〜第五街
EXPECTED_WEST_BY_STREET = [9, 9, 13, 11, 13]   # 西第一街〜第五街
EXPECTED_AREA_COUNT = 10
EXPECTED_PLACES_TOTAL = 700
EXPECTED_FANG_PLACES = 540
EXPECTED_AREA_PLACES = 160
EXPECTED_UNPLACED = 14
EXPECTED_PLACE_CONFIDENCE = {"高": 133, "中": 181, "低": 386}
EXPECTED_PLACE_KINDS = {
    "宮殿": 38, "官署": 95, "寺": 113, "観": 41, "邸宅": 273,
    "市場": 1, "祠廟": 43, "池園": 26, "門": 52, "その他": 18,
}
# Issue #5: 外郭城門10門（area-outer・kind=門）。
# (name, vol, line, source_text, abs_x, abs_y, confidence, basis_keyword)
EXPECTED_OUTER_GATES = [
    ("明徳門", 7, 45, "正中曰明徳門", 0.0, 5321.0, "高", "朱雀門街"),
    ("啓夏門", 7, 45, "東曰啓夏門", 1425.375, 5321.0, "中", "x=1425.375"),
    ("安化門", 7, 45, "西曰安化門", -1425.375, 5321.0, "中", "x=-1425.375"),
    ("通化門", 7, 46, "北曰通化門", 4860.5, -1590.85, "中", "y=-1590.85"),
    ("春明門", 7, 46, "中曰春明門", 4860.5, 34.525, "中", "y=34.525"),
    ("延興門", 7, 46, "南曰延興門", 4860.5, 2952.275, "中", "y=2952.275"),
    ("開逺門", 7, 47, "北曰開逺門", -4860.5, -1590.85, "中", "y=-1590.85"),
    ("金光門", 7, 47, "中曰金光門", -4860.5, 34.525, "中", "y=34.525"),
    ("延平門", 7, 47, "南曰延平門", -4860.5, 2368.725, "中", "y=2368.725"),
    ("光化門", 7, 47, "北靣一門曰光化門", -2504.625, -3330.7, "中", "x=-2504.625"),
]
OUTER_GATE_SIDE = {
    "明徳門": "south", "啓夏門": "south", "安化門": "south",
    "通化門": "east", "春明門": "east", "延興門": "east",
    "開逺門": "west", "金光門": "west", "延平門": "west",
    "光化門": "north",
}
OUTER_GATE_ALIAS_NOTES = {"明徳門": "明德門", "開逺門": "開遠門"}
# 任意掲載を見送った門（配置根拠が本文にない、または別門の可能性）
OPTIONAL_GATES_SKIPPED = {"進芳門", "芳林門"}
EXPECTED_STREETS = [
    ("street-zhuque", "朱雀門街（朱雀大街）", 155.0, "高"),
    ("street-danfengmen", "丹鳳門街", 176.0, "高"),
    ("street-imperial-south", "皇城南面街（春明門大街）", 69.05, "中"),
    ("street-chengtianmen", "承天門街", 155.0, "中"),
    ("street-palace-south-ew", "宮城南門外東西大街（横街）", 441.0, "中"),
]
EXPECTED_WATER = [
    ("water-longshou", "龍首渠（西渠・城内幹線）", "中"),
    ("water-qingming", "清明渠", "中"),
    ("water-yongan", "永安渠", "中"),
    ("water-cao-hanchao", "漕渠（韓朝宗・西市西街潭）", "低"),
    ("water-cao-ligan", "漕渠（黎幹・永泰二年）", "低"),
    ("water-huang", "黄渠", "低"),
    ("water-chan-branch", "滻水渠支渠（東市放生池へ）", "中"),
]
EXPECTED_STREET_CONFIDENCE = {"高": 2, "中": 3, "低": 0}
EXPECTED_WATER_CONFIDENCE = {"高": 0, "中": 4, "低": 3}
PUBLIC_BASE_URL = "https://aki-asahi.com/hobby/史書/長安志/map"
EXPECTED_OGP_IMAGE = f"{PUBLIC_BASE_URL}/assets/ogp.png"
EXPECTED_REMOTE_BASE = "/public_html/hobby/史書/長安志/map"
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


def check_outer_gates(v: Validator, doc: dict, areas_doc: dict) -> None:
    v.begin("Issue #5 外郭城門: 10門の原文・壁辺・街路軸整合・確度・根拠・表示名")
    places = doc.get("places", [])
    outer = next((a for a in areas_doc.get("areas", []) if a.get("id") == "area-outer"), None)
    if not outer or not isinstance(outer.get("rect"), dict):
        v.err("area-outer の矩形がない")
        v.end()
        return
    rect = outer["rect"]
    by_name: dict[str, list[dict]] = {}
    for p in places:
        by_name.setdefault(p.get("name"), []).append(p)
    gates = [p for p in places if p.get("area") == "area-outer" and p.get("kind") == "門"]
    expected_names = [g[0] for g in EXPECTED_OUTER_GATES]
    if len(gates) != len(EXPECTED_OUTER_GATES):
        v.err(f"area-outer の門が {len(gates)} 件 != 期待値 {len(EXPECTED_OUTER_GATES)} 件")
    got_names = [p.get("name") for p in gates]
    if got_names != expected_names:
        v.err(f"外郭城門の名称/並びが期待値と不一致: {got_names!r}")
    for name in expected_names:
        recs = by_name.get(name, [])
        if len(recs) != 1:
            v.err(f"{name}: places に {len(recs)} 件ある（期待 1 件）")
            continue
        p = recs[0]
        spec = next(g for g in EXPECTED_OUTER_GATES if g[0] == name)
        _, vol, line, src, ex, ey, conf, basis_key = spec
        pid = p.get("id", "?")
        if p.get("area") != "area-outer" or p.get("kind") != "門":
            v.err(f"{pid} {name}: area=area-outer・kind=門 でない")
        if p.get("vol") != vol or p.get("line") != line:
            v.err(f"{pid} {name}: 巻/行が 巻{vol} L{line} でない: 巻{p.get('vol')} L{p.get('line')}")
        if p.get("source_text") != src:
            v.err(f"{pid} {name}: source_text が {src!r} でない: {p.get('source_text')!r}")
        if p.get("confidence") != conf:
            v.err(f"{pid} {name}: confidence が {conf!r} でない: {p.get('confidence')!r}")
        rx, ry = p.get("rx"), p.get("ry")
        if not (is_number(rx) and is_number(ry)):
            v.err(f"{pid} {name}: rx/ry が数値でない")
            continue
        ax = rect["x"] + rx * rect["w"]
        ay = rect["y"] + ry * rect["h"]
        if abs(ax - ex) > 1e-3 or abs(ay - ey) > 1e-3:
            v.err(f"{pid} {name}: 絶対座標 ({ax:.4f}, {ay:.4f}) が期待 ({ex}, {ey}) と不一致")
        side = OUTER_GATE_SIDE[name]
        if side == "south" and abs(ay - (rect["y"] + rect["h"])) > 1e-3:
            v.err(f"{pid} {name}: 南壁（y={rect['y'] + rect['h']}）上にない: y={ay:.4f}")
        if side == "north" and abs(ay - rect["y"]) > 1e-3:
            v.err(f"{pid} {name}: 北壁（y={rect['y']}）上にない: y={ay:.4f}")
        if side == "east" and abs(ax - (rect["x"] + rect["w"])) > 1e-3:
            v.err(f"{pid} {name}: 東壁（x={rect['x'] + rect['w']}）上にない: x={ax:.4f}")
        if side == "west" and abs(ax - rect["x"]) > 1e-3:
            v.err(f"{pid} {name}: 西壁（x={rect['x']}）上にない: x={ax:.4f}")
        basis = p.get("basis") or ""
        if "長安志 巻7 line" not in basis or basis_key not in basis:
            v.err(f"{pid} {name}: basis に原文行と街路軸の根拠 {basis_key!r} がない")
        if len(basis) < 60:
            v.err(f"{pid} {name}: basis の根拠記述が短すぎる")
        if name in OUTER_GATE_ALIAS_NOTES:
            alias = OUTER_GATE_ALIAS_NOTES[name]
            note = p.get("note") or ""
            if alias not in note or "原文" not in note:
                v.err(f"{pid} {name}: 表示名と原文表記の関係（{alias}）が note に明記されていない")
        if name == "光化門":
            note = p.get("note") or ""
            if "L48" not in basis or "解釈" not in note:
                v.err(f"{pid} 光化門: L47北面一門とL48皇城西二門の解釈が basis/note に明記されていない")
    for skipped in sorted(OPTIONAL_GATES_SKIPPED):
        if skipped in by_name:
            v.err(f"任意掲載を見送った門 {skipped} が places に含まれている")
    counts = doc.get("counts", {})
    if counts.get("by_area", {}).get("area-outer") != len(EXPECTED_OUTER_GATES):
        v.err(f"counts.by_area.area-outer {counts.get('by_area', {}).get('area-outer')!r} != {len(EXPECTED_OUTER_GATES)}")
    # 外郭城門以外の門は 42 件（52 − 10）
    non_outer_gates = [p for p in places if p.get("kind") == "門" and p.get("area") != "area-outer"]
    if len(non_outer_gates) != 42:
        v.err(f"外郭城門以外の門が {len(non_outer_gates)} 件 != 42 件")
    v.end()


def check_ui_wiring(v: Validator) -> None:
    v.begin("T2-3/T2-4/T3-1/Issue #5 UI・検索・レイヤー配線（index.html / app.js / search_norm.js / style.css）")
    index_path = ROOT / "index.html"
    app_path = ROOT / "js" / "app.js"
    norm_path = ROOT / "js" / "search_norm.js"
    css_path = ROOT / "css" / "style.css"
    for path in (index_path, app_path, norm_path, css_path):
        if not path.exists():
            v.err(f"必要なファイルがない: {path.relative_to(ROOT)}")
    if index_path.exists():
        html = index_path.read_text(encoding="utf-8")
        for needle in (
            'id="search-input"', "js/search_norm.js", "js/app.js", "js/public_data/",
            'id="toggle-streets"', 'id="toggle-water"', "guide.html", "guide.html#sources",
        ):
            if needle not in html:
                v.err(f"index.html に {needle} がない")
        if re.search(r"""["'`](?:\./)?data/[A-Za-z_]+\.json""", html):
            v.err("index.html が data/ 配下の JSON を直接参照している（公開時は js/public_data/）")
    if app_path.exists():
        js = app_path.read_text(encoding="utf-8")
        for needle in (
            "js/public_data/fang.json", "js/public_data/areas.json", "js/public_data/places.json",
            "js/public_data/streets.json", "js/public_data/water.json",
            "../和訳/巻", "showPlaceInfo", "showStreetInfo", "showWaterInfo",
            "updateMarkerScaleAndVisibility", "search-input", "setupLayerToggles",
            "OUTER_GATE_LABELS", "layer-gates", "gate-label", "isOuterGate",
            "if (entry.isOuterGate) visible = true;", 'p.note || ""',
        ):
            if needle not in js:
                v.err(f"js/app.js に {needle} がない")
        for gate_name in ("明徳門", "開逺門", "光化門"):
            if gate_name not in js:
                v.err(f"js/app.js の門名ラベル定義に {gate_name} がない")
        if re.search(r"""["'`](?:\./)?data/[A-Za-z_]+\.json""", js):
            v.err("js/app.js が data/ 配下の JSON を直接参照している（公開時は js/public_data/）")
    if norm_path.exists():
        norm = norm_path.read_text(encoding="utf-8")
        if "太平寰宇記" not in norm:
            v.err("js/search_norm.js に太平寰宇記方式の出典表記がない")
        for needle in ("CHAR_MAP", "normalize", "NFKC", '"逺":"遠"'):
            if needle not in norm:
                v.err(f"js/search_norm.js に {needle} がない")
    if css_path.exists():
        css = css_path.read_text(encoding="utf-8")
        for needle in (".layer-gates", ".outer-gate", ".gate-label", "paint-order: stroke"):
            if needle not in css:
                v.err(f"css/style.css に {needle} がない")
    v.end()


def check_linear(v: Validator, streets_doc: dict | None, water_doc: dict | None, fang: dict) -> None:
    v.begin("T3-1 街路・水系: 生成スクリプト・仕様・自動生成マーカー・スキーマ")
    for path in (STREETS_SPEC, WATER_SPEC, STREETS_JSON, WATER_JSON, STREETS_GENERATOR, ROOT / "scripts" / "build_public.py"):
        if not path.exists():
            v.err(f"必要なファイルがない: {path.relative_to(ROOT)}")
    for label, doc in (("streets.json", streets_doc), ("water.json", water_doc)):
        if not isinstance(doc, dict):
            v.err(f"{label} が読み込めない")
            continue
        gen = doc.get("_generated", "")
        if "自動生成" not in gen or "手編集禁止" not in gen or "generate_linear.py" not in gen:
            v.err(f"{label} の _generated に「自動生成」「手編集禁止」「generate_linear.py」がない: {gen!r}")
        if doc.get("schema_version") != "1.0":
            v.err(f"{label}: schema_version が 1.0 でない: {doc.get('schema_version')!r}")
        if doc.get("coordinate_definition") != fang.get("coordinate_definition"):
            v.err(f"{label}: coordinate_definition が fang.json と不一致")
    v.end()

    if isinstance(streets_doc, dict):
        streets = streets_doc.get("streets", [])
        v.begin("T3-1 streets.json: 街路5・必須項目・ID/名称/幅/確度・ラベル・件数")
        if len(streets) != len(EXPECTED_STREETS):
            v.err(f"街路総数 {len(streets)} != 期待値 {len(EXPECTED_STREETS)}")
        actual = [(s.get("id"), s.get("name"), s.get("width_m"), s.get("confidence")) for s in streets]
        if actual != EXPECTED_STREETS:
            v.err(f"街路の ID/名称/採用幅/確度が期待値と不一致: {actual!r}")
        if len({s.get("id") for s in streets}) != len(streets):
            v.err("街路 ID が重複")
        counts = streets_doc.get("counts", {})
        by_conf = {c: sum(1 for s in streets if s.get("confidence") == c) for c in ("高", "中", "低")}
        if counts.get("total") != len(streets) or counts.get("total") != len(EXPECTED_STREETS):
            v.err(f"streets.json counts.total が実数/期待値と不一致: {counts.get('total')!r}")
        if counts.get("by_confidence") != by_conf or by_conf != EXPECTED_STREET_CONFIDENCE:
            v.err(f"streets.json 確度内訳が不一致: meta={counts.get('by_confidence')!r} actual={by_conf!r} expected={EXPECTED_STREET_CONFIDENCE!r}")
        for s in streets:
            sid = s.get("id", "?")
            for key in ("id", "name", "road_class", "points", "width_m", "width_basis", "from", "to",
                        "label", "vol", "line", "source_text", "confidence", "basis"):
                if key not in s or s.get(key) in (None, ""):
                    v.err(f"{sid}: 必須フィールド {key} が欠落")
            pts = s.get("points")
            if not (isinstance(pts, list) and len(pts) >= 2 and all(
                    isinstance(p, list) and len(p) == 2 and all(is_number(c) for c in p) for p in pts)):
                v.err(f"{sid}: points が2点以上の [x,y] 数値でない: {pts!r}")
            if not (is_number(s.get("width_m")) and s.get("width_m") > 0):
                v.err(f"{sid}: width_m が正の数値でない: {s.get('width_m')!r}")
            if s.get("source_width_steps") is not None:
                if not (is_number(s.get("source_width_steps")) and is_number(s.get("source_width_m"))):
                    v.err(f"{sid}: source_width_steps / source_width_m の型が不正")
                else:
                    expected_m = float(s["source_width_steps"]) * 1.47
                    if abs(float(s["source_width_m"]) - expected_m) > 0.11:
                        v.err(f"{sid}: source_width_m {s['source_width_m']} が 歩数×1.47={expected_m} と不一致")
            label = s.get("label")
            if not (isinstance(label, dict) and is_number(label.get("x")) and is_number(label.get("y"))
                    and is_number(label.get("size")) and label.get("size") > 0
                    and label.get("orientation") in ("vertical", "horizontal")):
                v.err(f"{sid}: label が不正: {label!r}")
            if not valid_conf(s):
                v.err(f"{sid}: confidence が不正: {s.get('confidence')!r}")
            if not (isinstance(s.get("vol"), int) and 1 <= s["vol"] <= 20):
                v.err(f"{sid}: vol が 1〜20 の整数でない")
            if not (isinstance(s.get("line"), int) and s["line"] >= 1):
                v.err(f"{sid}: line が正の整数でない")
            if not isinstance(s.get("basis"), str) or not s["basis"].strip():
                v.err(f"{sid}: basis が空")
        # 格子との整合（代表街路）
        by_id = {s.get("id"): s for s in streets}
        zq = by_id.get("street-zhuque", {})
        if zq.get("points") != [[0.0, 0.0], [0.0, 5321.0]]:
            v.err(f"朱雀門街の中心線が原点〜明德門 [[0,0],[0,5321]] でない: {zq.get('points')!r}")
        df = by_id.get("street-danfengmen", {})
        if df.get("points") and any(abs(p[0] - 1965.0) > EPS for p in df.get("points", []) if isinstance(p, list) and len(p) == 2):
            v.err(f"丹鳳門街の中心線 x が 1965 でない: {df.get('points')!r}")
        cm = by_id.get("street-chengtianmen", {})
        if cm.get("points") and any(abs(p[0]) > EPS for p in cm.get("points", []) if isinstance(p, list) and len(p) == 2):
            v.err(f"承天門街の中心線が皇城の東西軸 x=0 でない: {cm.get('points')!r}")
        v.end()

        v.begin("T3-1 streets.json: 街路の範囲（外郭±800m以内）と仕様とのID一致")
        outer = fang.get("grid", {}).get("outer_rect", {})
        for s in streets:
            pts = s.get("points")
            if not isinstance(pts, list):
                continue
            for p in pts:
                if not (isinstance(p, list) and len(p) == 2 and all(is_number(c) for c in p)):
                    continue
                x, y = p
                if not (outer.get("x", 0) - OUTER_MARGIN <= x <= outer.get("x", 0) + outer.get("w", 0) + OUTER_MARGIN):
                    v.err(f"{s.get('id')}: x={x} が外郭±{OUTER_MARGIN}m の外")
                if not (outer.get("y", 0) - OUTER_MARGIN <= y <= outer.get("y", 0) + outer.get("h", 0) + OUTER_MARGIN):
                    v.err(f"{s.get('id')}: y={y} が外郭±{OUTER_MARGIN}m の外")
        if STREETS_SPEC.exists():
            spec = load_json(STREETS_SPEC)
            if [x.get("id") for x in spec.get("streets", [])] != [s.get("id") for s in streets]:
                v.err("streets_spec.json と streets.json の ID 順・集合が不一致")
        v.end()

    if isinstance(water_doc, dict):
        waterways = water_doc.get("waterways", [])
        v.begin("T3-1 water.json: 水系7・必須項目・ID/名称/確度・形状（全線破線の推定経路）・件数")
        if len(waterways) != len(EXPECTED_WATER):
            v.err(f"水系総数 {len(waterways)} != 期待値 {len(EXPECTED_WATER)}")
        actual = [(w.get("id"), w.get("name"), w.get("confidence")) for w in waterways]
        if actual != EXPECTED_WATER:
            v.err(f"水系の ID/名称/確度が期待値と不一致: {actual!r}")
        if len({w.get("id") for w in waterways}) != len(waterways):
            v.err("水系 ID が重複")
        counts = water_doc.get("counts", {})
        by_conf = {c: sum(1 for w in waterways if w.get("confidence") == c) for c in ("高", "中", "低")}
        if counts.get("total") != len(waterways) or counts.get("total") != len(EXPECTED_WATER):
            v.err(f"water.json counts.total が実数/期待値と不一致: {counts.get('total')!r}")
        if counts.get("by_confidence") != by_conf or by_conf != EXPECTED_WATER_CONFIDENCE:
            v.err(f"water.json 確度内訳が不一致: meta={counts.get('by_confidence')!r} actual={by_conf!r} expected={EXPECTED_WATER_CONFIDENCE!r}")
        for w in waterways:
            wid = w.get("id", "?")
            for key in ("id", "name", "geometry_type", "stroke_style", "points", "route_note",
                        "label", "vol", "line", "source_text", "confidence", "basis"):
                if key not in w or w.get(key) in (None, ""):
                    v.err(f"{wid}: 必須フィールド {key} が欠落")
            if w.get("geometry_type") != "schematic":
                v.err(f"{wid}: geometry_type が schematic でない: {w.get('geometry_type')!r}")
            if w.get("stroke_style") != "dashed":
                v.err(f"{wid}: stroke_style が dashed でない: {w.get('stroke_style')!r}")
            if w.get("confidence") not in ("中", "低"):
                v.err(f"{wid}: 推定経路の水系は確度 中/低 のみ（高は不可）: {w.get('confidence')!r}")
            pts = w.get("points")
            if not (isinstance(pts, list) and len(pts) >= 2 and all(
                    isinstance(p, list) and len(p) == 2 and all(is_number(c) for c in p) for p in pts)):
                v.err(f"{wid}: points が2点以上の [x,y] 数値でない: {pts!r}")
            label = w.get("label")
            if not (isinstance(label, dict) and is_number(label.get("x")) and is_number(label.get("y"))
                    and is_number(label.get("size")) and label.get("size") > 0
                    and label.get("orientation", "horizontal") in ("vertical", "horizontal")):
                v.err(f"{wid}: label が不正: {label!r}")
            if not (isinstance(w.get("vol"), int) and 1 <= w["vol"] <= 20):
                v.err(f"{wid}: vol が 1〜20 の整数でない")
            if not (isinstance(w.get("line"), int) and w["line"] >= 1):
                v.err(f"{wid}: line が正の整数でない")
            if not isinstance(w.get("basis"), str) or not w["basis"].strip():
                v.err(f"{wid}: basis が空")
        v.end()

        v.begin("T3-1 water.json: 水系の範囲（外郭±800m以内）と仕様とのID一致")
        outer = fang.get("grid", {}).get("outer_rect", {})
        for w in waterways:
            pts = w.get("points")
            if not isinstance(pts, list):
                continue
            for p in pts:
                if not (isinstance(p, list) and len(p) == 2 and all(is_number(c) for c in p)):
                    continue
                x, y = p
                if not (outer.get("x", 0) - OUTER_MARGIN <= x <= outer.get("x", 0) + outer.get("w", 0) + OUTER_MARGIN):
                    v.err(f"{w.get('id')}: x={x} が外郭±{OUTER_MARGIN}m の外")
                if not (outer.get("y", 0) - OUTER_MARGIN <= y <= outer.get("y", 0) + outer.get("h", 0) + OUTER_MARGIN):
                    v.err(f"{w.get('id')}: y={y} が外郭±{OUTER_MARGIN}m の外")
        if WATER_SPEC.exists():
            spec = load_json(WATER_SPEC)
            if [x.get("id") for x in spec.get("waterways", [])] != [w.get("id") for w in waterways]:
                v.err("water_spec.json と water.json の ID 順・集合が不一致")
        v.end()

    v.begin("T3-1 街路・水系: source_text / additional_sources が原文の該当行に存在（原文照合）")
    sources: dict = {}
    def verify_refs(rec: dict, label: str) -> None:
        recs = [{"vol": rec.get("vol"), "line": rec.get("line"), "source_text": rec.get("source_text")}]
        extra = rec.get("additional_sources", [])
        if not isinstance(extra, list):
            v.err(f"{label}: additional_sources が配列でない")
        else:
            recs.extend(extra)
        for ref in recs:
            vol, line, src = ref.get("vol"), ref.get("line"), ref.get("source_text")
            if not isinstance(vol, int) or not isinstance(line, int) or not isinstance(src, str) or not src:
                v.err(f"{label}: 出典参照の型が不正: {ref!r}")
                continue
            lines = source_lines_for(sources, vol)
            if lines is None:
                v.err(f"{label}: 原文/巻{vol}.txt が読めない")
                continue
            if not (1 <= line <= len(lines)):
                v.err(f"{label}: 巻{vol} line{line} が原文行数 {len(lines)} の範囲外")
                continue
            if src not in lines[line - 1]:
                v.err(f"{label}: source_text が原文 巻{vol} line{line} の部分文字列でない: {src!r}")
    if isinstance(streets_doc, dict):
        for s in streets_doc.get("streets", []):
            verify_refs(s, f"街路 {s.get('id', '?')}")
    if isinstance(water_doc, dict):
        for w in water_doc.get("waterways", []):
            verify_refs(w, f"水系 {w.get('id', '?')}")
    v.end()


def check_public_data(v: Validator) -> None:
    v.begin("T3-3 公開用データ: js/public_data/ の5ファイルが data/ とバイト一致・余分なし")
    if not PUBLIC_DATA_DIR.is_dir():
        v.err("js/public_data/ がない（scripts/build_public.py を実行）")
        v.end()
        return
    for name in RUNTIME_FILES:
        src = ROOT / "data" / name
        dst = PUBLIC_DATA_DIR / name
        if not src.exists():
            v.err(f"data/{name} がない")
        if not dst.exists():
            v.err(f"js/public_data/{name} がない（scripts/build_public.py を実行）")
        elif src.exists() and dst.read_bytes() != src.read_bytes():
            v.err(f"js/public_data/{name} が data/{name} と不一致（scripts/build_public.py を再実行）")
    extra = sorted(p.name for p in PUBLIC_DATA_DIR.iterdir() if p.is_file() and p.name not in RUNTIME_FILES)
    if extra:
        v.err(f"js/public_data/ に公開対象外のファイルがある: {extra}")
    v.end()


def meta_content(html: str, attr: str, key: str) -> str | None:
    for tag in re.findall(r"<meta\b[^>]*>", html, re.I):
        if re.search(rf"\b{re.escape(attr)}\s*=\s*[\"']{re.escape(key)}[\"']", tag, re.I):
            m = re.search(r"\bcontent\s*=\s*[\"']([^\"']*)[\"']", tag, re.I)
            if m:
                return m.group(1)
    return None


def png_size(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()[:24]
    except OSError:
        return None
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def check_pages(v: Validator) -> None:
    index_path = ROOT / "index.html"
    guide_path = ROOT / "guide.html"
    v.begin("T3-2 index.html / guide.html: canonical・OGP・Twitter・favicon・noscript")
    for label, path, expected_url in (
        ("index.html", index_path, f"{PUBLIC_BASE_URL}/index.html"),
        ("guide.html", guide_path, f"{PUBLIC_BASE_URL}/guide.html"),
    ):
        if not path.exists():
            v.err(f"{label} がない")
            continue
        html = path.read_text(encoding="utf-8")
        m = re.search(r'<link\b[^>]*rel="canonical"[^>]*href="([^"]+)"', html)
        if not m or m.group(1) != expected_url:
            v.err(f"{label}: canonical が {expected_url} でない: {m.group(1) if m else None!r}")
        expected_meta = {
            ("property", "og:type"): "website",
            ("property", "og:locale"): "ja_JP",
            ("property", "og:url"): expected_url,
            ("property", "og:image"): EXPECTED_OGP_IMAGE,
            ("property", "og:image:width"): "1200",
            ("property", "og:image:height"): "630",
            ("name", "twitter:card"): "summary_large_image",
            ("name", "twitter:image"): EXPECTED_OGP_IMAGE,
        }
        for (attr, key), expected in expected_meta.items():
            got = meta_content(html, attr, key)
            if got != expected:
                v.err(f"{label}: {key} が {expected!r} でない: {got!r}")
        for attr, key in (("property", "og:title"), ("property", "og:description"),
                          ("property", "og:image:alt"), ("name", "twitter:title"),
                          ("name", "twitter:description")):
            got = meta_content(html, attr, key)
            if not got or not got.strip():
                v.err(f"{label}: {key} が空/欠落")
        if 'href="assets/favicon.svg"' not in html or 'rel="icon"' not in html:
            v.err(f"{label}: favicon（assets/favicon.svg）の link がない")
        if "<noscript>" not in html.lower():
            v.err(f"{label}: noscript がない")
    if index_path.exists():
        html = index_path.read_text(encoding="utf-8")
        for needle in ('href="guide.html"', 'href="guide.html#sources"', "はじめに", "データ・出典", "js/public_data/"):
            if needle not in html:
                v.err(f"index.html に {needle} がない")
        no = re.search(r"<noscript>(.*?)</noscript>", html, re.I | re.S)
        if not no or "js/public_data/" not in no.group(1):
            v.err("index.html の noscript が js/public_data/ を案内していない")
    if guide_path.exists():
        html = guide_path.read_text(encoding="utf-8")
        for sid in ("about", "values", "quickstart", "screen", "reading", "fang109", "sources"):
            if f'id="{sid}"' not in html:
                v.err(f"guide.html に id=\"{sid}\" のセクションがない")
        for needle in ("概要", "確定値", "画面の見方", "確度の読み方", "109坊", "補完3坊", "校注", "出典", "注意",
                       'href="index.html"', 'href="LICENSE"', "assets/screenshots/issue5_overview.png",
                       "外郭城門", "明徳門", "開逺門", "明德門", "開遠門", "進芳門", "芳林門"):
            if needle not in html:
                v.err(f"guide.html に {needle} がない")
        for needle in ("Wikisource", "CC BY-SA", "長安地図.pdf", "太平寰宇記", "LICENSE", "和訳"):
            if needle not in html:
                v.err(f"guide.html の出典表記に {needle} がない")
    if not (ROOT / "assets" / "favicon.svg").is_file():
        v.err("assets/favicon.svg がない")
    ogp_path = ROOT / "assets" / "ogp.png"
    if not ogp_path.is_file():
        v.err("assets/ogp.png がない")
    else:
        size = png_size(ogp_path)
        if size != (1200, 630):
            v.err(f"assets/ogp.png の寸法が 1200×630 でない: {size!r}")
    v.end()


def check_license(v: Validator) -> None:
    v.begin("T3-2 LICENSE: MIT ライセンスと出典表記（Wikisource CC BY-SA・参考図・検索正規化）")
    path = ROOT / "LICENSE"
    if not path.exists():
        v.err("LICENSE がない")
        v.end()
        return
    text = path.read_text(encoding="utf-8")
    for needle in (
        "MIT License", "Copyright (c) 2026 akiasahi2008-hue", "Wikisource", "CC BY-SA", "四庫全書本",
        "長安志", "長安地図.pdf", "太平寰宇記", "search_norm", "和訳", "data/", "scripts/", "js/public_data/",
    ):
        if needle not in text:
            v.err(f"LICENSE に {needle} がない")
    v.end()


def check_displayed_counts(v: Validator, fang: dict, areas_doc: dict, places_doc: dict,
                           streets_doc: dict | None, water_doc: dict | None) -> None:
    v.begin("T3-3 確定値と表示件数（data 実数・index/guide/README・古い件数なし）")
    fangs = fang.get("fangs", [])
    areas = areas_doc.get("areas", [])
    places = places_doc.get("places", [])
    unplaced = places_doc.get("unplaced_entries", [])
    pc = places_doc.get("counts", {})
    if len(fangs) != EXPECTED_TOTAL:
        v.err(f"data 実数: 坊 {len(fangs)} != 確定値 {EXPECTED_TOTAL}")
    if len(areas) != EXPECTED_AREA_COUNT:
        v.err(f"data 実数: 区域 {len(areas)} != 確定値 {EXPECTED_AREA_COUNT}")
    if len(places) != EXPECTED_PLACES_TOTAL or pc.get("total") != EXPECTED_PLACES_TOTAL:
        v.err(f"data 実数: 施設 {len(places)} (counts {pc.get('total')}) != 確定値 {EXPECTED_PLACES_TOTAL}")
    if pc.get("fang_places") != EXPECTED_FANG_PLACES or pc.get("area_places") != EXPECTED_AREA_PLACES:
        v.err(f"data 実数: 坊内/区域施設 {pc.get('fang_places')}/{pc.get('area_places')} != 確定値 {EXPECTED_FANG_PLACES}/{EXPECTED_AREA_PLACES}")
    if len(unplaced) != EXPECTED_UNPLACED or pc.get("unplaced") != EXPECTED_UNPLACED:
        v.err(f"data 実数: 未配置 {len(unplaced)} (counts {pc.get('unplaced')}) != 確定値 {EXPECTED_UNPLACED}")
    if pc.get("by_confidence") != EXPECTED_PLACE_CONFIDENCE:
        v.err(f"data 実数: 施設確度内訳 {pc.get('by_confidence')!r} != 確定値 {EXPECTED_PLACE_CONFIDENCE!r}")
    if pc.get("by_kind") != EXPECTED_PLACE_KINDS:
        v.err(f"data 実数: 施設種別内訳 {pc.get('by_kind')!r} != 確定値 {EXPECTED_PLACE_KINDS!r}")
    if isinstance(streets_doc, dict) and streets_doc.get("counts", {}).get("total") != len(EXPECTED_STREETS):
        v.err(f"data 実数: 街路 {streets_doc.get('counts', {}).get('total')} != 確定値 {len(EXPECTED_STREETS)}")
    if isinstance(water_doc, dict) and water_doc.get("counts", {}).get("total") != len(EXPECTED_WATER):
        v.err(f"data 実数: 水系 {water_doc.get('counts', {}).get('total')} != 確定値 {len(EXPECTED_WATER)}")

    guide_path = ROOT / "guide.html"
    if guide_path.exists():
        guide = guide_path.read_text(encoding="utf-8")
        cards = re.findall(r'<article class="value-card">\s*<strong>(\d+)</strong>\s*<h3>([^<]+)</h3>', guide)
        expected_cards = [
            (str(EXPECTED_TOTAL), "坊"), (str(EXPECTED_PLACES_TOTAL), "施設"), (str(EXPECTED_UNPLACED), "未配置"),
            (str(EXPECTED_AREA_COUNT), "区域"), (str(len(EXPECTED_STREETS)), "主要街路"), (str(len(EXPECTED_WATER)), "水系"),
        ]
        if cards != expected_cards:
            v.err(f"guide.html の確定値カードが data/確定値と不一致: {cards!r} != {expected_cards!r}")
        hero = re.findall(r'<div class="hero-stat"><strong>(\d+)</strong>', guide)
        if hero != [str(x) for x in (109, 700, 14, 10, 5, 7)]:
            v.err(f"guide.html のヒーロー件数が確定値と不一致: {hero!r}")
        conf = pc.get("by_confidence", {})
        kinds = pc.get("by_kind", {})
        kind_order = ["宮殿", "官署", "寺", "観", "邸宅", "市場", "祠廟", "池園", "門", "その他"]
        needles = [
            f"高{conf.get('高')}・中{conf.get('中')}・低{conf.get('低')}",
            "・".join(f"{k}{kinds.get(k, 0)}" for k in kind_order),
            "採用幅は 155m・176m・69.05m・155m・441m",
            "高2・中3",
            "中4・低3",
            "坊内540＋区域160",
            "外郭城門10",
            "明徳門・啓夏門・安化門・通化門・春明門・延興門・開逺門・金光門・延平門・光化門",
        ]
        for needle in needles:
            if needle not in guide:
                v.err(f"guide.html に確定値の表示 {needle!r} がない（data と不一致の可能性）")
    index_path = ROOT / "index.html"
    if index_path.exists():
        html = index_path.read_text(encoding="utf-8")
        for needle in ("坊109", "区域10", "施設700", "未配置14", "外郭城門"):
            if needle not in html:
                v.err(f"index.html の説明に確定値 {needle!r} がない")
    readme_path = ROOT / "README.md"
    if readme_path.exists():
        readme = readme_path.read_text(encoding="utf-8")
        for needle in (
            "坊109（東54・西55）", "区域10", "施設700（坊内540・区域160）", "未配置14", "主要街路5", "水系7",
            "Phase 2", "bc2ef03", "T3-1", "T3-2", "T3-3", "T3-4", "js/public_data/", "ホワイトリスト",
            "dry-run", "guide.html", "LICENSE", "Issue #5", "外郭城門10", "assets/screenshots/issue5_overview.png",
            "assets/screenshots/issue5_gate_card.png", "assets/screenshots/issue5_search.png",
        ):
            if needle not in readme:
                v.err(f"README.md に {needle!r} がない")
        for gate in EXPECTED_OUTER_GATES:
            if gate[0] not in readme:
                v.err(f"README.md に外郭城門 {gate[0]!r} の記載がない")
        for needle in ("明德門", "開遠門", "進芳門", "芳林門"):
            if needle not in readme:
                v.err(f"README.md に表示名・任意門の記載 {needle!r} がない")
        # 街路・水系の名称と採用幅が README に記載されているか
        for sid, name, width, conf in EXPECTED_STREETS:
            if name not in readme:
                v.err(f"README.md に街路名 {name!r} の記載がない")
        for width_txt in ("155m", "176m", "69.05m", "441m"):
            if width_txt not in readme:
                v.err(f"README.md に街路の採用幅 {width_txt!r} の記載がない")
        for wid, name, conf in EXPECTED_WATER:
            if name not in readme:
                v.err(f"README.md に水系名 {name!r} の記載がない")

    # 古い件数・古い進捗表現が残っていないこと
    stale = [
        "Phase 3 は未着手", "T3-1 で作成予定", "T3-3 で完成予定", "18チェック", "29チェック",
        "Phase 2（T2-1〜T2-4）のローカル実装・検証まで完了",
        "Phase 2 の変更はローカルにのみ存在",
        "Phase 2 分はローカルにのみ存在",
        "LICENSE・guide.html で明記予定",
    ]
    stale_counts = re.compile(
        r"施設[ \t]*690|690[ \t]*(?:件|/|／|（|）|\))|区域[ \t]*150|門[ \t]*42|高[ \t]*132|中[ \t]*172|"
        r"施設[ \t]*(?:132|172)|19\.1%|24\.9%|55\.9%|132[ \t]*/|172[ \t]*/|304[ \t]*/|高のみ"
    )
    for path in (index_path, guide_path, readme_path):
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for pat in stale:
            if pat in text:
                v.err(f"{path.name} に古い表現/件数が残っている: {pat!r}")
        m = stale_counts.search(text)
        if m:
            v.err(f"{path.name} に古い件数/表現が残っている: {m.group(0)!r}")
    v.end()


def check_ftp_whitelist(v: Validator) -> None:
    v.begin("T3-3 FTPホワイトリスト: 公開範囲の限定・data/scripts/親フォルダ除外・dry-run")
    ftp_path = ROOT / "scripts" / "ftp_upload.py"
    if not ftp_path.exists():
        v.err("scripts/ftp_upload.py がない")
        v.end()
        return
    src = ftp_path.read_text(encoding="utf-8")
    for needle in ("FTP_HOST", "FTP_USER", "FTP_PASS", "os.environ.get", "if args.dry_run",
                   "ROOT_FILES", "ALLOWED_SUBDIRS", "REMOTE_BASE"):
        if needle not in src:
            v.err(f"scripts/ftp_upload.py に {needle} がない")
        if "FTP_PASS" in src and re.search(r"FTP_PASS\s*=\s*[\"'][^\"']+[\"']", src):
            v.err("scripts/ftp_upload.py に FTP_PASS がハードコードされている")

    spec = importlib.util.spec_from_file_location("changan_ftp_upload", ftp_path)
    if spec is None or spec.loader is None:
        v.err("scripts/ftp_upload.py をモジュールとして読み込めない")
        v.end()
        return
    mod = importlib.util.module_from_spec(spec)
    prev_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = prev_dont_write
    if getattr(mod, "REMOTE_BASE", None) != EXPECTED_REMOTE_BASE:
        v.err(f"REMOTE_BASE が {EXPECTED_REMOTE_BASE!r} でない: {getattr(mod, 'REMOTE_BASE', None)!r}")
    if getattr(mod, "ROOT_FILES", None) != ("index.html", "guide.html", "LICENSE"):
        v.err(f"ROOT_FILES が限定的な公開ファイル3件でない: {getattr(mod, 'ROOT_FILES', None)!r}")
    if tuple(getattr(mod, "ALLOWED_SUBDIRS", ())) != ("css", "js", "assets"):
        v.err(f"ALLOWED_SUBDIRS が css/js/assets でない: {getattr(mod, 'ALLOWED_SUBDIRS', None)!r}")
    items = mod.collect_files(ROOT)
    rels = [rel for _, rel in items]
    allowed_roots = {"index.html", "guide.html", "LICENSE"}
    forbidden_segments = {"data", "scripts", "原文", "和訳", "解説", ".git", "node_modules"}
    for rel in rels:
        parts = rel.split("/")
        if len(parts) == 1:
            if rel not in allowed_roots:
                v.err(f"FTP対象にルート直下の許可外ファイル: {rel}")
        elif parts[0] not in ("css", "js", "assets"):
            v.err(f"FTP対象が許可サブディレクトリ外: {rel}")
        if any(seg in forbidden_segments for seg in parts):
            v.err(f"FTP対象に禁止パスが含まれる: {rel}")
        if any(part.startswith(("preview_", "hero_demo_")) for part in parts) or parts[-1].startswith("."):
            v.err(f"FTP対象にスキップ対象ファイルが含まれる: {rel}")
    required = {
        "index.html", "guide.html", "LICENSE",
        "css/style.css", "css/guide.css",
        "js/app.js", "js/search_norm.js",
        "js/public_data/fang.json", "js/public_data/areas.json", "js/public_data/places.json",
        "js/public_data/streets.json", "js/public_data/water.json",
        "assets/favicon.svg", "assets/ogp.png", "assets/screenshots/phase3_overview.png",
        "assets/screenshots/issue5_overview.png", "assets/screenshots/issue5_gate_card.png",
        "assets/screenshots/issue5_search.png",
    }
    missing = sorted(required - set(rels))
    if missing:
        v.err(f"FTP対象に必須の公開ファイルが欠落: {missing}")
    if len(rels) != len(set(rels)):
        v.err("FTP対象一覧に重複がある")
    for rel in rels:
        if not (ROOT / rel).is_file():
            v.err(f"FTP対象のローカルファイルが存在しない: {rel}")

    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(ftp_path), "--dry-run"],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        v.err(f"ftp_upload.py --dry-run が失敗（終了コード {proc.returncode}）: {proc.stderr[:300]}")
    out = proc.stdout
    if "[DRY-RUN]" not in out or "Would upload" not in out:
        v.err("ftp_upload.py --dry-run の出力に DRY-RUN サマリーがない")
    listed = re.findall(r"^\s*\[UPLOAD\]\s+(\S+)\s+\(", out, re.M)
    if set(listed) != set(rels) or len(listed) != len(rels):
        v.err(f"dry-run の一覧が collect_files と一致しない: listed={len(listed)} expected={len(rels)}")
    for rel in listed:
        if rel.startswith(("data/", "scripts/", "../")) or rel in ("README.md", "TASKS.md", "DESIGN.md", "AGENTS.md"):
            v.err(f"dry-run 一覧に公開禁止ファイルが含まれる: {rel}")
    for token in ("[UPLOAD] data/", "[UPLOAD] scripts/", "[UPLOAD] ../", "[UPLOAD] README.md", "[UPLOAD] TASKS.md"):
        if token in out:
            v.err(f"dry-run 出力に禁止トークン: {token}")
    v.end()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=== scripts/validate.py — 唐長安ミクロGIS Phase 3 + Issue #5 外郭城門 (T1-4 + T2-1〜T2-4 + T3-1〜T3-3 + #5) ===")
    v = Validator()
    for path in (FANG_JSON, FANG_SOURCE_JSON, AREAS_JSON, PLACES_JSON, STREETS_JSON, WATER_JSON):
        if not path.exists():
            print(f"ERROR: 必要なファイルがない: {path}")
            return 1
    fang = load_json(FANG_JSON)
    areas_doc = load_json(AREAS_JSON)
    places_doc = load_json(PLACES_JSON)
    streets_doc = load_json(STREETS_JSON)
    water_doc = load_json(WATER_JSON)

    check_areas(v, areas_doc)
    check_fang(v, fang, areas_doc)
    check_fang_area(v, fang, areas_doc)
    check_places(v, places_doc, fang, areas_doc)
    check_outer_gates(v, places_doc, areas_doc)
    check_linear(v, streets_doc, water_doc, fang)
    check_public_data(v)
    check_ui_wiring(v)
    check_pages(v)
    check_license(v)
    check_displayed_counts(v, fang, areas_doc, places_doc, streets_doc, water_doc)
    check_ftp_whitelist(v)

    print()
    print(f"確認したチェック: {len(v.checks)} 項目")
    print(f"坊: {len(fang.get('fangs', []))}（東 {sum(1 for f in fang.get('fangs', []) if f.get('side') == 'east')}・西 {sum(1 for f in fang.get('fangs', []) if f.get('side') == 'west')}）")
    print(f"区域: {len(areas_doc.get('areas', []))}")
    pc = places_doc.get("counts", {})
    print(f"施設: {pc.get('total')}（坊内 {pc.get('fang_places')}・区域 {pc.get('area_places')}）／未配置 {pc.get('unplaced')}")
    print(f"外郭城門: {pc.get('by_area', {}).get('area-outer', 0)}（area-outer・門）")
    sc = streets_doc.get("counts", {})
    wc = water_doc.get("counts", {})
    print(f"街路: {sc.get('total')}（{sc.get('by_confidence')}）")
    print(f"水系: {wc.get('total')}（{wc.get('by_confidence')}）")
    if v.errors:
        print(f"RESULT: NG — エラー {len(v.errors)} 件")
        return 1
    print("RESULT: OK — エラー 0 件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

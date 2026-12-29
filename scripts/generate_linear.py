# -*- coding: utf-8 -*-
"""T3-1: 主要街路・水系のデータを生成する。

- 入力:
  - data/fang.json（採用格子。T1-3 の生成物）
  - data/areas.json（区域矩形。T1-2）
  - data/streets_spec.json（主要街路の編集元仕様）
  - data/water_spec.json（水系の編集元仕様）
  - ../原文/巻N.txt（source_text の原文照合）
- 出力:
  - data/streets.json（自動生成。手編集禁止）
  - data/water.json（自動生成。手編集禁止）
- 座標: 朱雀門を原点 (0,0)、x 東、y 南、単位メートル。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FANG_JSON = ROOT / "data" / "fang.json"
AREAS_JSON = ROOT / "data" / "areas.json"
STREETS_SPEC = ROOT / "data" / "streets_spec.json"
WATER_SPEC = ROOT / "data" / "water_spec.json"
STREETS_OUT = ROOT / "data" / "streets.json"
WATER_OUT = ROOT / "data" / "water.json"
SOURCE_DIR = ROOT.parent / "原文"

GENERATED_AT = "2026-12-29"
EPS = 1e-6


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class SourceChecker:
    def __init__(self) -> None:
        self.cache: dict[int, list[str]] = {}

    def lines(self, vol: int) -> list[str] | None:
        if vol not in self.cache:
            path = SOURCE_DIR / f"巻{vol}.txt"
            if not path.exists():
                return None
            self.cache[vol] = path.read_text(encoding="utf-8").splitlines()
        return self.cache[vol]

    def verify(self, rec_id: str, refs: list[dict]) -> None:
        for ref in refs:
            vol, line, text = ref.get("vol"), ref.get("line"), ref.get("source_text")
            if not isinstance(vol, int) or not isinstance(line, int) or not isinstance(text, str) or not text:
                raise ValueError(f"{rec_id}: 出典参照の型が不正: {ref!r}")
            lines = self.lines(vol)
            if lines is None:
                raise ValueError(f"{rec_id}: 原文/巻{vol}.txt が読めない")
            if not (1 <= line <= len(lines)):
                raise ValueError(f"{rec_id}: 巻{vol} line{line} が範囲外（全{len(lines)}行）")
            if text not in lines[line - 1]:
                raise ValueError(f"{rec_id}: source_text が巻{vol} line{line} の部分文字列でない: {text!r}")


def round_point(p: list[float]) -> list[float]:
    return [round(float(p[0]), 3), round(float(p[1]), 3)]


def check_point_in_outer(p: list[float], outer: dict, label: str, margin: float = 800.0) -> None:
    x, y = p
    if not (outer["x"] - margin <= x <= outer["x"] + outer["w"] + margin):
        raise ValueError(f"{label}: x={x} が外郭範囲（余裕{margin}m込み）の外")
    if not (outer["y"] - margin <= y <= outer["y"] + outer["h"] + margin):
        raise ValueError(f"{label}: y={y} が外郭範囲（余裕{margin}m込み）の外")


def build_streets(fang: dict, areas: dict, spec: dict, checker: SourceChecker) -> dict:
    outer = fang["grid"]["outer_rect"]
    grid = fang["grid"]
    area_by_id = {a["id"]: a for a in areas["areas"]}
    imperial = area_by_id["area-imperial"]["rect"]
    checker_expected = {
        "street-zhuque": (abs(grid["zhuque_street_half_width_m"] * 2 - 155.0) < EPS, "朱雀門街の幅が格子の半幅×2と不一致"),
        "street-danfengmen": (abs(grid["danfengmen_street"]["width_m"] - 176.0) < EPS, "丹鳳門街の幅が格子定義と不一致"),
        "street-imperial-south": (abs(grid["south_band"]["gap_m"] - 69.05) < EPS, "皇城南面街の幅が格子の南帯 gap と不一致"),
    }
    streets = []
    for s in spec["streets"]:
        sid = s["id"]
        if sid in checker_expected:
            ok, msg = checker_expected[sid]
            if not ok:
                raise ValueError(f"{sid}: {msg}")
        geo = s["geometry"]
        if geo["type"] == "ns":
            points = [[geo["x"], geo["y1"]], [geo["x"], geo["y2"]]]
        elif geo["type"] == "ew":
            points = [[geo["x1"], geo["y"]], [geo["x2"], geo["y"]]]
        else:
            raise ValueError(f"{sid}: geometry.type が ns/ew でない: {geo['type']!r}")
        points = [round_point(p) for p in points]
        for p in points:
            check_point_in_outer(p, outer, sid)
        # 承天門街は皇城矩形の軸・範囲に一致すること
        if sid == "street-chengtianmen":
            for p in points:
                if abs(p[0] - (imperial["x"] + imperial["w"] / 2)) > EPS:
                    raise ValueError(f"{sid}: 中心線が皇城の東西軸と不一致")
                if p[1] < imperial["y"] - EPS or p[1] > imperial["y"] + imperial["h"] + EPS:
                    raise ValueError(f"{sid}: 路線が皇城矩形の南北範囲外")
        if not (isinstance(s.get("width_m"), (int, float)) and s["width_m"] > 0):
            raise ValueError(f"{sid}: width_m が正の数値でない")
        if not s.get("width_basis"):
            raise ValueError(f"{sid}: width_basis が空")
        refs = [{"vol": s["vol"], "line": s["line"], "source_text": s["source_text"]}]
        refs.extend(s.get("additional_sources", []))
        checker.verify(sid, refs)
        rec = {
            "id": sid,
            "name": s["name"],
            "road_class": s["road_class"],
            "points": points,
            "width_m": s["width_m"],
            "width_basis": s["width_basis"],
            "source_width_steps": s.get("source_width_steps"),
            "source_width_m": s.get("source_width_m"),
            "from": s["from"],
            "to": s["to"],
            "label": s["label"],
            "vol": s["vol"],
            "line": s["line"],
            "source_text": s["source_text"],
            "additional_sources": s.get("additional_sources", []),
            "confidence": s["confidence"],
            "basis": s["basis"],
            "note": s.get("note", ""),
        }
        streets.append(rec)

    by_conf = {c: sum(1 for x in streets if x["confidence"] == c) for c in ("高", "中", "低")}
    return {
        "_generated": "scripts/generate_linear.py により data/streets_spec.json と data/fang.json の格子から自動生成。手編集禁止。",
        "_note": "T3-1 主要街路データ。中心線 points は朱雀門を原点とする城内ローカル座標（メートル、x東・y南）。幅 width_m は採用値、その根拠は width_basis に明記。原典の歩数換算は 1歩=1.47m。",
        "schema_version": "1.0",
        "generated_at": GENERATED_AT,
        "coordinate_definition": fang["coordinate_definition"],
        "counts": {"total": len(streets), "by_confidence": by_conf},
        "streets": streets,
    }


def build_water(fang: dict, spec: dict, checker: SourceChecker) -> dict:
    outer = fang["grid"]["outer_rect"]
    waterways = []
    for w in spec["waterways"]:
        wid = w["id"]
        pts = w.get("points")
        if not isinstance(pts, list) or len(pts) < 2:
            raise ValueError(f"{wid}: points が2点未満")
        for p in pts:
            if not (isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p)):
                raise ValueError(f"{wid}: points の要素が [x,y] でない: {p!r}")
            check_point_in_outer(p, outer, wid)
        refs = [{"vol": w["vol"], "line": w["line"], "source_text": w["source_text"]}]
        refs.extend(w.get("additional_sources", []))
        checker.verify(wid, refs)
        if w.get("geometry_type") != "schematic":
            raise ValueError(f"{wid}: 本Phaseの水系はすべて schematic（推定経路）とする")
        rec = {
            "id": wid,
            "name": w["name"],
            "alias": w.get("alias", ""),
            "geometry_type": "schematic",
            "stroke_style": "dashed",
            "points": [round_point(p) for p in pts],
            "route_note": w["route_note"],
            "label": w["label"],
            "vol": w["vol"],
            "line": w["line"],
            "source_text": w["source_text"],
            "additional_sources": w.get("additional_sources", []),
            "confidence": w["confidence"],
            "basis": w["basis"],
            "note": w.get("note", ""),
        }
        waterways.append(rec)

    by_conf = {c: sum(1 for x in waterways if x["confidence"] == c) for c in ("高", "中", "低")}
    return {
        "_generated": "scripts/generate_linear.py により data/water_spec.json と data/fang.json の格子から自動生成。手編集禁止。",
        "_note": "T3-1 水系データ（長安志記載分）。原典に数値座標はないため全線が推定経路（geometry_type=schematic, stroke_style=dashed）。points は朱雀門を原点とする城内ローカル座標（メートル、x東・y南）。",
        "schema_version": "1.0",
        "generated_at": GENERATED_AT,
        "coordinate_definition": fang["coordinate_definition"],
        "counts": {"total": len(waterways), "by_confidence": by_conf},
        "waterways": waterways,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    fang = load_json(FANG_JSON)
    areas = load_json(AREAS_JSON)
    checker = SourceChecker()

    streets_doc = build_streets(fang, areas, load_json(STREETS_SPEC), checker)
    water_doc = build_water(fang, load_json(WATER_SPEC), checker)

    STREETS_OUT.write_text(json.dumps(streets_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    WATER_OUT.write_text(json.dumps(water_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sc = streets_doc["counts"]
    wc = water_doc["counts"]
    print(f"wrote {STREETS_OUT.name}: {sc['total']} streets {sc['by_confidence']}")
    print(f"wrote {WATER_OUT.name}: {wc['total']} waterways {wc['by_confidence']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

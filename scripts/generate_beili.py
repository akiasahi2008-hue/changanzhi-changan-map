#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Issue #6: 『北里志』レイヤー（平康坊北里・三曲）データを生成する。

入力（読み取り専用）:
  - data/beili_spec.json             編集用の正本（人物・エピソード・三曲模式区画・既存施設への出典追加）
  - data/fang.json                   平康坊の矩形（fang-025）
  - ../../北里志/原文/行対応表.json      原文字キストと章・小見出し・行ID
  - ../../北里志/和訳/北里志_和訳.json   和訳行の存在確認
出力:
  - data/beili.json                  公開用ランタイム JSON（自動生成・手編集禁止）

原文句（quote）は行対応表の該当行に完全な部分文字列として含まれることを検査し、
不一致があれば書き出さずに終了コード 1 で失敗する。
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "data" / "beili_spec.json"
FANG_PATH = ROOT / "data" / "fang.json"
OUT_PATH = ROOT / "data" / "beili.json"
BEILI_ROOT = ROOT.parent.parent / "北里志"
SOURCE_TABLE = BEILI_ROOT / "原文" / "行対応表.json"
TRANSLATION_JSON = BEILI_ROOT / "和訳" / "北里志_和訳.json"
GENERATED_AT = "2026-12-29"
TRANSLATION_BASE = "../../北里志/index.html"
FANG_ID = "fang-025"
VALID_CONF = {"高", "中", "低"}
VALID_ROLES = ("妓女", "假母", "客・官人・文人")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def line_number(line_id: str) -> int:
    if not isinstance(line_id, str) or len(line_id) != 4 or not line_id.startswith("L") or not line_id[1:].isdigit():
        raise ValueError(f"行IDの形式が不正: {line_id!r}")
    return int(line_id[1:])


def translation_url(line_id: str) -> str:
    return f"{TRANSLATION_BASE}#{line_id}"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    spec = load_json(SPEC_PATH)
    fang = load_json(FANG_PATH)
    source_rows = load_json(SOURCE_TABLE)["rows"]
    trans_rows = load_json(TRANSLATION_JSON)["rows"]

    fang_rec = next((f for f in fang["fangs"] if f["id"] == FANG_ID), None)
    if fang_rec is None or "rect" not in fang_rec:
        raise SystemExit(f"ERROR: fang.json に {FANG_ID} の矩形がない")
    if spec.get("fang_id") != FANG_ID:
        raise SystemExit(f"ERROR: beili_spec.json の fang_id が {FANG_ID} でない")

    source_by_id = {r["line_id"]: r for r in source_rows}
    trans_by_id = {r["line_id"]: r for r in trans_rows}

    def make_citation(owner: str, data: dict) -> dict:
        line_id = data.get("anchor")
        quote = data.get("quote")
        if line_id not in source_by_id:
            raise ValueError(f"{owner}: 行ID {line_id!r} が行対応表にない")
        if line_id not in trans_by_id:
            raise ValueError(f"{owner}: 行ID {line_id!r} が和訳 JSON にない")
        if not isinstance(quote, str) or not quote:
            raise ValueError(f"{owner}: quote が空")
        src = source_by_id[line_id]
        if quote not in src["text"]:
            raise ValueError(f"{owner}: quote が {line_id} の原文に含まれない\n  quote={quote!r}\n  line ={src['text']!r}")
        if quote not in (trans_by_id[line_id].get("original") or ""):
            raise ValueError(f"{owner}: quote が和訳 JSON の {line_id} 原文に含まれない")
        return {
            "line_id": line_id,
            "line": line_number(line_id),
            "chapter": src.get("chapter") or "",
            "subsection": src.get("subsection") or "",
            "kind": src.get("kind") or "",
            "source_text": quote,
            "translation_url": translation_url(line_id),
        }

    layer_spec = spec["layer"]
    layer = {
        "id": "beili",
        "source_title": "北里志",
        "label": "北里（三曲）",
        "short_label": "北里",
        "confidence_range": "中〜低",
        "fang_id": FANG_ID,
        "fang_name": fang_rec["name"],
        "translation_base": TRANSLATION_BASE,
        "note": layer_spec["note"],
        "basis": layer_spec["basis"],
        "citations": [make_citation(f"layer:{i + 1}", c) for i, c in enumerate(layer_spec.get("citations", []))],
    }

    frame_in = spec["frame"]
    frame = {
        "rx": frame_in["rx"],
        "ry": frame_in["ry"],
        "rw": frame_in["rw"],
        "rh": frame_in["rh"],
        "label": frame_in["label"],
        "label_rx": frame_in["label_rx"],
        "label_ry": frame_in["label_ry"],
        "confidence": frame_in["confidence"],
        "basis": frame_in["basis"],
        "note": frame_in["note"],
    }
    if not all(0.0 <= frame[k] <= 1.0 for k in ("rx", "ry")):
        raise ValueError("frame の rx/ry が 0〜1 の範囲外")
    if frame["rx"] + frame["rw"] > 1.0000001 or frame["ry"] + frame["rh"] > 1.0000001:
        raise ValueError("frame が平康坊の矩形をはみ出す")

    zones = []
    zone_ids = set()
    frame_poly = (frame["rx"], frame["ry"], frame["rx"] + frame["rw"], frame["ry"] + frame["rh"])
    for i, z in enumerate(spec["zones"]):
        zid = z["id"]
        if zid in zone_ids:
            raise ValueError(f"zone id 重複: {zid}")
        zone_ids.add(zid)
        if z["confidence"] not in VALID_CONF or z["confidence"] == "高":
            raise ValueError(f"{zid}: confidence は中〜低（{z['confidence']!r}）")
        pts = z["polygon"]
        if not isinstance(pts, list) or len(pts) < 3:
            raise ValueError(f"{zid}: polygon が不正")
        for px, py in pts:
            if not (frame_poly[0] - 1e-9 <= px <= frame_poly[2] + 1e-9 and frame_poly[1] - 1e-9 <= py <= frame_poly[3] + 1e-9):
                raise ValueError(f"{zid}: polygon 頂点 ({px},{py}) が frame の外")
        zones.append({
            "id": zid,
            "name": z["name"],
            "grade": z["grade"],
            "grade_label": z["grade_label"],
            "confidence": z["confidence"],
            "polygon": pts,
            "label_rx": z["label_rx"],
            "label_ry": z["label_ry"],
            "label": z["label"],
            "fill": z["fill"],
            "stroke": z["stroke"],
            "basis": z["basis"],
            "note": z["note"],
            "citations": [make_citation(f"{zid}:{j + 1}", c) for j, c in enumerate(z.get("citations", []))],
        })
    if len(zones) != 3:
        raise ValueError(f"zones は3区画（南曲・中曲・北曲）である必要がある: {len(zones)}")
    zone_conf_counts = Counter(z["confidence"] for z in zones)

    def point_in_polygon(px: float, py: float, poly: list[list[float]]) -> bool:
        inside = False
        j = len(poly) - 1
        for i in range(len(poly)):
            xi, yi = poly[i]
            xj, yj = poly[j]
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-15) + xi):
                inside = not inside
            j = i
        return inside

    zone_by_id = {z["id"]: z for z in zones}
    role_counts = Counter()
    conf_counts = Counter()
    zone_counts = Counter()
    persons = []
    episodes_total = 0
    for i, p in enumerate(spec["persons"]):
        pid = p.get("id") or f"beili-person-{i + 1:03d}"
        if p["role"] not in VALID_ROLES:
            raise ValueError(f"{pid}: role が不正: {p['role']!r}")
        if p["confidence"] not in VALID_CONF or p["confidence"] == "高":
            raise ValueError(f"{pid}: 人物の confidence は中〜低（{p['confidence']!r}）")
        rx, ry = float(p["rx"]), float(p["ry"])
        if not (frame_poly[0] <= rx <= frame_poly[2] and frame_poly[1] <= ry <= frame_poly[3]):
            raise ValueError(f"{pid}: 配置 ({rx},{ry}) が frame の外")
        zid = p.get("zone_id")
        if zid is not None:
            if zid not in zone_by_id:
                raise ValueError(f"{pid}: zone_id {zid!r} が存在しない")
            if not point_in_polygon(rx, ry, zone_by_id[zid]["polygon"]):
                raise ValueError(f"{pid}: 配置 ({rx},{ry}) が zone {zid} の polygon 外")
        else:
            if p["confidence"] != "低":
                raise ValueError(f"{pid}: 曲記載なし/前曲/客の人物は confidence 低とする: {p['confidence']!r}")
        eps_in = p.get("episodes") or []
        if not eps_in:
            raise ValueError(f"{pid}: episodes が空")
        episodes = []
        for j, ep in enumerate(eps_in):
            episodes.append({
                "id": f"beili-ep-{episodes_total + 1:03d}",
                "title": ep["title"],
                "summary": ep["summary"],
                "anchor": make_citation(f"{pid}:ep{j + 1}", ep),
            })
            episodes_total += 1
        persons.append({
            "id": pid,
            "name": p["name"],
            "alias": p.get("alias") or "",
            "role": p["role"],
            "role_short": p["role_short"],
            "zone_id": zid,
            "zone_name": p.get("zone_name") or (zone_by_id[zid]["name"] if zid else "曲名記載なし"),
            "rx": rx,
            "ry": ry,
            "confidence": p["confidence"],
            "basis": p["basis"],
            "anchor": make_citation(pid, p["anchor"]),
            "bio": p["bio"],
            "episodes": episodes,
        })
        role_counts[p["role"]] += 1
        conf_counts[p["confidence"]] += 1
        zone_counts[zid or "unassigned"] += 1

    if len({p["id"] for p in persons}) != len(persons):
        raise ValueError("人物 id が重複")

    place_citations = []
    seen_places = set()
    for i, pc in enumerate(spec.get("place_citations", [])):
        place_id = pc["place_id"]
        if place_id in seen_places:
            raise ValueError(f"place_citations の place_id 重複: {place_id}")
        seen_places.add(place_id)
        place_citations.append({
            "place_id": place_id,
            "place_name": pc["place_name"],
            "beili_name": pc["beili_name"],
            "relation": pc["relation"],
            "citations": [make_citation(f"{place_id}:{j + 1}", c) for j, c in enumerate(pc["citations"])],
        })

    counts = {
        "zones": len(zones),
        "zones_by_confidence": {k: zone_conf_counts.get(k, 0) for k in ("高", "中", "低")},
        "persons": len(persons),
        "by_role": {role: role_counts.get(role, 0) for role in VALID_ROLES},
        "by_confidence": {k: conf_counts.get(k, 0) for k in ("高", "中", "低")},
        "by_zone": {
            **{z["id"]: zone_counts.get(z["id"], 0) for z in zones},
            "unassigned": zone_counts.get("unassigned", 0),
        },
        "episodes": episodes_total,
        "place_citations": len(place_citations),
    }

    doc = {
        "_generated": "自動生成・手編集禁止: このファイルは scripts/generate_beili.py が data/beili_spec.json と ../../北里志/原文/行対応表.json から生成した。直接編集しない。",
        "_note": "Issue #6 平康坊「北里（三曲）」レイヤー。『長安志』由来の施設700件とは別レイヤーとして、『北里志』の三曲模式区画（位置は推定・確度中〜低）、主要人物31名（妓女19・假母2・客・官人・文人10）、エピソード60件を収録する。原文句は北里志の行対応表に照合済み。既存施設（菩提寺＝保唐寺）へは出典のみ追加し、重複マーカーは作らない。",
        "schema_version": "1.0",
        "generated_at": GENERATED_AT,
        "source": {
            "title": "北里志",
            "author": "唐・孫棨",
            "original_table": "../../北里志/原文/行対応表.json",
            "translation_json": "../../北里志/和訳/北里志_和訳.json",
            "translation_page": "../../北里志/index.html",
            "anchor_scheme": "和訳ページの各行アンカー #L###（例: #L057）",
        },
        "layer": layer,
        "frame": frame,
        "counts": counts,
        "zones": zones,
        "persons": persons,
        "place_citations": place_citations,
    }

    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[WRITE] data/beili.json ({OUT_PATH.stat().st_size} bytes)")
    print(f"zones={counts['zones']} persons={counts['persons']} episodes={counts['episodes']} place_citations={counts['place_citations']}")
    print(f"by_role={counts['by_role']} by_confidence={counts['by_confidence']} by_zone={counts['by_zone']}")
    print("RESULT: OK — beili.json を生成")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

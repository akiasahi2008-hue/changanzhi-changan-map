#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Issue #7: 既存施設への『寺塔記』『両京新記』出典を生成する。

入力（読み取り専用）:
  - data/external_sources_spec.json     編集用の正本（対応施設・原文句・行ID）
  - data/places.json                    既存施設（place_id）の存在確認
  - ../../寺塔記/原文/行対応表.json・和訳/寺塔記_和訳.json
  - ../../両京新記/原文/行対応表.json・和訳/兩京新記_和訳.json
出力:
  - data/external_sources.json          公開用ランタイム JSON（自動生成・手編集禁止）

原文句（quote）は行対応表の該当行に完全な部分文字列として含まれること、および
和訳JSONの original に部分文字列として含まれることを検査し、不一致があれば
書き出さずに終了コード 1 で失敗する。原文の表記は一切書き換えない。
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "data" / "external_sources_spec.json"
PLACES_PATH = ROOT / "data" / "places.json"
OUT_PATH = ROOT / "data" / "external_sources.json"
ROOT_PARENT2 = ROOT.parent.parent
SOURCES = {
    "sitaji": {
        "id": "sitaji",
        "name": "寺塔記",
        "title": "寺塔記",
        "author": "唐・段成式",
        "translation_base": "../../寺塔記/index.html",
        "source_table": ROOT_PARENT2 / "寺塔記" / "原文" / "行対応表.json",
        "translation_json": ROOT_PARENT2 / "寺塔記" / "和訳" / "寺塔記_和訳.json",
        "gis_table": ROOT_PARENT2 / "寺塔記" / "解説" / "GIS対応表.json",
    },
    "ryokyo": {
        "id": "ryokyo",
        "name": "両京新記",
        "title": "両京新記",
        "author": "唐・韋述",
        "translation_base": "../../両京新記/index.html",
        "source_table": ROOT_PARENT2 / "両京新記" / "原文" / "行対応表.json",
        "translation_json": ROOT_PARENT2 / "両京新記" / "和訳" / "兩京新記_和訳.json",
        "gis_table": ROOT_PARENT2 / "両京新記" / "解説" / "GIS対応表.json",
    },
}
GENERATED_AT = "2026-12-29"
# identification の区分（原文・対応表の表現をそのまま保持。推定同定は断定しない）
IDENT_REQUIRES_KAKU = ("要確認", "推定", "位置未確認", "関連記載")
EXPECTED_COUNTS = {
    "sitaji_places": 11,
    "ryokyo_places": 71,
    "places_total": 82,
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def line_number(line_id: str) -> int:
    if not isinstance(line_id, str) or len(line_id) != 4 or not line_id.startswith("L") or not line_id[1:].isdigit():
        raise ValueError(f"行IDの形式が不正: {line_id!r}")
    return int(line_id[1:])


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    spec = load_json(SPEC_PATH)
    places_doc = load_json(PLACES_PATH)
    place_by_id = {p["id"]: p for p in places_doc.get("places", [])}

    src_data = {}
    for sid, meta in SOURCES.items():
        for key in ("source_table", "translation_json"):
            if not Path(meta[key]).exists():
                raise SystemExit(f"ERROR: {meta[key]} が存在しない（正本フォルダを確認）")
        src_rows = load_json(Path(meta["source_table"]))["rows"]
        trans_rows = load_json(Path(meta["translation_json"]))["rows"]
        src_data[sid] = {
            "meta": meta,
            "source_by_id": {r["line_id"]: r for r in src_rows},
            "trans_by_id": {r["line_id"]: r for r in trans_rows},
        }

    def make_citation(owner: str, sid: str, data: dict) -> dict:
        line_id = data.get("anchor")
        quote = data.get("quote")
        sd = src_data[sid]
        if line_id not in sd["source_by_id"]:
            raise ValueError(f"{owner}: 行ID {line_id!r} が {sid} の行対応表にない")
        if line_id not in sd["trans_by_id"]:
            raise ValueError(f"{owner}: 行ID {line_id!r} が {sid} の和訳 JSON にない")
        if not isinstance(quote, str) or not quote:
            raise ValueError(f"{owner}: quote が空")
        src = sd["source_by_id"][line_id]
        if quote not in src["text"]:
            raise ValueError(f"{owner}: quote が {line_id} の原文に含まれない\n  quote={quote!r}\n  line ={src['text']!r}")
        if quote not in (sd["trans_by_id"][line_id].get("original") or ""):
            raise ValueError(f"{owner}: quote が和訳 JSON の {line_id} 原文に含まれない")
        return {
            "line_id": line_id,
            "line": line_number(line_id),
            "section": src.get("section") or "",
            "subsection": src.get("subsection") or "",
            "kind": src.get("kind") or "",
            "source_text": quote,
            "translation_url": f"{sd['meta']['translation_base']}#{line_id}",
        }

    place_citations = []
    seen_places = set()
    by_source = Counter()
    ident_counts = Counter()
    art_places = 0
    for i, sp in enumerate(spec.get("places", [])):
        pid = sp.get("place_id")
        sid = sp.get("source_id")
        if sid not in SOURCES:
            raise ValueError(f"places[{i}] {pid}: source_id が不正: {sid!r}")
        if pid in seen_places:
            raise ValueError(f"places[{i}]: place_id 重複: {pid}")
        if pid not in place_by_id:
            raise ValueError(f"places[{i}]: place_id {pid!r} が places.json にない")
        place = place_by_id[pid]
        if place.get("name") != sp.get("place_name"):
            raise ValueError(f"{pid}: place_name が places.json と不一致: {place.get('name')!r} != {sp.get('place_name')!r}")
        seen_places.add(pid)
        ident = sp.get("ident_kind") or ""
        if not ident:
            raise ValueError(f"{pid}: ident_kind が空")
        cites = [make_citation(f"{pid}:{sid}:{j + 1}", sid, c) for j, c in enumerate(sp.get("citations", []))]
        if not cites:
            raise ValueError(f"{pid}: citations が空")
        art_ids = sp.get("art_line_ids") or []
        cite_ids = {c["line_id"] for c in cites}
        for lid in art_ids:
            if lid not in cite_ids:
                raise ValueError(f"{pid}: art_line_ids {lid} が citations にない")
        meta = SOURCES[sid]
        rel_sources = {
            "sitaji": "寺塔記",
            "ryokyo": "両京新記",
        }
        place_citations.append({
            "place_id": pid,
            "place_name": place["name"],
            "kind": place.get("kind") or "",
            "fang_id": place.get("fang_id"),
            "source_id": sid,
            "source_name": rel_sources[sid],
            "entry_name": sp.get("entry_name") or place["name"],
            "temple_id": sp.get("temple_id") or "",
            "section": sp.get("section") or "",
            "lines": sp.get("lines") or "",
            "ident_kind": ident,
            "note": sp.get("note") or "",
            "relation": sp.get("relation") or "",
            "description": sp.get("description") or "",
            "art_line_ids": art_ids,
            "art_desc": sp.get("art_desc") or "",
            "citations": cites,
        })
        by_source[sid] += 1
        ident_counts[ident] += 1
        if art_ids:
            art_places += 1

    for key, expected in EXPECTED_COUNTS.items():
        actual = {"sitaji_places": by_source["sitaji"], "ryokyo_places": by_source["ryokyo"],
                  "places_total": len(place_citations)}[key]
        if actual != expected:
            raise ValueError(f"{key} が確定値 {expected} でない: {actual}")

    counts = {
        "places_total": len(place_citations),
        "by_source": {"sitaji": by_source["sitaji"], "ryokyo": by_source["ryokyo"]},
        "by_ident": dict(sorted(ident_counts.items())),
        "citations": sum(len(pc["citations"]) for pc in place_citations),
        "art_places": art_places,
    }

    doc = {
        "_generated": "自動生成・手編集禁止: このファイルは scripts/generate_external_sources.py が data/external_sources_spec.json と ../../寺塔記・../../両京新記 の行対応表から生成した。直接編集しない。",
        "_note": "Issue #7 既存施設への『寺塔記』『両京新記』出典追加。対応する既存施設カード（『長安志』由来の施設700件）に出典節を追加するもので、新規マーカーは置かない。原文句は両書の行対応表・和訳JSONに照合済みで原文表記のまま。推定同定・坊歸屬の食い違いは ident_kind と note に「と見られる」「要確認」等で明記し、断定しない。",
        "schema_version": "1.0",
        "generated_at": GENERATED_AT,
        "sources": {
            sid: {
                "id": meta["id"], "name": meta["name"], "title": meta["title"], "author": meta["author"],
                "translation_base": meta["translation_base"],
                "anchor_scheme": "和訳ページの各行アンカー #L###（例: #L057）",
            }
            for sid, meta in SOURCES.items()
        },
        "counts": counts,
        "place_citations": place_citations,
    }
    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[WRITE] data/external_sources.json ({OUT_PATH.stat().st_size} bytes)")
    print(f"places_total={counts['places_total']} by_source={counts['by_source']} citations={counts['citations']} art_places={counts['art_places']}")
    print(f"by_ident={counts['by_ident']}")
    print("RESULT: OK — external_sources.json を生成")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

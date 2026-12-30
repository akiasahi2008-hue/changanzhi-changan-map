#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Issue #9: 既存施設・坊カードへの『唐兩京城坊考』出典を生成する。

入力（読み取り専用）:
  - data/tangliangjing_spec.json                   編集用の正本（対応施設・坊・原文句・行ID）
  - data/places.json・data/fang.json               既存施設（place-*）・坊（fang-*）の存在確認
  - ../../唐兩京城坊考/原文/行対応表.json            原文字キスト・巻・行ID・source_layer（徐松原文／張穆校補／程鴻詔校補記）
  - ../../唐兩京城坊考/和訳/唐兩京城坊考_和訳.json   和訳・原文の存在確認・source_layer
  - ../../唐兩京城坊考/解説/GIS対応表_長安.json      対応表（対応・推定同定）との一致確認
出力:
  - data/tangliangjing.json                         公開用ランタイム JSON（自動生成・手編集禁止）

原文句（quote）は行対応表の該当行に完全な部分文字列として含まれること、および
和訳JSONの original に部分文字列として含まれることを検査し、不一致があれば
書き出さずに終了コード 1 で失敗する。原文の表記は一切書き換えない。

『唐兩京城坊考』は清・徐松の考証（道光刊）に、張穆の校補、程鴻詔の校補記を加えた
清代の考証書（唐代同時代の記録ではない二次編纂）。引用行ごとに source_layer を明記し、
「徐松原文」「張穆校補」「程鴻詔校補記」を区別する。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "data" / "tangliangjing_spec.json"
PLACES_PATH = ROOT / "data" / "places.json"
FANG_PATH = ROOT / "data" / "fang.json"
OUT_PATH = ROOT / "data" / "tangliangjing.json"
TLJ_ROOT = ROOT.parent.parent / "唐兩京城坊考"
SOURCE_TABLE = TLJ_ROOT / "原文" / "行対応表.json"
TRANSLATION_JSON = TLJ_ROOT / "和訳" / "唐兩京城坊考_和訳.json"
GIS_JSON = TLJ_ROOT / "解説" / "GIS対応表_長安.json"
TRANSLATION_BASE = "../../唐兩京城坊考/index.html"
GENERATED_AT = "2026-12-30"
# 対応表の status 語との対応（GIS対応表_長安.json 内の status 文字列そのまま）
STATUS_MATCH = "対応"
STATUS_EST = "推定同定（要確認）"
VALID_CITE_KIND = ("対応記載",)
VALID_SOURCE_LAYERS = ("徐松原文", "張穆校補", "程鴻詔校補記")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def line_number(line_id: str) -> int:
    if not isinstance(line_id, str) or len(line_id) != 5 or not line_id.startswith("L") or not line_id[1:].isdigit():
        raise ValueError(f"行IDの形式が不正: {line_id!r}")
    return int(line_id[1:])


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    spec = load_json(SPEC_PATH)
    places_doc = load_json(PLACES_PATH)
    fang_doc = load_json(FANG_PATH)
    place_by_id = {p["id"]: p for p in places_doc.get("places", [])}
    fang_by_id = {f["id"]: f for f in fang_doc.get("fangs", [])}

    for p in (SOURCE_TABLE, TRANSLATION_JSON, GIS_JSON):
        if not p.exists():
            raise SystemExit(f"ERROR: {p} が存在しない（唐兩京城坊考フォルダを確認）")
    source_rows = load_json(SOURCE_TABLE)["rows"]
    trans_rows = load_json(TRANSLATION_JSON)["rows"]
    src_by_id = {r["line_id"]: r for r in source_rows}
    trans_by_id = {r["line_id"]: r for r in trans_rows}

    def make_citation(owner: str, data: dict) -> dict:
        line_id = data.get("anchor")
        quote = data.get("quote")
        if line_id not in src_by_id:
            raise ValueError(f"{owner}: 行ID {line_id!r} が行対応表にない")
        if line_id not in trans_by_id:
            raise ValueError(f"{owner}: 行ID {line_id!r} が和訳 JSON にない")
        if not isinstance(quote, str) or not quote:
            raise ValueError(f"{owner}: quote が空")
        src = src_by_id[line_id]
        tr = trans_by_id[line_id]
        if quote not in src["text"]:
            raise ValueError(f"{owner}: quote が {line_id} の原文に含まれない\n  quote={quote!r}\n  line ={src['text']!r}")
        if quote not in (tr.get("original") or ""):
            raise ValueError(f"{owner}: quote が和訳 JSON の {line_id} 原文に含まれない")
        cite_kind = data.get("kind")
        if cite_kind not in VALID_CITE_KIND:
            raise ValueError(f"{owner}: kind が不正: {cite_kind!r}")
        layer = src.get("source_layer") or ""
        if layer not in VALID_SOURCE_LAYERS:
            raise ValueError(f"{owner}: source_layer が不正: {layer!r}")
        if tr.get("source_layer") != layer:
            raise ValueError(f"{owner}: 行対応表と和訳JSONの source_layer が不一致: {layer!r} != {tr.get('source_layer')!r}")
        return {
            "line_id": line_id,
            "line": line_number(line_id),
            "volume": src.get("volume") or "",
            "kind": cite_kind,
            "source_layer": layer,
            "source_text": quote,
            "translation_url": f"{TRANSLATION_BASE}#{line_id}",
        }

    # GIS対応表（長安・巻一〜四）から、対応・推定同定の (gis_id, status, refs) を集める
    gis = load_json(GIS_JSON)
    gis_by_id: dict[str, set[str]] = {}
    gis_unlisted_places = 0
    gis_unlisted_fangs = 0
    gis_unlisted_cats: Counter = Counter()
    for key, kind in (("fang_matches", "fang"), ("place_matches", "place")):
        for e in gis.get(key, []):
            st = e.get("status")
            if st in ("対応", "推定同定"):
                gis_by_id.setdefault(e.get("gis_id") or "", set()).add(
                    STATUS_MATCH if st == "対応" else STATUS_EST
                )
            elif st == "未収録":
                if kind == "fang":
                    gis_unlisted_fangs += 1
                else:
                    gis_unlisted_places += 1
                    gis_unlisted_cats[e.get("category") or "(none)"] += 1

    items_out = []
    seen = set()
    by_kind = Counter()
    by_status = Counter()
    by_cite_kind = Counter()
    by_source_layer = Counter()
    by_place_layer = Counter()
    by_fang_layer = Counter()
    for i, sp in enumerate(spec.get("items", [])):
        gid = sp.get("gis_id")
        kind = sp.get("target_kind")
        if kind not in ("place", "fang"):
            raise ValueError(f"items[{i}]: target_kind が不正: {kind!r}")
        if gid in seen:
            raise ValueError(f"items[{i}]: gis_id 重複: {gid}")
        seen.add(gid)
        if kind == "place":
            rec = place_by_id.get(gid)
            if rec is None:
                raise ValueError(f"{gid}: places.json に存在しない")
            if rec.get("name") != sp.get("target_name"):
                raise ValueError(f"{gid}: target_name が places.json と不一致: {rec.get('name')!r} != {sp.get('target_name')!r}")
        else:
            rec = fang_by_id.get(gid)
            if rec is None:
                raise ValueError(f"{gid}: fang.json に存在しない")
            if rec.get("name") != sp.get("target_name"):
                raise ValueError(f"{gid}: target_name が fang.json と不一致: {rec.get('name')!r} != {sp.get('target_name')!r}")
        status = sp.get("status")
        if status not in (STATUS_MATCH, STATUS_EST):
            raise ValueError(f"{gid}: status が不正: {status!r}")
        # GIS対応表の status と一致すること（推定同定を対応と偽らない）
        gis_status = gis_by_id.get(gid, set())
        if status not in gis_status:
            raise ValueError(f"{gid}: status {status!r} が GIS対応表の {sorted(gis_status)!r} にない")
        cites = [make_citation(f"{gid}:{j + 1}", c) for j, c in enumerate(sp.get("citations", []))]
        if not cites:
            raise ValueError(f"{gid}: citations が空")
        rel = sp.get("relation") or ""
        if status == STATUS_EST and not any(k in rel for k in ("要確認", "と見られる")):
            raise ValueError(f"{gid}: 推定同定なのに relation に「要確認」「と見られる」がない")
        layers = sorted({c["source_layer"] for c in cites})
        items_out.append({
            "gis_id": gid,
            "target_kind": kind,
            "target_name": sp.get("target_name"),
            "category": sp.get("category") or "",
            "status": status,
            "entry_name": sp.get("entry_name") or sp.get("target_name"),
            "volumes": sp.get("volumes") or [],
            "lines": sp.get("lines") or "",
            "source_layers": layers,
            "relation": rel,
            "note": sp.get("note") or "",
            "citations": cites,
        })
        by_kind[kind] += 1
        by_status[status] += 1
        for c in cites:
            by_cite_kind[c["kind"]] += 1
            by_source_layer[c["source_layer"]] += 1
            (by_place_layer if kind == "place" else by_fang_layer)[c["source_layer"]] += 1

    counts = {
        "items": len(items_out),
        "by_kind": {"place": by_kind["place"], "fang": by_kind["fang"]},
        "by_status": {STATUS_MATCH: by_status[STATUS_MATCH], STATUS_EST: by_status[STATUS_EST]},
        "by_citation_kind": {k: by_cite_kind[k] for k in VALID_CITE_KIND},
        "by_source_layer": {k: by_source_layer[k] for k in VALID_SOURCE_LAYERS},
        "by_source_layer_place": {k: by_place_layer[k] for k in VALID_SOURCE_LAYERS},
        "by_source_layer_fang": {k: by_fang_layer[k] for k in VALID_SOURCE_LAYERS},
        "citations": sum(len(x["citations"]) for x in items_out),
        "unlisted_places": gis_unlisted_places,
        "unlisted_fangs": gis_unlisted_fangs,
    }
    expected = spec.get("expected_counts") or {}
    for key in ("items", "citations"):
        if key in expected and counts[key] != expected[key]:
            raise ValueError(f"expected_counts.{key} {expected[key]} != 実数 {counts[key]}")
    for key in ("by_kind", "by_status", "by_citation_kind", "by_source_layer"):
        if key in expected and counts[key] != expected[key]:
            raise ValueError(f"expected_counts.{key} {expected[key]!r} != {counts[key]!r}")

    doc = {
        "_generated": "自動生成・手編集禁止: このファイルは scripts/generate_tangliangjing.py が data/tangliangjing_spec.json と ../../唐兩京城坊考/原文/行対応表.json・和訳/唐兩京城坊考_和訳.json から生成した。直接編集しない。",
        "_note": "Issue #9 既存施設・坊カードへの『唐兩京城坊考』出典追加。清・徐松『唐兩京城坊考』（長安・巻一〜四）の対応記載を、既存の施設カード（place-*）・坊カード（fang-*）に出典節として追加するもので、新規マーカーは置かない。『唐兩京城坊考』は清代の考証書（徐松原文・張穆校補・程鴻詔校補記の二次編纂）であり、同時代の記録ではない。引用行ごとに source_layer（徐松原文／張穆校補／程鴻詔校補記）を区別する。原文句は行対応表・和訳JSONに照合済みで原文表記のまま。推定同定は「推定同定（要確認）」と明記し、断定しない。",
        "schema_version": "1.0",
        "generated_at": GENERATED_AT,
        "source": {
            "id": "tangliangjingjing",
            "name": "唐兩京城坊考",
            "title": "唐兩京城坊考",
            "author": "清・徐松（張穆校補・程鴻詔校補記）",
            "era": "清（道光刊・考証書）",
            "scope": "長安・巻一〜四",
            "translation_base": TRANSLATION_BASE,
            "anchor_scheme": "和訳ページの各行アンカー #L####（例: #L0752）",
            "source_layers": list(VALID_SOURCE_LAYERS),
            "note": "唐代同時代の記録ではなく、清代の考証書（二次編纂）。徐松原文・張穆校補・程鴻詔校補記の3層を引用行ごとに区別して表示する。",
        },
        "counts": counts,
        "unlisted": {
            "places": {"total": gis_unlisted_places, "by_category": dict(sorted(gis_unlisted_cats.items(), key=lambda kv: (-kv[1], kv[0])))},
            "fangs": {"total": gis_unlisted_fangs},
        },
        "gis_summary": {
            "fang": gis.get("fang_summary"),
            "place": gis.get("place_summary"),
            "note": gis.get("note"),
        },
        "items": items_out,
    }
    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[WRITE] data/tangliangjing.json ({OUT_PATH.stat().st_size} bytes)")
    print(f"items={counts['items']} by_kind={counts['by_kind']} by_status={counts['by_status']} citations={counts['citations']} by_source_layer={counts['by_source_layer']}")
    print(f"unlisted places={gis_unlisted_places} fangs={gis_unlisted_fangs} cats={len(gis_unlisted_cats)}")
    print("RESULT: OK — tangliangjing.json を生成")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

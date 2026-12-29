#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Issue #8: 既存施設・坊カードへの『類編長安志』出典を生成する。

入力（読み取り専用）:
  - data/ruibian_spec.json                   編集用の正本（対応施設・坊・原文句・行ID）
  - data/places.json・data/fang.json         既存施設（place-*）・坊（fang-*）の存在確認
  - ../../類編長安志/原文/行対応表.json         原文字キスト・巻・行ID
  - ../../類編長安志/和訳/類編長安志_和訳.json    和訳・訳文・原文の存在確認
  - ../../類編長安志/解説/GIS対応表*.json      対応表（対応・推定同定）との一致確認
出力:
  - data/ruibian.json                         公開用ランタイム JSON（自動生成・手編集禁止）

原文句（quote）は行対応表の該当行に完全な部分文字列として含まれること、および
和訳JSONの original に部分文字列として含まれることを検査し、不一致があれば
書き出さずに終了コード 1 で失敗する。原文の表記は一切書き換えない。

『類編長安志』は元・駱天驤が『長安志』を増補・類編した元代の書（二次編纂）。
同時代の記録（『長安志』『両京新記』『寺塔記』『北里志』）とは出典の性質が異なるため、
「元代の考訂・増補（二次編纂）」として別出典の出典節に表示する。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "data" / "ruibian_spec.json"
PLACES_PATH = ROOT / "data" / "places.json"
FANG_PATH = ROOT / "data" / "fang.json"
OUT_PATH = ROOT / "data" / "ruibian.json"
RUIBIAN_ROOT = ROOT.parent.parent / "類編長安志"
SOURCE_TABLE = RUIBIAN_ROOT / "原文" / "行対応表.json"
TRANSLATION_JSON = RUIBIAN_ROOT / "和訳" / "類編長安志_和訳.json"
GIS_DIR = RUIBIAN_ROOT / "解説"
TRANSLATION_BASE = "../../類編長安志/index.html"
GENERATED_AT = "2026-12-30"
# 対応表の status 語との対応（対応表ファイル内の status 文字列そのまま）
STATUS_MATCH = "対応"
STATUS_EST = "推定同定（要確認）"
VALID_CITE_KIND = ("対応記載", "新説")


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

    for p in (SOURCE_TABLE, TRANSLATION_JSON, GIS_DIR):
        if not p.exists():
            raise SystemExit(f"ERROR: {p} が存在しない（類編長安志フォルダを確認）")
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
        if quote not in src["text"]:
            raise ValueError(f"{owner}: quote が {line_id} の原文に含まれない\n  quote={quote!r}\n  line ={src['text']!r}")
        if quote not in (trans_by_id[line_id].get("original") or ""):
            raise ValueError(f"{owner}: quote が和訳 JSON の {line_id} 原文に含まれない")
        cite_kind = data.get("kind")
        if cite_kind not in VALID_CITE_KIND:
            raise ValueError(f"{owner}: kind が不正: {cite_kind!r}")
        return {
            "line_id": line_id,
            "line": line_number(line_id),
            "volume": src.get("volume") or "",
            "kind": cite_kind,
            "source_text": quote,
            "translation_url": f"{TRANSLATION_BASE}#{line_id}",
        }

    # GIS対応表（全巻）から、対応・推定同定の (gis_id, status, refs) を集める
    gis_rows = []
    for gf in sorted(GIS_DIR.glob("GIS対応表*.json")):
        d = load_json(gf)
        vol = re.sub(r"^GIS対応表_?|\.json$", "", gf.name) or "巻首巻一"
        for ek, items in (("entry", d.get("entries", [])), ("fang", d.get("fang_entries", []))):
            for e in items:
                if e.get("status") in (STATUS_MATCH, STATUS_EST):
                    gis_rows.append({"file": gf.name, "volume": vol, "entry_kind": ek, **e})
    gis_by_id: dict[str, list[dict]] = {}
    for g in gis_rows:
        gis_by_id.setdefault(g.get("gis_id") or "", []).append(g)

    items_out = []
    seen = set()
    by_kind = Counter()
    by_status = Counter()
    by_cite_kind = Counter()
    art_places = 0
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
        gis_status = {g.get("status") for g in gis_by_id.get(gid, [])}
        if status not in gis_status:
            raise ValueError(f"{gid}: status {status!r} が GIS対応表の {sorted(gis_status)!r} にない")
        cites = [make_citation(f"{gid}:{j + 1}", c) for j, c in enumerate(sp.get("citations", []))]
        if not cites:
            raise ValueError(f"{gid}: citations が空")
        rel = sp.get("relation") or ""
        if status == STATUS_EST and not any(k in rel for k in ("要確認", "と見られる")):
            raise ValueError(f"{gid}: 推定同定なのに relation に「要確認」「と見られる」がない")
        if any(c["kind"] == "新説" for c in cites) and "新説" not in rel and "新説" not in (sp.get("note") or ""):
            rel = rel + " 新説（駱氏の増補）による記載。"
        items_out.append({
            "gis_id": gid,
            "target_kind": kind,
            "target_name": sp.get("target_name"),
            "category": sp.get("category") or "",
            "status": status,
            "entry_name": sp.get("entry_name") or sp.get("target_name"),
            "volumes": sp.get("volumes") or [],
            "lines": sp.get("lines") or "",
            "relation": rel,
            "note": sp.get("note") or "",
            "citations": cites,
        })
        by_kind[kind] += 1
        by_status[status] += 1
        for c in cites:
            by_cite_kind[c["kind"]] += 1

    counts = {
        "items": len(items_out),
        "by_kind": {"place": by_kind["place"], "fang": by_kind["fang"]},
        "by_status": {STATUS_MATCH: by_status[STATUS_MATCH], STATUS_EST: by_status[STATUS_EST]},
        "by_citation_kind": {k: by_cite_kind[k] for k in VALID_CITE_KIND},
        "citations": sum(len(x["citations"]) for x in items_out),
    }
    expected = spec.get("expected_counts") or {}
    for key in ("items", "citations"):
        if key in expected and counts[key] != expected[key]:
            raise ValueError(f"expected_counts.{key} {expected[key]} != 実数 {counts[key]}")
    if "by_kind" in expected and counts["by_kind"] != expected["by_kind"]:
        raise ValueError(f"expected_counts.by_kind {expected['by_kind']!r} != {counts['by_kind']!r}")
    if "by_status" in expected and counts["by_status"] != expected["by_status"]:
        raise ValueError(f"expected_counts.by_status {expected['by_status']!r} != {counts['by_status']!r}")

    doc = {
        "_generated": "自動生成・手編集禁止: このファイルは scripts/generate_ruibian.py が data/ruibian_spec.json と ../../類編長安志/原文/行対応表.json から生成した。直接編集しない。",
        "_note": "Issue #8 既存施設・坊カードへの『類編長安志』出典追加。元・駱天驤『類編長安志』（宋敏求『長安志』を増補・類編した元代の二次編纂）の対応記載を、既存の施設カード（place-*）・坊カード（fang-*）に出典節として追加するもので、新規マーカーは置かない。原文句は類編長安志の行対応表・和訳JSONに照合済みで原文表記のまま。推定同定は「推定同定（要確認）」と明記し、断定しない。新説（駱氏の増補）は kind=新説 で区別する。",
        "schema_version": "1.0",
        "generated_at": GENERATED_AT,
        "source": {
            "id": "ruibian",
            "name": "類編長安志",
            "title": "類編長安志",
            "author": "元・駱天驤",
            "translation_base": TRANSLATION_BASE,
            "anchor_scheme": "和訳ページの各行アンカー #L####（例: #L0571）",
            "note": "『長安志』の元代増補・類編。二次編纂なので同時代の記録（『長安志』『両京新記』『寺塔記』『北里志』）とは別の出典レイヤーとして表示する。",
        },
        "counts": counts,
        "items": items_out,
    }
    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[WRITE] data/ruibian.json ({OUT_PATH.stat().st_size} bytes)")
    print(f"items={counts['items']} by_kind={counts['by_kind']} by_status={counts['by_status']} citations={counts['citations']} by_citation_kind={counts['by_citation_kind']}")
    print("RESULT: OK — ruibian.json を生成")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

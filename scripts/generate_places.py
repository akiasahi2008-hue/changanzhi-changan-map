#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data/places.json 生成スクリプト（T2-1/T2-2）

data/places_specs/ の抽出仕様（vol7〜10・areas・unplaced）と原文（巻6〜10）を照合し、
data/places.json を生成する。原文の地名・表記は保持し、source_text が原文行の
部分文字列であることを生成時に検査する（不一致があれば書き出さない）。

使い方: python scripts/generate_places.py
"""
import json, math, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPECS = ROOT / "data" / "places_specs"
SRC = ROOT.parent / "原文"
sys.stdout.reconfigure(encoding="utf-8")

ALLOWED_KINDS = ["宮殿", "官署", "寺", "観", "邸宅", "市場", "祠廟", "池園", "門", "橋", "その他"]


def parse_pos(pos: str):
    """Infer (rx, ry, confidence) from an original positional phrase."""
    if not pos or pos == "記載なし":
        return None  # handled later (center lattice)
    p = pos
    if p.startswith("坊") and "隅" not in p:
        if "西" in p and "南" in p:
            return 0.15, 0.85, "高"
        if "西" in p and "北" in p:
            return 0.15, 0.15, "高"
        if "東" in p and "南" in p:
            return 0.85, 0.85, "高"
        if "東" in p and "北" in p:
            return 0.85, 0.15, "高"
    if "隅" in p:
        if "西" in p and "南" in p:
            return 0.15, 0.85, "高"
        if "西" in p and "北" in p:
            return 0.15, 0.15, "高"
        if "東" in p and "南" in p:
            return 0.85, 0.85, "高"
        if "東" in p and "北" in p:
            return 0.85, 0.15, "高"
        if "西" in p:
            return 0.15, 0.5, "高"
        if "東" in p:
            return 0.85, 0.5, "高"
        if "南" in p:
            return 0.5, 0.85, "高"
        if "北" in p:
            return 0.5, 0.15, "高"
    if "盡一坊" in p or "全一坊" in p:
        return 0.5, 0.5, "中"
    if "半" in p:
        if "東" in p:
            return 0.68, 0.5, "中"
        if "西" in p:
            return 0.32, 0.5, "中"
        if "南" in p:
            return 0.5, 0.72, "中"
        if "北" in p:
            return 0.5, 0.28, "中"
    # gates
    gate_map = {
        ("西", "南"): (0.16, 0.68, "中"), ("西", "北"): (0.16, 0.34, "中"),
        ("東", "南"): (0.84, 0.68, "中"), ("東", "北"): (0.84, 0.34, "中"),
        ("南", "東"): (0.65, 0.87, "中"), ("南", "西"): (0.35, 0.87, "中"),
        ("北", "東"): (0.65, 0.13, "中"), ("北", "西"): (0.35, 0.13, "中"),
        ("北", "南"): (0.5, 0.2, "中"), ("南", "北"): (0.5, 0.75, "中"),
        ("西", "東"): (0.2, 0.5, "中"), ("東", "西"): (0.8, 0.5, "中"),
    }
    m = re.search(r"([東西南北])門之([東西南北])", p)
    if m:
        return gate_map[(m.group(1), m.group(2))]
    # streets / horizontal streets
    if "横街之北" in p or "横街北" in p:
        return 0.5, 0.3, "中"
    if "横街之南" in p or "横街南" in p:
        return 0.5, 0.68, "中"
    if "南街之北" in p:
        return 0.5, 0.72, "中"
    if "南街之南" in p:
        return 0.5, 0.9, "中"
    if "北街之東" in p:
        return 0.65, 0.22, "中"
    if "北街之西" in p:
        return 0.35, 0.22, "中"
    if "街東之北" in p or "街東北" in p:
        return 0.75, 0.35, "中"
    if "街西之北" in p or "街西北" in p:
        return 0.25, 0.35, "中"
    if "街南之東" in p or "街東之南" in p:
        return 0.72, 0.68, "中"
    if "街南之西" in p or "街西之南" in p:
        return 0.28, 0.68, "中"
    if "街北之東" in p:
        return 0.72, 0.32, "中"
    if "街北之西" in p:
        return 0.28, 0.32, "中"
    if p in ("街之北", "街北"):
        return 0.5, 0.32, "中"
    if p in ("街之南", "街南"):
        return 0.5, 0.68, "中"
    if "坊西" in p:
        return 0.25, 0.5, "中"
    if "坊東" in p:
        return 0.75, 0.5, "中"
    if "坊南" in p:
        return 0.5, 0.75, "中"
    if "坊北" in p:
        return 0.5, 0.25, "中"
    # relative direction like 寺東 / 廟北 / 觀西 / 宅西 / 隔街
    if "東" in p and len(p) <= 4:
        return 0.65, 0.5, "低"
    if "西" in p and len(p) <= 4:
        return 0.35, 0.5, "低"
    if "南" in p and len(p) <= 4:
        return 0.5, 0.68, "低"
    if "北" in p and len(p) <= 4:
        return 0.5, 0.35, "低"
    return 0.42, 0.42, "低"


def load_fang_line_map(fang_doc):
    """(vol, line) -> fang_id using the latest fang heading at or before line."""
    by_vol = {}
    for f in fang_doc["fangs"]:
        if f.get("line"):
            by_vol.setdefault(f["vol"], []).append((f["line"], f["id"]))
    for v in by_vol:
        by_vol[v].sort()
    def lookup(vol, line):
        cur = None
        for ln, fid in by_vol.get(vol, []):
            if ln <= line:
                cur = fid
            else:
                break
        return cur
    return lookup


def center_lattice(n):
    if n <= 0:
        return []
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    step = 0.055 if n <= 16 else 0.04
    out = []
    for i in range(n):
        r, c = divmod(i, cols)
        dx = (c - (cols - 1) / 2) * step
        dy = (r - (rows - 1) / 2) * step
        out.append((round(0.5 + dx, 3), round(0.5 + dy, 3)))
    return out


def merge_if_needed(a, b):
    return a


def main():
    fang_doc = json.loads((ROOT / "data/fang.json").read_text(encoding="utf-8"))
    areas_doc = json.loads((ROOT / "data/areas.json").read_text(encoding="utf-8"))
    fang_by_id = {f["id"]: f for f in fang_doc["fangs"]}
    area_by_id = {a["id"]: a for a in areas_doc["areas"]}
    line_map = load_fang_line_map(fang_doc)
    texts = {}
    for v in range(6, 11):
        texts[v] = (SRC / f"巻{v}.txt").read_text(encoding="utf-8").splitlines()

    specs = []
    for v in (7, 8, 9, 10):
        p = SPECS / f"vol{v}.json"
        if p.exists():
            arr = json.loads(p.read_text(encoding="utf-8"))
            for e in arr:
                e["_vol"] = v
                specs.append(e)
    pa = SPECS / "areas.json"
    if pa.exists():
        for e in json.loads(pa.read_text(encoding="utf-8")):
            e["_vol"] = e["vol"]
            e["_area_mode"] = True
            specs.append(e)

    # determine fang_id and unpositioned order
    nopos_by_fang = {}
    for e in specs:
        if e.get("_area_mode"):
            continue
        vol, line = e["_vol"], e["line"]
        fid = e.get("fang") or line_map(vol, line)
        if not fid:
            print(f"[WARN] no fang for vol{vol} line{line}: {e.get('name')}")
        e["_fang"] = fid
        if not e.get("pos"):
            nopos_by_fang.setdefault(fid, []).append(e)
    lattices = {fid: center_lattice(len(arr)) for fid, arr in nopos_by_fang.items()}
    counters = {fid: 0 for fid in nopos_by_fang}

    places = []
    unplaced = []
    errors = []
    warnings = []
    for e in specs:
        vol, line = e["_vol"], e["line"]
        lines = texts[vol]
        if not (1 <= line <= len(lines)):
            errors.append(f"line out of range: vol{vol} line{line}")
            continue
        full = lines[line - 1]
        src = e["source"]
        if not src:
            errors.append(f"empty source_text: vol{vol} L{line} {e.get('name')}")
        elif src not in full:
            errors.append(f"source_text not substring of vol{vol} L{line}: {src!r}\n  actual: {full[:70]}")
        name = e["name"]
        kind = e["kind"]
        if kind not in ALLOWED_KINDS:
            errors.append(f"bad kind {kind!r}: {name}")
        volname = f"巻{vol}"
        note = e.get("note") or ""
        b_extra = e.get("basis_extra") or ""
        if e.get("_area_mode"):
            aid = e["area"]
            a = area_by_id.get(aid)
            if not a or "rect" not in a:
                errors.append(f"area not found/rect required: {aid}")
                continue
            rx, ry = float(e["rx"]), float(e["ry"])
            conf = e.get("conf") or e.get("confidence") or "中"
            pos = e.get("pos", "")
            basis = (f"長安志 {volname} line{line}「{src}」；{aid} 内の相対位置（rx={rx:.2f}, ry={ry:.2f}）に配置。")
            if b_extra:
                basis += " " + b_extra
            rec = {
                "id": None, "name": name, "kind": kind,
                "fang_id": None, "area": aid,
                "pos_in_fang": None, "pos_in_area": pos,
                "rx": rx, "ry": ry,
                "vol": vol, "line": line, "source_text": src,
                "confidence": conf, "basis": basis,
            }
        else:
            fid = e["_fang"]
            if fid not in fang_by_id:
                errors.append(f"unknown fang {fid}: {name} v{vol} L{line}")
                continue
            pos = e.get("pos") or ""
            if pos == "記載なし":
                pos = ""
            if "rx" in e and e["rx"] is not None:
                rx, ry = float(e["rx"]), float(e["ry"])
                conf = e.get("conf") or e.get("confidence") or parse_pos(pos)[2] if parse_pos(pos) else (e.get("conf") or "低")
            else:
                parsed = parse_pos(pos)
                if parsed is None:
                    idx = counters[fid]
                    counters[fid] += 1
                    rx, ry = lattices[fid][idx]
                    conf = e.get("conf") or "低"
                else:
                    rx, ry, conf = parsed
                    if e.get("conf"):
                        conf = e["conf"]
            if not pos:
                pos_out = "記載なし"
                basis = (f"長安志 {volname} line{line}「{src}」；原文に位置表現なし。"
                         f"坊中心付近（rx={rx:.2f}, ry={ry:.2f}）に仮配置（推定）。")
            else:
                pos_out = pos
                basis = (f"長安志 {volname} line{line}「{src}」；原文位置表現「{pos}」を坊内"
                         f"（rx={rx:.2f}, ry={ry:.2f}）に配置。")
            if b_extra:
                basis += " " + b_extra
            rec = {
                "id": None, "name": name, "kind": kind,
                "fang_id": fid, "area": None,
                "pos_in_fang": pos_out, "pos_in_area": None,
                "rx": round(rx, 3), "ry": round(ry, 3),
                "vol": vol, "line": line, "source_text": src,
                "confidence": conf, "basis": basis,
            }
        if e.get("confidence"):
            rec["confidence"] = e["confidence"]
        if note:
            rec["note"] = note
        if e.get("status"):
            rec["status"] = e["status"]
        places.append(rec)

    # unplaced specs
    pu = SPECS / "unplaced.json"
    if pu.exists():
        for j, u in enumerate(json.loads(pu.read_text(encoding="utf-8")), 1):
            vol, line = u["vol"], u["line"]
            full = texts[vol][line - 1]
            src = u["source"]
            if src not in full:
                errors.append(f"unplaced source_text not substring vol{vol} L{line}: {src!r}")
            rec = {
                "id": f"unplaced-{j:04d}",
                "name": u["name"],
                "kind": u["kind"],
                "vol": vol,
                "line": line,
                "source_text": src,
                "fang_hint": u.get("fang_hint"),
                "status": u.get("status"),
                "confidence": u.get("confidence", "低"),
                "basis": u.get("basis"),
                "note": u.get("note", ""),
            }
            unplaced.append(rec)

    # sort places by vol,line (stable; spec order preserved within a line)
    places.sort(key=lambda p: (p["vol"], p["line"]))
    for i, p in enumerate(places, 1):
        p["id"] = f"place-{i:04d}"
    # metadata
    def count(pred):
        return sum(1 for p in places if pred(p))
    by_kind = {k: count(lambda p, k=k: p["kind"] == k) for k in ALLOWED_KINDS if count(lambda p, k=k: p["kind"] == k)}
    by_vol = {}
    for v in sorted({p["vol"] for p in places}):
        arr = [p for p in places if p["vol"] == v]
        by_vol[str(v)] = {
            "total": len(arr),
            "fang": sum(1 for p in arr if p["fang_id"]),
            "area": sum(1 for p in arr if p["area"]),
            "confidence": {c: sum(1 for p in arr if p["confidence"] == c) for c in ("高", "中", "低")},
            "kind": {k: sum(1 for p in arr if p["kind"] == k) for k in ALLOWED_KINDS if any(p["kind"] == k for p in arr)},
        }
    by_area = {}
    for aid in [a["id"] for a in areas_doc["areas"]]:
        n = sum(1 for p in places if p["area"] == aid)
        if n:
            by_area[aid] = n
    unplaced_by_vol = {}
    for u in unplaced:
        unplaced_by_vol[str(u["vol"])] = unplaced_by_vol.get(str(u["vol"]), 0) + 1
    doc = {
        "_generated": "自動生成・手編集禁止: このファイルは scripts/generate_places.py が data/places_specs/ と原文（巻6〜10）から生成した。直接編集しない。",
        "_note": ("T2-1/T2-2 坊内・区域内施設データ。原文の地名・表記を保持し、位置表現から rx/ry（0〜1）を付与。"
                  "rx は坊/区域の西→東、ry は北→南。位置表現のない坊内施設は坊中心付近に仮配置し confidence=低。"
                  "絶対座標は fang.json / areas.json の矩形から計算する。"),
        "schema_version": "1.0",
        "generated_at": "2026-12-29",
        "coordinate_definition": ("rx: 0=西端, 1=東端; ry: 0=北端, 1=南端（y南向き）。"
                                  "坊内施設は fang_id の rect、区域施設は area の rect に相対。"),
        "kind_values": ALLOWED_KINDS,
        "selection_criteria": [
            "対象は原文に固有の地名・施設名が立項されているもの（寺、観、邸宅、官署、祠廟、池園、市場、宮殿、門、橋、楼閣、亭、旧跡など）。",
            "坊名・街名・渠（運河）など線状・道路・行政区画そのものは原則として施設に含めず、必要に応じて施設の note に記す。",
            "「本○○宅」「後為○○」のように同一地の前身・後身が別名で記される場合は、双方を資料上の施設として記録し、basis/note に継承関係を明記する（例: 李思訓宅と九華觀）。",
            "位置表現は原文の語句を pos_in_fang / pos_in_area にそのまま保持する。隅・門の東西南北・街の東西南北・半・全一坊などの定型表現は parse 規則で rx/ry を決め、高〜中とする。",
            "「宅東」「寺西」「次北」などの相対表現は、直前に記載された基準施設からの推定として rx/ry を与え confidence を低（または中）とし、basis に推定根拠を明記する。",
            "位置表現のない施設は坊中心付近の格子状に仮配置し、confidence=低、pos_in_fang=「記載なし」、basis に「推定」と明記する。",
            "ある位置表現が列挙の先頭施設にのみ係る場合、後続の無修飾の施設には位置表現を継承させない（過剰推定を避け、記載なし・低とする）。",
            "坊外・城外・四坊別見・失坊名の施設は places に含めず unplaced_entries に status 付きで分離する（T2-1 の「未配置」集計対象）。",
            "外郭城門は巻7 L45〜L47の10門を area-outer・kind=門 として収録する（Issue #5）。位置は外郭矩形の辺上（南壁 ry=1.00、東壁 rx=1.00、西壁 rx=0.00、北壁 ry=0.00）とし、対応する街路軸の rx/ry を basis に、表示名と原文表記の関係を note に明記する。"
        ],
        "counts": {
            "total": len(places),
            "fang_places": count(lambda p: bool(p["fang_id"])),
            "area_places": count(lambda p: bool(p["area"])),
            "by_kind": by_kind,
            "by_confidence": {c: count(lambda p, c=c: p["confidence"] == c) for c in ("高", "中", "低")},
            "by_vol": by_vol,
            "by_area": by_area,
            "unplaced": len(unplaced),
            "unplaced_by_vol": unplaced_by_vol,
        },
        "unplaced_entries": unplaced,
        "places": places,
    }
    if errors:
        print(f"ERRORS: {len(errors)}")
        for er in errors[:60]:
            print(" -", er)
        return 1
    out = ROOT / "data/places.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}: places {len(places)} (fang {doc['counts']['fang_places']}, area {doc['counts']['area_places']}), unplaced {len(unplaced)}")
    for v, st in by_vol.items():
        print(f"  vol{v}: total {st['total']} (fang {st['fang']}, area {st['area']}) conf {st['confidence']} kind {st['kind']}")
    print("  by_area:", by_area, "unplaced_by_vol:", unplaced_by_vol)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T3-3: 公開用ランタイム JSON を生成する。

`data/` は編集・生成の正本であり FTP 公開対象から除外する（DESIGN.md §6）。
地図ページが実行時に読む JSON だけを `js/public_data/` へ複製し、FTP の
ホワイトリスト（js/）に含める。複製はバイト単位で同一とし、手編集禁止。

使い方:
  python -X utf8 scripts/build_public.py
  python -X utf8 scripts/build_public.py --check   # 差分があれば終了コード 1
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PUBLIC_DIR = ROOT / "js" / "public_data"
RUNTIME_FILES = ["fang.json", "areas.json", "places.json", "streets.json", "water.json", "beili.json", "external_sources.json", "ruibian.json", "tangliangjing.json"]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="data/ の公開用ランタイム JSON を js/public_data/ へ複製")
    parser.add_argument("--check", action="store_true", help="複製せず、js/public_data/ が data/ と一致するか確認")
    args = parser.parse_args()

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    diffs = 0
    for name in RUNTIME_FILES:
        src = DATA_DIR / name
        dst = PUBLIC_DIR / name
        if not src.exists():
            print(f"[MISSING] data/{name}")
            diffs += 1
            continue
        data = src.read_bytes()
        if args.check:
            if not dst.exists():
                print(f"[DIFF] js/public_data/{name} がない")
                diffs += 1
            elif dst.read_bytes() != data:
                print(f"[DIFF] js/public_data/{name} が data/{name} と不一致（scripts/build_public.py を再実行）")
                diffs += 1
        else:
            if not dst.exists() or dst.read_bytes() != data:
                dst.write_bytes(data)
                print(f"[COPY] data/{name} -> js/public_data/{name} ({len(data)} bytes)")
    if args.check:
        if diffs:
            print(f"RESULT: NG — {diffs} 件の差分")
            return 1
        print(f"RESULT: OK — {len(RUNTIME_FILES)} ファイルが data/ と一致")
        return 0
    print(f"RESULT: OK — js/public_data/ に {len(RUNTIME_FILES)} ファイルを同期")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

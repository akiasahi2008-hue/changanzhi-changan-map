#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""長安志 唐長安ミクロGIS 検証スクリプト（Phase 1 初版: T1-4／Phase 2: T2-1〜T2-4／Phase 3: T3-1〜T3-3／Issue #5・#6）

対象:
  data/fang.json   — 坊109・重なりなし・外郭内包・格子位置の過不足なし
  data/areas.json  — 区域10の基本構造・外郭内包（例外: 大明宮・芙蓉園）・区域相互の重なりなし
  data/fang_source.json との一致
  data/places.json — T2-1/T2-2 施設レコードの必須項目・原文照合・相対位置・区域/坊内包・件数整合・未配置
  data/streets.json / data/water.json — T3-1 街路5・水系7の必須項目・原文照合・形状・幅・確度・件数
  data/beili.json / data/beili_spec.json — Issue #6 北里（三曲）3区画・人物31名・エピソード60件・
                      『北里志』原文（行対応表）と和訳JSONの照合・和訳行アンカー・菩提寺（保唐寺）への出典追加
  js/public_data/  — T3-3 公開用ランタイム JSON が data/ とバイト一致
  guide.html / index.html — T3-2 OGP・canonical・noscript・ヘッダーリンク・確定値表示・古い件数なし
  LICENSE          — T3-2 ライセンスと出典表記
  scripts/ftp_upload.py — T3-3 ホワイトリスト方式・dry-run 一覧の範囲
  UI/検索配線     — T2-3/T2-4/T3-1/Issue #5・#6 の必要ファイル・参照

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
BEILI_JSON = ROOT / "data" / "beili.json"
BEILI_SPEC = ROOT / "data" / "beili_spec.json"
BEILI_GENERATOR = ROOT / "scripts" / "generate_beili.py"
BEILI_TRANSLATION_BASE = "../../北里志/index.html"
BEILI_SOURCE_TABLE = ROOT.parent.parent / "北里志" / "原文" / "行対応表.json"
BEILI_TRANSLATION_JSON = ROOT.parent.parent / "北里志" / "和訳" / "北里志_和訳.json"
PUBLIC_DATA_DIR = ROOT / "js" / "public_data"
PLACES_SPECS_DIR = ROOT / "data" / "places_specs"
PLACES_GENERATOR = ROOT / "scripts" / "generate_places.py"
PLACES_SPEC_FILES = ["vol7.json", "vol8.json", "vol9.json", "vol10.json", "areas.json", "unplaced.json"]
SOURCE_DIR = ROOT.parent / "原文"
ALLOWED_KINDS = ["宮殿", "官署", "寺", "観", "邸宅", "市場", "祠廟", "池園", "門", "橋", "その他"]
RUNTIME_FILES = ["fang.json", "areas.json", "places.json", "streets.json", "water.json", "beili.json", "external_sources.json", "ruibian.json", "tangliangjing.json"]
# Issue #6: 北里（三曲）レイヤー（『北里志』由来・別レイヤー）
EXPECTED_BEILI_ZONES = [
    # (id, name, grade, confidence)
    ("beili-nanqu", "南曲", "上等", "中"),
    ("beili-zhongqu", "中曲", "上等", "中"),
    ("beili-beiqu", "北曲", "下等", "低"),
]
EXPECTED_BEILI_ZONE_POLYGONS = {
    "beili-nanqu": [[0.655, 0.33], [0.915, 0.33], [0.915, 0.465], [0.655, 0.465]],
    "beili-zhongqu": [[0.655, 0.20], [0.915, 0.20], [0.915, 0.29], [0.655, 0.29]],
    "beili-beiqu": [[0.655, 0.07], [0.915, 0.07], [0.915, 0.165], [0.655, 0.165]],
}
EXPECTED_BEILI_ZONE_LABELS = {
    "beili-nanqu": (0.663, 0.457, "#c8557a", "#9c2f55"),
    "beili-zhongqu": (0.663, 0.282, "#a85fc0", "#7a3c96"),
    "beili-beiqu": (0.663, 0.157, "#6b7f9e", "#44566f"),
}
EXPECTED_BEILI_NAMES = [
    "天水仙哥", "楚兒", "鄭舉舉", "牙娘", "顏令賓", "鄭休範", "劉覃", "鄭光業", "趙為山",
    "孫龍光", "李文遠", "李標", "胡證", "裴思謙", "裴度", "楊妙兒", "王團兒", "萊兒",
    "永兒", "迎兒", "桂兒", "小潤", "福娘", "小福（能之）", "俞洛真", "王蘇蘇", "王蓮蓮",
    "小仙", "劉泰娘", "張住住", "小福（北曲王團兒の假女）",
]
EXPECTED_BEILI_EPISODE_COUNTS = {
    "天水仙哥": 3, "楚兒": 3, "鄭舉舉": 3, "牙娘": 2, "顏令賓": 3, "鄭休範": 2, "劉覃": 2,
    "鄭光業": 2, "趙為山": 2, "孫龍光": 1, "李文遠": 1, "李標": 2, "胡證": 2, "裴思謙": 1,
    "裴度": 1, "楊妙兒": 2, "王團兒": 2, "萊兒": 2, "永兒": 1, "迎兒": 1, "桂兒": 1,
    "小潤": 2, "福娘": 3, "小福（能之）": 2, "俞洛真": 3, "王蘇蘇": 2, "王蓮蓮": 2,
    "小仙": 1, "劉泰娘": 2, "張住住": 3, "小福（北曲王團兒の假女）": 1,
}
EXPECTED_BEILI_ROLES = ("妓女", "假母", "客・官人・文人")
EXPECTED_BEILI_BY_ROLE = {"妓女": 19, "假母": 2, "客・官人・文人": 10}
EXPECTED_BEILI_BY_CONFIDENCE = {"高": 0, "中": 6, "低": 25}
EXPECTED_BEILI_BY_ZONE = {"beili-nanqu": 4, "beili-zhongqu": 0, "beili-beiqu": 2, "unassigned": 25}
EXPECTED_BEILI_ZONES_BY_CONFIDENCE = {"高": 0, "中": 2, "低": 1}
EXPECTED_BEILI_ZONE_MEMBERS = {
    "beili-nanqu": ["天水仙哥", "顏令賓", "王蘇蘇", "張住住"],
    "beili-zhongqu": [],
    "beili-beiqu": ["劉泰娘", "小福（北曲王團兒の假女）"],
}
EXPECTED_BEILI_ROLE_SHORTS = {
    "妓女": {"妓女"}, "假母": {"假母"}, "客・官人・文人": {"官人", "客", "文人"},
}
EXPECTED_BEILI_EPISODES = 60
EXPECTED_BEILI_PLACE_CITATIONS = 1
BEILI_PLACE_ID = "place-0242"
BEILI_FANG_ID = "fang-025"
# Issue #7: 既存施設カードへの『寺塔記』『両京新記』出典追加（新規マーカーなし）
EXTERNAL_JSON = ROOT / "data" / "external_sources.json"
EXTERNAL_SPEC = ROOT / "data" / "external_sources_spec.json"
EXTERNAL_GENERATOR = ROOT / "scripts" / "generate_external_sources.py"
EXTERNAL_SOURCES = {
    "sitaji": {
        "name": "寺塔記",
        "translation_base": "../../寺塔記/index.html",
        "source_table": ROOT.parent.parent / "寺塔記" / "原文" / "行対応表.json",
        "translation_json": ROOT.parent.parent / "寺塔記" / "和訳" / "寺塔記_和訳.json",
        "gis_table": ROOT.parent.parent / "寺塔記" / "解説" / "GIS対応表.json",
    },
    "ryokyo": {
        "name": "両京新記",
        "translation_base": "../../両京新記/index.html",
        "source_table": ROOT.parent.parent / "両京新記" / "原文" / "行対応表.json",
        "translation_json": ROOT.parent.parent / "両京新記" / "和訳" / "兩京新記_和訳.json",
        "gis_table": ROOT.parent.parent / "両京新記" / "解説" / "GIS対応表.json",
    },
}
# 寺塔記11寺（place_id, 寺条ID, 寺条見出し, 同定区分）
EXPECTED_SITAJI = {
    "place-0149": ("T01", "靖恭坊大興善寺", "坊名の食い違い（要確認）"),
    "place-0340": ("T02", "長樂坊安國寺", "推定同定（要確認）"),
    "place-0154": ("T03", "光明寺", "対応（位置未確認）"),
    "place-0452": ("T04", "常樂坊趙景公寺", "対応"),
    "place-0451": ("T05", "道政坊寶應寺", "対応"),
    "place-0242": ("T06", "平康坊菩薩寺", "推定同定（要確認）"),
    "place-0223": ("T07", "光宅坊光宅寺", "対応"),
    "place-0257": ("T08", "宣陽坊靜域寺", "対応"),
    "place-0315": ("T09", "招國坊崇濟寺", "対応"),
    "place-0236": ("T10", "崇聖坊資聖寺", "坊名の食い違い（要確認）"),
    "place-0321": ("T11", "慈恩寺", "対応（位置未確認）"),
}
# 両京新記: 同定区分ごとの件数と、対応表の推定同定・関連記載の place_id
EXPECTED_RYOKYO_PLACES = 71
EXPECTED_RYOKYO_IDENT = {
    "対応": 46,
    "対応（表記の揺れ）": 8,
    "対応（部分名）": 1,
    "対応（同名別坊）": 2,
    "推定同定（要確認）": 13,
    "関連記載（推定）": 1,
}
EXPECTED_SITAJI_IDENT = {
    "坊名の食い違い（要確認）": 2,
    "推定同定（要確認）": 2,
    "対応（位置未確認）": 2,
    "対応": 5,
}
EXPECTED_EXTERNAL_PLACES = 82
EXPECTED_EXTERNAL_CITATIONS = 172
EXPECTED_EXTERNAL_ART_PLACES = 11
EXPECTED_RYOKYO_PLACE_IDS = [
    "place-0543", "place-0544", "place-0545", "place-0546", "place-0547", "place-0554", "place-0555", "place-0556",
    "place-0558", "place-0566", "place-0571", "place-0572", "place-0578", "place-0580", "place-0585", "place-0586",
    "place-0591", "place-0607", "place-0608", "place-0609", "place-0614", "place-0615", "place-0616", "place-0622",
    "place-0624", "place-0625", "place-0627", "place-0628", "place-0629", "place-0630", "place-0631", "place-0639",
    "place-0641", "place-0505", "place-0506", "place-0514", "place-0519", "place-0524", "place-0525", "place-0541",
    "place-0665", "place-0666", "place-0670", "place-0671", "place-0672", "place-0675", "place-0676", "place-0677",
    "place-0643", "place-0644", "place-0645", "place-0650", "place-0651", "place-0653", "place-0682", "place-0698",
    "place-0699", "place-0683", "place-0684", "place-0687", "place-0688", "place-0689", "place-0557", "place-0570",
    "place-0579", "place-0089", "place-0507", "place-0521", "place-0659", "place-0642", "place-0681",
]
# 両京新記: 推定同定（要確認）13件と関連記載（推定）1件（relation に「と見られる」「要確認」を必須）
EXPECTED_RYOKYO_UNCERTAIN = [
    "place-0625", "place-0541", "place-0675", "place-0676", "place-0643", "place-0644", "place-0645", "place-0698",
    "place-0699", "place-0683", "place-0684", "place-0642", "place-0681",
]
EXPECTED_RYOKYO_RELATED = ["place-0089"]
# 坊名の食い違い（寺塔記）: place_id -> relation に必ず含める語
EXPECTED_FANG_MISMATCH = {
    "place-0149": ("靖恭坊", "靖善坊", "fang-005"),
    "place-0236": ("崇聖坊", "崇仁坊", "fang-024"),
}
# Issue #8: 既存施設・坊カードへの『類編長安志』出典追加（元代の増補・二次編纂。新規マーカーなし）
RUIBIAN_JSON = ROOT / "data" / "ruibian.json"
RUIBIAN_SPEC = ROOT / "data" / "ruibian_spec.json"
RUIBIAN_GENERATOR = ROOT / "scripts" / "generate_ruibian.py"
RUIBIAN_TRANSLATION_BASE = "../../類編長安志/index.html"
RUIBIAN_ROOT = ROOT.parent.parent / "類編長安志"
RUIBIAN_SOURCE_TABLE = RUIBIAN_ROOT / "原文" / "行対応表.json"
RUIBIAN_TRANSLATION_JSON = RUIBIAN_ROOT / "和訳" / "類編長安志_和訳.json"
RUIBIAN_GIS_DIR = RUIBIAN_ROOT / "解説"
EXPECTED_RUIBIAN_ITEMS = 147
EXPECTED_RUIBIAN_BY_KIND = {"place": 72, "fang": 75}
EXPECTED_RUIBIAN_BY_STATUS = {"対応": 143, "推定同定（要確認）": 4}
EXPECTED_RUIBIAN_BY_CITE_KIND = {"対応記載": 146, "新説": 1}
EXPECTED_RUIBIAN_CITATIONS = 147
EXPECTED_RUIBIAN_EST = ["place-0664", "place-0663", "place-0661", "place-0037"]
EXPECTED_RUIBIAN_NEWSETS = ["place-0306"]
EXPECTED_RUIBIAN_PLACE_IDS = {
    "place-0001", "place-0010", "place-0013", "place-0014", "place-0032", "place-0037", "place-0039", "place-0047",
    "place-0050", "place-0051", "place-0052", "place-0053", "place-0055", "place-0061", "place-0124", "place-0125",
    "place-0126", "place-0157", "place-0164", "place-0179", "place-0196", "place-0203", "place-0213", "place-0222",
    "place-0223", "place-0236", "place-0248", "place-0250", "place-0271", "place-0277", "place-0306", "place-0315",
    "place-0323", "place-0336", "place-0341", "place-0350", "place-0351", "place-0364", "place-0370", "place-0420",
    "place-0421", "place-0422", "place-0426", "place-0427", "place-0431", "place-0437", "place-0440", "place-0442",
    "place-0443", "place-0473", "place-0487", "place-0489", "place-0490", "place-0492", "place-0495", "place-0500",
    "place-0516", "place-0524", "place-0541", "place-0543", "place-0548", "place-0592", "place-0609", "place-0615",
    "place-0625", "place-0639", "place-0661", "place-0663", "place-0664", "place-0687", "place-0697", "place-0698",
}
EXPECTED_RUIBIAN_FANG_IDS = {
    "fang-003", "fang-007", "fang-009", "fang-010", "fang-011", "fang-012", "fang-014", "fang-015", "fang-016",
    "fang-017", "fang-019", "fang-020", "fang-021", "fang-022", "fang-023", "fang-024", "fang-025", "fang-026",
    "fang-027", "fang-029", "fang-030", "fang-031", "fang-032", "fang-033", "fang-034", "fang-036", "fang-037",
    "fang-038", "fang-039", "fang-040", "fang-042", "fang-043", "fang-046", "fang-048", "fang-049", "fang-050",
    "fang-051", "fang-052", "fang-053", "fang-055", "fang-056", "fang-057", "fang-058", "fang-062", "fang-063",
    "fang-064", "fang-065", "fang-066", "fang-069", "fang-070", "fang-071", "fang-072", "fang-074", "fang-076",
    "fang-079", "fang-080", "fang-082", "fang-083", "fang-084", "fang-085", "fang-086", "fang-087", "fang-088",
    "fang-089", "fang-093", "fang-095", "fang-096", "fang-098", "fang-099", "fang-103", "fang-104", "fang-105",
    "fang-107", "fang-108", "fang-109",
}
# GIS未収録（723件）の分類別一覧（README に必ず記載する語・件数）
EXPECTED_RUIBIAN_UNLISTED_CATS = {
    "隋唐碑刻": 75, "陵": 62, "寺觀": 41, "宮殿": 40, "勝遊": 40, "墓": 35, "宋金元": 33, "紀異": 32,
    "華清宮": 30, "數目故事": 22, "山": 21, "辨惑": 19, "殿": 18, "池沼": 18, "苑囿": 15, "原": 13,
    "堂": 12, "亭": 12, "渠": 12, "周秦漢魏": 11, "臺榭": 10, "雜題": 10, "園": 9, "法帖": 9,
    "街": 8, "樓閣": 7, "宅": 7, "水": 7, "陂澤": 6, "鎮": 6, "驛": 6, "闕": 6, "古跡": 6,
    "關塞": 5, "冢": 5, "郊社": 4, "市": 4, "里": 4, "橋": 4, "都城": 3, "堡": 2, "官署": 1,
}
EXPECTED_RUIBIAN_UNLISTED_ENTRIES = 694
EXPECTED_RUIBIAN_UNLISTED_FANGS = 29

# Issue #9: 既存施設・坊カードへの『唐兩京城坊考』出典（清の考証書・二次編纂。新規マーカーなし）
TANGLIANG_JSON = ROOT / "data" / "tangliangjing.json"
TANGLIANG_SPEC = ROOT / "data" / "tangliangjing_spec.json"
TANGLIANG_GENERATOR = ROOT / "scripts" / "generate_tangliangjing.py"
TANGLIANG_ROOT = ROOT.parent.parent / "唐兩京城坊考"
TANGLIANG_SOURCE_TABLE = TANGLIANG_ROOT / "原文" / "行対応表.json"
TANGLIANG_TRANSLATION_JSON = TANGLIANG_ROOT / "和訳" / "唐兩京城坊考_和訳.json"
TANGLIANG_GIS_JSON = TANGLIANG_ROOT / "解説" / "GIS対応表_長安.json"
TANGLIANG_TRANSLATION_BASE = "../../唐兩京城坊考/index.html"
TANGLIANG_SOURCE_LAYERS = ("徐松原文", "張穆校補", "程鴻詔校補記")
TANGLIANG_CITE_KINDS = ("対応記載",)
EXPECTED_TANGLIANG_ITEMS = 592
EXPECTED_TANGLIANG_BY_KIND = {"place": 486, "fang": 106}
EXPECTED_TANGLIANG_BY_STATUS = {"対応": 567, "推定同定（要確認）": 25}
EXPECTED_TANGLIANG_CITATIONS = 1112
EXPECTED_TANGLIANG_BY_SOURCE_LAYER = {"徐松原文": 715, "張穆校補": 397, "程鴻詔校補記": 0}
EXPECTED_TANGLIANG_BY_SOURCE_LAYER_PLACE = {"徐松原文": 609, "張穆校補": 397, "程鴻詔校補記": 0}
EXPECTED_TANGLIANG_BY_SOURCE_LAYER_FANG = {"徐松原文": 106, "張穆校補": 0, "程鴻詔校補記": 0}
EXPECTED_TANGLIANG_UNLISTED_PLACES = 842
EXPECTED_TANGLIANG_UNLISTED_FANGS = 2
EXPECTED_TANGLIANG_UNLISTED_CATS = {"邸宅官署": 787, "寺観": 55}
EXPECTED_TANGLIANG_GIS_FANG = {"対応": 101, "推定同定": 5, "未収録": 2}
EXPECTED_TANGLIANG_GIS_PLACE = {"対応": 594, "推定同定": 20, "未収録": 842}
EXPECTED_TANGLIANG_EST_IDS = ["fang-031", "fang-035", "fang-063", "fang-068", "fang-075", "place-0177", "place-0184", "place-0201", "place-0247", "place-0284", "place-0295", "place-0317", "place-0320", "place-0335", "place-0379", "place-0381", "place-0386", "place-0420", "place-0448", "place-0478", "place-0503", "place-0512", "place-0582", "place-0653", "place-0690"]
# GIS対応表の行が「推定同定」のみの対象（上記25件のうち、対応行と推定同定行が混在する3件を除いた22件）
EXPECTED_TANGLIANG_EST_ONLY_IDS = ["fang-031", "fang-035", "fang-063", "fang-068", "fang-075", "place-0177", "place-0184", "place-0201", "place-0247", "place-0284", "place-0295", "place-0317", "place-0320", "place-0335", "place-0379", "place-0386", "place-0448", "place-0478", "place-0503", "place-0512", "place-0582", "place-0690"]
# GIS対応表で対応行と推定同定行の両方がある施設（注記つき一致を伴うため対応に含める）
EXPECTED_TANGLIANG_BOTH_STATUS_IDS = ["place-0381", "place-0420", "place-0653"]
EXPECTED_TANGLIANG_PLACE_IDS = {
    "place-0001", "place-0002", "place-0003", "place-0004", "place-0005", "place-0006", "place-0008", "place-0009", "place-0010", "place-0011", "place-0012", "place-0013",
    "place-0014", "place-0015", "place-0016", "place-0017", "place-0018", "place-0019", "place-0020", "place-0021", "place-0022", "place-0023", "place-0024", "place-0025",
    "place-0026", "place-0027", "place-0028", "place-0029", "place-0030", "place-0031", "place-0032", "place-0033", "place-0034", "place-0035", "place-0037", "place-0038",
    "place-0039", "place-0040", "place-0041", "place-0042", "place-0043", "place-0045", "place-0047", "place-0048", "place-0049", "place-0050", "place-0051", "place-0052",
    "place-0053", "place-0054", "place-0055", "place-0057", "place-0058", "place-0059", "place-0060", "place-0061", "place-0064", "place-0065", "place-0066", "place-0067",
    "place-0068", "place-0069", "place-0070", "place-0071", "place-0072", "place-0073", "place-0074", "place-0075", "place-0076", "place-0077", "place-0078", "place-0079",
    "place-0080", "place-0081", "place-0082", "place-0083", "place-0084", "place-0085", "place-0086", "place-0087", "place-0088", "place-0089", "place-0090", "place-0091",
    "place-0092", "place-0093", "place-0094", "place-0095", "place-0096", "place-0097", "place-0098", "place-0099", "place-0101", "place-0102", "place-0103", "place-0104",
    "place-0105", "place-0106", "place-0108", "place-0109", "place-0111", "place-0112", "place-0113", "place-0114", "place-0115", "place-0116", "place-0117", "place-0118",
    "place-0119", "place-0120", "place-0121", "place-0122", "place-0123", "place-0124", "place-0125", "place-0126", "place-0127", "place-0128", "place-0133", "place-0134",
    "place-0135", "place-0136", "place-0140", "place-0143", "place-0145", "place-0149", "place-0152", "place-0154", "place-0156", "place-0157", "place-0158", "place-0159",
    "place-0161", "place-0164", "place-0167", "place-0169", "place-0172", "place-0175", "place-0177", "place-0179", "place-0180", "place-0183", "place-0184", "place-0185",
    "place-0189", "place-0192", "place-0193", "place-0194", "place-0195", "place-0196", "place-0198", "place-0201", "place-0203", "place-0204", "place-0205", "place-0209",
    "place-0210", "place-0211", "place-0213", "place-0215", "place-0219", "place-0221", "place-0222", "place-0223", "place-0224", "place-0226", "place-0227", "place-0228",
    "place-0229", "place-0234", "place-0235", "place-0236", "place-0240", "place-0242", "place-0243", "place-0246", "place-0247", "place-0248", "place-0249", "place-0250",
    "place-0253", "place-0256", "place-0257", "place-0259", "place-0261", "place-0262", "place-0263", "place-0266", "place-0267", "place-0270", "place-0271", "place-0273",
    "place-0275", "place-0277", "place-0278", "place-0279", "place-0281", "place-0282", "place-0283", "place-0284", "place-0285", "place-0288", "place-0290", "place-0291",
    "place-0295", "place-0301", "place-0302", "place-0303", "place-0305", "place-0306", "place-0307", "place-0308", "place-0309", "place-0311", "place-0314", "place-0315",
    "place-0316", "place-0317", "place-0318", "place-0320", "place-0321", "place-0323", "place-0324", "place-0326", "place-0328", "place-0329", "place-0331", "place-0333",
    "place-0335", "place-0336", "place-0338", "place-0339", "place-0340", "place-0341", "place-0342", "place-0346", "place-0348", "place-0349", "place-0350", "place-0351",
    "place-0352", "place-0353", "place-0354", "place-0355", "place-0357", "place-0359", "place-0361", "place-0362", "place-0367", "place-0368", "place-0370", "place-0371",
    "place-0372", "place-0377", "place-0378", "place-0379", "place-0381", "place-0382", "place-0384", "place-0386", "place-0387", "place-0388", "place-0389", "place-0390",
    "place-0392", "place-0393", "place-0394", "place-0395", "place-0396", "place-0397", "place-0399", "place-0400", "place-0402", "place-0403", "place-0404", "place-0405",
    "place-0406", "place-0410", "place-0411", "place-0413", "place-0414", "place-0416", "place-0417", "place-0418", "place-0419", "place-0420", "place-0421", "place-0422",
    "place-0423", "place-0426", "place-0428", "place-0429", "place-0430", "place-0431", "place-0432", "place-0434", "place-0435", "place-0436", "place-0437", "place-0438",
    "place-0439", "place-0440", "place-0441", "place-0442", "place-0443", "place-0444", "place-0445", "place-0446", "place-0447", "place-0448", "place-0450", "place-0452",
    "place-0453", "place-0456", "place-0457", "place-0458", "place-0459", "place-0460", "place-0463", "place-0464", "place-0465", "place-0466", "place-0467", "place-0470",
    "place-0472", "place-0473", "place-0474", "place-0476", "place-0477", "place-0478", "place-0480", "place-0481", "place-0482", "place-0484", "place-0485", "place-0486",
    "place-0487", "place-0488", "place-0489", "place-0490", "place-0492", "place-0493", "place-0495", "place-0496", "place-0500", "place-0501", "place-0503", "place-0504",
    "place-0505", "place-0506", "place-0507", "place-0510", "place-0512", "place-0514", "place-0516", "place-0519", "place-0521", "place-0522", "place-0524", "place-0525",
    "place-0526", "place-0527", "place-0528", "place-0530", "place-0531", "place-0532", "place-0534", "place-0535", "place-0536", "place-0538", "place-0539", "place-0540",
    "place-0541", "place-0543", "place-0545", "place-0546", "place-0547", "place-0548", "place-0550", "place-0551", "place-0554", "place-0555", "place-0556", "place-0557",
    "place-0559", "place-0560", "place-0561", "place-0563", "place-0565", "place-0566", "place-0567", "place-0568", "place-0570", "place-0571", "place-0572", "place-0573",
    "place-0578", "place-0580", "place-0581", "place-0582", "place-0583", "place-0584", "place-0585", "place-0586", "place-0587", "place-0591", "place-0592", "place-0593",
    "place-0594", "place-0595", "place-0598", "place-0599", "place-0601", "place-0602", "place-0603", "place-0604", "place-0607", "place-0608", "place-0612", "place-0613",
    "place-0614", "place-0615", "place-0616", "place-0617", "place-0619", "place-0620", "place-0621", "place-0622", "place-0623", "place-0624", "place-0625", "place-0626",
    "place-0627", "place-0628", "place-0629", "place-0630", "place-0633", "place-0635", "place-0638", "place-0639", "place-0641", "place-0642", "place-0643", "place-0644",
    "place-0645", "place-0647", "place-0650", "place-0651", "place-0653", "place-0654", "place-0656", "place-0658", "place-0659", "place-0660", "place-0663", "place-0664",
    "place-0665", "place-0666", "place-0668", "place-0670", "place-0671", "place-0672", "place-0673", "place-0675", "place-0676", "place-0677", "place-0678", "place-0679",
    "place-0680", "place-0681", "place-0682", "place-0684", "place-0685", "place-0686", "place-0687", "place-0688", "place-0689", "place-0690", "place-0691", "place-0692",
    "place-0693", "place-0694", "place-0695", "place-0696", "place-0697", "place-0698",
}
EXPECTED_TANGLIANG_FANG_IDS = {
    "fang-001", "fang-002", "fang-003", "fang-004", "fang-005", "fang-006", "fang-007", "fang-008", "fang-009", "fang-010", "fang-011", "fang-012",
    "fang-013", "fang-014", "fang-015", "fang-016", "fang-017", "fang-018", "fang-019", "fang-020", "fang-021", "fang-022", "fang-023", "fang-024",
    "fang-025", "fang-026", "fang-027", "fang-028", "fang-030", "fang-031", "fang-032", "fang-033", "fang-034", "fang-035", "fang-036", "fang-037",
    "fang-038", "fang-039", "fang-040", "fang-041", "fang-042", "fang-043", "fang-044", "fang-045", "fang-046", "fang-047", "fang-048", "fang-049",
    "fang-050", "fang-051", "fang-052", "fang-053", "fang-054", "fang-057", "fang-058", "fang-059", "fang-060", "fang-061", "fang-062", "fang-063",
    "fang-064", "fang-065", "fang-066", "fang-067", "fang-068", "fang-069", "fang-070", "fang-071", "fang-072", "fang-073", "fang-074", "fang-075",
    "fang-076", "fang-077", "fang-078", "fang-079", "fang-080", "fang-081", "fang-082", "fang-083", "fang-084", "fang-085", "fang-086", "fang-087",
    "fang-088", "fang-089", "fang-090", "fang-091", "fang-092", "fang-093", "fang-094", "fang-095", "fang-096", "fang-097", "fang-098", "fang-099",
    "fang-100", "fang-101", "fang-102", "fang-103", "fang-104", "fang-105", "fang-106", "fang-107", "fang-108", "fang-109",
}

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
        self._check_issues: list[int | None] = []  # 各チェックが属する Issue 番号（Issue #7 のチェック数報告用）
        self._issue: int | None = None

    def set_issue(self, issue: int | None) -> None:
        self._issue = issue

    def begin(self, label: str) -> None:
        self._label = label
        self._before_errors = len(self.errors)

    def end(self) -> None:
        n = len(self.errors) - self._before_errors
        self.checks.append((self._label, n, len(self.errors)))
        self._check_issues.append(self._issue)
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
    v.begin("T2-3/T2-4/T3-1/Issue #5・#6 UI・検索・レイヤー配線（index.html / app.js / search_norm.js / style.css）")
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
            'id="toggle-beili"', 'id="beili-zoom-btn"', 'id="beili-zoom-legend"',
            "legend-beili", "北里（三曲）", "『北里志』", "三曲3区画", "人物31名", "エピソード60件",
            "菩提寺＝保唐寺",
            # Issue #7 既存施設カードへの『寺塔記』『両京新記』出典
            'id="ext-zoom-legend"', "legend-ext", "『寺塔記』", "『両京新記』", "82施設", "新規マーカーなし",
            "壁画・塑像", "推定同定", "要確認",
            # Issue #8 既存施設・坊カードへの『類編長安志』出典
            "『類編長安志』", "元代の増補", "施設72", "坊75", "147件", "新説",
        ):
            if needle not in html:
                v.err(f"index.html に {needle} がない")
        if re.search(r"""["'`](?:\./)?data/[A-Za-z_]+\.json""", html):
            v.err("index.html が data/ 配下の JSON を直接参照している（公開時は js/public_data/）")
    if app_path.exists():
        js = app_path.read_text(encoding="utf-8")
        for needle in (
            "js/public_data/fang.json", "js/public_data/areas.json", "js/public_data/places.json",
            "js/public_data/streets.json", "js/public_data/water.json", "js/public_data/beili.json",
            "../和訳/巻", "showPlaceInfo", "showStreetInfo", "showWaterInfo",
            "updateMarkerScaleAndVisibility", "search-input", "setupLayerToggles",
            "OUTER_GATE_LABELS", "layer-gates", "gate-label", "isOuterGate",
            "if (entry.isOuterGate) visible = true;", 'p.note || ""',
            "renderBeiliLayer", "updateBeiliScaleAndVisibility", "BEILI_ROLE_META",
            "showBeiliPersonInfo", "showBeiliZoneInfo", "showBeiliLayerInfo",
            "setBeiliLayerVisible", "focusOnBeili", "focusOnBeiliPerson", "focusOnBeiliZone",
            "toggle-beili", "beili-zoom-btn", "beili-zoom-legend", "layer-beili",
            "beili-person", "beili-zone", "beili-cite", "beili-place-citations",
            "beili-person-item", "beili-zone-item", "beili-episodes",
            "translation_url", "beili-source-tag", "北里（三曲）の人物（『北里志』由来）",
            "北里（三曲）の区画（『北里志』由来）",
            # Issue #7 既存施設カードへの『寺塔記』『両京新記』出典
            "js/public_data/external_sources.json", "externalSourcesData", "externalSourcesByPlace",
            "ext-source-tag", "ext-section", "ext-ident", "ext-relation", "ext-art", "ext-citations", "ext-link",
            "出典追加", "search-ext-tag", "ext-zoom-legend", "ext-ryokyo", "ext-sitaji",
            "extSourceSection", "EXT_SOURCE_META",
            # Issue #8 既存施設・坊カードへの『類編長安志』出典
            "js/public_data/ruibian.json", "ruibianData", "ruibianByPlace", "ruibianByFang", "ruibianSourceSection",
            "ruibianCitationNode", "ext-ruibian", "ruibian-section", "ruibian-kind",
            ' "ruibian-kind is-newsetu"', "新説（駱氏の増補）", "対応記載",
            "『類編長安志』", "元代の考訂・増補",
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
        for needle in (".layer-gates", ".outer-gate", ".gate-label", "paint-order: stroke",
                       ".layer-beili", ".beili-frame", ".beili-zone", ".beili-person", ".beili-dot",
                       ".beili-person-label", ".beili-cite", ".beili-episodes", ".beili-source-tag",
                       ".beili-place-citations", ".legend-beili", ".mark-beili", ".mark-beili-zone",
                       ".ext-section", ".ext-source-tag", ".ext-ident.is-uncertain", ".ext-relation", ".ext-art",
                       ".ext-cite", ".ext-link", ".search-ext-tag", ".legend-ext", ".legend-ext-swatch",
                       ".ext-source-tag.ext-ruibian", ".ext-section.ext-ruibian", ".ruibian-kind", ".ruibian-kind.is-newsetu",
                       ".ext-ruibian .ext-link"):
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


def check_beili(v: Validator, fang: dict, places_doc: dict) -> None:
    """Issue #6: 平康坊「北里（三曲）」レイヤー（『北里志』由来・別レイヤー）の検証。"""
    docs_ok = True
    for path in (BEILI_JSON, BEILI_SPEC, BEILI_GENERATOR, BEILI_SOURCE_TABLE, BEILI_TRANSLATION_JSON):
        if not path.exists():
            v.err(f"必要なファイルがない: {path}")
            docs_ok = False
    doc = load_json(BEILI_JSON) if BEILI_JSON.exists() else None
    spec = load_json(BEILI_SPEC) if BEILI_SPEC.exists() else None
    source_doc = load_json(BEILI_SOURCE_TABLE) if BEILI_SOURCE_TABLE.exists() else None
    trans_doc = load_json(BEILI_TRANSLATION_JSON) if BEILI_TRANSLATION_JSON.exists() else None
    source_rows = source_doc.get("rows", []) if isinstance(source_doc, dict) else []
    trans_rows = trans_doc.get("rows", []) if isinstance(trans_doc, dict) else []
    source_by_id = {r.get("line_id"): r for r in source_rows if isinstance(r, dict)}
    trans_by_id = {r.get("line_id"): r for r in trans_rows if isinstance(r, dict)}
    fang_rec = next((f for f in fang.get("fangs", []) if f.get("id") == BEILI_FANG_ID), None)
    if fang_rec is None:
        v.err(f"fang.json に {BEILI_FANG_ID}（平康坊）がない")
    places = places_doc.get("places", []) if isinstance(places_doc, dict) else []

    def same_polygon(a, b) -> bool:
        if not isinstance(a, list) or len(a) != len(b):
            return False
        try:
            sa = sorted((round(float(x), 6), round(float(y), 6)) for x, y in a)
            sb = sorted((round(float(x), 6), round(float(y), 6)) for x, y in b)
        except (TypeError, ValueError):
            return False
        return sa == sb

    def verify_citation(cite, owner: str) -> bool:
        """『北里志』行対応表・和訳JSON・和訳行アンカーの整合を確認する。"""
        if not isinstance(cite, dict):
            v.err(f"{owner}: citation がオブジェクトでない")
            return False
        line_id = cite.get("line_id")
        if not isinstance(line_id, str) or not re.fullmatch(r"L\d{3}", line_id):
            v.err(f"{owner}: line_id の形式が不正: {line_id!r}")
            return False
        src = source_by_id.get(line_id)
        tr = trans_by_id.get(line_id)
        if src is None:
            v.err(f"{owner}: {line_id} が『北里志』行対応表にない")
        if tr is None:
            v.err(f"{owner}: {line_id} が『北里志』和訳JSONにない")
        if src is None or tr is None:
            return False
        if cite.get("line") != int(line_id[1:]):
            v.err(f"{owner}: line {cite.get('line')!r} が {line_id} と不一致")
        if cite.get("chapter") != (src.get("chapter") or ""):
            v.err(f"{owner}: chapter {cite.get('chapter')!r} が行対応表と不一致（{src.get('chapter')!r}）")
        if cite.get("subsection") != (src.get("subsection") or ""):
            v.err(f"{owner}: subsection {cite.get('subsection')!r} が行対応表と不一致（{src.get('subsection')!r}）")
        if cite.get("kind") != (src.get("kind") or ""):
            v.err(f"{owner}: kind {cite.get('kind')!r} が行対応表と不一致（{src.get('kind')!r}）")
        quote = cite.get("source_text")
        if not isinstance(quote, str) or not quote:
            v.err(f"{owner}: source_text（原文句）が空")
        else:
            if quote not in (src.get("text") or ""):
                v.err(f"{owner}: 原文句が行対応表 {line_id} の原文に含まれない: {quote!r}")
            if quote not in (tr.get("original") or ""):
                v.err(f"{owner}: 原文句が和訳JSON {line_id} の原文に含まれない: {quote!r}")
        expected_url = f"{BEILI_TRANSLATION_BASE}#{line_id}"
        if cite.get("translation_url") != expected_url:
            v.err(f"{owner}: translation_url が {expected_url!r} でない: {cite.get('translation_url')!r}")
        return True

    # 1) 生成スクリプト・仕様・自動生成マーカー・スキーマ・レイヤー/模式枠
    v.begin("Issue #6 北里（三曲）: 生成スクリプト・自動生成マーカー・スキーマ・レイヤー/模式枠")
    if BEILI_GENERATOR.exists():
        gen_src = BEILI_GENERATOR.read_text(encoding="utf-8")
        for needle in ("beili_spec.json", "行対応表.json", "北里志_和訳.json", "自動生成", "手編集禁止", "TRANSLATION_BASE"):
            if needle not in gen_src:
                v.err(f"scripts/generate_beili.py に {needle!r} がない")
    if isinstance(doc, dict):
        gen = doc.get("_generated", "")
        for needle in ("自動生成", "手編集禁止", "generate_beili.py"):
            if needle not in gen:
                v.err(f"beili.json の _generated に {needle!r} がない")
        note = doc.get("_note", "")
        if "北里志" not in note or "重複マーカー" not in note:
            v.err("beili.json の _note に『北里志』由来・重複マーカーなしの注記がない")
        if doc.get("schema_version") != "1.0":
            v.err(f"beili.json: schema_version が 1.0 でない: {doc.get('schema_version')!r}")
        if doc.get("generated_at") != "2026-12-29":
            v.err(f"beili.json: generated_at が 2026-12-29 でない: {doc.get('generated_at')!r}")
        source = doc.get("source", {})
        for key, expected in (
            ("title", "北里志"), ("author", "唐・孫棨"),
            ("original_table", "../../北里志/原文/行対応表.json"),
            ("translation_json", "../../北里志/和訳/北里志_和訳.json"),
            ("translation_page", BEILI_TRANSLATION_BASE),
        ):
            if source.get(key) != expected:
                v.err(f"beili.json source.{key} が {expected!r} でない: {source.get(key)!r}")
        if "#L###" not in (source.get("anchor_scheme") or ""):
            v.err("beili.json source.anchor_scheme に行アンカー #L### の説明がない")
        layer = doc.get("layer", {})
        for key, expected in (
            ("id", "beili"), ("source_title", "北里志"), ("label", "北里（三曲）"),
            ("short_label", "北里"), ("confidence_range", "中〜低"), ("fang_id", BEILI_FANG_ID),
            ("translation_base", BEILI_TRANSLATION_BASE),
        ):
            if layer.get(key) != expected:
                v.err(f"beili.json layer.{key} が {expected!r} でない: {layer.get(key)!r}")
        if fang_rec is not None and layer.get("fang_name") != fang_rec.get("name"):
            v.err(f"beili.json layer.fang_name が fang.json の {fang_rec.get('name')!r} と不一致")
        for key in ("note", "basis"):
            if not isinstance(layer.get(key), str) or not layer.get(key).strip():
                v.err(f"beili.json layer.{key} が空")
        if "推定" not in (layer.get("basis", "") + layer.get("note", "")):
            v.err("beili.json layer の basis/note に模式推定の明記がない")
        if not isinstance(layer.get("citations"), list) or len(layer.get("citations", [])) < 5:
            v.err("beili.json layer.citations が不足")
        frame = doc.get("frame", {})
        for key, expected in (
            ("rx", 0.56), ("ry", 0.055), ("rw", 0.36), ("rh", 0.46),
            ("label", "北里（三曲）模式区画"), ("label_rx", 0.74), ("label_ry", 0.044), ("confidence", "低"),
        ):
            got = frame.get(key)
            if key in ("rx", "ry", "rw", "rh", "label_rx", "label_ry"):
                if not is_number(got) or abs(float(got) - expected) > 1e-9:
                    v.err(f"beili.json frame.{key} が {expected} でない: {got!r}")
            elif got != expected:
                v.err(f"beili.json frame.{key} が {expected!r} でない: {got!r}")
        for key in ("rx", "ry"):
            if is_number(frame.get(key)) and not (0.0 <= frame[key] <= 1.0):
                v.err(f"beili.json frame.{key} が 0〜1 の範囲外: {frame[key]!r}")
        if all(is_number(frame.get(k)) for k in ("rx", "rw")) and frame["rx"] + frame["rw"] > 1.0 + 1e-9:
            v.err("beili.json frame が平康坊の矩形（rx+rw）をはみ出す")
        if all(is_number(frame.get(k)) for k in ("ry", "rh")) and frame["ry"] + frame["rh"] > 1.0 + 1e-9:
            v.err("beili.json frame が平康坊の矩形（ry+rh）をはみ出す")
        if "推定" not in (frame.get("basis", "") + frame.get("note", "")):
            v.err("beili.json frame の basis/note に模式推定の明記がない")
        if not all(isinstance(source_by_id.get(c.get("line_id")), dict)
                   for c in layer.get("citations", []) if isinstance(c, dict)):
            v.err("beili.json layer.citations の行IDが『北里志』行対応表にない")
    else:
        v.err("data/beili.json が読み込めない")
    v.end()

    # 2) 三曲3区画
    v.begin("Issue #6 beili.json: 三曲3区画（南曲・中曲・北曲）の形状・確度・色・重なりなし・件数")
    if isinstance(doc, dict):
        zones = doc.get("zones", [])
        frame = doc.get("frame", {})
        if not isinstance(zones, list) or len(zones) != 3:
            v.err(f"beili.json zones が3件でない: {len(zones) if isinstance(zones, list) else type(zones).__name__}")
            zones = []
        actual_zone_meta = [(z.get("id"), z.get("name"), z.get("grade"), z.get("confidence")) for z in zones]
        if actual_zone_meta != EXPECTED_BEILI_ZONES:
            v.err(f"beili.json 三曲の id/name/grade/confidence が不一致: {actual_zone_meta!r} != {EXPECTED_BEILI_ZONES!r}")
        fr = None
        if all(is_number(frame.get(k)) for k in ("rx", "ry", "rw", "rh")):
            fr = (frame["rx"], frame["ry"], frame["rx"] + frame["rw"], frame["ry"] + frame["rh"])
        zone_bboxes = []
        for z in zones:
            zid = z.get("id", "?")
            poly = z.get("polygon")
            if not isinstance(poly, list) or len(poly) != 4 or not all(
                    isinstance(pt, list) and len(pt) == 2 and all(is_number(v) for v in pt) for pt in poly):
                v.err(f"beili.json {zid}: polygon が4頂点の数値配列でない")
                continue
            if zid in EXPECTED_BEILI_ZONE_POLYGONS and not same_polygon(poly, EXPECTED_BEILI_ZONE_POLYGONS[zid]):
                v.err(f"beili.json {zid}: polygon が模式帯の期待値と不一致: {poly!r}")
            if fr is not None:
                for px, py in poly:
                    if not (fr[0] - EPS <= px <= fr[2] + EPS and fr[1] - EPS <= py <= fr[3] + EPS):
                        v.err(f"beili.json {zid}: 頂点 ({px}, {py}) が模式枠の外")
            bbox = polygon_bbox(poly)
            zone_bboxes.append((zid, bbox))
            if zid in EXPECTED_BEILI_ZONE_LABELS:
                lrx, lry, fill, stroke = EXPECTED_BEILI_ZONE_LABELS[zid]
                if not (is_number(z.get("label_rx")) and abs(float(z["label_rx"]) - lrx) < 1e-9):
                    v.err(f"beili.json {zid}: label_rx が {lrx} でない: {z.get('label_rx')!r}")
                if not (is_number(z.get("label_ry")) and abs(float(z["label_ry"]) - lry) < 1e-9):
                    v.err(f"beili.json {zid}: label_ry が {lry} でない: {z.get('label_ry')!r}")
                if z.get("fill") != fill or z.get("stroke") != stroke:
                    v.err(f"beili.json {zid}: 色が期待値（{fill}/{stroke}）と不一致: {z.get('fill')!r}/{z.get('stroke')!r}")
                if lrx < bbox["x"] or lrx > bbox["x"] + bbox["w"] or lry < bbox["y"] or lry > bbox["y"] + bbox["h"]:
                    v.err(f"beili.json {zid}: 曲ラベル位置 ({lrx}, {lry}) が模式帯の外")
            label = z.get("label") or ""
            if z.get("name") not in label or "推定" not in label:
                v.err(f"beili.json {zid}: label に曲名と「推定」がない: {label!r}")
            if not isinstance(z.get("grade_label"), str) or not z.get("grade_label").strip():
                v.err(f"beili.json {zid}: grade_label が空")
            for key in ("basis", "note"):
                if not isinstance(z.get(key), str) or not z.get(key).strip():
                    v.err(f"beili.json {zid}: {key} が空")
            if not isinstance(z.get("citations"), list) or not z.get("citations"):
                v.err(f"beili.json {zid}: citations が空")
            if z.get("confidence") == "高":
                v.err(f"beili.json {zid}: 区画の確度に「高」は使えない")
        for (a_id, a_bb), (b_id, b_bb) in combinations(zone_bboxes, 2):
            if rects_overlap(a_bb, b_bb):
                v.err(f"beili.json 三曲の模式帯が重なる: {a_id} × {b_id}")
        by_conf = {}
        for z in zones:
            c = z.get("confidence")
            by_conf[c] = by_conf.get(c, 0) + 1
        by_conf = {k: by_conf.get(k, 0) for k in ("高", "中", "低")}
        if by_conf != EXPECTED_BEILI_ZONES_BY_CONFIDENCE:
            v.err(f"beili.json 区画の確度内訳が不一致: {by_conf!r} != {EXPECTED_BEILI_ZONES_BY_CONFIDENCE!r}")
        counts = doc.get("counts", {})
        if counts.get("zones") != 3:
            v.err(f"beili.json counts.zones が 3 でない: {counts.get('zones')!r}")
        if counts.get("zones_by_confidence") != EXPECTED_BEILI_ZONES_BY_CONFIDENCE:
            v.err(f"beili.json counts.zones_by_confidence が不一致: {counts.get('zones_by_confidence')!r}")
        if counts.get("place_citations") != EXPECTED_BEILI_PLACE_CITATIONS:
            v.err(f"beili.json counts.place_citations が {EXPECTED_BEILI_PLACE_CITATIONS} でない: {counts.get('place_citations')!r}")
    else:
        v.err("data/beili.json が読み込めない")
    v.end()

    # 3) 人物31名・エピソード60件・配置整合
    v.begin("Issue #6 beili.json: 人物31名・役割/確度/曲別配置・エピソード60件・配置整合")
    if isinstance(doc, dict):
        frame = doc.get("frame", {})
        fr = None
        if all(is_number(frame.get(k)) for k in ("rx", "ry", "rw", "rh")):
            fr = (frame["rx"], frame["ry"], frame["rx"] + frame["rw"], frame["ry"] + frame["rh"])
        zones = doc.get("zones", []) if isinstance(doc.get("zones"), list) else []
        zone_by_id = {z.get("id"): z for z in zones if isinstance(z, dict)}
        persons = doc.get("persons", [])
        if not isinstance(persons, list) or len(persons) != len(EXPECTED_BEILI_NAMES):
            v.err(f"beili.json persons が {len(EXPECTED_BEILI_NAMES)} 名でない: {len(persons) if isinstance(persons, list) else type(persons).__name__}")
            persons = []
        if [p.get("name") for p in persons] != EXPECTED_BEILI_NAMES:
            v.err(f"beili.json 人物の並び・名称が期待値と不一致: {[p.get('name') for p in persons]!r}")
        ids = [p.get("id") for p in persons]
        if len(ids) != len(set(ids)):
            v.err("beili.json 人物 id が重複")
        if ids != [f"beili-person-{i + 1:03d}" for i in range(len(persons))]:
            v.err(f"beili.json 人物 id が連番でない: {ids[:3]!r}…")
        role_counts: dict[str, int] = {}
        conf_counts: dict[str, int] = {}
        zone_counts: dict[str, int] = {}
        zone_members: dict[str, list[str]] = {zid: [] for zid in EXPECTED_BEILI_ZONE_POLYGONS}
        unassigned_members: list[str] = []
        ep_ids: list[str] = []
        ep_total = 0
        ep_by_person: dict[str, int] = {}
        for p in persons:
            pid = p.get("id", "?")
            name = p.get("name", "?")
            role = p.get("role")
            if role not in EXPECTED_BEILI_ROLES:
                v.err(f"beili.json {pid}: role が不正: {role!r}")
            else:
                role_counts[role] = role_counts.get(role, 0) + 1
                if p.get("role_short") not in EXPECTED_BEILI_ROLE_SHORTS[role]:
                    v.err(f"beili.json {pid}: role_short {p.get('role_short')!r} が role {role!r} と不整合")
            conf = p.get("confidence")
            if conf not in ("中", "低"):
                v.err(f"beili.json {pid}: 人物の confidence は中〜低（高は不可）: {conf!r}")
            else:
                conf_counts[conf] = conf_counts.get(conf, 0) + 1
            zid = p.get("zone_id")
            zone = zone_by_id.get(zid) if zid is not None else None
            if zid is not None and zone is None:
                v.err(f"beili.json {pid}: zone_id {zid!r} が存在しない")
            if zid is None:
                if conf != "低":
                    v.err(f"beili.json {pid}（{name}）: 三曲帯外（zone_id なし）の人物は確度 低とする: {conf!r}")
                if not isinstance(p.get("zone_name"), str) or not p.get("zone_name").strip():
                    v.err(f"beili.json {pid}: zone_name が空")
                zone_counts["unassigned"] = zone_counts.get("unassigned", 0) + 1
                unassigned_members.append(name)
            else:
                if conf != "中":
                    v.err(f"beili.json {pid}（{name}）: 曲名記載のある人物は確度 中とする: {conf!r}")
                if zone is not None and p.get("zone_name") != zone.get("name"):
                    v.err(f"beili.json {pid}: zone_name {p.get('zone_name')!r} が区画名 {zone.get('name')!r} と不一致")
                zone_counts[zid] = zone_counts.get(zid, 0) + 1
                zone_members.setdefault(zid, []).append(name)
            rx, ry = p.get("rx"), p.get("ry")
            if not (is_number(rx) and is_number(ry)):
                v.err(f"beili.json {pid}: rx/ry が数値でない")
            else:
                rx_f, ry_f = float(rx), float(ry)
                if not (0.0 <= rx_f <= 1.0 and 0.0 <= ry_f <= 1.0):
                    v.err(f"beili.json {pid}: rx/ry が 0〜1 の範囲外: ({rx_f}, {ry_f})")
                if fr is not None and not (fr[0] - EPS <= rx_f <= fr[2] + EPS and fr[1] - EPS <= ry_f <= fr[3] + EPS):
                    v.err(f"beili.json {pid}: 配置 ({rx_f}, {ry_f}) が模式枠の外")
                if zone is not None and isinstance(zone.get("polygon"), list) and not point_in_polygon(rx_f, ry_f, zone["polygon"]):
                    v.err(f"beili.json {pid}: 配置 ({rx_f}, {ry_f}) が {zid} の polygon 外")
                if zid is None:
                    for z_id2, z2 in zone_by_id.items():
                        if isinstance(z2.get("polygon"), list) and point_in_polygon(rx_f, ry_f, z2["polygon"]):
                            v.err(f"beili.json {pid}: 三曲帯外の人物が {z_id2} の polygon 内に置かれている")
            for key in ("basis", "bio"):
                if not isinstance(p.get(key), str) or not p.get(key).strip():
                    v.err(f"beili.json {pid}: {key} が空")
            if not isinstance(p.get("alias"), str):
                v.err(f"beili.json {pid}: alias が文字列でない")
            eps = p.get("episodes")
            if not isinstance(eps, list) or not eps:
                v.err(f"beili.json {pid}: episodes が空")
                eps = []
            ep_by_person[name] = len(eps)
            ep_total += len(eps)
            for ep in eps:
                eid = ep.get("id")
                ep_ids.append(eid)
                if not isinstance(eid, str) or not re.fullmatch(r"beili-ep-\d{3}", eid):
                    v.err(f"beili.json {pid}: エピソード id が不正: {eid!r}")
                for key in ("title", "summary"):
                    if not isinstance(ep.get(key), str) or not ep.get(key).strip():
                        v.err(f"beili.json {eid}: {key} が空")
        if len(ep_ids) != len(set(ep_ids)):
            v.err("beili.json エピソード id が重複")
        if ep_ids != [f"beili-ep-{i + 1:03d}" for i in range(len(ep_ids))]:
            v.err("beili.json エピソード id が連番でない")
        if ep_by_person != EXPECTED_BEILI_EPISODE_COUNTS:
            v.err(f"beili.json 人物別エピソード件数が不一致: {ep_by_person!r}")
        if ep_total != EXPECTED_BEILI_EPISODES:
            v.err(f"beili.json エピソード総数 {ep_total} != {EXPECTED_BEILI_EPISODES}")
        for zid, expected_names in EXPECTED_BEILI_ZONE_MEMBERS.items():
            if zone_members.get(zid) != expected_names:
                v.err(f"beili.json {zid} の配置人物が不一致: {zone_members.get(zid)!r} != {expected_names!r}")
        if len(unassigned_members) != 25:
            v.err(f"beili.json 三曲帯外の人物が 25 名でない: {len(unassigned_members)}")
        recomputed = {
            "persons": len(persons),
            "by_role": {r: role_counts.get(r, 0) for r in EXPECTED_BEILI_ROLES},
            "by_confidence": {k: conf_counts.get(k, 0) for k in ("高", "中", "低")},
            "by_zone": {
                **{zid: zone_counts.get(zid, 0) for zid in EXPECTED_BEILI_ZONE_POLYGONS},
                "unassigned": zone_counts.get("unassigned", 0),
            },
            "episodes": ep_total,
        }
        if recomputed["by_role"] != EXPECTED_BEILI_BY_ROLE:
            v.err(f"beili.json 役割内訳が不一致: {recomputed['by_role']!r} != {EXPECTED_BEILI_BY_ROLE!r}")
        if recomputed["by_confidence"] != EXPECTED_BEILI_BY_CONFIDENCE:
            v.err(f"beili.json 人物確度内訳が不一致: {recomputed['by_confidence']!r} != {EXPECTED_BEILI_BY_CONFIDENCE!r}")
        if recomputed["by_zone"] != EXPECTED_BEILI_BY_ZONE:
            v.err(f"beili.json 曲別配置が不一致: {recomputed['by_zone']!r} != {EXPECTED_BEILI_BY_ZONE!r}")
        if recomputed["persons"] != 31 or recomputed["episodes"] != EXPECTED_BEILI_EPISODES:
            v.err(f"beili.json 人物/エピソード件数が不一致: {recomputed['persons']}/{recomputed['episodes']}")
        counts = doc.get("counts", {})
        for key in ("persons", "by_role", "by_confidence", "by_zone", "episodes"):
            if counts.get(key) != recomputed.get(key):
                v.err(f"beili.json counts.{key} が実数と不一致: {counts.get(key)!r} != {recomputed.get(key)!r}")
    else:
        v.err("data/beili.json が読み込めない")
    v.end()

    # 4) 原文照合・和訳行アンカー・既存施設への出典追加
    v.begin("Issue #6 北里（三曲）: 『北里志』原文句・和訳JSON照合・和訳行アンカー・菩提寺（保唐寺）への出典追加")
    cite_ok = 0
    cite_total = 0
    if not source_by_id or not trans_by_id:
        v.err("『北里志』行対応表または和訳JSONが空/読み込み不可のため原文句を照合できない")
    if isinstance(doc, dict):
        layer = doc.get("layer", {})
        for i, c in enumerate(layer.get("citations", []) if isinstance(layer.get("citations"), list) else []):
            cite_total += 1
            cite_ok += 1 if verify_citation(c, f"layer:{i + 1}") else 0
        for z in doc.get("zones", []) if isinstance(doc.get("zones"), list) else []:
            zid = z.get("id", "?")
            cites = z.get("citations")
            if not isinstance(cites, list) or not cites:
                v.err(f"beili.json {zid}: citations が空")
                continue
            for i, c in enumerate(cites):
                cite_total += 1
                cite_ok += 1 if verify_citation(c, f"{zid}:{i + 1}") else 0
        for p in doc.get("persons", []) if isinstance(doc.get("persons"), list) else []:
            pid = p.get("id", "?")
            cite_total += 1
            cite_ok += 1 if verify_citation(p.get("anchor"), f"{pid}:anchor") else 0
            for ep in p.get("episodes", []) if isinstance(p.get("episodes"), list) else []:
                eid = ep.get("id", pid)
                cite_total += 1
                cite_ok += 1 if verify_citation(ep.get("anchor"), f"{eid}:anchor") else 0
                if (ep.get("anchor") or {}).get("line_id", "").strip() == "":
                    v.err(f"beili.json {eid}: 行IDが空")
        pcs = doc.get("place_citations")
        if not isinstance(pcs, list) or len(pcs) != EXPECTED_BEILI_PLACE_CITATIONS:
            v.err(f"beili.json place_citations が {EXPECTED_BEILI_PLACE_CITATIONS} 件でない: {len(pcs) if isinstance(pcs, list) else type(pcs).__name__}")
            pcs = pcs if isinstance(pcs, list) else []
        place_by_id = {p.get("id"): p for p in places if isinstance(p, dict)}
        beili_person_names = {p.get("name") for p in doc.get("persons", []) if isinstance(p, dict)}
        zone_names = {z.get("name") for z in doc.get("zones", []) if isinstance(z, dict)}
        for pc in pcs:
            pc_keys = set(pc.keys()) if isinstance(pc, dict) else set()
            if pc_keys != {"place_id", "place_name", "beili_name", "relation", "citations"}:
                v.err(f"beili.json place_citations のキーが想定外（重複マーカー用の座標等を持たない）: {sorted(pc_keys)}")
            if pc.get("place_id") != BEILI_PLACE_ID:
                v.err(f"beili.json place_citations の place_id が {BEILI_PLACE_ID!r} でない: {pc.get('place_id')!r}")
            if pc.get("place_name") != "菩提寺" or pc.get("beili_name") != "保唐寺":
                v.err(f"beili.json place_citations が 菩提寺＝保唐寺 でない: {pc.get('place_name')!r} / {pc.get('beili_name')!r}")
            if not isinstance(pc.get("relation"), str) or not pc.get("relation").strip():
                v.err("beili.json place_citations.relation が空")
            place = place_by_id.get(BEILI_PLACE_ID)
            if place is None:
                v.err(f"places.json に {BEILI_PLACE_ID} が存在しない")
            else:
                if place.get("name") != "菩提寺":
                    v.err(f"places.json {BEILI_PLACE_ID} の名称が 菩提寺 でない: {place.get('name')!r}")
                if place.get("kind") != "寺" or place.get("fang_id") != BEILI_FANG_ID:
                    v.err(f"places.json {BEILI_PLACE_ID} が 寺・{BEILI_FANG_ID} でない: {place.get('kind')!r}/{place.get('fang_id')!r}")
                if "保唐寺" not in (place.get("note") or ""):
                    v.err(f"places.json {BEILI_PLACE_ID} の note に保唐寺（改称）の記載がない")
            if any(p.get("name") == "保唐寺" for p in places if isinstance(p, dict)):
                v.err("places.json に 保唐寺 の別マーカー（重複施設）が存在する")
            if "保唐寺" in beili_person_names or "保唐寺" in zone_names:
                v.err("beili.json の人物/区画に 保唐寺 の重複マーカーがある")
            cites = pc.get("citations")
            if not isinstance(cites, list) or not cites:
                v.err("beili.json place_citations.citations が空")
                cites = []
            for i, c in enumerate(cites):
                cite_total += 1
                cite_ok += 1 if verify_citation(c, f"{BEILI_PLACE_ID}:{i + 1}") else 0
            if {c.get("line_id") for c in cites if isinstance(c, dict)} != {"L049", "L052"}:
                v.err(f"beili.json 菩提寺（保唐寺）の出典行が L049・L052 でない: {sorted(str(c.get('line_id')) for c in cites if isinstance(c, dict))!r}")
        if cite_total == 0 or cite_ok != cite_total:
            v.err(f"beili.json の原文句照合が全件 OK でない: {cite_ok}/{cite_total}")
        # 最低件数（人物31+エピソード60+区画+レイヤー+施設）
        if cite_total < 31 + 60:
            v.err(f"beili.json の照合対象 citation が少なすぎる: {cite_total}")
    else:
        v.err("data/beili.json が読み込めない")
    v.end()

    # 5) 仕様と生成物の一致
    v.begin("Issue #6 data/beili_spec.json と data/beili.json の一致（仕様・生成物）")
    if isinstance(spec, dict) and isinstance(doc, dict):
        if spec.get("fang_id") != BEILI_FANG_ID:
            v.err(f"beili_spec.json の fang_id が {BEILI_FANG_ID!r} でない: {spec.get('fang_id')!r}")
        if not isinstance(spec.get("_note"), str) or not spec.get("_note").strip():
            v.err("beili_spec.json に _note がない")

        def cmp_citations(spec_cites, gen_cites, owner: str) -> None:
            spec_cites = spec_cites if isinstance(spec_cites, list) else []
            gen_cites = gen_cites if isinstance(gen_cites, list) else []
            if len(spec_cites) != len(gen_cites):
                v.err(f"{owner}: citation 件数が仕様 {len(spec_cites)} / 生成 {len(gen_cites)} で不一致")
                return
            for i, (sc, gc) in enumerate(zip(spec_cites, gen_cites)):
                if not isinstance(sc, dict) or not isinstance(gc, dict):
                    v.err(f"{owner}: citation[{i}] がオブジェクトでない")
                    continue
                if sc.get("anchor") != gc.get("line_id") or sc.get("quote") != gc.get("source_text"):
                    v.err(f"{owner}: citation[{i}] が仕様と不一致（anchor/quote）")

        slayer, glayer = spec.get("layer", {}), doc.get("layer", {})
        for key in ("note", "basis"):
            if slayer.get(key) != glayer.get(key):
                v.err(f"layer.{key} が仕様と不一致")
        cmp_citations(slayer.get("citations"), glayer.get("citations"), "layer")
        sframe, gframe = spec.get("frame", {}), doc.get("frame", {})
        for key in ("rx", "ry", "rw", "rh", "label", "label_rx", "label_ry", "confidence", "basis", "note"):
            if sframe.get(key) != gframe.get(key):
                v.err(f"frame.{key} が仕様と不一致: {sframe.get(key)!r} != {gframe.get(key)!r}")
        szones, gzones = spec.get("zones", []), doc.get("zones", [])
        if len(szones) != len(gzones):
            v.err(f"zones 件数が仕様 {len(szones)} / 生成 {len(gzones)} で不一致")
        else:
            for sz, gz in zip(szones, gzones):
                zid = sz.get("id", "?")
                for key in ("id", "name", "grade", "grade_label", "confidence", "polygon", "label_rx",
                            "label_ry", "label", "fill", "stroke", "basis", "note"):
                    if sz.get(key) != gz.get(key):
                        v.err(f"zone {zid}: {key} が仕様と不一致")
                cmp_citations(sz.get("citations"), gz.get("citations"), f"zone {zid}")
        spersons, gpersons = spec.get("persons", []), doc.get("persons", [])
        if len(spersons) != len(gpersons):
            v.err(f"persons 件数が仕様 {len(spersons)} / 生成 {len(gpersons)} で不一致")
        else:
            gzone_by_id = {z.get("id"): z for z in gzones if isinstance(z, dict)}
            for i, (sp, gp) in enumerate(zip(spersons, gpersons)):
                expected_id = sp.get("id") or f"beili-person-{i + 1:03d}"
                if expected_id != gp.get("id"):
                    v.err(f"person[{i}]: id が仕様と不一致: {expected_id!r} != {gp.get('id')!r}")
                zid = sp.get("zone_id")
                expected_zone_name = sp.get("zone_name") or (gzone_by_id[zid]["name"] if zid in gzone_by_id else "曲名記載なし")
                checks = {
                    "name": sp.get("name"), "alias": sp.get("alias") or "", "role": sp.get("role"),
                    "role_short": sp.get("role_short"), "zone_id": zid, "zone_name": expected_zone_name,
                    "rx": float(sp.get("rx")), "ry": float(sp.get("ry")), "confidence": sp.get("confidence"),
                    "basis": sp.get("basis"), "bio": sp.get("bio"),
                }
                for key, expected in checks.items():
                    if gp.get(key) != expected:
                        v.err(f"person[{i}] {sp.get('name')!r}: {key} が仕様と不一致: {gp.get(key)!r} != {expected!r}")
                sa, ga = sp.get("anchor") or {}, gp.get("anchor") or {}
                if sa.get("anchor") != ga.get("line_id") or sa.get("quote") != ga.get("source_text"):
                    v.err(f"person[{i}] {sp.get('name')!r}: anchor が仕様と不一致")
                seps, geps = sp.get("episodes") or [], gp.get("episodes") or []
                if len(seps) != len(geps):
                    v.err(f"person[{i}] {sp.get('name')!r}: episodes 件数が仕様と不一致")
                else:
                    for j, (se, ge) in enumerate(zip(seps, geps)):
                        if se.get("title") != ge.get("title") or se.get("summary") != ge.get("summary"):
                            v.err(f"person[{i}] {sp.get('name')!r}: episode[{j}] の title/summary が仕様と不一致")
                        sea, gea = se.get("anchor") or {}, ge.get("anchor") or {}
                        if sea != gea.get("line_id") or se.get("quote") != gea.get("source_text"):
                            v.err(f"person[{i}] {sp.get('name')!r}: episode[{j}] の anchor が仕様と不一致")
        spcs, gpcs = spec.get("place_citations", []) or [], doc.get("place_citations", []) or []
        if len(spcs) != len(gpcs):
            v.err(f"place_citations 件数が仕様 {len(spcs)} / 生成 {len(gpcs)} で不一致")
        else:
            for i, (spc, gpc) in enumerate(zip(spcs, gpcs)):
                for key in ("place_id", "place_name", "beili_name", "relation"):
                    if spc.get(key) != gpc.get(key):
                        v.err(f"place_citations[{i}]: {key} が仕様と不一致")
                cmp_citations(spc.get("citations"), gpc.get("citations"), f"place_citations[{i}]")
    else:
        v.err("beili_spec.json または beili.json が読み込めない")
    v.end()


def check_external_sources(v: Validator, places_doc: dict) -> None:
    """Issue #7: 既存施設カードへの『寺塔記』『両京新記』出典追加（新規マーカーなし）。"""
    for path in (EXTERNAL_JSON, EXTERNAL_SPEC, EXTERNAL_GENERATOR):
        if not path.exists():
            v.err(f"必要なファイルがない: {path.relative_to(ROOT)}")
    for sid, meta in EXTERNAL_SOURCES.items():
        for key in ("source_table", "translation_json", "gis_table"):
            if not Path(meta[key]).exists():
                v.err(f"参照元がない: {sid} {key} = {meta[key]}")
    doc = load_json(EXTERNAL_JSON) if EXTERNAL_JSON.exists() else None
    spec = load_json(EXTERNAL_SPEC) if EXTERNAL_SPEC.exists() else None
    if not isinstance(doc, dict) or not isinstance(spec, dict):
        v.begin("Issue #7 『寺塔記』『両京新記』出典: 生成・スキーマ・件数")
        v.err("external_sources.json または external_sources_spec.json が読み込めない")
        v.end()
        return
    place_by_id = {p["id"]: p for p in places_doc.get("places", [])}
    src_data = {}
    for sid, meta in EXTERNAL_SOURCES.items():
        if Path(meta["source_table"]).exists() and Path(meta["translation_json"]).exists():
            src_rows = load_json(Path(meta["source_table"]))["rows"]
            trans_rows = load_json(Path(meta["translation_json"]))["rows"]
            src_data[sid] = {
                "source_by_id": {r["line_id"]: r for r in src_rows},
                "trans_by_id": {r["line_id"]: r for r in trans_rows},
            }
        else:
            src_data[sid] = {"source_by_id": {}, "trans_by_id": {}}

    # 1) 生成・スキーマ・件数・新規マーカーなし
    v.begin("Issue #7 『寺塔記』『両京新記』出典: 生成スクリプト・スキーマ・件数（82施設）・新規マーカーなし")
    if EXTERNAL_GENERATOR.exists():
        gen_src = EXTERNAL_GENERATOR.read_text(encoding="utf-8")
        for needle in ("external_sources_spec.json", "external_sources.json", "自動生成・手編集禁止",
                       "寺塔記", "両京新記", "translation_base", "行対応表.json", "和訳"):
            if needle not in gen_src:
                v.err(f"scripts/generate_external_sources.py に {needle!r} がない")
    if not str(doc.get("_generated", "")).startswith("自動生成・手編集禁止"):
        v.err("external_sources.json に自動生成・手編集禁止の注記がない")
    if not isinstance(doc.get("_note"), str) or "新規マーカー" not in doc.get("_note", ""):
        v.err("external_sources.json の _note に新規マーカーなしの説明がない")
    if doc.get("generated_at") != "2026-12-29":
        v.err(f"external_sources.json の generated_at が 2026-12-29 でない: {doc.get('generated_at')!r}")
    srcs = doc.get("sources", {})
    for sid, meta in EXTERNAL_SOURCES.items():
        s = srcs.get(sid, {})
        if s.get("name") != meta["name"] or s.get("translation_base") != meta["translation_base"]:
            v.err(f"external_sources.json sources.{sid} が {meta['name']} / {meta['translation_base']} でない: {s!r}")
    pcs = doc.get("place_citations")
    if not isinstance(pcs, list):
        v.err("external_sources.json place_citations がリストでない")
        pcs = []
    by_id = {}
    for pc in pcs:
        pid = pc.get("place_id") if isinstance(pc, dict) else None
        if pid in by_id:
            v.err(f"place_citations の place_id 重複: {pid}")
        by_id[pid] = pc
    counts = doc.get("counts", {})
    if counts.get("places_total") != EXPECTED_EXTERNAL_PLACES or counts.get("places_total") != len(pcs):
        v.err(f"外部出典 places_total が {EXPECTED_EXTERNAL_PLACES} / 実数 {len(pcs)} でない: {counts.get('places_total')!r}")
    if counts.get("by_source") != {"sitaji": len(EXPECTED_SITAJI), "ryokyo": EXPECTED_RYOKYO_PLACES}:
        v.err(f"外部出典 by_source が不一致: {counts.get('by_source')!r}")
    if counts.get("citations") != EXPECTED_EXTERNAL_CITATIONS:
        v.err(f"外部出典 citations が {EXPECTED_EXTERNAL_CITATIONS} でない: {counts.get('citations')!r}")
    if counts.get("art_places") != EXPECTED_EXTERNAL_ART_PLACES:
        v.err(f"外部出典 art_places が {EXPECTED_EXTERNAL_ART_PLACES} でない: {counts.get('art_places')!r}")
    cite_total = sum(len(pc.get("citations", [])) for pc in pcs if isinstance(pc, dict))
    if cite_total != EXPECTED_EXTERNAL_CITATIONS:
        v.err(f"外部出典の原文句実数 {cite_total} != {EXPECTED_EXTERNAL_CITATIONS}")
    # 新規マーカーなし: places 700件・beili 31名の不変、外部出典の place_id がすべて既存の places に存在
    if len(places_doc.get("places", [])) != EXPECTED_PLACES_TOTAL:
        v.err(f"places.json の施設数が {EXPECTED_PLACES_TOTAL} でない（新規マーカー禁止）: {len(places_doc.get('places', []))}")
    for pid in by_id:
        if pid not in place_by_id:
            v.err(f"外部出典の place_id {pid!r} が places.json に存在しない")
    if BEILI_JSON.exists():
        bc = load_json(BEILI_JSON).get("counts", {})
        if bc.get("persons") != 31 or bc.get("zones") != 3:
            v.err(f"beili.json の人物/区画数が変わっている（新規マーカー禁止）: {bc.get('persons')}/{bc.get('zones')}")
    v.end()

    # 2) 寺塔記: 11寺の寺条・行ID・同定区分・坊名の食い違い・壁画・塑像の記載
    v.begin("Issue #7 『寺塔記』出典: 11寺の寺条・行ID・同定区分・坊名の食い違い（要確認）・壁画／塑像の記載")
    sj_pcs = [pc for pc in pcs if isinstance(pc, dict) and pc.get("source_id") == "sitaji"]
    if {pc.get("place_id") for pc in sj_pcs} != set(EXPECTED_SITAJI):
        v.err(f"『寺塔記』の対象 place_id が11寺と不一致: {sorted(set(pc.get('place_id') for pc in sj_pcs) ^ set(EXPECTED_SITAJI))!r}")
    for pid, (temple_id, section, ident) in EXPECTED_SITAJI.items():
        pc = by_id.get(pid)
        if not pc:
            continue
        if pc.get("source_id") != "sitaji" or pc.get("source_name") != "寺塔記":
            v.err(f"『寺塔記』{pid}: source_id/source_name が不正: {pc.get('source_id')!r}/{pc.get('source_name')!r}")
        if pc.get("temple_id") != temple_id:
            v.err(f"『寺塔記』{pid}: temple_id が {temple_id} でない: {pc.get('temple_id')!r}")
        if pc.get("section") != section:
            v.err(f"『寺塔記』{pid}: section（寺条見出し）が {section!r} でない: {pc.get('section')!r}")
        if pc.get("ident_kind") != ident:
            v.err(f"『寺塔記』{pid}: ident_kind が {ident!r} でない: {pc.get('ident_kind')!r}")
        if not str(pc.get("lines", "")).startswith("L") or "–" not in str(pc.get("lines", "")):
            v.err(f"『寺塔記』{pid}: lines（行ID範囲）が不正: {pc.get('lines')!r}")
        art_ids = pc.get("art_line_ids") or []
        cite_ids = {c.get("line_id") for c in pc.get("citations", []) if isinstance(c, dict)}
        if not art_ids:
            v.err(f"『寺塔記』{pid}: 壁画／塑像の記載（art_line_ids）がない")
        for lid in art_ids:
            if lid not in cite_ids:
                v.err(f"『寺塔記』{pid}: art_line_ids {lid} が citations にない")
        if not str(pc.get("art_desc", "")).strip():
            v.err(f"『寺塔記』{pid}: art_desc が空")
        # 壁画・塑像を含む寺塔記の原文句が最低1つ citations にあること
        art_n = sum(1 for c in pc.get("citations", []) if isinstance(c, dict) and c.get("line_id") in art_ids)
        if art_n == 0:
            v.err(f"『寺塔記』{pid}: 壁画・塑像の記載の原文句が citations にない")
        rel = pc.get("relation", "")
        if "『寺塔記』" not in rel or section not in rel or temple_id not in rel:
            v.err(f"『寺塔記』{pid}: relation に寺条・寺条IDの記載がない")
        if ident in ("推定同定（要確認）", "坊名の食い違い（要確認）", "対応（位置未確認）"):
            if "要確認" not in rel and "未確認" not in rel:
                v.err(f"『寺塔記』{pid}: 推定・食い違いの注記に「要確認」「未確認」がない")
    for pid, keys in EXPECTED_FANG_MISMATCH.items():
        pc = by_id.get(pid, {})
        rel = pc.get("relation", "") + " " + pc.get("note", "")
        miss = [k for k in keys if k not in rel]
        if miss:
            v.err(f"『寺塔記』坊名の食い違い {pid}: relation/note に {miss!r} がない")
        if "要確認" not in rel:
            v.err(f"『寺塔記』坊名の食い違い {pid}: 「要確認」の明記がない")
    v.end()

    # 3) 両京新記: 71施設の同定区分・推定同定の「と見られる／要確認」・新規マーカーなし
    v.begin("Issue #7 『両京新記』出典: 寺観62件・邸宅官署9件の同定区分・推定同定は「と見られる／要確認」と明記")
    rk_pcs = [pc for pc in pcs if isinstance(pc, dict) and pc.get("source_id") == "ryokyo"]
    rk_ids = {pc.get("place_id") for pc in rk_pcs}
    if rk_ids != set(EXPECTED_RYOKYO_PLACE_IDS):
        missing = sorted(set(EXPECTED_RYOKYO_PLACE_IDS) - rk_ids)
        extra = sorted(rk_ids - set(EXPECTED_RYOKYO_PLACE_IDS))
        v.err(f"『両京新記』の対象 place_id が71施設と不一致: missing={missing} extra={extra}")
    # GIS対応表の matched（寺観・邸宅官署）と一致すること（対応表が読める場合）
    gis_path = Path(EXTERNAL_SOURCES["ryokyo"]["gis_table"])
    if gis_path.exists():
        gis_rows = load_json(gis_path).get("rows", [])
        gis_matched = {r["place_id"] for r in gis_rows if r.get("status") == "matched" and r.get("category") in ("寺観", "邸宅・官署")}
        if gis_matched != rk_ids:
            v.err(f"『両京新記』の対象が GIS対応表の matched と不一致: missing={sorted(gis_matched - rk_ids)} extra={sorted(rk_ids - gis_matched)}")
    ident_counts = {}
    for pc in rk_pcs:
        ik = pc.get("ident_kind")
        ident_counts[ik] = ident_counts.get(ik, 0) + 1
        if pc.get("source_name") != "両京新記":
            v.err(f"『両京新記』{pc.get('place_id')}: source_name が 両京新記 でない")
        if not str(pc.get("section", "")).strip() or not str(pc.get("lines", "")).startswith("L"):
            v.err(f"『両京新記』{pc.get('place_id')}: section/lines が空または不正")
        rel = pc.get("relation", "")
        if "『両京新記』" not in rel:
            v.err(f"『両京新記』{pc.get('place_id')}: relation に『両京新記』の記載がない")
        if ik in ("推定同定（要確認）", "関連記載（推定）"):
            if "要確認" not in rel and "推定" not in rel:
                v.err(f"『両京新記』{pc.get('place_id')}: 推定の記載に「要確認」「推定」がない")
            if ik == "推定同定（要確認）" and "と見られる" not in rel and "要確認" not in rel:
                v.err(f"『両京新記』{pc.get('place_id')}: 推定同定に「と見られる」「要確認」がない")
    if ident_counts != EXPECTED_RYOKYO_IDENT:
        v.err(f"『両京新記』ident_kind 内訳が不一致: {ident_counts!r} != {EXPECTED_RYOKYO_IDENT!r}")
    if counts.get("by_ident") != {**EXPECTED_SITAJI_IDENT, **EXPECTED_RYOKYO_IDENT} and counts.get("by_ident") != {
        k: EXPECTED_SITAJI_IDENT.get(k, 0) + EXPECTED_RYOKYO_IDENT.get(k, 0)
        for k in set(EXPECTED_SITAJI_IDENT) | set(EXPECTED_RYOKYO_IDENT)
    }:
        v.err(f"外部出典 by_ident 内訳が不一致: {counts.get('by_ident')!r}")
    unc_ids = {pc.get("place_id") for pc in rk_pcs if pc.get("ident_kind") == "推定同定（要確認）"}
    if unc_ids != set(EXPECTED_RYOKYO_UNCERTAIN):
        v.err(f"『両京新記』推定同定の place_id が確定リストと不一致: missing={sorted(set(EXPECTED_RYOKYO_UNCERTAIN) - unc_ids)} extra={sorted(unc_ids - set(EXPECTED_RYOKYO_UNCERTAIN))}")
    rel_ids = {pc.get("place_id") for pc in rk_pcs if pc.get("ident_kind") == "関連記載（推定）"}
    if rel_ids != set(EXPECTED_RYOKYO_RELATED):
        v.err(f"『両京新記』関連記載（推定）の place_id が確定リストと不一致: {sorted(rel_ids)!r}")
    if by_id.get("place-0089", {}).get("ident_kind") != "関連記載（推定）":
        v.err("『両京新記』太府寺（place-0089）が「関連記載（推定）」でない")
    # 推定同定13件・関連記載1件は relation に「と見られる」または「要確認」を含むこと
    for pid in EXPECTED_RYOKYO_UNCERTAIN:
        rel = by_id.get(pid, {}).get("relation", "")
        if "と見られる" not in rel and "要確認" not in rel:
            v.err(f"『両京新記』推定同定 {pid}: relation に「と見られる」「要確認」がない")
    for pid in EXPECTED_RYOKYO_RELATED:
        rel = by_id.get(pid, {}).get("relation", "")
        if "推定" not in rel and "要確認" not in rel:
            v.err(f"『両京新記』関連記載 {pid}: relation に「推定」「要確認」がない")
    # 推定同定・関連記載以外の対応は、断定できる対応（対応・表記の揺れ・同名別坊・部分名）のみ
    for pc in rk_pcs:
        if pc.get("ident_kind") not in EXPECTED_RYOKYO_IDENT:
            v.err(f"『両京新記』{pc.get('place_id')}: 未知の ident_kind {pc.get('ident_kind')!r}")
    # 同定区分に推定・要確認を含むものは、区分自体か relation に「推定」「要確認」「と見られる」「未確認」が必須
    for pc in pcs:
        ik = pc.get("ident_kind", "")
        rel = pc.get("relation", "") + " " + pc.get("note", "")
        if any(k in ik for k in ("推定", "要確認", "食い違い", "未確認", "関連記載")):
            if not any(k in rel for k in ("要確認", "と見られる", "未確認", "推定")):
                v.err(f"{pc.get('place_id')}: 推定・要確認の区分 {ik!r} なのに relation に明記がない")
        if "食い違い" in rel:
            if "要確認" not in rel:
                v.err(f"{pc.get('place_id')}: 坊の歸屬の食い違いに「要確認」がない")
            if "と見られる" not in rel and "食い違い" not in ik:
                v.err(f"{pc.get('place_id')}: 坊の歸屬の食い違いが断定調（「と見られる」がない）")
    v.end()

    # 4) 原文句の照合・和訳行アンカー・壁画/塑像の原文一致
    v.begin("Issue #7 『寺塔記』『両京新記』出典: 全原文句の原文・和訳JSON照合と和訳行アンカー #L###")
    by_section_head = {}
    for sid in ("sitaji", "ryokyo"):
        for row in src_data[sid]["source_by_id"].values():
            if row.get("kind") == "heading" and (row.get("section") or "").strip():
                by_section_head.setdefault((sid, row.get("section")), row.get("line_id"))
    cite_ok = cit_total = 0
    for pc in pcs:
        pid = pc.get("place_id")
        sid = pc.get("source_id")
        if sid not in src_data:
            v.err(f"{pid}: source_id {sid!r} が不正")
            continue
        sd = src_data[sid]
        base = EXTERNAL_SOURCES[sid]["translation_base"]
        cites = pc.get("citations") or []
        if not cites:
            v.err(f"{pid}: citations が空")
        for i, c in enumerate(cites):
            cit_total += 1
            lid = c.get("line_id")
            q = c.get("source_text") or ""
            src = sd["source_by_id"].get(lid)
            trans = sd["trans_by_id"].get(lid)
            if src is None or trans is None:
                v.err(f"{pid}:{i + 1}: 行ID {lid!r} が {sid} の行対応表/和訳JSONにない")
                continue
            ok = True
            if not q or q not in src["text"]:
                v.err(f"{pid}:{i + 1}: source_text が {sid} {lid} の原文に含まれない: {q!r}")
                ok = False
            if not q or q not in (trans.get("original") or ""):
                v.err(f"{pid}:{i + 1}: source_text が {sid} 和訳JSONの {lid} 原文に含まれない: {q!r}")
                ok = False
            if c.get("translation_url") != f"{base}#{lid}":
                v.err(f"{pid}:{i + 1}: translation_url が {base}#{lid} でない: {c.get('translation_url')!r}")
                ok = False
            if not (isinstance(lid, str) and re.fullmatch(r"L\d{3}", lid)) or c.get("line") != int(lid[1:]):
                v.err(f"{pid}:{i + 1}: line が行IDと不一致: {c.get('line')!r} != {lid}")
                ok = False
            if c.get("section") != (src.get("section") or "") or c.get("kind") != (src.get("kind") or ""):
                v.err(f"{pid}:{i + 1}: section/kind が行対応表と不一致")
                ok = False
            if ok:
                cite_ok += 1
        # 行ID範囲の整合（lines の両端が citations の最小・最大と一致）
        lines_txt = pc.get("lines", "")
        m = re.match(r"^(L\d{3})(?:〜|–|-)?(L\d{3})?$", lines_txt)
        ids = sorted(c.get("line_id") for c in cites if c.get("line_id"))
        if not m or not ids:
            v.err(f"{pid}: lines {lines_txt!r} が不正")
        elif sid == "ryokyo":
            # 両京新記: lines は収録原文句の行ID範囲と一致すること
            if m.group(1) != ids[0] or (m.group(2) or m.group(1)) != ids[-1]:
                v.err(f"{pid}: lines {lines_txt!r} が citations の範囲 {ids[0]}〜{ids[-1]} と不一致")
        else:
            # 寺塔記: lines は寺条全体の行ID範囲（GIS対応表の refs_compact）。収録原文句がその範囲内にあること
            lo, hi = m.group(1), (m.group(2) or m.group(1))
            if not (lo <= ids[0] and ids[-1] <= hi):
                v.err(f"{pid}: citations の行が寺条範囲 {lines_txt!r} の外: {ids[0]}〜{ids[-1]}")
            section_head = by_section_head.get((sid, pc.get("section")))
            if section_head and not (lo <= section_head <= hi):
                v.err(f"{pid}: 寺条見出し行 {section_head} が lines {lines_txt!r} の外")
        # 壁画・塑像の記載（寺塔記）: art_line_ids が citations の行IDに含まれること
        for lid in pc.get("art_line_ids") or []:
            if lid not in {c.get("line_id") for c in cites}:
                v.err(f"{pid}: art_line_ids {lid} が citations にない")
    if cite_total == 0 or cite_ok != cite_total:
        v.err(f"外部出典の原文句照合が全件 OK でない: {cite_ok}/{cite_total}")
    if cite_total != EXPECTED_EXTERNAL_CITATIONS:
        v.err(f"外部出典の照合対象 citation 数 {cite_total} != {EXPECTED_EXTERNAL_CITATIONS}")
    v.end()

    # 5) 仕様と生成物の一致
    v.begin("Issue #7 data/external_sources_spec.json と data/external_sources.json の一致（仕様・生成物）")
    spcs = spec.get("places")
    if not isinstance(spcs, list):
        v.err("external_sources_spec.json の places がリストでない")
        spcs = []
    if len(spcs) != len(pcs):
        v.err(f"places 件数が仕様 {len(spcs)} / 生成 {len(pcs)} で不一致")
    else:
        for i, (sp, gp) in enumerate(zip(spcs, pcs)):
            for key in ("place_id", "place_name", "source_id", "entry_name", "section", "lines", "ident_kind", "note"):
                if sp.get(key) != gp.get(key):
                    v.err(f"places[{i}] {sp.get('place_id')}: {key} が仕様と不一致")
            if (sp.get("art_line_ids") or []) != (gp.get("art_line_ids") or []):
                v.err(f"places[{i}] {sp.get('place_id')}: art_line_ids が仕様と不一致")
            if (sp.get("art_desc") or "") != (gp.get("art_desc") or ""):
                v.err(f"places[{i}] {sp.get('place_id')}: art_desc が仕様と不一致")
            scites = sp.get("citations") or []
            gcites = gp.get("citations") or []
            if len(scites) != len(gcites):
                v.err(f"places[{i}] {sp.get('place_id')}: citation 件数が仕様 {len(scites)} / 生成 {len(gcites)} で不一致")
            else:
                for j, (sc, gc) in enumerate(zip(scites, gcites)):
                    if sc.get("anchor") != gc.get("line_id") or sc.get("quote") != gc.get("source_text"):
                        v.err(f"places[{i}] {sp.get('place_id')}: citation[{j}] が仕様と不一致（anchor/quote）")
    v.end()


def check_ruibian(v: Validator, fang: dict, places_doc: dict) -> None:
    """Issue #8: 既存施設・坊カードへの『類編長安志』出典追加（元代の増補・二次編纂。新規マーカーなし）。"""
    v.begin("Issue #8 『類編長安志』出典: 生成スクリプト・スキーマ・件数（147件）・新規マーカーなし")
    for path in (RUIBIAN_JSON, RUIBIAN_SPEC, RUIBIAN_GENERATOR):
        if not path.exists():
            v.err(f"必要なファイルがない: {path.relative_to(ROOT)}")
    for path in (RUIBIAN_SOURCE_TABLE, RUIBIAN_TRANSLATION_JSON, RUIBIAN_GIS_DIR):
        if not path.exists():
            v.err(f"参照元がない: {path}")
    doc = load_json(RUIBIAN_JSON) if RUIBIAN_JSON.exists() else None
    spec = load_json(RUIBIAN_SPEC) if RUIBIAN_SPEC.exists() else None
    if not isinstance(doc, dict) or not isinstance(spec, dict):
        v.err("ruibian.json または ruibian_spec.json が読み込めない")
        v.end()
        return
    place_by_id = {p["id"]: p for p in places_doc.get("places", [])}
    fang_by_id = {f["id"]: f for f in fang.get("fangs", [])}
    src_by_id = {r["line_id"]: r for r in load_json(RUIBIAN_SOURCE_TABLE)["rows"]} if RUIBIAN_SOURCE_TABLE.exists() else {}
    trans_by_id = {r["line_id"]: r for r in load_json(RUIBIAN_TRANSLATION_JSON)["rows"]} if RUIBIAN_TRANSLATION_JSON.exists() else {}

    if RUIBIAN_GENERATOR.exists():
        gen_src = RUIBIAN_GENERATOR.read_text(encoding="utf-8")
        for needle in ("ruibian_spec.json", "ruibian.json", "自動生成・手編集禁止", "類編長安志", "translation_base",
                       "行対応表.json", "和訳", "推定同定（要確認）", "新説"):
            if needle not in gen_src:
                v.err(f"scripts/generate_ruibian.py に {needle!r} がない")
    if not str(doc.get("_generated", "")).startswith("自動生成・手編集禁止"):
        v.err("ruibian.json に自動生成・手編集禁止の注記がない")
    if not isinstance(doc.get("_note"), str) or "新規マーカー" not in doc.get("_note", ""):
        v.err("ruibian.json の _note に新規マーカーなしの説明がない")
    if "元代" not in doc.get("_note", "") and "二次編纂" not in doc.get("_note", ""):
        v.err("ruibian.json の _note に元代の増補・二次編纂の説明がない")
    src = doc.get("source", {})
    if src.get("name") != "類編長安志" or src.get("translation_base") != RUIBIAN_TRANSLATION_BASE or src.get("author") != "元・駱天驤":
        v.err(f"ruibian.json source が 類編長安志 / 元・駱天驤 / {RUIBIAN_TRANSLATION_BASE} でない: {src!r}")
    items = doc.get("items")
    if not isinstance(items, list):
        v.err("ruibian.json items がリストでない")
        items = []
    counts = doc.get("counts", {})
    if counts.get("items") != EXPECTED_RUIBIAN_ITEMS or counts.get("items") != len(items):
        v.err(f"ruibian 件数が {EXPECTED_RUIBIAN_ITEMS} / 実数 {len(items)} でない: {counts.get('items')!r}")
    if counts.get("by_kind") != EXPECTED_RUIBIAN_BY_KIND:
        v.err(f"ruibian by_kind が不一致: {counts.get('by_kind')!r}")
    if counts.get("by_status") != EXPECTED_RUIBIAN_BY_STATUS:
        v.err(f"ruibian by_status が不一致: {counts.get('by_status')!r}")
    if counts.get("by_citation_kind") != EXPECTED_RUIBIAN_BY_CITE_KIND:
        v.err(f"ruibian by_citation_kind が不一致: {counts.get('by_citation_kind')!r}")
    cite_total = sum(len(i.get("citations", [])) for i in items if isinstance(i, dict))
    if counts.get("citations") != EXPECTED_RUIBIAN_CITATIONS or cite_total != EXPECTED_RUIBIAN_CITATIONS:
        v.err(f"ruibian 原文句数が {EXPECTED_RUIBIAN_CITATIONS} でない: counts={counts.get('citations')!r} 実数={cite_total}")
    seen = set()
    place_ids, fang_ids = set(), set()
    for it in items:
        gid = it.get("gis_id")
        k = it.get("target_kind")
        if gid in seen:
            v.err(f"ruibian gis_id 重複: {gid}")
        seen.add(gid)
        if k == "place":
            place_ids.add(gid)
            if gid not in place_by_id:
                v.err(f"ruibian place {gid} が places.json にない")
            elif place_by_id[gid].get("name") != it.get("target_name"):
                v.err(f"ruibian {gid}: target_name が places.json と不一致: {it.get('target_name')!r} != {place_by_id[gid].get('name')!r}")
        elif k == "fang":
            fang_ids.add(gid)
            if gid not in fang_by_id:
                v.err(f"ruibian fang {gid} が fang.json にない")
            elif fang_by_id[gid].get("name") != it.get("target_name"):
                v.err(f"ruibian {gid}: target_name が fang.json と不一致: {it.get('target_name')!r} != {fang_by_id[gid].get('name')!r}")
        else:
            v.err(f"ruibian {gid}: target_kind が不正: {k!r}")
    if place_ids != EXPECTED_RUIBIAN_PLACE_IDS:
        v.err(f"ruibian 施設 place_id が確定リストと不一致: missing={sorted(EXPECTED_RUIBIAN_PLACE_IDS - place_ids)} extra={sorted(place_ids - EXPECTED_RUIBIAN_PLACE_IDS)}")
    if fang_ids != EXPECTED_RUIBIAN_FANG_IDS:
        v.err(f"ruibian 坊 fang_id が確定リストと不一致: missing={sorted(EXPECTED_RUIBIAN_FANG_IDS - fang_ids)} extra={sorted(fang_ids - EXPECTED_RUIBIAN_FANG_IDS)}")
    # 新規マーカーなし: 施設700件・坊109・北里31名の不変、既存の external_sources 82施設も不変
    if len(places_doc.get("places", [])) != EXPECTED_PLACES_TOTAL:
        v.err(f"places.json の施設数が {EXPECTED_PLACES_TOTAL} でない（新規マーカー禁止）: {len(places_doc.get('places', []))}")
    if len(fang.get("fangs", [])) != EXPECTED_TOTAL:
        v.err(f"fang.json の坊数が {EXPECTED_TOTAL} でない（新規マーカー禁止）: {len(fang.get('fangs', []))}")
    if BEILI_JSON.exists():
        bc = load_json(BEILI_JSON).get("counts", {})
        if bc.get("persons") != 31 or bc.get("zones") != 3:
            v.err(f"beili.json の人物/区画数が変わっている（新規マーカー禁止）: {bc.get('persons')}/{bc.get('zones')}")
    if EXTERNAL_JSON.exists():
        xc = load_json(EXTERNAL_JSON).get("counts", {})
        if xc.get("places_total") != EXPECTED_EXTERNAL_PLACES:
            v.err(f"external_sources.json の施設数が変わっている: {xc.get('places_total')!r}")
    v.end()

    # 2) 対応表との一致（対応143・推定同定（要確認）4）・推定同定の「と見られる／要確認」・新説の区別
    v.begin("Issue #8 『類編長安志』出典: GIS対応表との一致（対応143・推定同定（要確認）4）・推定同定は「と見られる／要確認」・新説の区分")
    gis_by_id: dict[str, set] = {}
    gis_entry_count = 0
    gis_unlisted = {}
    gis_unlisted_fangs = 0
    if RUIBIAN_GIS_DIR.exists():
        for gf in sorted(RUIBIAN_GIS_DIR.glob("GIS対応表*.json")):
            gd = load_json(gf)
            for e in gd.get("entries", []):
                if e.get("status") != "未収録":
                    gis_by_id.setdefault(e.get("gis_id") or "", set()).add(e.get("status"))
                    if not str(e.get("gis_id", "")).startswith("area-"):
                        gis_entry_count += 1
                else:
                    cat = e.get("category") or "(none)"
                    gis_unlisted[cat] = gis_unlisted.get(cat, 0) + 1
            for e in gd.get("fang_entries", []):
                if e.get("status") != "未収録":
                    gis_by_id.setdefault(e.get("gis_id") or "", set()).add(e.get("status"))
                else:
                    gis_unlisted_fangs += 1
        gis_targets = {gid for gid in gis_by_id if gid.startswith(("place-", "fang-"))}
        if gis_targets != set(seen):
            v.err(f"ruibian の対象が GIS対応表の対応・推定同定と一致しない: missing={sorted(gis_targets - set(seen))} extra={sorted(set(seen) - gis_targets)}")
        if gis_unlisted_fangs != EXPECTED_RUIBIAN_UNLISTED_FANGS:
            v.err(f"GIS未収録の坊数が {EXPECTED_RUIBIAN_UNLISTED_FANGS} でない: {gis_unlisted_fangs}")
        if sum(gis_unlisted.values()) != EXPECTED_RUIBIAN_UNLISTED_ENTRIES:
            v.err(f"GIS未収録の本表件数が {EXPECTED_RUIBIAN_UNLISTED_ENTRIES} でない: {sum(gis_unlisted.values())}")
        for cat, n in EXPECTED_RUIBIAN_UNLISTED_CATS.items():
            if gis_unlisted.get(cat, 0) != n:
                v.err(f"GIS未収録の分類 {cat!r} が {n} 件でない: {gis_unlisted.get(cat, 0)!r}")
    est_ids = set()
    new_ids = set()
    for it in items:
        gid = it.get("gis_id")
        st = it.get("status")
        if st not in gis_by_id.get(gid, set()):
            v.err(f"ruibian {gid}: status {st!r} が GIS対応表の {sorted(gis_by_id.get(gid, set()))!r} にない")
        rel = it.get("relation", "")
        if st == "推定同定（要確認）":
            est_ids.add(gid)
            for kw in ("要確認", "と見られる"):
                if kw not in rel:
                    v.err(f"ruibian {gid}: 推定同定の relation に「{kw}」がない")
        elif st == "対応":
            pass
        else:
            v.err(f"ruibian {gid}: 未知の status {st!r}")
        cites = it.get("citations") or []
        if not cites:
            v.err(f"ruibian {gid}: citations が空")
        if any(c.get("kind") == "新説" for c in cites):
            new_ids.add(gid)
            if "新説" not in rel and "新説" not in (it.get("note") or ""):
                v.err(f"ruibian {gid}: kind=新説 なのに relation/note に「新説」の記載がない")
        if not str(it.get("entry_name", "")).strip():
            v.err(f"ruibian {gid}: entry_name が空")
        if not str(rel).strip():
            v.err(f"ruibian {gid}: relation が空")
    if est_ids != set(EXPECTED_RUIBIAN_EST):
        v.err(f"ruibian 推定同定（要確認）の place_id が確定リストと不一致: {sorted(est_ids)!r} != {sorted(EXPECTED_RUIBIAN_EST)!r}")
    if new_ids != set(EXPECTED_RUIBIAN_NEWSETS):
        v.err(f"ruibian 新説の place_id が確定リストと不一致: {sorted(new_ids)!r} != {sorted(EXPECTED_RUIBIAN_NEWSETS)!r}")
    # 推定同定は断定しない（relation に「対応すると見られる」「要確認」の形を必須にする）
    for it in items:
        if it.get("status") == "推定同定（要確認）":
            if "対応すると見られる" not in it.get("relation", ""):
                v.err(f"ruibian {it.get('gis_id')}: 推定同定は「対応すると見られる（推定同定・要確認）」の形で明記する")
    v.end()

    # 3) 原文句の照合・和訳行アンカー
    v.begin("Issue #8 『類編長安志』出典: 全原文句の原文・和訳JSON照合と和訳行アンカー #L####")
    cite_ok = cit_total = 0
    for it in items:
        gid = it.get("gis_id")
        for j, c in enumerate(it.get("citations") or []):
            cit_total += 1
            lid = c.get("line_id")
            q = c.get("source_text") or ""
            src = src_by_id.get(lid)
            trans = trans_by_id.get(lid)
            if src is None or trans is None:
                v.err(f"ruibian {gid}:{j + 1}: 行ID {lid!r} が類編長安志の行対応表/和訳JSONにない")
                continue
            ok = True
            if not q or q not in src["text"]:
                v.err(f"ruibian {gid}:{j + 1}: source_text が {lid} の原文に含まれない: {q!r}")
                ok = False
            if not q or q not in (trans.get("original") or ""):
                v.err(f"ruibian {gid}:{j + 1}: source_text が和訳JSONの {lid} 原文に含まれない: {q!r}")
                ok = False
            if c.get("translation_url") != f"{RUIBIAN_TRANSLATION_BASE}#{lid}":
                v.err(f"ruibian {gid}:{j + 1}: translation_url が {RUIBIAN_TRANSLATION_BASE}#{lid} でない: {c.get('translation_url')!r}")
                ok = False
            if not (isinstance(lid, str) and re.fullmatch(r"L\d{4}", lid)) or c.get("line") != int(lid[1:]):
                v.err(f"ruibian {gid}:{j + 1}: line が行IDと不一致: {c.get('line')!r} != {lid!r}")
                ok = False
            if c.get("volume") != (src.get("volume") or ""):
                v.err(f"ruibian {gid}:{j + 1}: volume が行対応表と不一致: {c.get('volume')!r} != {src.get('volume')!r}")
                ok = False
            if c.get("kind") not in ("対応記載", "新説"):
                v.err(f"ruibian {gid}:{j + 1}: kind が不正: {c.get('kind')!r}")
                ok = False
            if ok:
                cite_ok += 1
        # 行IDの範囲表記の整合（lines が citation の行IDを含むこと）
        lines_txt = it.get("lines") or ""
        cids = [c.get("line_id") for c in (it.get("citations") or []) if c.get("line_id")]
        if not lines_txt or not cids or lines_txt not in cids:
            v.err(f"ruibian {gid}: lines {lines_txt!r} が citations の行ID {cids!r} に含まれない")
    if cite_total != EXPECTED_RUIBIAN_CITATIONS:
        v.err(f"ruibian の照合対象 citation 数 {cite_total} != {EXPECTED_RUIBIAN_CITATIONS}")
    if cite_ok != cite_total:
        v.err(f"ruibian の原文句照合が全件 OK でない: {cite_ok}/{cite_total}")
    v.end()

    # 4) 仕様と生成物の一致
    v.begin("Issue #8 data/ruibian_spec.json と data/ruibian.json の一致（仕様・生成物）")
    sitems = spec.get("items")
    if not isinstance(sitems, list):
        v.err("ruibian_spec.json の items がリストでない")
        sitems = []
    if len(sitems) != len(items):
        v.err(f"ruibian items 件数が仕様 {len(sitems)} / 生成 {len(items)} で不一致")
    else:
        for i, (si, gi) in enumerate(zip(sitems, items)):
            for key in ("gis_id", "target_kind", "target_name", "status", "entry_name", "lines"):
                if si.get(key) != gi.get(key):
                    v.err(f"ruibian items[{i}] {si.get('gis_id')}: {key} が仕様と不一致")
            # 新説の注記は生成側で relation に補う場合があるので「仕様の relation を含む」ことで一致を確認する
            srel = si.get("relation") or ""
            grel = gi.get("relation") or ""
            if srel != grel and not (grel.startswith(srel) and "新説" in grel[len(srel):]):
                v.err(f"ruibian items[{i}] {si.get('gis_id')}: relation が仕様と不一致")
            sc = si.get("citations") or []
            gc = gi.get("citations") or []
            if len(sc) != len(gc):
                v.err(f"ruibian items[{i}] {si.get('gis_id')}: citation 件数が仕様 {len(sc)} / 生成 {len(gc)} で不一致")
            else:
                for j, (a, b) in enumerate(zip(sc, gc)):
                    if a.get("anchor") != b.get("line_id") or a.get("quote") != b.get("source_text") or a.get("kind") != b.get("kind"):
                        v.err(f"ruibian items[{i}] {si.get('gis_id')}: citation[{j}] が仕様と不一致")
    v.end()


def check_tangliangjing(v: Validator, fang: dict, places_doc: dict) -> None:
    """Issue #9: 既存施設・坊カードへの『唐兩京城坊考』出典追加（清の考証書・二次編纂。新規マーカーなし）。"""
    v.begin("Issue #9 『唐兩京城坊考』出典: 生成スクリプト・スキーマ・件数（592件）・新規マーカーなし")
    for path in (TANGLIANG_JSON, TANGLIANG_SPEC, TANGLIANG_GENERATOR):
        if not path.exists():
            v.err(f"必要なファイルがない: {path.relative_to(ROOT)}")
    for path in (TANGLIANG_SOURCE_TABLE, TANGLIANG_TRANSLATION_JSON, TANGLIANG_GIS_JSON):
        if not path.exists():
            v.err(f"参照元がない: {path}")
    doc = load_json(TANGLIANG_JSON) if TANGLIANG_JSON.exists() else None
    spec = load_json(TANGLIANG_SPEC) if TANGLIANG_SPEC.exists() else None
    if not isinstance(doc, dict) or not isinstance(spec, dict):
        v.err("tangliangjing.json または tangliangjing_spec.json が読み込めない")
        v.end()
        return
    place_by_id = {p["id"]: p for p in places_doc.get("places", [])}
    fang_by_id = {f["id"]: f for f in fang.get("fangs", [])}
    src_by_id = {r["line_id"]: r for r in load_json(TANGLIANG_SOURCE_TABLE)["rows"]} if TANGLIANG_SOURCE_TABLE.exists() else {}
    trans_by_id = {r["line_id"]: r for r in load_json(TANGLIANG_TRANSLATION_JSON)["rows"]} if TANGLIANG_TRANSLATION_JSON.exists() else {}

    if TANGLIANG_GENERATOR.exists():
        gen_src = TANGLIANG_GENERATOR.read_text(encoding="utf-8")
        for needle in ("tangliangjing_spec.json", "tangliangjing.json", "自動生成・手編集禁止", "唐兩京城坊考", "translation_base",
                       "行対応表.json", "和訳", "推定同定（要確認）", "source_layer", "徐松原文", "張穆校補", "程鴻詔校補記"):
            if needle not in gen_src:
                v.err(f"scripts/generate_tangliangjing.py に {needle!r} がない")
    if not str(doc.get("_generated", "")).startswith("自動生成・手編集禁止"):
        v.err("tangliangjing.json に自動生成・手編集禁止の注記がない")
    if not isinstance(doc.get("_note"), str) or "新規マーカー" not in doc.get("_note", ""):
        v.err("tangliangjing.json の _note に新規マーカーなしの説明がない")
    if "清代" not in doc.get("_note", "") or "二次編纂" not in doc.get("_note", ""):
        v.err("tangliangjing.json の _note に清代の考証書・二次編纂の説明がない")
    src = doc.get("source", {})
    if (src.get("name") != "唐兩京城坊考" or src.get("translation_base") != TANGLIANG_TRANSLATION_BASE
            or "徐松" not in str(src.get("author", "")) or "程鴻詔" not in str(src.get("author", ""))
            or src.get("source_layers") != list(TANGLIANG_SOURCE_LAYERS)):
        v.err(f"tangliangjing.json source が 唐兩京城坊考 / 徐松（張穆校補・程鴻詔校補記）/ {TANGLIANG_TRANSLATION_BASE} / {TANGLIANG_SOURCE_LAYERS!r} でない: {src!r}")
    items = doc.get("items")
    if not isinstance(items, list):
        v.err("tangliangjing.json items がリストでない")
        items = []
    counts = doc.get("counts", {})
    if counts.get("items") != EXPECTED_TANGLIANG_ITEMS or counts.get("items") != len(items):
        v.err(f"tangliangjing 件数が {EXPECTED_TANGLIANG_ITEMS} / 実数 {len(items)} でない: {counts.get('items')!r}")
    if counts.get("by_kind") != EXPECTED_TANGLIANG_BY_KIND:
        v.err(f"tangliangjing by_kind が不一致: {counts.get('by_kind')!r}")
    if counts.get("by_status") != EXPECTED_TANGLIANG_BY_STATUS:
        v.err(f"tangliangjing by_status が不一致: {counts.get('by_status')!r}")
    if counts.get("by_source_layer") != EXPECTED_TANGLIANG_BY_SOURCE_LAYER:
        v.err(f"tangliangjing by_source_layer が不一致: {counts.get('by_source_layer')!r}")
    if counts.get("by_source_layer_place") != EXPECTED_TANGLIANG_BY_SOURCE_LAYER_PLACE or counts.get("by_source_layer_fang") != EXPECTED_TANGLIANG_BY_SOURCE_LAYER_FANG:
        v.err(f"tangliangjing by_source_layer_place/fang が不一致: {counts.get('by_source_layer_place')!r} / {counts.get('by_source_layer_fang')!r}")
    if counts.get("unlisted_places") != EXPECTED_TANGLIANG_UNLISTED_PLACES or counts.get("unlisted_fangs") != EXPECTED_TANGLIANG_UNLISTED_FANGS:
        v.err(f"tangliangjing 未収録件数が不一致: places={counts.get('unlisted_places')!r} fangs={counts.get('unlisted_fangs')!r}")
    cite_total = sum(len(i.get("citations", [])) for i in items if isinstance(i, dict))
    if counts.get("citations") != EXPECTED_TANGLIANG_CITATIONS or cite_total != EXPECTED_TANGLIANG_CITATIONS:
        v.err(f"tangliangjing 原文句数が {EXPECTED_TANGLIANG_CITATIONS} でない: counts={counts.get('citations')!r} 実数={cite_total}")
    seen = set()
    place_ids, fang_ids = set(), set()
    est_ids = set()
    for it in items:
        gid = it.get("gis_id")
        k = it.get("target_kind")
        if gid in seen:
            v.err(f"tangliangjing gis_id 重複: {gid}")
        seen.add(gid)
        if k == "place":
            place_ids.add(gid)
            if gid not in place_by_id:
                v.err(f"tangliangjing place {gid} が places.json にない")
            elif place_by_id[gid].get("name") != it.get("target_name"):
                v.err(f"tangliangjing {gid}: target_name が places.json と不一致: {it.get('target_name')!r} != {place_by_id[gid].get('name')!r}")
        elif k == "fang":
            fang_ids.add(gid)
            if gid not in fang_by_id:
                v.err(f"tangliangjing fang {gid} が fang.json にない")
            elif fang_by_id[gid].get("name") != it.get("target_name"):
                v.err(f"tangliangjing {gid}: target_name が fang.json と不一致: {it.get('target_name')!r} != {fang_by_id[gid].get('name')!r}")
        else:
            v.err(f"tangliangjing {gid}: target_kind が不正: {k!r}")
        if it.get("status") == "推定同定（要確認）":
            est_ids.add(gid)
    if place_ids != EXPECTED_TANGLIANG_PLACE_IDS:
        v.err(f"tangliangjing 施設 place_id が確定リストと不一致: missing={sorted(EXPECTED_TANGLIANG_PLACE_IDS - place_ids)} extra={sorted(place_ids - EXPECTED_TANGLIANG_PLACE_IDS)}")
    if fang_ids != EXPECTED_TANGLIANG_FANG_IDS:
        v.err(f"tangliangjing 坊 fang_id が確定リストと不一致: missing={sorted(EXPECTED_TANGLIANG_FANG_IDS - fang_ids)} extra={sorted(fang_ids - EXPECTED_TANGLIANG_FANG_IDS)}")
    if set(EXPECTED_TANGLIANG_EST_IDS) - set(EXPECTED_TANGLIANG_BOTH_STATUS_IDS) != set(EXPECTED_TANGLIANG_EST_ONLY_IDS):
        v.err("EXPECTED_TANGLIANG_EST_ONLY_IDS が EST_IDS - BOTH_STATUS_IDS と一致しない")
    if est_ids != set(EXPECTED_TANGLIANG_EST_IDS):
        v.err(f"tangliangjing 推定同定（要確認）の gis_id が確定リストと不一致: {sorted(est_ids)!r} != {sorted(EXPECTED_TANGLIANG_EST_IDS)!r}")
    # 新規マーカーなし: 施設700件・坊109・北里31名・既存の外部出典82施設・類編147件の不変
    if len(places_doc.get("places", [])) != EXPECTED_PLACES_TOTAL:
        v.err(f"places.json の施設数が {EXPECTED_PLACES_TOTAL} でない（新規マーカー禁止）: {len(places_doc.get('places', []))}")
    if len(fang.get("fangs", [])) != EXPECTED_TOTAL:
        v.err(f"fang.json の坊数が {EXPECTED_TOTAL} でない（新規マーカー禁止）: {len(fang.get('fangs', []))}")
    if BEILI_JSON.exists():
        bc = load_json(BEILI_JSON).get("counts", {})
        if bc.get("persons") != 31 or bc.get("zones") != 3:
            v.err(f"beili.json の人物/区画数が変わっている（新規マーカー禁止）: {bc.get('persons')}/{bc.get('zones')}")
    if EXTERNAL_JSON.exists():
        xc = load_json(EXTERNAL_JSON).get("counts", {})
        if xc.get("places_total") != EXPECTED_EXTERNAL_PLACES:
            v.err(f"external_sources.json の施設数が変わっている: {xc.get('places_total')!r}")
    if RUIBIAN_JSON.exists():
        rcd = load_json(RUIBIAN_JSON).get("counts", {})
        if rcd.get("items") != EXPECTED_RUIBIAN_ITEMS:
            v.err(f"ruibian.json の件数が変わっている: {rcd.get('items')!r}")
    v.end()

    # 2) GIS対応表との一致（施設 対応594・推定同定20、坊 対応101・推定同定5）・推定同定は「と見られる／要確認」・source_layer
    v.begin("Issue #9 『唐兩京城坊考』出典: GIS対応表_長安.json との一致（施設 対応594・推定同定20／坊 対応101・推定同定5）・推定同定は「と見られる／要確認」・source_layer（徐松原文／張穆校補／程鴻詔校補記）")
    gis_targets: dict[str, str] = {}
    gis_fang = {"対応": 0, "推定同定": 0, "未収録": 0}
    gis_place = {"対応": 0, "推定同定": 0, "未収録": 0}
    gis_unlisted_cats: dict[str, int] = {}
    if TANGLIANG_GIS_JSON.exists():
        gd = load_json(TANGLIANG_GIS_JSON)
        for key, kind, cnt in (("fang_matches", "fang", gis_fang), ("place_matches", "place", gis_place)):
            for e in gd.get(key, []):
                st = e.get("status")
                if st not in cnt:
                    v.err(f"tangliangjing GIS対応表 {key}: 未知の status {st!r}")
                    continue
                cnt[st] += 1
                if st in ("対応", "推定同定"):
                    gid0 = e.get("gis_id") or ""
                    if st == "推定同定":
                        gis_targets[gid0] = "推定同定（要確認）"   # 推定同定行があれば要確認（混在施設も要確認を優先）
                    else:
                        gis_targets.setdefault(gid0, "対応")
                elif kind == "place":
                    cat = e.get("category") or "(none)"
                    gis_unlisted_cats[cat] = gis_unlisted_cats.get(cat, 0) + 1
        if gis_fang != EXPECTED_TANGLIANG_GIS_FANG or gis_place != EXPECTED_TANGLIANG_GIS_PLACE:
            v.err(f"GIS対応表_長安.json の件数が確定値と不一致: fang={gis_fang!r} place={gis_place!r}")
        if set(gis_targets) != set(seen):
            v.err(f"tangliangjing の対象が GIS対応表の対応・推定同定と一致しない: missing={sorted(set(gis_targets) - set(seen))} extra={sorted(set(seen) - set(gis_targets))}")
        if gis_unlisted_cats != EXPECTED_TANGLIANG_UNLISTED_CATS:
            v.err(f"GIS未収録の分類 {gis_unlisted_cats!r} が確定値 {EXPECTED_TANGLIANG_UNLISTED_CATS!r} と不一致")
        if sum(gis_unlisted_cats.values()) != EXPECTED_TANGLIANG_UNLISTED_PLACES:
            v.err(f"GIS未収録の施設数が {EXPECTED_TANGLIANG_UNLISTED_PLACES} でない: {sum(gis_unlisted_cats.values())}")
    layer_counts = {k: 0 for k in TANGLIANG_SOURCE_LAYERS}
    est_est = 0
    for it in items:
        gid = it.get("gis_id")
        st = it.get("status")
        gst = gis_targets.get(gid)
        # 施設は対応行と推定同定行が混在しうる（3件）ため、混在施設は推定同定（要確認）を優先する
        want = st
        if gst != st:
            if gid in EXPECTED_TANGLIANG_BOTH_STATUS_IDS and st == "推定同定（要確認）":
                want = gst
            else:
                v.err(f"tangliangjing {gid}: status {st!r} が GIS対応表の {gst!r} と整合しない")
        del want
        rel = it.get("relation", "")
        if st == "推定同定（要確認）":
            est_est += 1
            for kw in ("要確認", "と見られる", "対応すると見られる"):
                if kw not in rel:
                    v.err(f"tangliangjing {gid}: 推定同定の relation に「{kw}」がない")
            if "推定同定・要確認" not in rel:
                v.err(f"tangliangjing {gid}: 推定同定の relation に「推定同定・要確認」の注記がない")
        elif st != "対応":
            v.err(f"tangliangjing {gid}: 未知の status {st!r}")
        cites = it.get("citations") or []
        if not cites:
            v.err(f"tangliangjing {gid}: citations が空")
        layers = sorted({c.get("source_layer") for c in cites})
        if it.get("source_layers") != layers:
            v.err(f"tangliangjing {gid}: source_layers {it.get('source_layers')!r} が citations の source_layer {layers!r} と不一致")
        for c in cites:
            if c.get("source_layer") not in TANGLIANG_SOURCE_LAYERS:
                v.err(f"tangliangjing {gid}: source_layer が不正: {c.get('source_layer')!r}")
            else:
                layer_counts[c["source_layer"]] += 1
        if not str(it.get("entry_name", "")).strip():
            v.err(f"tangliangjing {gid}: entry_name が空")
        if not str(rel).strip():
            v.err(f"tangliangjing {gid}: relation が空")
    if layer_counts != EXPECTED_TANGLIANG_BY_SOURCE_LAYER:
        v.err(f"tangliangjing citation の source_layer 内訳が確定値 {EXPECTED_TANGLIANG_BY_SOURCE_LAYER!r} と不一致: {layer_counts!r}")
    if est_est != EXPECTED_TANGLIANG_BY_STATUS["推定同定（要確認）"]:
        v.err(f"tangliangjing 推定同定件数が {EXPECTED_TANGLIANG_BY_STATUS['推定同定（要確認）']} でない: {est_est}")
    v.end()

    # 3) 原文句の照合・和訳行アンカー・source_layer（行対応表と和訳JSON）
    v.begin("Issue #9 『唐兩京城坊考』出典: 全原文句の原文・和訳JSON照合と和訳行アンカー #L####・source_layer 一致")
    cite_ok = cite_total = 0
    layer_seen = {k: 0 for k in TANGLIANG_SOURCE_LAYERS}
    for it in items:
        gid = it.get("gis_id")
        for j, c in enumerate(it.get("citations") or []):
            cite_total += 1
            lid = c.get("line_id")
            q = c.get("source_text") or ""
            src = src_by_id.get(lid)
            trans = trans_by_id.get(lid)
            if src is None or trans is None:
                v.err(f"tangliangjing {gid}:{j + 1}: 行ID {lid!r} が唐兩京城坊考の行対応表/和訳JSONにない")
                continue
            ok = True
            if not q or q not in src["text"]:
                v.err(f"tangliangjing {gid}:{j + 1}: source_text が {lid} の原文に含まれない: {q!r}")
                ok = False
            if not q or q not in (trans.get("original") or ""):
                v.err(f"tangliangjing {gid}:{j + 1}: source_text が和訳JSONの {lid} 原文に含まれない: {q!r}")
                ok = False
            if c.get("translation_url") != f"{TANGLIANG_TRANSLATION_BASE}#{lid}":
                v.err(f"tangliangjing {gid}:{j + 1}: translation_url が {TANGLIANG_TRANSLATION_BASE}#{lid} でない: {c.get('translation_url')!r}")
                ok = False
            if not (isinstance(lid, str) and re.fullmatch(r"L\d{4}", lid)) or c.get("line") != int(lid[1:]):
                v.err(f"tangliangjing {gid}:{j + 1}: line が行IDと不一致: {c.get('line')!r} != {lid!r}")
                ok = False
            if c.get("volume") != (src.get("volume") or ""):
                v.err(f"tangliangjing {gid}:{j + 1}: volume が行対応表と不一致: {c.get('volume')!r} != {src.get('volume')!r}")
                ok = False
            if c.get("source_layer") != (src.get("source_layer") or "") or trans.get("source_layer") != (src.get("source_layer") or ""):
                v.err(f"tangliangjing {gid}:{j + 1}: source_layer が行対応表/和訳JSONと不一致: {c.get('source_layer')!r} != {src.get('source_layer')!r} / {trans.get('source_layer')!r}")
                ok = False
            if c.get("kind") not in TANGLIANG_CITE_KINDS:
                v.err(f"tangliangjing {gid}:{j + 1}: kind が不正: {c.get('kind')!r}")
                ok = False
            if c.get("source_layer") in layer_seen:
                layer_seen[c["source_layer"]] += 1
            if ok:
                cite_ok += 1
        lines_txt = it.get("lines") or ""
        cids = [c.get("line_id") for c in (it.get("citations") or []) if c.get("line_id")]
        if not lines_txt or not cids:
            v.err(f"tangliangjing {gid}: lines/citations が空")
        elif len(cids) == 1:
            if lines_txt != cids[0]:
                v.err(f"tangliangjing {gid}: lines {lines_txt!r} が citation {cids[0]!r} と一致しない")
        else:
            m = re.fullmatch(r"(L\d{4})〜(L\d{4})（(\d+)行）(（複数巻）)?", lines_txt)
            if not m:
                v.err(f"tangliangjing {gid}: lines {lines_txt!r} が範囲表記でない")
            else:
                s_ids = sorted(cids, key=lambda x: int(x[1:]))
                if (int(m.group(1)[1:]), int(m.group(2)[1:]), int(m.group(3))) != (int(s_ids[0][1:]), int(s_ids[-1][1:]), len(cids)):
                    v.err(f"tangliangjing {gid}: lines {lines_txt!r} が citations {s_ids[0]}〜{s_ids[-1]}（{len(cids)}行）と不一致")
                if (len(it.get("volumes") or []) > 1) != bool(m.group(4)):
                    v.err(f"tangliangjing {gid}: lines の複数巻表記が volumes {it.get('volumes')!r} と不一致")
    if cite_total != EXPECTED_TANGLIANG_CITATIONS:
        v.err(f"tangliangjing の照合対象 citation 数 {cite_total} != {EXPECTED_TANGLIANG_CITATIONS}")
    if cite_ok != cite_total:
        v.err(f"tangliangjing の原文句照合が全件 OK でない: {cite_ok}/{cite_total}")
    if layer_seen != EXPECTED_TANGLIANG_BY_SOURCE_LAYER:
        v.err(f"tangliangjing 照合後の source_layer 内訳が一致しない: {layer_seen!r}")
    v.end()

    # 4) 仕様と生成物の一致
    v.begin("Issue #9 data/tangliangjing_spec.json と data/tangliangjing.json の一致（仕様・生成物）")
    sitems = spec.get("items")
    if not isinstance(sitems, list):
        v.err("tangliangjing_spec.json の items がリストでない")
        sitems = []
    if len(sitems) != len(items):
        v.err(f"tangliangjing items 件数が仕様 {len(sitems)} / 生成 {len(items)} で不一致")
    else:
        for i, (si, gi) in enumerate(zip(sitems, items)):
            for key in ("gis_id", "target_kind", "target_name", "status", "entry_name", "lines"):
                if si.get(key) != gi.get(key):
                    v.err(f"tangliangjing items[{i}] {si.get('gis_id')}: {key} が仕様と不一致")
            sc = si.get("citations") or []
            gc = gi.get("citations") or []
            if len(sc) != len(gc):
                v.err(f"tangliangjing items[{i}] {si.get('gis_id')}: citation 件数が仕様 {len(sc)} / 生成 {len(gc)} で不一致")
            else:
                for j, (a, b) in enumerate(zip(sc, gc)):
                    if a.get("anchor") != b.get("line_id") or a.get("quote") != b.get("source_text") or a.get("kind") != b.get("kind"):
                        v.err(f"tangliangjing items[{i}] {si.get('gis_id')}: citation[{j}] が仕様と不一致")
    v.end()



def check_public_data(v: Validator) -> None:
    v.begin("T3-3 公開用データ: js/public_data/ の8ファイルが data/ とバイト一致・余分なし")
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


def check_legend_collapse(v: Validator) -> None:
    v.begin("追加改善 凡例・マーカー: 初期状態で折りたたみ・右下の操作バー・開閉/Esc/自動クローズ・レイヤー切替常時表示")
    index_path = ROOT / "index.html"
    app_path = ROOT / "js" / "app.js"
    css_path = ROOT / "css" / "style.css"
    guide_path = ROOT / "guide.html"
    readme_path = ROOT / "README.md"
    html = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
    js = app_path.read_text(encoding="utf-8") if app_path.exists() else ""
    css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
    guide = guide_path.read_text(encoding="utf-8") if guide_path.exists() else ""
    readme = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""

    if 'id="legend" class="legend is-collapsed"' not in html:
        v.err("index.html: 凡例パネルが初期状態で折りたたみになっていない（id=\"legend\" class=\"legend is-collapsed\"）")
    if 'id="map-controls"' not in html or 'id="legend-toggle"' not in html:
        v.err("index.html: 右下の操作バー（#map-controls）または凡例開閉ボタン（#legend-toggle）がない")
    else:
        m = re.search(r'<div id="map-controls".*?</div>', html, re.S)
        block = m.group(0) if m else ""
        for tid in ('id="toggle-streets"', 'id="toggle-water"', 'id="toggle-beili"', 'id="legend-toggle"'):
            if tid not in block:
                v.err(f"index.html: 操作バー内に {tid} がない")
        for label in ("街路", "水系", "北里", "凡例・マーカー ▾"):
            if label not in block:
                v.err(f"index.html: 操作バーのラベル {label!r} がない")
    for tid in ("toggle-streets", "toggle-water", "toggle-beili"):
        n = html.count(f'id="{tid}"')
        if n != 1:
            v.err(f"index.html: id=\"{tid}\" が1つでない（重複/欠落）: {n}")
    for needle in ('aria-controls="legend"', 'aria-expanded="false"', "凡例・マーカー ▾", "折りたたみ", "操作バー"):
        if needle not in html:
            v.err(f"index.html に {needle!r} がない")

    for needle in ("setLegendOpen", "legend-toggle", "aria-expanded", "is-collapsed",
                   "凡例を閉じる ▴", "凡例・マーカー ▾", 'ev.key === "Escape"',
                   "setLegendOpen(false)", "map-controls", "controlsEl"):
        if needle not in js:
            v.err(f"js/app.js に {needle!r} がない")

    for needle in (".legend.is-collapsed", ".map-controls", ".quick-layer-toggle", ".legend-toggle",
                   "max-height: calc(100% - 84px)", "overscroll-behavior: contain"):
        if needle not in css:
            v.err(f"css/style.css に {needle!r} がない")
    if "@media (max-width: 520px)" in css:
        m520 = css[css.find("@media (max-width: 520px)"):]
        if ".legend { display: none; }" in m520:
            v.err("css/style.css: モバイル幅で凡例パネルが非表示のまま（開けない）")

    for needle in ("凡例・マーカー ▾", "凡例を閉じる ▴", "折りたたまれて", "Esc", "操作バー", "平康坊の北里へ"):
        if needle not in guide:
            v.err(f"guide.html に {needle!r} がない")

    for needle in ("追加改善", "凡例・マーカーの折りたたみ", "操作バー", "legend_collapsed_overview.png",
                   "legend_expanded_overview.png", "49チェック", "53ファイル"):
        if needle not in readme:
            v.err(f"README.md に {needle!r} がない")
    for shot in ("legend_collapsed_overview.png", "legend_expanded_overview.png"):
        if not (ROOT / "assets" / "screenshots" / shot).is_file():
            v.err(f"assets/screenshots/{shot} がない")
    v.end()


def check_pinch_zoom(v: Validator) -> None:
    v.begin("追加改善 タッチ操作: スマートフォンのピンチアウト/ピンチイン拡大縮小・2本指パン・Pointer Events 複数ポインタ")
    index_path = ROOT / "index.html"
    app_path = ROOT / "js" / "app.js"
    css_path = ROOT / "css" / "style.css"
    guide_path = ROOT / "guide.html"
    readme_path = ROOT / "README.md"
    html = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
    js = app_path.read_text(encoding="utf-8") if app_path.exists() else ""
    css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
    guide = guide_path.read_text(encoding="utf-8") if guide_path.exists() else ""
    readme = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""

    if '<meta name="viewport" content="width=device-width, initial-scale=1">' not in html:
        v.err("index.html: viewport meta（width=device-width, initial-scale=1）がない")
    for needle in ("2本指のピンチアウトで拡大、ピンチインで縮小", "ドラッグで移動"):
        if needle not in html:
            v.err(f"index.html に {needle!r} がない")

    for needle in ("startPinch", "updatePinch", "activePointers", "pinchState", "pointerDistance",
                   "pxPerUnitNew", "baseOffsetX", "baseOffsetY", "gesturestart", "gesturechange",
                   "2本指のピンチアウトで拡大、ピンチインで縮小", "pointerType === \"mouse\"",
                   "setPointerCapture", "ev.preventDefault()"):
        if needle not in js:
            v.err(f"js/app.js に {needle!r} がない")
    for needle in ("function startPinch", "function updatePinch", "activePointers.size >= 2"):
        if needle not in js:
            v.err(f"js/app.js に {needle!r} がない")
    if "#map {" not in css or "touch-action: none" not in css:
        v.err("css/style.css: #map の touch-action: none がない")

    for needle in ("ピンチアウトで拡大、ピンチインで縮小", "ピンチアウト・ピンチイン", "2本指のまま動かすとピンチ中心も移動"):
        if needle not in guide:
            v.err(f"guide.html に {needle!r} がない")

    for needle in ("追加改善: スマートフォンのピンチイン・ピンチアウト拡大縮小対応", "ピンチアウト", "ピンチイン",
                   "2本指", "2本指パン", "0.5倍", "50チェック"):
        if needle not in readme:
            v.err(f"README.md に {needle!r} がない")
    v.end()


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
                       'href="index.html"', 'href="LICENSE"', "assets/screenshots/issue8_overview.png", "assets/screenshots/issue5_overview.png",
                       "assets/screenshots/issue7_*.png",
                       "外郭城門", "明徳門", "開逺門", "明德門", "開遠門", "進芳門", "芳林門",
                       "assets/screenshots/issue6_overview.png", "北里（三曲）", "『北里志』",
                       "菩提寺（保唐寺）", "../../北里志/index.html", "北里志プロジェクト",
                       "三曲3区画", "人物31名", "エピソード60件",
                       # Issue #7 『寺塔記』『両京新記』出典
                       "『寺塔記』", "『両京新記』", "寺塔記プロジェクト",
                       "両京新記プロジェクト", "../../寺塔記/index.html", "../../両京新記/index.html",
                       "82施設", "新規マーカーなし", "壁画", "推定同定", "要確認",
                       # Issue #8
                       "『類編長安志』", "駱天驤", "元代", "類編長安志プロジェクト", "../../類編長安志/index.html",
                       "147件", "施設72", "坊75", "新説", "二次編纂"):
            if needle not in html:
                v.err(f"guide.html に {needle} がない")
        for needle in ("Wikisource", "CC BY-SA", "長安地図.pdf", "太平寰宇記", "LICENSE", "和訳", "北里志", "類編長安志"):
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
    v.begin("T3-2 LICENSE: MIT ライセンスと出典表記（Wikisource CC BY-SA・北里志・参考図・検索正規化）")
    path = ROOT / "LICENSE"
    if not path.exists():
        v.err("LICENSE がない")
        v.end()
        return
    text = path.read_text(encoding="utf-8")
    for needle in (
        "MIT License", "Copyright (c) 2026 akiasahi2008-hue", "Wikisource", "CC BY-SA", "四庫全書本",
        "長安志", "北里志", "data/beili.json", "../../北里志/index.html#L###", "北里志_和訳.json",
        "長安地図.pdf", "太平寰宇記", "search_norm", "和訳", "data/", "scripts/", "js/public_data/",
        # Issue #7 『寺塔記』『両京新記』出典
        "寺塔記", "両京新記", "data/external_sources.json", "../../寺塔記/index.html#L###",
        "../../両京新記/index.html#L###", "寺塔記_和訳.json", "兩京新記_和訳.json", "issue7_*.png",
        # Issue #8 『類編長安志』出典
        "類編長安志", "駱天驤", "data/ruibian.json", "../../類編長安志/index.html#L####",
        "類編長安志_和訳.json", "issue8_*.png", "元代の増補",
    ):
        if needle not in text:
            v.err(f"LICENSE に {needle} がない")
    v.end()


def check_displayed_counts(v: Validator, fang: dict, areas_doc: dict, places_doc: dict,
                           streets_doc: dict | None, water_doc: dict | None) -> None:
    v.begin("T3-3 確定値と表示件数（data 実数・index/guide/README・古い件数なし）＋Issue #7 寺塔記・両京新記出典")
    v.set_issue(7)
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
        cards = re.findall(r'<article class="value-card(?: is-beili| is-ext| is-ruibian)?">\s*<strong>(\d+)</strong>\s*<h3>([^<]+)</h3>', guide)
        expected_cards = [
            (str(EXPECTED_TOTAL), "坊"), (str(EXPECTED_PLACES_TOTAL), "施設"), (str(EXPECTED_UNPLACED), "未配置"),
            (str(EXPECTED_AREA_COUNT), "区域"), (str(len(EXPECTED_STREETS)), "主要街路"), (str(len(EXPECTED_WATER)), "水系"),
            ("3", "北里（三曲）区画（『北里志』由来）"),
            ("31", "北里（三曲）人物（『北里志』由来）"),
            ("60", "北里（三曲）エピソード（『北里志』由来）"),
            ("11", "寺塔記 出典（既存の寺・寺条11件）"),
            ("71", "両京新記 出典（寺観62件・邸宅官署9件）"),
            ("82", "寺塔記・両京新記 出典の既存施設（新規マーカーなし）"),
            ("147", "類編長安志 出典（既存の施設72件・坊75件）"),
        ]
        if cards != expected_cards:
            v.err(f"guide.html の確定値カードが data/確定値と不一致: {cards!r} != {expected_cards!r}")
        hero = re.findall(r'<div class="hero-stat(?: hero-stat-beili| hero-stat-ext| hero-stat-ruibian)?"><strong>(\d+)</strong>', guide)
        if hero != [str(x) for x in (109, 700, 14, 10, 5, 7, 3, 31, 60, 11, 71, 82, 147)]:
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
            # Issue #6 北里（三曲）: 『北里志』由来の別レイヤー
            "三曲3区画", "人物31名", "エピソード60件", "妓女19名・假母2名・客／官人／文人10名",
            "確度は 中6（南曲4・北曲2）・低25", "確度 中〜低", "菩提寺＝保唐寺",
            "『長安志』の施設700件とは", "『北里志』", "北里志プロジェクト",
            # Issue #7 『寺塔記』『両京新記』出典（既存施設カードへの出典追加・新規マーカーなし）
            "寺塔記 出典（既存の寺・寺条11件）", "両京新記 出典（寺観62件・邸宅官署9件）",
            "82施設", "新規マーカーなし", "坊名の食い違い", "推定同定（要確認）", "関連記載（推定）", "壁画・塑像",
            "../../寺塔記/index.html#L###", "../../両京新記/index.html#L###", "寺塔記プロジェクト", "両京新記プロジェクト",
            "寺観62件・邸宅官署9件", "寺条11件", "原文句172件",
            # Issue #8 『類編長安志』出典（元代の増補・二次編纂）
            "『類編長安志』", "類編長安志 出典（既存の施設72件・坊75件）", "147件", "施設72", "坊75",
            "対応143", "推定同定（要確認）4", "新説", "駱天驤", "元代", "二次編纂", "類編長安志プロジェクト",
            "../../類編長安志/index.html#L###", "施設・坊カード",
        ]
        for needle in needles:
            if needle not in guide:
                v.err(f"guide.html に確定値の表示 {needle!r} がない（data と不一致の可能性）")
    index_path = ROOT / "index.html"
    if index_path.exists():
        html = index_path.read_text(encoding="utf-8")
        for needle in (
            "坊109", "区域10", "施設700", "未配置14", "外郭城門",
            "北里（三曲）", "『北里志』", "三曲3区画", "人物31名", "エピソード60件",
            "妓女19", "假母2", "客・官人・文人10", "菩提寺＝保唐寺", "別レイヤー",
            # Issue #7
            "『寺塔記』", "『両京新記』", "82施設", "新規マーカーなし", "壁画", "推定同定", "要確認",
            # Issue #8
            "『類編長安志』", "元代の増補", "施設72", "坊75", "147件",
        ):
            if needle not in html:
                v.err(f"index.html の説明に確定値 {needle!r} がない")
        # index.html のヘッダーは app.js が data から組み立てる。JS に北里件数の表示があること
        app_path = ROOT / "js" / "app.js"
        if app_path.exists():
            js = app_path.read_text(encoding="utf-8")
            for needle in ("北里", "三曲", "人物", "エピソード", "beiliData.counts",
                           "externalSourcesData.counts", "『寺塔記』『両京新記』出典",
                           "ruibianData.counts", "『類編長安志』出典"):
                if needle not in js:
                    v.err(f"js/app.js のヘッダー/件数表示に {needle!r} がない")
    # 北里（三曲）の確定値（data/beili.json 実数）
    if BEILI_JSON.exists():
        bc = load_json(BEILI_JSON).get("counts", {})
        if (bc.get("zones"), bc.get("persons"), bc.get("episodes"), bc.get("place_citations")) != (3, 31, 60, 1):
            v.err(f"data 実数: 北里（三曲） (zones,persons,episodes,place_citations) が確定値 (3,31,60,1) でない: {bc!r}")
        if bc.get("by_role") != EXPECTED_BEILI_BY_ROLE:
            v.err(f"data 実数: 北里 人物役割内訳が確定値と不一致: {bc.get('by_role')!r}")
        if bc.get("by_confidence") != EXPECTED_BEILI_BY_CONFIDENCE:
            v.err(f"data 実数: 北里 人物確度内訳が確定値と不一致: {bc.get('by_confidence')!r}")
        if bc.get("by_zone") != EXPECTED_BEILI_BY_ZONE:
            v.err(f"data 実数: 北里 曲別配置が確定値と不一致: {bc.get('by_zone')!r}")
        if bc.get("zones_by_confidence") != EXPECTED_BEILI_ZONES_BY_CONFIDENCE:
            v.err(f"data 実数: 北里 区画確度内訳が確定値と不一致: {bc.get('zones_by_confidence')!r}")
    # Issue #7 既存施設への『寺塔記』『両京新記』出典の確定値（data/external_sources.json 実数）
    if EXTERNAL_JSON.exists():
        xc = load_json(EXTERNAL_JSON).get("counts", {})
        if xc.get("places_total") != EXPECTED_EXTERNAL_PLACES or xc.get("by_source") != {"sitaji": len(EXPECTED_SITAJI), "ryokyo": EXPECTED_RYOKYO_PLACES}:
            v.err(f"data 実数: 外部出典 (places_total, by_source) が確定値 (82, 11/71) でない: {xc!r}")
        if xc.get("citations") != EXPECTED_EXTERNAL_CITATIONS or xc.get("art_places") != EXPECTED_EXTERNAL_ART_PLACES:
            v.err(f"data 実数: 外部出典 citations/art_places が確定値 {EXPECTED_EXTERNAL_CITATIONS}/{EXPECTED_EXTERNAL_ART_PLACES} でない: {xc!r}")
        want_ident = {k: EXPECTED_SITAJI_IDENT.get(k, 0) + EXPECTED_RYOKYO_IDENT.get(k, 0)
                      for k in set(EXPECTED_SITAJI_IDENT) | set(EXPECTED_RYOKYO_IDENT)}
        if xc.get("by_ident") != want_ident:
            v.err(f"data 実数: 外部出典 by_ident が確定値と不一致: {xc.get('by_ident')!r} != {want_ident!r}")
        # 内訳表示の整合（推定同定は 寺塔記2＋両京新記13＝15、関連記載は 両京新記1）
        # Issue #8 既存施設・坊カードへの『類編長安志』出典の確定値（data/ruibian.json 実数）
        if RUIBIAN_JSON.exists():
            rcd = load_json(RUIBIAN_JSON).get("counts", {})
            if rcd.get("items") != EXPECTED_RUIBIAN_ITEMS or rcd.get("by_kind") != EXPECTED_RUIBIAN_BY_KIND:
                v.err(f"data 実数: 類編長安志 出典 (items, by_kind) が確定値 (147, {EXPECTED_RUIBIAN_BY_KIND!r}) でない: {rcd!r}")
            if rcd.get("by_status") != EXPECTED_RUIBIAN_BY_STATUS or rcd.get("by_citation_kind") != EXPECTED_RUIBIAN_BY_CITE_KIND:
                v.err(f"data 実数: 類編長安志 出典 by_status/by_citation_kind が不一致: {rcd!r}")
            if rcd.get("citations") != EXPECTED_RUIBIAN_CITATIONS:
                v.err(f"data 実数: 類編長安志 出典 citations が {EXPECTED_RUIBIAN_CITATIONS} でない: {rcd.get('citations')!r}")
        _xdoc = load_json(EXTERNAL_JSON).get("place_citations", [])
        sj_unc = {pc.get("place_id") for pc in _xdoc if pc.get("source_id") == "sitaji" and pc.get("ident_kind") == "推定同定（要確認）"}
        if sj_unc != {"place-0340", "place-0242"}:
            v.err(f"『寺塔記』の推定同定（要確認）が大安國寺・菩提寺の2件でない: {sorted(sj_unc)!r}")
        for label, got, expected in (
            ("推定同定（要確認）", xc.get("by_ident", {}).get("推定同定（要確認）"), 15),
            ("関連記載（推定）", xc.get("by_ident", {}).get("関連記載（推定）"), 1),
            ("坊名の食い違い（要確認）", xc.get("by_ident", {}).get("坊名の食い違い（要確認）"), 2),
            ("対応（位置未確認）", xc.get("by_ident", {}).get("対応（位置未確認）"), 2),
        ):
            if got != expected:
                v.err(f"data 実数: 外部出典 {label} が確定値 {expected} でない: {got!r}")
        # guide/README の表示件数が内訳（15件）と一致すること
        guide_text = (ROOT / "guide.html").read_text(encoding="utf-8") if (ROOT / "guide.html").exists() else ""
        readme_text = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else ""
        if "推定同定13件" not in guide_text:
            v.err("guide.html に『両京新記』の推定同定（要確認）13の内訳表示がない")
        if "推定同定13件" not in readme_text or "推定同定（要確認）13" not in readme_text:
            v.err("README.md に『両京新記』の推定同定（要確認）13の内訳表示がない")
    readme_path = ROOT / "README.md"
    if readme_path.exists():
        readme = readme_path.read_text(encoding="utf-8")
        for needle in (
            "坊109（東54・西55）", "区域10", "施設700（坊内540・区域160）", "未配置14", "主要街路5", "水系7",
            "Phase 2", "bc2ef03", "T3-1", "T3-2", "T3-3", "T3-4", "js/public_data/", "ホワイトリスト",
            "dry-run", "guide.html", "LICENSE", "Issue #5", "外郭城門10", "assets/screenshots/issue5_overview.png",
            "assets/screenshots/issue5_gate_card.png", "assets/screenshots/issue5_search.png",
            # Issue #6 北里（三曲）
            "Issue #6", "北里（三曲）", "『北里志』", "data/beili_spec.json", "data/beili.json",
            "scripts/generate_beili.py", "js/public_data/beili.json", "三曲3区画", "人物31名",
            "エピソード60件", "妓女19", "假母2", "客・官人・文人10", "確度 中6", "低25",
            "南曲4", "北曲2", "中曲0", "菩提寺＝保唐寺", "重複マーカー",
            "assets/screenshots/issue6_overview.png", "assets/screenshots/issue6_beili_zoom.png",
            "assets/screenshots/issue6_person_card.png", "assets/screenshots/issue6_search.png",
            "行対応表.json", "北里志_和訳.json", "../../北里志/index.html#L###", "同名の別人",
            # Issue #7 『寺塔記』『両京新記』出典
            "Issue #7", "『寺塔記』", "『両京新記』", "data/external_sources_spec.json", "data/external_sources.json",
            "scripts/generate_external_sources.py", "js/public_data/external_sources.json", "82施設",
            "新規マーカーなし", "寺塔記 寺11件", "寺観62件", "邸宅官署9件", "寺条11件", "原文句172件",
            "壁画", "塑像", "推定同定（要確認）", "関連記載（推定）", "と見られる", "要確認",
            "坊名の食い違い", "靖恭坊", "靖善坊", "崇聖坊", "崇仁坊", "../../寺塔記/index.html#L###",
            "../../両京新記/index.html#L###", "寺塔記_和訳.json", "兩京新記_和訳.json", "両京新記プロジェクト",
            "寺塔記プロジェクト", "assets/screenshots/issue7_overview.png", "assets/screenshots/issue7_sitaji_card.png",
            "assets/screenshots/issue7_ryokyo_card.png", "assets/screenshots/issue7_search.png",
            "assets/screenshots/issue7_guide_values.png", "41チェック", "7ファイル",
            "GIS未収録", "慧雲寺", "大崇福觀", "新都寺", "澄虚觀", "淨土院", "天堂", "福先寺", "凝觀寺", "寶昌寺",
            "妙象寺", "□心尼寺", "真化經寺", "淨虚觀", "會聖觀", "竇誕宅", "楊士宅", "賀秡華宅", "裴藴宅",
            "燕榮宅", "萬春公主宅", "郯王府", "章懷太子宅", "楊恭仁宅", "通義宫", "邠王府", "樂思晦宅",
            "王君廓宅", "賀拔氏別第", "尉遲樂宅", "尉遲剛宅", "鄭鳳熾宅", "鄭孝王亮宅", "張通宅", "屈突蓋宅",
            "不空三藏塔", "行香院", "曼殊堂", "素和尚院", "天王閣", "左顧蛤像", "于闐玉像", "紅樓", "東禪院",
            "山庭院", "上座璘公院", "三階院", "華嚴院", "普賢堂", "袈裟堂", "鐘樓",
            # Issue #8 既存施設・坊カードへの『類編長安志』出典（元代の増補・二次編纂）
            "Issue #8", "『類編長安志』", "駱天驤", "類編長安志プロジェクト", "元代", "二次編纂",
            "data/ruibian_spec.json", "data/ruibian.json", "scripts/generate_ruibian.py",
            "js/public_data/ruibian.json", "147件", "施設72", "坊75", "対応143", "推定同定（要確認）4",
            "新説", "147", "対応記載146", "新説1", "../../類編長安志/index.html#L###", "../../類編長安志/index.html#L####",
            "類編長安志_和訳.json", "assets/screenshots/issue8_overview.png", "assets/screenshots/issue8_card.png",
            "assets/screenshots/issue8_fang_card.png", "assets/screenshots/issue8_search.png",
            "assets/screenshots/issue8_guide_values.png", "44チェック", "8ファイル", "新規マーカーなし",
            "推定同定（要確認）", "対応すると見られる", "漢明堂", "漢辟雍", "漢靈臺餘阯", "掖庭", "靈應觀",
            "大莊嚴寺", "總持寺", "大薦福寺", "興福寺", "崇聖寺", "資聖寺", "光宅寺", "崇濟寺",
            "太極殿", "含元殿", "勤政務本樓", "花萼相輝樓",
            "沉香亭", "興慶池", "龍池", "太液池", "凌煙閣", "長生殿", "杏園", "芙蓉園", "東市", "西市",
            "元代の増補", "二次編纂",
        ):
            if needle not in readme:
                v.err(f"README.md に {needle!r} がない")
        # GIS未収録（723件）の分類別一覧: 画像・表のいずれかに「分類名 件数」が書かれていること
        for cat, n in EXPECTED_RUIBIAN_UNLISTED_CATS.items():
            if f"{cat} {n}" not in readme and f"{cat}{n}" not in readme and f"| {cat} | {n}" not in readme:
                v.err(f"README.md に GIS未収録の分類 {cat!r}（{n}件）の記載がない")
        for needle in ("723件", "本表694", "坊29"):
            if needle not in readme:
                v.err(f"README.md に GIS未収録の件数 {needle!r} がない")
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
        "30チェック", "30 チェック", "Issue #5 適用後",
        "Phase 2（T2-1〜T2-4）のローカル実装・検証まで完了",
        "Phase 2 の変更はローカルにのみ存在",
        "Phase 2 分はローカルにのみ存在",
        "LICENSE・guide.html で明記予定",
    ]
    stale_counts = re.compile(
        r"施設[ \t]*690|690[ \t]*(?:件|/|／|（|）|\))|区域[ \t]*150|門[ \t]*42|高[ \t]*132|中[ \t]*172|"
        r"施設[ \t]*(?:132|172)|19\.1%|24\.9%|55\.9%|132[ \t]*/|172[ \t]*/|304[ \t]*/|高のみ|"
        # Issue #7 以前の件数・表現（最新は 41チェック・7ファイル）
        r"35[ \t]*チェック|Issue #6 適用後"
        # 注: 「41チェック」は Issue #7 時点の記録として README に残すため stale 対象にしない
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
        "js/public_data/streets.json", "js/public_data/water.json", "js/public_data/beili.json",
        "js/public_data/external_sources.json", "js/public_data/ruibian.json",
        "assets/favicon.svg", "assets/ogp.png", "assets/screenshots/phase3_overview.png",
        "assets/screenshots/issue5_overview.png", "assets/screenshots/issue5_gate_card.png",
        "assets/screenshots/issue5_search.png",
        "assets/screenshots/issue6_overview.png", "assets/screenshots/issue6_beili_zoom.png",
        "assets/screenshots/issue6_person_card.png", "assets/screenshots/issue6_search.png",
        "assets/screenshots/issue7_overview.png", "assets/screenshots/issue7_sitaji_card.png",
        "assets/screenshots/issue7_ryokyo_card.png", "assets/screenshots/issue7_search.png",
        "assets/screenshots/issue7_guide_values.png",
        "assets/screenshots/issue8_overview.png", "assets/screenshots/issue8_card.png",
        "assets/screenshots/issue8_fang_card.png", "assets/screenshots/issue8_search.png",
        "assets/screenshots/issue8_guide_values.png",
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
    print("=== scripts/validate.py — 唐長安ミクロGIS Phase 3 + Issue #5 外郭城門 + Issue #6 北里（三曲） + Issue #7 寺塔記・両京新記出典 + Issue #8 類編長安志出典 ===")
    v = Validator()
    for path in (FANG_JSON, FANG_SOURCE_JSON, AREAS_JSON, PLACES_JSON, STREETS_JSON, WATER_JSON, BEILI_JSON, EXTERNAL_JSON, RUIBIAN_JSON, TANGLIANG_JSON):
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
    check_beili(v, fang, places_doc)
    check_external_sources(v, places_doc)
    check_ruibian(v, fang, places_doc)
    check_tangliangjing(v, fang, places_doc)
    check_public_data(v)
    check_ui_wiring(v)
    check_legend_collapse(v)
    check_pinch_zoom(v)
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
    if BEILI_JSON.exists():
        bc = load_json(BEILI_JSON).get("counts", {})
        print(f"北里（三曲）: 区画 {bc.get('zones')}（{bc.get('zones_by_confidence')}）／人物 {bc.get('persons')}（{bc.get('by_role')}・確度 {bc.get('by_confidence')}）")
        print(f"北里 エピソード: {bc.get('episodes')}／既存施設への出典追加: {bc.get('place_citations')}（菩提寺＝保唐寺）")
    if EXTERNAL_JSON.exists():
        ec = load_json(EXTERNAL_JSON).get("counts", {})
        print(f"『寺塔記』『両京新記』出典（既存施設カードへの出典追加・新規マーカーなし）: {ec.get('places_total')}施設（{ec.get('by_source')}）／原文句 {ec.get('citations')}／壁画・塑像の記載 {ec.get('art_places')}施設")
        print(f"同定区分: {ec.get('by_ident')}")
    if RUIBIAN_JSON.exists():
        rc = load_json(RUIBIAN_JSON).get("counts", {})
        print(f"『類編長安志』出典（既存施設・坊カードへの出典追加・新規マーカーなし）: {rc.get('items')}件（{rc.get('by_kind')}）／{rc.get('by_status')}／原文句 {rc.get('citations')}（{rc.get('by_citation_kind')}）")
    if v.errors:
        print(f"RESULT: NG — エラー {len(v.errors)} 件")
        return 1
    print("RESULT: OK — エラー 0 件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

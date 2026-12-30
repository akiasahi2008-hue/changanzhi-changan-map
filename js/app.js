/* 唐長安ミクロGIS — Phase 3 + Issue #5 外郭城門 + Issue #6 北里（三曲）レイヤー + Issue #7 『寺塔記』『両京新記』出典 + Issue #8 『類編長安志』出典 + Issue #9 『唐兩京城坊考』出典
 * データは js/public_data/ の fang.json・areas.json・places.json・streets.json・water.json・beili.json・external_sources.json・ruibian.json・tangliangjing.json を fetch して描画する。
 * 座標は朱雀門を原点とする城内ローカル座標（メートル、x東・y南）をそのまま SVG viewBox に使う。
 * 施設マーカーは坊/区域の矩形と rx/ry から絶対座標を計算し、拡大に応じて間引く。
 * 外郭城門（area-outer・kind=門）は間引き対象外・常時表示とし、門名ラベルを付ける。
 * 街路は採用幅の帯、水系は全線が推定経路のため破線で描画する。
 * 北里（三曲）は『北里志』由来の別レイヤーとして、平康坊（fang-025）内に三曲の模式区画と人物・エピソードを重ねる。
 * 北里の区画・人物配置は原典に座標がなく模式推定（確度 中〜低）であり、『長安志』由来の施設700件とは区別して描画する。
 * 『寺塔記』『両京新記』は既存施設カードへの出典追加（Issue #7）として external_sources.json を読み、新規マーカーは置かない。
 * 『類編長安志』（元・駱天驤）は元代の考訂・増補（二次編纂）として既存施設・坊カードへの出典追加（Issue #8）で ruibian.json を使う。
 * 『唐兩京城坊考』（清・徐松／張穆校補／程鴻詔校補記）は清代の考証書（二次編纂）として既存施設・坊カードへの出典追加（Issue #9）で tangliangjing.json を使い、引用行ごとに source_layer を別表示する。
 * 検索の字形正規化は js/search_norm.js（太平寰宇記方式を参考）を使う。
 */
(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const svg = document.getElementById("map");
  const info = document.getElementById("info");
  const loading = document.getElementById("loading");
  const stats = document.getElementById("stats");
  const scaleLine = document.getElementById("scale-line");
  const scaleLabel = document.getElementById("scale-label");
  const searchInput = document.getElementById("search-input");
  const searchResults = document.getElementById("search-results");
  const zoomLegend = document.getElementById("zoom-legend");
  const kindLegend = document.getElementById("kind-legend");
  const toggleStreets = document.getElementById("toggle-streets");
  const toggleWater = document.getElementById("toggle-water");
  const toggleBeili = document.getElementById("toggle-beili");
  const beiliZoomLegend = document.getElementById("beili-zoom-legend");
  const beiliZoomBtn = document.getElementById("beili-zoom-btn");
  const extZoomLegend = document.getElementById("ext-zoom-legend");

  const MIN_VIEW_WIDTH = 260;
  const MAX_VIEW_WIDTH = 24000;
  const PADDING = 430;
  const ZOOM_MID_MAX = 6500;   // これ以下で中確度も表示
  const ZOOM_LOW_MAX = 3200;   // これ以下で低確度も表示
  // 北里（三曲）レイヤーの表示段階（view.w の閾値）
  const BEILI_ALL_MAX = 1450;    // これ以下で人物31名を全表示
  const BEILI_LABELS_MAX = 950;  // これ以下で曲名記載のある人物（確度 中）の名前ラベルを常時表示
  const BEILI_LOW_LABELS_MAX = 460; // これ以下で曲名記載のない人物（確度 低）の名前ラベルも常時表示
  const BEILI_MID_MAX = 3600;    // これ以下で曲名記載のある人物（確度 中）を表示
  const BEILI_LABEL_MAX = 4600;  // これ以下で曲名ラベルを表示
  const BEILI_FANG_LABEL_HIDE_MAX = 2000; // これ以下では平康坊の巨大な坊名ラベルを隠す（北里の模式帯・人物・菩提寺マーカーと重なるため）
  const BEILI_FOCUS_WIDTH = 700; // 平康坊の北里へズームするときの viewBox 幅
  const BEILI_FOCUS_OFFSET_X = 50; // 画面右上の情報カード・右下の凡例/操作バーを避けるため、視点を東へ寄せる（m）
  const BEILI_FOCUS_OFFSET_Y = 45; // 同上、南へ寄せる（m）。北里枠は画面の左上寄りに収まる

  // 北里人物の役割色（『長安志』施設の種別色とは別系統）
  const BEILI_ROLE_META = {
    "妓女": { color: "#c2185b" },
    "假母": { color: "#8d6e63" },
    "客・官人・文人": { color: "#00838f" }
  };

  const AREA_LABEL_POS = {
    "area-ruyuan": { x: 4273.0, y: -2896.45, size: 190, text: "入苑" },
    "area-qujiang": { x: 4273.0, y: 4994.7, size: 190, text: "曲江" },
    "area-furong": { x: 4290.0, y: 5825.0, size: 195, text: "芙蓉園" },
    "area-east-market": { x: 3095.75, y: 618.075, size: 225, text: "東市" },
    "area-west-market": { x: -3095.75, y: 618.075, size: 225, text: "西市" },
    "area-imperial": { x: 0, y: -921.8, size: 280, text: "皇城" },
    "area-palace": { x: 0, y: -2587.15, size: 280, text: "宮城" },
    "area-daming": { x: 2247.0, y: -4580.7, size: 300, text: "大明宮" },
    "area-xingqing": { x: 4273.0, y: -127.225, size: 210, text: "興慶宮" }
  };

  // 外郭城門の門名ラベル（Issue #5）。dx/dy は画面ピクセル基準のオフセット（更新時に worldPerPx を乗じる）。
  // 画面端でラベルが収まらない場合は updateMarkerScaleAndVisibility が壁の内側へ反転する。
  const OUTER_GATE_LABELS = {
    "明徳門": { side: "S", dx: 0, dy: 22, anchor: "middle" },
    "啓夏門": { side: "S", dx: 0, dy: 22, anchor: "middle" },
    "安化門": { side: "S", dx: 0, dy: 22, anchor: "middle" },
    "通化門": { side: "E", dx: 14, dy: 0, anchor: "start" },
    "春明門": { side: "E", dx: 14, dy: 0, anchor: "start" },
    "延興門": { side: "E", dx: 14, dy: 0, anchor: "start" },
    "開逺門": { side: "W", dx: -14, dy: 0, anchor: "end" },
    "金光門": { side: "W", dx: -14, dy: 0, anchor: "end" },
    "延平門": { side: "W", dx: -14, dy: 0, anchor: "end" },
    "光化門": { side: "N", dx: 0, dy: -22, anchor: "middle" }
  };
  const GATE_LABEL_PX = 13;
  const GATE_HALO_PX = 4.2;

  function isOuterGate(p) {
    return p.area === "area-outer" && p.kind === "門";
  }

  // 種別色・アイコン（T2-3）
  const KIND_META = {
    "宮殿": { icon: "宮", color: "#8a4b2a" },
    "官署": { icon: "官", color: "#3f6d8e" },
    "寺":   { icon: "寺", color: "#b07d14" },
    "観":   { icon: "観", color: "#7259a6" },
    "邸宅": { icon: "宅", color: "#a35d3b" },
    "市場": { icon: "市", color: "#c27c20" },
    "祠廟": { icon: "祠", color: "#b04b5a" },
    "池園": { icon: "池", color: "#3f8f7a" },
    "門":   { icon: "門", color: "#5b6b73" },
    "橋":   { icon: "橋", color: "#6b7f8c" },
    "その他": { icon: "他", color: "#6f675c" }
  };
  const KIND_ORDER = ["宮殿", "官署", "寺", "観", "邸宅", "市場", "祠廟", "池園", "門", "橋", "その他"];

  let fangData = null;
  let areasData = null;
  let placesData = null;
  let streetsData = null;
  let waterData = null;
  let beiliData = null;
  let externalSourcesData = null;
  let ruibianData = null;
  let tangliangjingData = null;
  let fangById = new Map();
  let areaById = new Map();
  let placeById = new Map();
  let streetById = new Map();
  let waterById = new Map();
  let beiliPersonById = new Map();
  let beiliZoneById = new Map();
  let beiliPlaceCitationsByPlace = new Map();
  let externalSourcesByPlace = new Map();
  let ruibianByPlace = new Map();
  let ruibianByFang = new Map();
  let tangliangjingByPlace = new Map();
  let tangliangjingByFang = new Map();
  let placesByFang = new Map();
  let placesByArea = new Map();
  let markerNodes = new Map();
  let streetNodes = new Map();
  let waterNodes = new Map();
  let beiliMarkerNodes = new Map();
  let beiliZoneNodes = new Map();
  let beiliLabelNodes = [];
  let beiliFrameLabelNode = null;
  let searchIndex = [];
  let currentSearchItems = [];
  let searchActive = -1;

  let view = { x: 0, y: 0, w: 10000, h: 10000 };
  let initialView = null;
  let viewBounds = null;
  let selected = { type: null, id: null };
  let dragState = null;
  let suppressClick = false;
  // タッチのピンチイン・ピンチアウト（2本指）用: 押下中のポインタ位置とピンチ開始時の状態
  const activePointers = new Map();
  let pinchState = null;

  const labelNodes = new Map();

  // ---------- small helpers ----------

  function svgEl(tag, attrs = {}, text = null) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value !== null && value !== undefined) node.setAttribute(key, String(value));
    }
    if (text !== null) node.textContent = text;
    return node;
  }

  function htmlEl(tag, className, text = null) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== null) node.textContent = text;
    return node;
  }

  function fmt(n) {
    const r = Math.round(n * 10) / 10;
    return Math.abs(r - Math.round(r)) < 1e-9 ? String(Math.round(r)) : r.toFixed(1);
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function sideLabel(side) {
    return side === "east" ? "東" : "西";
  }

  function positionLabel(f) {
    let s = `${sideLabel(f.side)}・第${f.street}街・行${f.row}・列${f.col}`;
    if (f.part === "west") s += "・西半";
    else if (f.part === "east") s += "・東半";
    if (f.row_in_street) s += `（街内 從北第${f.row_in_street}坊）`;
    return s;
  }

  function confClass(conf) {
    if (conf === "高") return "high";
    if (conf === "中") return "mid";
    return "low";
  }

  function kindMeta(kind) {
    return KIND_META[kind] || KIND_META["その他"];
  }

  function kindChip(kind, extraClass = "") {
    const meta = kindMeta(kind);
    const chip = htmlEl("span", `kind-chip${extraClass ? " " + extraClass : ""}`, meta.icon);
    chip.style.background = meta.color;
    chip.title = kind;
    return chip;
  }

  function normalizeSearchText(str) {
    const api = window.ChanganSearchNorm;
    if (api && typeof api.normalize === "function") return api.normalize(str);
    const s = String(str == null ? "" : str);
    const base = typeof s.normalize === "function" ? s.normalize("NFKC") : s;
    return base.toLowerCase();
  }

  function anchorLabel(p) {
    if (p.fang_id && fangById.has(p.fang_id)) return fangById.get(p.fang_id).name;
    if (p.area && areaById.has(p.area)) return areaById.get(p.area).name;
    return p.area || p.fang_id || "";
  }

  function placePositionText(p) {
    const base = anchorLabel(p);
    if (p.fang_id) {
      return `${base}（${p.pos_in_fang === "記載なし" ? "位置表現なし・坊中心付近に仮配置" : p.pos_in_fang}）`;
    }
    return `${base}（${p.pos_in_area === "記載なし" ? "位置表現なし・区域内に仮配置" : p.pos_in_area}）`;
  }

  function absolutePosition(p) {
    if (p.fang_id) {
      const f = fangById.get(p.fang_id);
      if (!f || !f.rect) return null;
      const r = f.rect;
      return { x: r.x + p.rx * r.w, y: r.y + p.ry * r.h };
    }
    if (p.area) {
      const a = areaById.get(p.area);
      if (!a || !a.rect) return null;
      const r = a.rect;
      return { x: r.x + p.rx * r.w, y: r.y + p.ry * r.h };
    }
    return null;
  }

  function translationLink(vol) {
    const a = document.createElement("a");
    a.href = `../和訳/巻${vol}.html`;
    a.target = "_blank";
    a.rel = "noopener";
    a.className = "info-link";
    a.textContent = `巻${vol} 和訳（HTML）`;
    return a;
  }

  // ---------- 北里（三曲）レイヤー（Issue #6・『北里志』由来） ----------

  function beiliFangRect() {
    if (!beiliData) return null;
    const f = fangById.get(beiliData.layer.fang_id);
    return f && f.rect ? f.rect : null;
  }

  function beiliAbsPoint(rx, ry) {
    const r = beiliFangRect();
    if (!r) return null;
    return { x: r.x + rx * r.w, y: r.y + ry * r.h };
  }

  function beiliRoleMeta(person) {
    return BEILI_ROLE_META[person.role] || BEILI_ROLE_META["客・官人・文人"];
  }

  function beiliGlyph(person) {
    if (person.role === "妓女") return "妓";
    if (person.role === "假母") return "母";
    if (person.role_short === "官人") return "官";
    if (person.role_short === "文人") return "文";
    return "客";
  }

  function beiliTranslationLink(citation, text = null) {
    const a = document.createElement("a");
    a.href = citation.translation_url;
    a.target = "_blank";
    a.rel = "noopener";
    a.className = "info-link beili-link";
    a.textContent = text || `北里志 和訳 ${citation.line_id}`;
    return a;
  }

  function beiliCitationLoc(citation) {
    return `${citation.chapter}${citation.subsection ? "「" + citation.subsection + "」" : ""}・${citation.line_id}（行${citation.line}）`;
  }

  function beiliCitationNode(citation) {
    const wrap = htmlEl("div", "beili-cite");
    const head = htmlEl("div", "beili-cite-head");
    head.append(htmlEl("span", "beili-cite-loc", beiliCitationLoc(citation)));
    head.append(beiliTranslationLink(citation, `和訳 ${citation.line_id} を開く`));
    wrap.append(head);
    wrap.append(htmlEl("blockquote", "beili-cite-quote", citation.source_text));
    return wrap;
  }

  function beiliCitationsBlock(title, citations) {
    const sec = htmlEl("section", "beili-section");
    sec.append(htmlEl("h3", "beili-section-heading", title));
    const list = htmlEl("div", "beili-citations");
    for (const c of citations) list.append(beiliCitationNode(c));
    sec.append(list);
    return sec;
  }

  function beiliSourceTag() {
    return htmlEl("p", "source-tag beili-source-tag", "『北里志』由来 — 『長安志』の施設700件とは別レイヤー");
  }

  // ---------- 『寺塔記』『両京新記』出典（Issue #7・既存施設カードへの出典追加） ----------

  const EXT_SOURCE_META = {
    sitaji: { label: "寺塔記", cls: "ext-sitaji", mark: "塔", desc: "唐・段成式『寺塔記』（会昌廃仏前後の長安の寺を巡った壁画・塑像の記録）" },
    ryokyo: { label: "両京新記", cls: "ext-ryokyo", mark: "京", desc: "唐・韋述『両京新記』（現存・巻第三残巻。朱雀街西の坊々と西市の記録）" },
    ruibian: { label: "類編長安志", cls: "ext-ruibian", mark: "類", desc: "元・駱天驤『類編長安志』（宋敏求『長安志』を増補・類編した元代の書。元代の考訂・増補・新説を含む二次編纂）" },
    tangliangjing: { label: "唐兩京城坊考", cls: "ext-tangliang", mark: "坊", desc: "清・徐松『唐兩京城坊考』（長安・巻一〜四。清代の考証書で、徐松原文・張穆校補・程鴻詔校補記の3層からなる二次編纂）" }
  };
  const RUIBIAN_META = EXT_SOURCE_META.ruibian;
  const TANGLIANG_META = EXT_SOURCE_META.tangliangjing;

  function extTranslationLink(citation, text = null) {
    const a = document.createElement("a");
    a.href = citation.translation_url;
    a.target = "_blank";
    a.rel = "noopener";
    a.className = "info-link ext-link";
    a.textContent = text || `${citation.line_id} の和訳を開く`;
    return a;
  }

  function extCitationLoc(citation) {
    const tail = citation.section ? `「${citation.section}」` : "";
    return `${tail}${citation.line_id}（行${citation.line}）`;
  }

  function extCitationNode(citation, sourceId) {
    const wrap = htmlEl("div", `ext-cite ${EXT_SOURCE_META[sourceId] ? EXT_SOURCE_META[sourceId].cls : ""}`);
    const head = htmlEl("div", "ext-cite-head");
    head.append(htmlEl("span", "ext-cite-loc", extCitationLoc(citation)));
    head.append(extTranslationLink(citation, `和訳 ${citation.line_id} を開く`));
    wrap.append(head);
    wrap.append(htmlEl("blockquote", "ext-cite-quote", citation.source_text));
    return wrap;
  }

  function extIsUncertain(identKind) {
    return /要確認|推定|未確認|関連記載/.test(identKind || "");
  }

  function extSourceSection(pc) {
    const meta = EXT_SOURCE_META[pc.source_id] || EXT_SOURCE_META.sitaji;
    const sec = htmlEl("section", `beili-section ext-section ${meta.cls}`);
    sec.append(htmlEl("p", `source-tag ext-source-tag ${meta.cls}`, `『${meta.label}』由来 — 既存施設カードへの出典追加（『長安志』の施設700件・北里レイヤーとは出典が別）`));
    sec.append(htmlEl("h3", "beili-section-heading", `『${meta.label}』の記載: ${pc.entry_name}`));
    const badge = htmlEl("span", `ext-ident${extIsUncertain(pc.ident_kind) ? " is-uncertain" : ""}`, pc.ident_kind || "対応");
    badge.title = "対応の確度区分（推定同定は「と見られる」「要確認」と明記）";
    sec.append(badge);
    sec.append(htmlEl("p", "ext-relation", pc.relation));
    if (pc.art_desc) {
      const art = htmlEl("div", "ext-art");
      art.append(htmlEl("div", "ext-art-head", "壁画・塑像などの記載（原文）"));
      art.append(htmlEl("p", "ext-art-text", pc.art_desc));
      sec.append(art);
    }
    const cites = htmlEl("div", "beili-citations ext-citations");
    for (const c of pc.citations) cites.append(extCitationNode(c, pc.source_id));
    sec.append(cites);
    return sec;
  }

  // ---------- 『類編長安志』出典（Issue #8・既存の施設・坊カードへの出典追加・元代の増補） ----------

  function ruibianCitationLoc(citation) {
    const vol = citation.volume ? `${citation.volume} ` : "";
    return `${vol}${citation.line}（行${citation.line}）`;
  }

  function ruibianCitationNode(citation) {
    const wrap = htmlEl("div", "ext-cite ext-ruibian-cite");
    const head = htmlEl("div", "ext-cite-head");
    head.append(htmlEl("span", "ext-cite-loc", ruibianCitationLoc(citation)));
    const tag = htmlEl("span", citation.kind === "新説" ? "ruibian-kind is-newsetu" : "ruibian-kind", citation.kind === "新説" ? "新説（駱氏の増補）" : "対応記載");
    tag.title = "『類編長安志』の記載区分（新説は駱天驤の増補・考訂）";
    head.append(tag);
    head.append(extTranslationLink(citation, `和訳 ${citation.line_id} を開く`));
    wrap.append(head);
    wrap.append(htmlEl("blockquote", "ext-cite-quote", citation.source_text));
    return wrap;
  }

  function ruibianSourceSection(pc) {
    const meta = RUIBIAN_META;
    const sec = htmlEl("section", `beili-section ext-section ${meta.cls} ruibian-section`);
    sec.append(htmlEl("p", `source-tag ext-source-tag ${meta.cls}`, `『${meta.label}』由来 — 元代の考訂・増補（二次編纂）。既存カードへの出典追加（『長安志』700件・北里レイヤー・『寺塔記』『両京新記』とは出典が別）`));
    sec.append(htmlEl("h3", "beili-section-heading", `『${meta.label}』の記載: ${pc.entry_name}`));
    const uncertain = pc.status === "推定同定（要確認）";
    const badge = htmlEl("span", `ext-ident${uncertain ? " is-uncertain" : ""}`, pc.status || "対応");
    badge.title = "対応の確度区分（推定同定は「と見られる」「要確認」と明記）";
    sec.append(badge);
    sec.append(htmlEl("p", "ext-relation", pc.relation));
    const cites = htmlEl("div", "beili-citations ext-citations");
    for (const c of pc.citations) cites.append(ruibianCitationNode(c));
    sec.append(cites);
    return sec;
  }

  // ---------- 『唐兩京城坊考』出典（Issue #9・既存の施設・坊カードへの出典追加・清代の考証書） ----------

  function tangliangLayerBadge(layer) {
    const cls = layer === "張穆校補" ? "is-zhangmu" : layer === "程鴻詔校補記" ? "is-chenghongzhao" : "is-xusong";
    return htmlEl("span", `tangliang-layer ${cls}`, layer || "徐松原文");
  }

  function tangliangLayerShort(layer) {
    if (layer === "張穆校補") return "張穆校補";
    if (layer === "程鴻詔校補記") return "程鴻詔校補記";
    return "徐松原文";
  }

  function tangliangCitationLoc(citation) {
    const vol = citation.volume ? `${citation.volume} ` : "";
    return `${vol}${citation.line_id}（行${citation.line}）`;
  }

  function tangliangCitationNode(citation) {
    const wrap = htmlEl("div", `ext-cite ext-tangliang-cite layer-${citation.source_layer === "張穆校補" ? "zhangmu" : citation.source_layer === "程鴻詔校補記" ? "chenghongzhao" : "xusong"}`);
    const head = htmlEl("div", "ext-cite-head");
    head.append(htmlEl("span", "ext-cite-loc", tangliangCitationLoc(citation)));
    head.append(tangliangLayerBadge(citation.source_layer));
    head.append(extTranslationLink(citation, `和訳 ${citation.line_id} を開く`));
    wrap.append(head);
    wrap.append(htmlEl("blockquote", "ext-cite-quote", citation.source_text));
    return wrap;
  }

  function tangliangSourceSection(pc) {
    const meta = TANGLIANG_META;
    const sec = htmlEl("section", `beili-section ext-section ${meta.cls} tangliang-section`);
    sec.append(htmlEl("p", `source-tag ext-source-tag ${meta.cls}`, `『${meta.label}』由来 — 清代の考証書（徐松原文・張穆校補・程鴻詔校補記／二次編纂）。既存カードへの出典追加（『長安志』700件・北里レイヤー・『寺塔記』『両京新記』『類編長安志』とは出典が別）`));
    sec.append(htmlEl("h3", "beili-section-heading", `『${meta.label}』の記載: ${pc.entry_name}`));
    const uncertain = pc.status === "推定同定（要確認）";
    const badge = htmlEl("span", `ext-ident${uncertain ? " is-uncertain" : ""}`, pc.status || "対応");
    badge.title = "対応の確度区分（推定同定は「と見られる」「要確認」と明記）";
    sec.append(badge);
    sec.append(htmlEl("p", "ext-relation", pc.relation));
    if (pc.source_layers && pc.source_layers.length) {
      const row = htmlEl("p", "tangliang-layers");
      const layerCounts = {};
      for (const c of pc.citations) layerCounts[c.source_layer] = (layerCounts[c.source_layer] || 0) + 1;
      row.append(htmlEl("span", "tangliang-layers-label", "出典層: "));
      for (const layer of pc.source_layers) {
        row.append(tangliangLayerBadge(layer));
        row.append(htmlEl("span", "tangliang-layers-count", `${layerCounts[layer] || 0}行`));
      }
      sec.append(row);
    }
    const cites = htmlEl("div", "beili-citations ext-citations");
    for (const c of pc.citations) cites.append(tangliangCitationNode(c));
    sec.append(cites);
    return sec;
  }

  function pathD(points) {
    return points.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0]} ${p[1]}`).join(" ");
  }

  function lineBBox(points) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const [x, y] of points) {
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
    return { minX, minY, maxX, maxY };
  }

  function additionalSourcesText(rec) {
    const list = rec.additional_sources || [];
    if (!list.length) return "";
    return list.map((a) => `巻${a.vol} line${a.line}「${a.source_text}」`).join(" ／ ");
  }

  function focusOnLine(points) {
    const bb = lineBBox(points);
    const cx = (bb.minX + bb.maxX) / 2;
    const cy = (bb.minY + bb.maxY) / 2;
    const span = Math.max(bb.maxX - bb.minX, bb.maxY - bb.minY);
    setViewCenter(cx, cy, clamp(span * 1.5 + 700, 1700, 6200));
  }

  // ---------- rendering ----------

  function render() {
    const fangs = fangData.fangs;
    const areas = areasData.areas;
    const outer = areas.find((a) => a.id === "area-outer");
    if (!outer || !outer.rect) throw new Error("areas.json に外郭（area-outer）の矩形がありません");

    svg.replaceChildren();
    labelNodes.clear();
    markerNodes.clear();
    beiliMarkerNodes.clear();
    beiliZoneNodes.clear();
    beiliLabelNodes = [];
    beiliFrameLabelNode = null;

    // 1. 外郭の内側（街路の地色）
    const outerBase = svgEl("rect", {
      class: "outer-base",
      x: outer.rect.x,
      y: outer.rect.y,
      width: outer.rect.w,
      height: outer.rect.h
    });

    // 2. 坊（矩形＋坊名）
    const gFangs = svgEl("g", { class: "layer-fangs" });
    for (const f of fangs) {
      const r = f.rect;
      const rect = svgEl("rect", {
        class: "fang",
        x: r.x,
        y: r.y,
        width: r.w,
        height: r.h,
        "data-fang-id": f.id,
        role: "button",
        "aria-label": `${f.name}（${positionLabel(f)}）`
      });
      const tooltip = svgEl(
        "title",
        {},
        `${f.name}（${positionLabel(f)}）\n巻${f.vol}${f.line ? `・line ${f.line}` : "（見出しなし）"}／確度: ${f.confidence}`
      );
      rect.append(tooltip);
      rect.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showFangInfo(f);
      });
      rect.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          showFangInfo(f);
        }
      });

      const text = svgEl(
        "text",
        {
          class: "fang-label" + (f.part ? " split" : ""),
          x: r.x + r.w / 2,
          y: r.y + r.h / 2,
          "data-label-for": f.id
        },
        f.name
      );
      labelNodes.set(f.id, text);
      gFangs.append(rect, text);
    }

    // 3. 区域（外郭以外）。坊の上に描き、興慶宮は興慶坊を覆う。
    const gAreas = svgEl("g", { class: "layer-areas" });
    for (const a of areas) {
      if (a.id === "area-outer") continue;
      const cls = `area area-${a.id.replace(/^area-/, "")}`;
      let node;
      if (a.rect) {
        node = svgEl("rect", {
          class: cls,
          x: a.rect.x,
          y: a.rect.y,
          width: a.rect.w,
          height: a.rect.h,
          "data-area-id": a.id,
          role: "button",
          "aria-label": `${a.name}（${a.kind}）`
        });
      } else if (a.polygon) {
        node = svgEl("polygon", {
          class: cls,
          points: a.polygon.map((p) => p.join(",")).join(" "),
          "data-area-id": a.id,
          role: "button",
          "aria-label": `${a.name}（${a.kind}）`
        });
      } else {
        continue;
      }
      node.append(svgEl("title", {}, `${a.name}（${a.kind}）\n巻${a.vol}／確度: ${a.confidence}`));
      node.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showAreaInfo(a);
      });
      gAreas.append(node);
    }

    // 3b. 主要街路（T3-1）。採用幅の帯を中心線に沿って描く。
    const gStreets = svgEl("g", { class: "layer-streets" });
    streetNodes.clear();
    for (const s of streetsData.streets) {
      const g = svgEl("g", {
        class: `street conf-${confClass(s.confidence)}`,
        "data-street-id": s.id,
        role: "button",
        "aria-label": `${s.name}（${s.road_class}・採用幅 ${fmt(s.width_m)}m・確度: ${s.confidence}）`
      });
      const band = svgEl("path", {
        class: "street-band",
        d: pathD(s.points),
        "stroke-width": s.width_m
      });
      const titles = `街路: ${s.name}（${s.road_class}）\n採用幅: ${fmt(s.width_m)}m・${s.from} → ${s.to}\n巻${s.vol}・line ${s.line}／確度: ${s.confidence}`;
      g.append(svgEl("title", {}, titles), band);
      const lab = s.label;
      if (lab) {
        const text = svgEl(
          "text",
          {
            class: "street-label" + (lab.orientation === "vertical" ? " vertical" : ""),
            x: lab.x,
            y: lab.y,
            "font-size": lab.size
          },
          s.name
        );
        g.append(text);
      }
      g.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showStreetInfo(s);
      });
      streetNodes.set(s.id, g);
      gStreets.append(g);
    }

    // 3c. 水系（T3-1）。原典に座標がなく全線が推定経路のため破線で描く。
    const gWater = svgEl("g", { class: "layer-water" });
    waterNodes.clear();
    for (const w of waterData.waterways) {
      const g = svgEl("g", {
        class: `water conf-${confClass(w.confidence)}`,
        "data-water-id": w.id,
        role: "button",
        "aria-label": `${w.name}（水路・推定経路・確度: ${w.confidence}）`
      });
      const hit = svgEl("path", { class: "water-hit", d: pathD(w.points) });
      const line = svgEl("path", { class: "water-line", d: pathD(w.points) });
      const titles = `水路: ${w.name}（推定経路・破線）\n巻${w.vol}・line ${w.line}／確度: ${w.confidence}`;
      g.append(svgEl("title", {}, titles), hit, line);
      const lab = w.label;
      if (lab) {
        g.append(
          svgEl(
            "text",
            {
              class: "water-label",
              x: lab.x,
              y: lab.y,
              "font-size": lab.size
            },
            w.name
          )
        );
      }
      g.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showWaterInfo(w);
      });
      waterNodes.set(w.id, g);
      gWater.append(g);
    }

    // 4. 区域名
    const gAreaLabels = svgEl("g", { class: "layer-area-labels" });
    for (const a of areas) {
      if (a.id === "area-outer") continue;
      const spec = AREA_LABEL_POS[a.id];
      if (!spec) continue;
      gAreaLabels.append(
        svgEl(
          "text",
          { class: "area-label", x: spec.x, y: spec.y, "font-size": spec.size },
          spec.text
        )
      );
    }

    // 5. 施設マーカー（T2-3）。外郭城門（Issue #5）は城壁線の上に別レイヤーで描き、門名ラベルを付ける。
    const gPlaces = svgEl("g", { class: "layer-places" });
    const gGates = svgEl("g", { class: "layer-gates" });
    for (const p of placesData.places) {
      const pos = absolutePosition(p);
      if (!pos) continue;
      const gate = isOuterGate(p);
      const meta = kindMeta(p.kind);
      const g = svgEl("g", {
        class: `place-marker conf-${confClass(p.confidence)}${gate ? " outer-gate gate-marker" : ""}`,
        "data-place-id": p.id,
        "data-kind": p.kind,
        "data-confidence": p.confidence,
        role: "button",
        "aria-label": `${p.name}（${gate ? "外郭城門・" : ""}${p.kind}・確度: ${p.confidence}）`,
        transform: `translate(${pos.x.toFixed(2)} ${pos.y.toFixed(2)})`
      });
      const hit = svgEl("circle", { class: "place-hit", r: 14 });
      const circle = svgEl("circle", { class: "place-dot", r: 10, fill: meta.color });
      const glyph = svgEl("text", { class: "place-glyph", x: 0, y: 0 }, meta.icon);
      const titles = `施設: ${p.name}（${gate ? "外郭城門・" : ""}${p.kind}・確度: ${p.confidence}）\n${placePositionText(p)}`;
      g.append(svgEl("title", {}, titles), hit, circle, glyph);
      let label = null;
      let labelCfg = null;
      if (gate) {
        labelCfg = OUTER_GATE_LABELS[p.name] || { side: "N", dx: 0, dy: -22, anchor: "middle" };
        label = svgEl("text", { class: "gate-label", x: 0, y: 0 }, p.name);
        g.append(label);
      }
      g.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showPlaceInfo(p, { focus: false });
      });
      markerNodes.set(p.id, {
        g, hit, circle, glyph, place: p, x: pos.x, y: pos.y,
        lastR: null, lastHitR: null, lastFont: null,
        isOuterGate: gate, label, labelCfg
      });
      (gate ? gGates : gPlaces).append(g);
    }

    // 5b. 北里（三曲）レイヤー（Issue #6）。平康坊の模式区画・人物を『長安志』施設とは別レイヤーで重ねる。
    const gBeili = renderBeiliLayer();

    // 6. 外郭の城壁線（施設より前面、外郭城門はその上）
    const outerWall = svgEl("rect", {
      class: "outer-wall",
      x: outer.rect.x,
      y: outer.rect.y,
      width: outer.rect.w,
      height: outer.rect.h
    });

    svg.append(outerBase, gFangs, gAreas, gStreets, gWater, gAreaLabels, gPlaces, gBeili, outerWall, gGates);
  }

  function renderBeiliLayer() {
    const g = svgEl("g", {
      class: "layer-beili",
      "data-source-layer": "beili",
      "aria-label": "北里（三曲）レイヤー（『北里志』由来）"
    });
    if (!beiliData) return g;
    const r = beiliFangRect();
    if (!r) return g;
    const frame = beiliData.frame;
    const fx = r.x + frame.rx * r.w;
    const fy = r.y + frame.ry * r.h;
    const fw = frame.rw * r.w;
    const fh = frame.rh * r.h;

    // 三曲の模式枠（枠は推定範囲・クリック対象にしない）
    g.append(svgEl("rect", {
      class: "beili-frame",
      x: fx.toFixed(2),
      y: fy.toFixed(2),
      width: fw.toFixed(2),
      height: fh.toFixed(2)
    }));
    beiliFrameLabelNode = svgEl("text", {
      class: "beili-frame-label",
      x: (r.x + frame.label_rx * r.w).toFixed(2),
      y: (r.y + frame.label_ry * r.h).toFixed(2)
    }, frame.label);
    g.append(beiliFrameLabelNode);

    // 南曲・中曲・北曲の模式帯（曲名の位置は推定・確度 中〜低）
    for (const z of beiliData.zones) {
      const pts = z.polygon.map(([px, py]) => [r.x + px * r.w, r.y + py * r.h]);
      const polygon = svgEl("polygon", {
        class: `beili-zone conf-${confClass(z.confidence)}`,
        points: pts.map((p) => p.join(",")).join(" "),
        fill: z.fill,
        stroke: z.stroke,
        "data-zone-id": z.id,
        "data-confidence": z.confidence,
        role: "button",
        tabindex: "0",
        "aria-label": `北里 ${z.name}（${z.grade}・模式区画・確度: ${z.confidence}）`
      });
      polygon.append(svgEl("title", {}, `北里（三曲）: ${z.name}（${z.grade}・模式区画）\n${z.grade_label}\n確度: ${z.confidence}（位置は模式推定）`));
      polygon.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showBeiliZoneInfo(z, { focus: false });
      });
      polygon.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          showBeiliZoneInfo(z, { focus: false });
        }
      });
      const label = svgEl("text", {
        class: "beili-zone-label",
        x: (r.x + z.label_rx * r.w).toFixed(2),
        y: (r.y + z.label_ry * r.h).toFixed(2),
        fill: z.stroke
      }, z.name);
      beiliZoneNodes.set(z.id, polygon);
      beiliLabelNodes.push({ node: label, zone: z });
      g.append(polygon, label);
    }

    // 主要人物31名。曲名を特定できない人物（zone_id なし）は白抜き＋破線の縁取りで区別する。
    for (const p of beiliData.persons) {
      const pos = beiliAbsPoint(p.rx, p.ry);
      if (!pos) continue;
      const meta = beiliRoleMeta(p);
      const unassigned = !p.zone_id;
      const pg = svgEl("g", {
        class: `beili-person${unassigned ? " unassigned" : ""} conf-${confClass(p.confidence)}`,
        "data-person-id": p.id,
        "data-role": p.role,
        "data-zone-id": p.zone_id || "unassigned",
        "data-confidence": p.confidence,
        style: `--role-color: ${meta.color}`,
        role: "button",
        tabindex: "0",
        "aria-label": `北里人物: ${p.name}（${p.role}・${p.zone_name}・確度: ${p.confidence}）`,
        transform: `translate(${pos.x.toFixed(2)} ${pos.y.toFixed(2)})`
      });
      const hit = svgEl("circle", { class: "beili-hit", r: 11 });
      const dot = svgEl("circle", { class: "beili-dot", r: 5, fill: meta.color });
      const glyph = svgEl("text", { class: "beili-glyph", x: 0, y: 0, "font-size": 6 }, beiliGlyph(p));
      const label = svgEl("text", { class: "beili-person-label", x: 8, y: -6, "font-size": 11 }, p.name);
      const titles = `北里人物: ${p.name}${p.alias ? "（" + p.alias + "）" : ""}\n${p.role}${p.role_short !== p.role ? "（" + p.role_short + "）" : ""}・${p.zone_name}・確度: ${p.confidence}\n${p.anchor.chapter}${p.anchor.subsection ? "「" + p.anchor.subsection + "」" : ""}・${p.anchor.line_id}`;
      pg.append(svgEl("title", {}, titles), hit, dot, glyph, label);
      pg.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showBeiliPersonInfo(p, { focus: false });
      });
      pg.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          showBeiliPersonInfo(p, { focus: false });
        }
      });
      beiliMarkerNodes.set(p.id, {
        g: pg, hit, dot, glyph, label, person: p, x: pos.x, y: pos.y,
        lastR: null, lastHitR: null, lastFont: null, lastLabelFont: null
      });
      g.append(pg);
    }
    return g;
  }

  function computeInitialView() {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const include = (x, y) => {
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    };
    for (const f of fangData.fangs) {
      include(f.rect.x, f.rect.y);
      include(f.rect.x + f.rect.w, f.rect.y + f.rect.h);
    }
    for (const a of areasData.areas) {
      if (a.rect) {
        include(a.rect.x, a.rect.y);
        include(a.rect.x + a.rect.w, a.rect.y + a.rect.h);
      } else if (a.polygon) {
        for (const p of a.polygon) include(p[0], p[1]);
      }
    }
    for (const s of streetsData.streets) {
      for (const p of s.points) include(p[0], p[1]);
    }
    for (const w of waterData.waterways) {
      for (const p of w.points) include(p[0], p[1]);
    }
    const x = minX - PADDING;
    const y = minY - PADDING;
    const w = (maxX - minX) + 2 * PADDING;
    const h = (maxY - minY) + 2 * PADDING;
    initialView = { x, y, w, h };
    viewBounds = {
      minX: minX - 2500,
      maxX: maxX + 2500,
      minY: minY - 2500,
      maxY: maxY + 2500
    };
    view = { ...initialView };
  }

  // ---------- marker scale & zoom-linked thinning (T2-3) ----------

  function updateMarkerScaleAndVisibility() {
    if (!markerNodes.size && !beiliMarkerNodes.size) return;
    const box = svg.getBoundingClientRect();
    const worldPerPx = (box.width > 0 && box.height > 0)
      ? Math.max(view.w / box.width, view.h / box.height)
      : view.w / 1200;
    const radius = 8.5 * worldPerPx;
    const hitRadius = 14 * worldPerPx;
    const glyphSize = 10.5 * worldPerPx;
    const showMid = view.w <= ZOOM_MID_MAX;
    const showLow = view.w <= ZOOM_LOW_MAX;

    let selFang = null, selArea = null, selPlace = null;
    if (selected.type === "fang") selFang = selected.id;
    else if (selected.type === "area") selArea = selected.id;
    else if (selected.type === "place") selPlace = selected.id;

    let visibleCount = 0;
    for (const entry of markerNodes.values()) {
      const p = entry.place;
      let visible = false;
      // 外郭城門（area-outer・kind=門）は間引き対象外・常時表示（Issue #5）
      if (entry.isOuterGate) visible = true;
      else if (p.confidence === "高") visible = true;
      else if (p.confidence === "中") visible = showMid;
      else visible = showLow;
      if (selFang && p.fang_id === selFang) visible = true;
      // 区域全体は施設が密集するため、選択時もズーム連動の間引きを維持する
      if (selPlace && p.id === selPlace) visible = true;

      const display = visible ? "" : "none";
      if (entry.g.style.display !== display) entry.g.style.display = display;
      if (!visible) continue;
      visibleCount += 1;
      if (entry.lastR === null || Math.abs(entry.lastR - radius) > 1e-9) {
        entry.circle.setAttribute("r", radius.toFixed(3));
        entry.lastR = radius;
      }
      if (entry.lastHitR === null || Math.abs(entry.lastHitR - hitRadius) > 1e-9) {
        entry.hit.setAttribute("r", hitRadius.toFixed(3));
        entry.lastHitR = hitRadius;
      }
      if (entry.lastFont === null || Math.abs(entry.lastFont - glyphSize) > 1e-9) {
        entry.glyph.setAttribute("font-size", glyphSize.toFixed(3));
        entry.lastFont = glyphSize;
      }
      if (entry.label && entry.labelCfg) {
        const cfg = entry.labelCfg;
        let dx = cfg.dx, dy = cfg.dy, anchor = cfg.anchor;
        // 全体表示や画面端でラベルが外へはみ出す場合は、壁の内側へ反転する
        const rightPx = (view.x + view.w - entry.x) / worldPerPx;
        const leftPx = (entry.x - view.x) / worldPerPx;
        const topPx = (entry.y - view.y) / worldPerPx;
        const bottomPx = (view.y + view.h - entry.y) / worldPerPx;
        if (cfg.side === "E" && rightPx < 72) { dx = -Math.abs(cfg.dx); anchor = "end"; }
        else if (cfg.side === "W" && leftPx < 72) { dx = Math.abs(cfg.dx); anchor = "start"; }
        else if (cfg.side === "N" && topPx < 36) { dy = Math.abs(cfg.dy); }
        else if (cfg.side === "S" && bottomPx < 36) { dy = -Math.abs(cfg.dy); }
        const cls = `gate-label ${anchor}`;
        if (entry.label.getAttribute("class") !== cls) entry.label.setAttribute("class", cls);
        entry.label.setAttribute("x", (dx * worldPerPx).toFixed(2));
        entry.label.setAttribute("y", (dy * worldPerPx).toFixed(2));
        entry.label.setAttribute("font-size", (GATE_LABEL_PX * worldPerPx).toFixed(3));
        entry.label.setAttribute("stroke-width", (GATE_HALO_PX * worldPerPx).toFixed(3));
      }
    }

    if (zoomLegend) {
      const total = placesData ? placesData.places.length : markerNodes.size;
      let tier = "高＋外郭城門10（拡大で中・低を表示）";
      if (showLow) tier = "高・中・低＋外郭城門10（全件）";
      else if (showMid) tier = "高・中＋外郭城門10（拡大で低を表示）";
      zoomLegend.textContent = `表示: ${tier} — ${visibleCount} / ${total}`;
    }
    updateBeiliScaleAndVisibility(worldPerPx);
  }

  function updateBeiliScaleAndVisibility(worldPerPx) {
    if (!beiliData) return;
    const layerOn = !toggleBeili || toggleBeili.checked;
    // 北里へ拡大したときは、坊名（平康坊）の巨大ラベルが三曲の模式帯と人物に重なるため隠す
    const pkLabel = labelNodes.get(beiliData.layer.fang_id);
    if (pkLabel) pkLabel.style.display = layerOn && view.w <= BEILI_FANG_LABEL_HIDE_MAX ? "none" : "";
    if (!layerOn) {
      if (beiliZoomLegend) beiliZoomLegend.textContent = "北里表示: 非表示（右下の操作バーで表示）";
      return;
    }
    const showAll = view.w <= BEILI_ALL_MAX;
    const showMidLabels = view.w <= BEILI_LABELS_MAX;
    const showLowLabels = view.w <= BEILI_LOW_LABELS_MAX;
    const showMidPersons = view.w <= BEILI_MID_MAX;
    const showZoneLabels = view.w <= BEILI_LABEL_MAX;

    if (beiliFrameLabelNode) {
      const far = view.w > BEILI_LABEL_MAX;
      const text = far ? "北里" : beiliData.frame.label;
      if (beiliFrameLabelNode.textContent !== text) beiliFrameLabelNode.textContent = text;
      beiliFrameLabelNode.setAttribute("font-size", ((far ? 9.5 : 11.5) * worldPerPx).toFixed(3));
      beiliFrameLabelNode.setAttribute("stroke-width", ((far ? 2.8 : 3.6) * worldPerPx).toFixed(3));
    }

    for (const { node, zone } of beiliLabelNodes) {
      node.style.display = showZoneLabels ? "" : "none";
      if (!showZoneLabels) continue;
      const full = view.w <= BEILI_ALL_MAX;
      const text = full ? zone.label : zone.name;
      if (node.textContent !== text) node.textContent = text;
      node.setAttribute("font-size", ((full ? 11.5 : 10.5) * worldPerPx).toFixed(3));
      node.setAttribute("stroke-width", (3.6 * worldPerPx).toFixed(3));
    }

    const r = (showAll ? 5.0 : 4.0) * worldPerPx;
    const hitR = (showAll ? 11.0 : 9.0) * worldPerPx;
    const glyphSize = (showAll ? 6.2 : 5.0) * worldPerPx;
    const labelSize = 11.0 * worldPerPx;
    let shown = 0;
    for (const entry of beiliMarkerNodes.values()) {
      const p = entry.person;
      const personVisible = showAll || (showMidPersons && p.zone_id !== null);
      const display = personVisible ? "" : "none";
      if (entry.g.style.display !== display) entry.g.style.display = display;
      if (!personVisible) continue;
      // 名前ラベルは混雑を避けるため段階表示（広い表示では隠し、ホバー・選択時だけ出す）
      const hideLabel = p.zone_id === null ? !showLowLabels : !showMidLabels;
      entry.g.classList.toggle("label-hidden", hideLabel);
      shown += 1;
      if (entry.lastR === null || Math.abs(entry.lastR - r) > 1e-9) {
        entry.dot.setAttribute("r", r.toFixed(3));
        entry.lastR = r;
      }
      if (entry.lastHitR === null || Math.abs(entry.lastHitR - hitR) > 1e-9) {
        entry.hit.setAttribute("r", hitR.toFixed(3));
        entry.lastHitR = hitR;
      }
      if (entry.lastFont === null || Math.abs(entry.lastFont - glyphSize) > 1e-9) {
        entry.glyph.setAttribute("font-size", glyphSize.toFixed(3));
        entry.lastFont = glyphSize;
      }
      if (entry.lastLabelFont === null || Math.abs(entry.lastLabelFont - labelSize) > 1e-9) {
        entry.label.setAttribute("font-size", labelSize.toFixed(3));
        entry.label.setAttribute("x", (8.0 * worldPerPx).toFixed(2));
        entry.label.setAttribute("y", (-6.0 * worldPerPx).toFixed(2));
        entry.label.setAttribute("stroke-width", (3.2 * worldPerPx).toFixed(3));
        entry.lastLabelFont = labelSize;
      }
    }

    if (beiliZoomLegend) {
      let tier = "三曲模式区画のみ（拡大で人物を表示）";
      if (showAll) tier = "三曲模式区画＋人物31名（全件・確度 中〜低）";
      else if (showMidPersons) tier = "三曲模式区画＋曲名記載のある人物6名（拡大で全31名）";
      beiliZoomLegend.textContent = `北里表示: ${tier} — ${shown} / ${beiliData.counts.persons}`;
    }
  }

  function renderKindLegend() {
    if (!kindLegend || !placesData) return;
    kindLegend.replaceChildren();
    const counts = placesData.counts.by_kind || {};
    for (const kind of KIND_ORDER) {
      if (!counts[kind]) continue;
      const row = htmlEl("div", "legend-row kind-legend-row");
      const chip = kindChip(kind, "chip-small");
      row.append(chip, htmlEl("span", "kind-legend-label", `${kind} ${counts[kind]}`));
      kindLegend.append(row);
    }
  }

  // ---------- viewBox / pan / zoom ----------

  function applyViewBox() {
    svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);
    updateScaleBar();
    updateMarkerScaleAndVisibility();
  }

  function clampViewCenter() {
    if (!viewBounds) return;
    const cx = view.x + view.w / 2;
    const cy = view.y + view.h / 2;
    const ncx = clamp(cx, viewBounds.minX, viewBounds.maxX);
    const ncy = clamp(cy, viewBounds.minY, viewBounds.maxY);
    view.x += ncx - cx;
    view.y += ncy - cy;
  }

  function zoomAt(point, factor) {
    const newW = clamp(view.w * factor, MIN_VIEW_WIDTH, MAX_VIEW_WIDTH);
    const k = newW / view.w;
    const newH = view.h * k;
    view.x = point.x - (point.x - view.x) * k;
    view.y = point.y - (point.y - view.y) * k;
    view.w = newW;
    view.h = newH;
    clampViewCenter();
    applyViewBox();
  }

  function zoomAtCenter(factor) {
    zoomAt({ x: view.x + view.w / 2, y: view.y + view.h / 2 }, factor);
  }

  function resetView() {
    view = { ...initialView };
    applyViewBox();
  }

  function setViewCenter(cx, cy, newW) {
    const w = clamp(newW, MIN_VIEW_WIDTH, MAX_VIEW_WIDTH);
    const aspect = view.h / view.w;
    view = { x: cx - w / 2, y: cy - (w * aspect) / 2, w, h: w * aspect };
    clampViewCenter();
    applyViewBox();
  }

  function focusOnFang(f) {
    const r = f.rect;
    const cx = r.x + r.w / 2;
    const cy = r.y + r.h / 2;
    const w = clamp(Math.max(r.w, r.h) * 2.6, MIN_VIEW_WIDTH, ZOOM_LOW_MAX);
    setViewCenter(cx, cy, w);
  }

  function focusOnPlace(p) {
    const pos = absolutePosition(p);
    if (!pos) return;
    const inView = pos.x >= view.x && pos.x <= view.x + view.w && pos.y >= view.y && pos.y <= view.y + view.h;
    if (!inView || view.w > 2600) {
      setViewCenter(pos.x, pos.y, 1600);
    }
  }

  function setBeiliLayerVisible(flag) {
    if (!beiliData) return;
    if (toggleBeili) toggleBeili.checked = flag;
    const layer = svg.querySelector(".layer-beili");
    if (layer) layer.style.display = flag ? "" : "none";
    updateMarkerScaleAndVisibility();
  }

  function focusOnBeili() {
    const r = beiliFangRect();
    if (!r) return;
    const frame = beiliData.frame;
    const cx = r.x + (frame.rx + frame.rw / 2) * r.w;
    const cy = r.y + (frame.ry + frame.rh / 2) * r.h;
    setViewCenter(cx + BEILI_FOCUS_OFFSET_X, cy + BEILI_FOCUS_OFFSET_Y, BEILI_FOCUS_WIDTH);
  }

  function focusOnBeiliPerson(p) {
    const pos = beiliAbsPoint(p.rx, p.ry);
    if (!pos) return;
    setViewCenter(pos.x + BEILI_FOCUS_OFFSET_X, pos.y + BEILI_FOCUS_OFFSET_Y, BEILI_FOCUS_WIDTH);
  }

  function focusOnBeiliZone(z) {
    const r = beiliFangRect();
    if (!r) return;
    const xs = z.polygon.map((pt) => pt[0]);
    const ys = z.polygon.map((pt) => pt[1]);
    const cx = r.x + ((Math.min(...xs) + Math.max(...xs)) / 2) * r.w;
    const cy = r.y + ((Math.min(...ys) + Math.max(...ys)) / 2) * r.h;
    setViewCenter(cx + BEILI_FOCUS_OFFSET_X, cy + BEILI_FOCUS_OFFSET_Y, BEILI_FOCUS_WIDTH);
  }

  function clientToSvgPoint(clientX, clientY) {
    const pt = svg.createSVGPoint();
    pt.x = clientX;
    pt.y = clientY;
    const ctm = svg.getScreenCTM();
    if (!ctm) return { x: view.x + view.w / 2, y: view.y + view.h / 2 };
    const p = pt.matrixTransform(ctm.inverse());
    return { x: p.x, y: p.y };
  }

  function updateScaleBar() {
    const box = svg.getBoundingClientRect();
    if (!box.width || !box.height || !view) return;
    // preserveAspectRatio="xMidYMid meet" の実効スケール（px / メートル）
    const pxPerMeter = Math.min(box.width / view.w, box.height / view.h);
    if (!(pxPerMeter > 0)) return;
    const targetMeters = 135 / pxPerMeter;
    const candidates = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000];
    let meters = candidates[0];
    for (const c of candidates) {
      if (c <= targetMeters) meters = c;
    }
    scaleLine.style.width = `${Math.max(20, meters * pxPerMeter).toFixed(1)}px`;
    scaleLabel.textContent = meters >= 1000 ? `${meters / 1000} km` : `${meters} m`;
    // 右下の操作バーの高さに合わせて、北矢印と情報カードが操作バーに重ならないようにする
    // （凡例パネルは初期状態で折りたたみ。開いたときは右側の一時的なオーバーレイとして重ねる）
    const northEl = document.querySelector(".north");
    const controlsEl = document.getElementById("map-controls");
    const stage = document.getElementById("stage");
    if (northEl && stage) {
      const stageRect = stage.getBoundingClientRect();
      const controlsRect = controlsEl ? controlsEl.getBoundingClientRect() : null;
      const reserved = controlsRect && controlsRect.height
        ? Math.max(24, stageRect.bottom - controlsRect.top + 8)
        : 24;
      northEl.style.bottom = `${reserved}px`;
      info.style.maxHeight = `${Math.max(150, stageRect.height - reserved - 22)}px`;
    }
  }

  function setupInteractions() {
    svg.addEventListener(
      "wheel",
      (ev) => {
        ev.preventDefault();
        const point = clientToSvgPoint(ev.clientX, ev.clientY);
        const delta = clamp(ev.deltaY, -600, 600);
        const factor = Math.exp(delta * 0.0012);
        zoomAt(point, factor);
      },
      { passive: false }
    );

    // ---- タッチのピンチアウト（拡大）・ピンチイン（縮小）＋2本指パン（Pointer Events） ----
    const pointerDistance = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);

    function startPinch() {
      const ids = [...activePointers.keys()];
      if (ids.length < 2) return;
      const a = activePointers.get(ids[0]);
      const b = activePointers.get(ids[1]);
      const rect = svg.getBoundingClientRect();
      const dist = pointerDistance(a, b);
      if (!dist || !rect.width || !rect.height) return;
      const midX = (a.x + b.x) / 2;
      const midY = (a.y + b.y) / 2;
      const anchor = clientToSvgPoint(midX, midY);
      const pxPerUnit = Math.min(rect.width / view.w, rect.height / view.h);
      if (!(pxPerUnit > 0)) return;
      pinchState = {
        pointerIds: [ids[0], ids[1]],
        startDist: dist,
        startView: { x: view.x, y: view.y, w: view.w, h: view.h },
        pxPerUnit,
        // preserveAspectRatio="xMidYMid meet" の余白を含めた、viewBox 左上の画面座標
        baseOffsetX: rect.left + (rect.width - view.w * pxPerUnit) / 2,
        baseOffsetY: rect.top + (rect.height - view.h * pxPerUnit) / 2,
        anchorX: anchor.x,
        anchorY: anchor.y
      };
      dragState = null;
      svg.classList.remove("dragging");
      // ピンチ中は2本指のポインタをキャプチャし、指がSVG外に出ても追従する
      for (const id of pinchState.pointerIds) {
        try {
          svg.setPointerCapture(id);
        } catch (_) {
          // 合成イベントなどでポインタキャプチャできない場合は無視
        }
      }
    }

    function updatePinch() {
      if (!pinchState) return;
      const a = activePointers.get(pinchState.pointerIds[0]);
      const b = activePointers.get(pinchState.pointerIds[1]);
      if (!a || !b) return;
      const dist = pointerDistance(a, b);
      if (!dist) return;
      const midX = (a.x + b.x) / 2;
      const midY = (a.y + b.y) / 2;
      // ピンチアウト（指を広げる）で dist が増える → 表示幅 newW が小さくなり拡大
      const newW = clamp(pinchState.startView.w * (pinchState.startDist / dist), MIN_VIEW_WIDTH, MAX_VIEW_WIDTH);
      const scale = newW / pinchState.startView.w;
      const newH = pinchState.startView.h * scale;
      // ピンチ開始時に2本指の中心にあった世界座標（anchorX/anchorY）を
      // 現在の2本指の中心（midX/midY）の下に保つ。
      // これにより「指の中心を軸にした拡大縮小」と「2本指のまま動かすパン」の両方が正しく動く。
      const pxPerUnitNew = pinchState.pxPerUnit / scale;
      view = {
        x: pinchState.anchorX - (midX - pinchState.baseOffsetX) / pxPerUnitNew,
        y: pinchState.anchorY - (midY - pinchState.baseOffsetY) / pxPerUnitNew,
        w: newW,
        h: newH
      };
      clampViewCenter();
      applyViewBox();
    }

    svg.addEventListener("pointerdown", (ev) => {
      if (ev.pointerType === "mouse" && ev.button !== 0) return;
      // マウス操作開始時は残留したタッチポインタ情報を破棄（SVG外で離した場合等の保険）
      if (ev.pointerType === "mouse") activePointers.clear();
      activePointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
      if (activePointers.size >= 2) {
        startPinch();
        return;
      }
      if (pinchState) return;
      dragState = {
        pointerId: ev.pointerId,
        startX: ev.clientX,
        startY: ev.clientY,
        lastX: ev.clientX,
        lastY: ev.clientY,
        moved: false,
        captured: false
      };
      // クリック先を奪わないよう、ポインタキャプチャはドラッグ開始（3px 超）まで遅らせる
    });

    svg.addEventListener("pointermove", (ev) => {
      const pos = activePointers.get(ev.pointerId);
      if (pos) {
        pos.x = ev.clientX;
        pos.y = ev.clientY;
      }
      if (pinchState) {
        if (pinchState.pointerIds.includes(ev.pointerId)) {
          ev.preventDefault();
          updatePinch();
        }
        return;
      }
      if (!dragState || dragState.pointerId !== ev.pointerId) return;
      const dx = ev.clientX - dragState.lastX;
      const dy = ev.clientY - dragState.lastY;
      dragState.lastX = ev.clientX;
      dragState.lastY = ev.clientY;
      if (!dragState.moved && Math.hypot(ev.clientX - dragState.startX, ev.clientY - dragState.startY) > 3) {
        dragState.moved = true;
        svg.classList.add("dragging");
        try {
          svg.setPointerCapture(ev.pointerId);
          dragState.captured = true;
        } catch (_) {
          // 合成イベントなどでポインタキャプチャできない場合は無視
        }
      }
      if (!dragState.moved) return;
      const ctm = svg.getScreenCTM();
      if (!ctm || !ctm.a || !ctm.d) return;
      view.x -= dx / ctm.a;
      view.y -= dy / ctm.d;
      clampViewCenter();
      applyViewBox();
    });

    const finishPointer = (ev) => {
      const pid = ev && ev.pointerId !== undefined ? ev.pointerId : null;
      if (pid !== null) activePointers.delete(pid);
      if (pinchState) {
        if (pid === null || pinchState.pointerIds.includes(pid)) {
          const ids = pinchState.pointerIds.slice();
          pinchState = null;
          for (const id of ids) {
            try {
              if (svg.hasPointerCapture && svg.hasPointerCapture(id)) svg.releasePointerCapture(id);
            } catch (_) {
              // キャプチャ解除できない場合は無視
            }
          }
          dragState = null;
          svg.classList.remove("dragging");
          suppressClick = true;
          window.setTimeout(() => {
            suppressClick = false;
          }, 0);
        }
        return;
      }
      if (!dragState || dragState.pointerId !== ev.pointerId) return;
      const moved = dragState.moved;
      const captured = dragState.captured;
      dragState = null;
      svg.classList.remove("dragging");
      try {
        if (captured && svg.hasPointerCapture && svg.hasPointerCapture(ev.pointerId)) {
          svg.releasePointerCapture(ev.pointerId);
        }
      } catch (_) {
        // キャプチャ解除できない場合は無視
      }
      if (moved) {
        suppressClick = true;
        window.setTimeout(() => {
          suppressClick = false;
        }, 0);
      }
    };
    svg.addEventListener("pointerup", finishPointer);
    svg.addEventListener("pointercancel", finishPointer);
    // 古いSafari等の Gesture Events によるページピンチを地図上で抑止（地図のピンチズームは Pointer Events で処理）
    svg.addEventListener("gesturestart", (ev) => ev.preventDefault());
    svg.addEventListener("gesturechange", (ev) => ev.preventDefault());

    svg.addEventListener(
      "click",
      (ev) => {
        if (suppressClick) {
          suppressClick = false;
          ev.stopPropagation();
          ev.preventDefault();
          return;
        }
        if (ev.target === svg || (ev.target.classList && ev.target.classList.contains("outer-base"))) {
          clearSelection();
        }
      },
      true
    );

    svg.addEventListener("dblclick", (ev) => {
      ev.preventDefault();
      zoomAt(clientToSvgPoint(ev.clientX, ev.clientY), 0.62);
    });

    document.getElementById("zoom-in").addEventListener("click", () => zoomAtCenter(0.7));
    document.getElementById("zoom-out").addEventListener("click", () => zoomAtCenter(1 / 0.7));
    document.getElementById("zoom-reset").addEventListener("click", () => {
      resetView();
      clearSelection();
    });

    window.addEventListener("resize", () => {
      updateScaleBar();
      updateMarkerScaleAndVisibility();
    });
    if ("ResizeObserver" in window) {
      new ResizeObserver(() => {
        updateScaleBar();
        updateMarkerScaleAndVisibility();
      }).observe(document.getElementById("stage"));
    }
  }

  // ---------- selection & info cards ----------

  function resetInfoDefault() {
    const p = htmlEl(
      "p",
      "info-default",
      "坊・区域・施設マーカー・主要街路・水系・北里（三曲）の曲や人物をクリックすると、『長安志』または『北里志』の原文・校注・確度を表示します。『寺塔記』『両京新記』の出典は対応する既存施設カード（82施設）に、『類編長安志』（元代の増補）の出典は既存施設72施設・坊75坊のカードに、『唐兩京城坊考』（清・徐松／張穆校補／程鴻詔校補記の清代の考証書）の出典は既存施設486施設・坊106坊のカードに出典節として表示し、新規マーカーは置きません。ドラッグで移動、ホイールで拡大・縮小できます。スマートフォン等のタッチ操作では、2本指のピンチアウトで拡大、ピンチインで縮小、ドラッグで移動できます。施設マーカーは拡大に応じて間引きますが、外郭城門10門は門名ラベル付きで常時表示します。街路は採用幅の帯、水系は推定経路の破線で描画します。北里（三曲）は『北里志』由来の別レイヤーで、右下の操作バーで表示を切り替えられます。凡例・マーカーは右下の「凡例・マーカー ▾」ボタンで開閉できます（初期状態は折りたたみ）。"
    );
    info.replaceChildren(p);
  }

  function clearSelectedClasses() {
    for (const node of svg.querySelectorAll(".selected")) node.classList.remove("selected");
  }

  function select(type, id) {
    // 凡例パネルを開いたまま検索結果などから項目を選んだときは、地図と情報カードが見えるよう凡例を閉じる
    const legendPanel = document.getElementById("legend");
    if (legendPanel && !legendPanel.classList.contains("is-collapsed")) setLegendOpen(false);
    clearSelectedClasses();
    selected = { type, id };
    if (type === "fang") {
      const rect = svg.querySelector(`.fang[data-fang-id="${id}"]`);
      if (rect) rect.classList.add("selected");
      const label = labelNodes.get(id);
      if (label) label.classList.add("selected");
    } else if (type === "area") {
      const node = svg.querySelector(`.area[data-area-id="${id}"]`);
      if (node) node.classList.add("selected");
    } else if (type === "place") {
      const entry = markerNodes.get(id);
      if (entry) entry.g.classList.add("selected");
    } else if (type === "street") {
      const entry = streetNodes.get(id);
      if (entry) entry.classList.add("selected");
    } else if (type === "water") {
      const entry = waterNodes.get(id);
      if (entry) entry.classList.add("selected");
    } else if (type === "beili-person") {
      const entry = beiliMarkerNodes.get(id);
      if (entry) entry.g.classList.add("selected");
    } else if (type === "beili-zone") {
      const entry = beiliZoneNodes.get(id);
      if (entry) entry.classList.add("selected");
    }
    updateMarkerScaleAndVisibility();
  }

  function clearSelection() {
    clearSelectedClasses();
    selected = { type: null, id: null };
    updateMarkerScaleAndVisibility();
    resetInfoDefault();
  }

  function addInfoRow(dl, term, value, ddClass = null) {
    dl.append(htmlEl("dt", null, term), htmlEl("dd", ddClass, value));
  }

  function addInfoRowNode(dl, term, node, ddClass = null) {
    const dd = htmlEl("dd", ddClass);
    dd.append(node);
    dl.append(htmlEl("dt", null, term), dd);
  }

  function facilityListFor(places, anchorLabelText) {
    const section = htmlEl("section", "facility-section");
    section.append(htmlEl("h3", "facility-heading", `施設（${places.length}件）`));
    if (!places.length) {
      section.append(htmlEl("p", "facility-empty", "この区域・坊に抽出された施設はありません。"));
      return section;
    }
    const list = htmlEl("div", "facility-list");
    for (const p of places) {
      const btn = htmlEl("button", "facility-item");
      btn.type = "button";
      btn.title = `${p.name}（${p.kind}・確度: ${p.confidence}）`;
      btn.append(kindChip(p.kind, "chip-list"));
      btn.append(htmlEl("span", "fac-name", p.name));
      const meta = p.fang_id
        ? `${p.confidence}${p.pos_in_fang && p.pos_in_fang !== "記載なし" ? "・" + p.pos_in_fang : ""}`
        : `${p.confidence}${p.pos_in_area && p.pos_in_area !== "記載なし" ? "・" + p.pos_in_area : ""}`;
      btn.append(htmlEl("span", "fac-meta", meta));
      btn.addEventListener("click", () => {
        focusOnPlace(p);
        showPlaceInfo(p, { focus: false });
      });
      list.append(btn);
    }
    section.append(list);
    return section;
  }

  function showFangInfo(f) {
    select("fang", f.id);
    const frag = document.createDocumentFragment();
    frag.append(
      htmlEl("p", "info-title", f.name),
      htmlEl("p", "info-subtitle", `${positionLabel(f)} ／ ${f.id}`),
      htmlEl("span", `info-badge conf-${confClass(f.confidence)}`, `確度: ${f.confidence}`)
    );
    const dl = document.createElement("dl");
    addInfoRow(dl, "配置", positionLabel(f));
    if (f.alias && f.alias.length) addInfoRow(dl, "別名", f.alias.join("・"));
    addInfoRow(dl, "巻・行", `巻${f.vol}${f.line ? `・line ${f.line}` : "（原文に見出しなし）"}`);
    addInfoRow(dl, "原文見出し", f.source_text, "source-text");
    if (f.note) addInfoRow(dl, "校注", f.note);
    addInfoRow(dl, "根拠", f.basis);
    addInfoRowNode(dl, "和訳", translationLink(f.vol));
    frag.append(dl);
    // Issue #8: 坊カードへの『類編長安志』出典（対応76坊）。施設一覧の前に出典節を表示する。
    const rbFang = ruibianByFang.get(f.id);
    if (rbFang) frag.append(ruibianSourceSection(rbFang));
    // Issue #9: 坊カードへの『唐兩京城坊考』出典（対応101坊・推定同定5坊）。類編の後に表示する。
    const tlFang = tangliangjingByFang.get(f.id);
    if (tlFang) frag.append(tangliangSourceSection(tlFang));
    frag.append(facilityListFor(placesByFang.get(f.id) || [], f.name));
    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  function areaSizeLabel(a) {
    if (a.rect) {
      return `東西 ${fmt(a.rect.w)}m × 南北 ${fmt(a.rect.h)}m（x=${fmt(a.rect.x)}, y=${fmt(a.rect.y)}）`;
    }
    if (a.bbox) {
      return `polygon・bbox 東西 ${fmt(a.bbox.w)}m × 南北 ${fmt(a.bbox.h)}m（模式図）`;
    }
    return "polygon";
  }

  function showAreaInfo(a) {
    select("area", a.id);
    const frag = document.createDocumentFragment();
    frag.append(
      htmlEl("p", "info-title", a.name),
      htmlEl("p", "info-subtitle", `${a.kind} ／ ${a.id}`),
      htmlEl("span", `info-badge conf-${confClass(a.confidence)}`, `確度: ${a.confidence}`)
    );
    const dl = document.createElement("dl");
    addInfoRow(dl, "原文", a.source_text, "source-text");
    addInfoRow(dl, "採用寸法", areaSizeLabel(a));
    addInfoRow(dl, "巻", `巻${a.vol}`);
    addInfoRow(dl, "根拠", a.basis);
    if (a.note) addInfoRow(dl, "校注", a.note);
    addInfoRowNode(dl, "和訳", translationLink(a.vol));
    frag.append(dl);
    const areaPlaces = placesByArea.get(a.id) || [];
    if (areaPlaces.length) frag.append(facilityListFor(areaPlaces, a.name));
    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  function showPlaceInfo(p, opts = {}) {
    if (opts.focus) focusOnPlace(p);
    select("place", p.id);
    const frag = document.createDocumentFragment();
    frag.append(
      htmlEl("p", "info-title", p.name),
      htmlEl("p", "info-subtitle", `${p.kind} ／ ${p.id}`),
      htmlEl("span", `info-badge conf-${confClass(p.confidence)}`, `確度: ${p.confidence}`)
    );

    // 戻るリンク（坊カード・区域カードへ）
    const back = htmlEl("button", "back-link");
    back.type = "button";
    if (p.fang_id && fangById.has(p.fang_id)) {
      const f = fangById.get(p.fang_id);
      back.textContent = `← 坊「${f.name}」へ`;
      back.addEventListener("click", () => showFangInfo(f));
    } else if (p.area && areaById.has(p.area)) {
      const a = areaById.get(p.area);
      back.textContent = `← 区域「${a.name}」へ`;
      back.addEventListener("click", () => showAreaInfo(a));
    }
    if (back.textContent) frag.append(back);

    const dl = document.createElement("dl");
    addInfoRow(dl, "種別", p.kind);
    addInfoRow(dl, "配置", placePositionText(p));
    addInfoRow(dl, "相対位置", `rx=${fmt(p.rx * 100)}%・ry=${fmt(p.ry * 100)}%（0=西/北端、1=東/南端）`);
    addInfoRow(dl, "巻・行", `巻${p.vol}・line ${p.line}`);
    addInfoRow(dl, "原文句", p.source_text, "source-text");
    if (p.note) addInfoRow(dl, "校注", p.note);
    addInfoRow(dl, "根拠", p.basis);
    if (p.fang_id && p.pos_in_fang === "記載なし") {
      addInfoRow(dl, "注意", "原文に位置表現がないため、坊中心付近に仮配置した推定位置です（確度: 低）。");
    } else if (p.area && p.pos_in_area === "記載なし") {
      addInfoRow(dl, "注意", "原文に位置表現がないため、区域内に仮配置した推定位置です（確度: 低）。");
    }
    addInfoRowNode(dl, "和訳", translationLink(p.vol));
    frag.append(dl);

    // Issue #6: 『北里志』の関連地点（例: 菩提寺＝保唐寺）。既存カードに出典のみ追加し、重複マーカーは置かない。
    const beiliCites = beiliPlaceCitationsByPlace.get(p.id);
    if (beiliCites) {
      const sec = htmlEl("section", "beili-section beili-place-citations");
      sec.append(beiliSourceTag());
      sec.append(htmlEl("h3", "beili-section-heading", `『北里志』の関連地点: ${beiliCites.beili_name}`));
      sec.append(htmlEl("p", "beili-relation", beiliCites.relation));
      const cites = htmlEl("div", "beili-citations");
      for (const c of beiliCites.citations) cites.append(beiliCitationNode(c));
      sec.append(cites);
      frag.append(sec);
    }

    // Issue #7: 『寺塔記』『両京新記』の出典。既存施設カードに「原文・巻行・確度」の後に出典節を追加し、新規マーカーは置かない。
    const extCites = externalSourcesByPlace.get(p.id);
    if (extCites && extCites.length) {
      for (const pc of extCites) frag.append(extSourceSection(pc));
    }
    // Issue #8: 『類編長安志』の出典（元代の増補・二次編纂）。既存施設カードに出典節を追加し、新規マーカーは置かない。
    const rb = ruibianByPlace.get(p.id);
    if (rb) frag.append(ruibianSourceSection(rb));
    // Issue #9: 『唐兩京城坊考』の出典（清代の考証書・二次編纂）。既存施設カードに出典節を追加し、新規マーカーは置かない。
    const tl = tangliangjingByPlace.get(p.id);
    if (tl) frag.append(tangliangSourceSection(tl));
    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  function showStreetInfo(s) {
    select("street", s.id);
    const frag = document.createDocumentFragment();
    frag.append(
      htmlEl("p", "info-title", s.name),
      htmlEl("p", "info-subtitle", `${s.road_class} ／ ${s.id}`),
      htmlEl("span", `info-badge conf-${confClass(s.confidence)}`, `確度: ${s.confidence}`)
    );
    const dl = document.createElement("dl");
    addInfoRow(dl, "区間", `${s.from} → ${s.to}`);
    let widthText = `${fmt(s.width_m)}m（採用幅）`;
    if (s.source_width_steps && s.source_width_m) {
      widthText += `／原文 ${s.source_width_steps}歩＝${fmt(s.source_width_m)}m（1歩=1.47m換算）`;
    }
    addInfoRow(dl, "幅", widthText);
    addInfoRow(dl, "幅の根拠", s.width_basis);
    addInfoRow(dl, "巻・行", `巻${s.vol}・line ${s.line}`);
    addInfoRow(dl, "原文句", s.source_text, "source-text");
    const add = additionalSourcesText(s);
    if (add) addInfoRow(dl, "関連原文", add, "source-text");
    addInfoRow(dl, "根拠", s.basis);
    if (s.note) addInfoRow(dl, "校注", s.note);
    addInfoRow(dl, "描画", "格子の街路帯に合わせた採用幅の帯（中心線＋幅）。幅は実測値ではなく採用値です。");
    addInfoRowNode(dl, "和訳", translationLink(s.vol));
    frag.append(dl);
    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  function showWaterInfo(w) {
    select("water", w.id);
    const frag = document.createDocumentFragment();
    const sub = `${w.alias ? "別名 " + w.alias + " ／ " : ""}推定経路（破線） ／ ${w.id}`;
    frag.append(
      htmlEl("p", "info-title", w.name),
      htmlEl("p", "info-subtitle", sub),
      htmlEl("span", `info-badge conf-${confClass(w.confidence)}`, `確度: ${w.confidence}`)
    );
    const dl = document.createElement("dl");
    addInfoRow(dl, "描画", "模式線（推定経路・破線）。原典に数値座標はありません。");
    addInfoRow(dl, "経路", w.route_note);
    addInfoRow(dl, "巻・行", `巻${w.vol}・line ${w.line}`);
    addInfoRow(dl, "原文句", w.source_text, "source-text");
    const add = additionalSourcesText(w);
    if (add) addInfoRow(dl, "関連原文", add, "source-text");
    addInfoRow(dl, "根拠", w.basis);
    if (w.note) addInfoRow(dl, "校注", w.note);
    addInfoRowNode(dl, "和訳", translationLink(w.vol));
    frag.append(dl);
    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  function showUnplacedInfo(u) {
    clearSelectedClasses();
    selected = { type: "unplaced", id: u.id };
    updateMarkerScaleAndVisibility();
    const frag = document.createDocumentFragment();
    frag.append(
      htmlEl("p", "info-title", u.name),
      htmlEl("p", "info-subtitle", `${u.kind} ／ ${u.id}`),
      htmlEl("span", "info-badge conf-unplaced", "未配置")
    );
    const dl = document.createElement("dl");
    addInfoRow(dl, "状態", u.status || "未配置");
    addInfoRow(dl, "種別", u.kind);
    if (u.fang_hint) addInfoRow(dl, "坊名の手がかり", u.fang_hint);
    addInfoRow(dl, "巻・行", `巻${u.vol}・line ${u.line}`);
    addInfoRow(dl, "原文句", u.source_text, "source-text");
    if (u.note) addInfoRow(dl, "校注", u.note);
    addInfoRow(dl, "根拠", u.basis);
    addInfoRow(dl, "確度", `確度: ${u.confidence}（配置を確定できないため地図には置かない）`);
    addInfoRowNode(dl, "和訳", translationLink(u.vol));
    frag.append(dl);
    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  // ---------- 北里（三曲）情報カード（Issue #6・『北里志』由来） ----------

  function beiliBackLink(text, handler) {
    const back = htmlEl("button", "back-link", text);
    back.type = "button";
    back.addEventListener("click", handler);
    return back;
  }

  function showBeiliPersonInfo(p, opts = {}) {
    if (opts.focus) focusOnBeiliPerson(p);
    select("beili-person", p.id);
    const frag = document.createDocumentFragment();
    const roleText = p.role_short === p.role ? p.role : `${p.role}（${p.role_short}）`;
    frag.append(
      htmlEl("p", "info-title beili-title", p.name),
      htmlEl("p", "info-subtitle", `${roleText} ／ ${p.zone_name} ／ ${p.id}`),
      htmlEl("span", `info-badge conf-${confClass(p.confidence)}`, `確度: ${p.confidence}`),
      beiliSourceTag()
    );
    frag.append(beiliBackLink("← 北里（三曲）レイヤーへ", () => showBeiliLayerInfo()));

    const dl = document.createElement("dl");
    addInfoRow(dl, "役割", roleText);
    if (p.alias) addInfoRow(dl, "字号・別称", p.alias);
    addInfoRow(
      dl,
      "三曲",
      p.zone_id
        ? `${p.zone_name}（曲名の記載あり・確度 ${p.confidence}）`
        : `${p.zone_name}（曲名を特定できないため確度 低。三曲帯の外の模式枠内に配置）`
    );
    addInfoRow(dl, "配置（模式）", `平康坊内 rx=${fmt(p.rx * 100)}%・ry=${fmt(p.ry * 100)}%（原典に座標なし・推定）`);
    addInfoRow(dl, "根拠", p.basis);
    frag.append(dl);

    const bioSec = htmlEl("section", "beili-section");
    bioSec.append(htmlEl("h3", "beili-section-heading", "人物概説"));
    bioSec.append(htmlEl("p", "beili-bio", p.bio));
    frag.append(bioSec);

    frag.append(beiliCitationsBlock("『北里志』人物記載（原文句・和訳）", [p.anchor]));

    const epSec = htmlEl("section", "beili-section beili-episodes");
    epSec.append(htmlEl("h3", "beili-section-heading", `エピソード（${p.episodes.length}件）`));
    for (const ep of p.episodes) {
      const card = htmlEl("article", "beili-episode");
      card.append(htmlEl("h4", "beili-episode-title", ep.title));
      card.append(htmlEl("p", "beili-episode-summary", ep.summary));
      card.append(beiliCitationNode(ep.anchor));
      epSec.append(card);
    }
    frag.append(epSec);

    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  function beiliPersonListButtons(persons) {
    const list = htmlEl("div", "beili-person-list");
    for (const p of persons) {
      const meta = beiliRoleMeta(p);
      const btn = htmlEl("button", "beili-person-item");
      btn.type = "button";
      btn.title = `${p.name}（${p.role}・${p.zone_name}・確度: ${p.confidence}）`;
      const chip = htmlEl("span", "beili-dot-chip", beiliGlyph(p));
      chip.style.background = meta.color;
      btn.append(chip);
      btn.append(htmlEl("span", "bp-name", p.name));
      btn.append(htmlEl("span", "bp-meta", `${p.role_short}・確度 ${p.confidence}`));
      btn.addEventListener("click", () => {
        setBeiliLayerVisible(true);
        focusOnBeiliPerson(p);
        showBeiliPersonInfo(p, { focus: false });
      });
      list.append(btn);
    }
    return list;
  }

  function showBeiliZoneInfo(z, opts = {}) {
    if (opts.focus) focusOnBeiliZone(z);
    select("beili-zone", z.id);
    const frag = document.createDocumentFragment();
    frag.append(
      htmlEl("p", "info-title", `${z.name}（${z.grade}）`),
      htmlEl("p", "info-subtitle", `北里（三曲）模式区画 ／ ${z.id}`),
      htmlEl("span", `info-badge conf-${confClass(z.confidence)}`, `確度: ${z.confidence}（模式推定）`),
      beiliSourceTag()
    );
    const r = beiliFangRect();
    if (r) {
      const f = fangById.get(beiliData.layer.fang_id);
      if (f) frag.append(beiliBackLink(`← 坊「${f.name}」へ`, () => showFangInfo(f)));
    }
    frag.append(beiliBackLink("← 北里（三曲）レイヤーへ", () => showBeiliLayerInfo()));

    const dl = document.createElement("dl");
    addInfoRow(dl, "格", z.grade_label);
    addInfoRow(dl, "性格", "三曲の模式帯（原典に位置・範囲の記載なし。順序と「循牆」の語からの推定）");
    addInfoRow(dl, "確度", `${z.confidence}（南曲・中曲＝中、北曲＝低）`);
    addInfoRow(dl, "根拠", z.basis);
    if (z.note) addInfoRow(dl, "校注", z.note);
    frag.append(dl);

    frag.append(beiliCitationsBlock("『北里志』該当原文句（原文句・和訳）", z.citations));

    const persons = beiliData.persons.filter((p) => p.zone_id === z.id);
    const sec = htmlEl("section", "beili-section beili-persons-in-zone");
    sec.append(htmlEl("h3", "beili-section-heading", `この曲に配置した人物（${persons.length}名）`));
    if (persons.length) {
      sec.append(beiliPersonListButtons(persons));
    } else {
      sec.append(htmlEl("p", "beili-empty", "この曲に曲名の記載がある人物は収録されていない。中曲を曲名まで特定できる人物は原文になく、曲名記載なし・前曲・客の人物は確度 低として三曲帯の外（模式枠内）に置いている（人物カード参照）。"));
    }
    frag.append(sec);

    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  function showBeiliLayerInfo() {
    clearSelectedClasses();
    selected = { type: "beili-layer", id: "beili" };
    if (!beiliData) {
      resetInfoDefault();
      return;
    }
    const layer = beiliData.layer;
    const c = beiliData.counts;
    const frag = document.createDocumentFragment();
    frag.append(
      htmlEl("p", "info-title beili-title", "北里（三曲）"),
      htmlEl("p", "info-subtitle", `『北里志』由来（別レイヤー） ／ ${layer.fang_name}（${layer.fang_id}）`),
      htmlEl("span", "info-badge conf-mid", `確度: ${layer.confidence_range}（模式推定）`),
      beiliSourceTag()
    );

    const dl = document.createElement("dl");
    addInfoRow(dl, "出典", "唐・孫棨『北里志』（原典テキストは北里志プロジェクトの和訳・行対応表を参照）");
    addInfoRow(dl, "対象坊", `${layer.fang_name}（${layer.fang_id}）`);
    addInfoRow(dl, "範囲", `坊内の北東部に模式枠を置く（rx=${fmt(beiliData.frame.rx * 100)}%〜${fmt((beiliData.frame.rx + beiliData.frame.rw) * 100)}%、ry=${fmt(beiliData.frame.ry * 100)}%〜${fmt((beiliData.frame.ry + beiliData.frame.rh) * 100)}%・原典に範囲の記載なし）`);
    addInfoRow(dl, "収録内訳", `三曲 ${c.zones}区画（確度 中${c.zones_by_confidence.中}・低${c.zones_by_confidence.低}）／人物 ${c.persons}名（妓女${c.by_role.妓女}・假母${c.by_role.假母}・客・官人・文人${c.by_role["客・官人・文人"]}）／エピソード ${c.episodes}件`);
    addInfoRow(dl, "人物の確度", `中${c.by_confidence.中}（南曲${c.by_zone["beili-nanqu"]}・北曲${c.by_zone["beili-beiqu"]}）・低${c.by_confidence.低}（曲名記載なし・前曲・客・中曲該当なし）`);
    addInfoRow(dl, "既存施設", `『北里志』の保唐寺は『長安志』の菩提寺（place-0242）と同一施設として既存カードに出典を追加（${c.place_citations}件）。重複マーカーは置かない。`);
    addInfoRow(dl, "根拠", layer.basis);
    if (layer.note) addInfoRow(dl, "校注", layer.note);
    frag.append(dl);

    frag.append(beiliCitationsBlock("レイヤーの出典（『北里志』原文句・和訳）", layer.citations));

    const zSec = htmlEl("section", "beili-section beili-zone-list-section");
    zSec.append(htmlEl("h3", "beili-section-heading", "三曲（模式区画・確度 中〜低）"));
    const zList = htmlEl("div", "beili-zone-list");
    for (const z of beiliData.zones) {
      const count = c.by_zone[z.id] || 0;
      const btn = htmlEl("button", "beili-zone-item");
      btn.type = "button";
      btn.title = `${z.name}（${z.grade}・確度: ${z.confidence}）`;
      const chip = htmlEl("span", "beili-zone-chip");
      chip.style.background = z.fill;
      btn.append(chip);
      btn.append(htmlEl("span", "bz-name", `${z.name}（${z.grade}・推定）`));
      btn.append(htmlEl("span", "bz-meta", `人物${count}名・確度${z.confidence}`));
      btn.addEventListener("click", () => {
        setBeiliLayerVisible(true);
        focusOnBeiliZone(z);
        showBeiliZoneInfo(z, { focus: false });
      });
      zList.append(btn);
    }
    zSec.append(zList);
    zSec.append(htmlEl("p", "beili-empty", "人物カードには『北里志』の章・行、原文句、和訳ページの行アンカー（#L###）へのリンク、エピソード一覧を表示する。三曲の区画・人物配置はすべて模式推定であり、確定した位置ではない。"));
    frag.append(zSec);

    info.replaceChildren(frag);
    info.scrollTop = 0;
  }

  // ---------- search (T2-4) ----------

  function buildSearchIndex() {
    searchIndex = [];
    const rbHayOf = (rb) => (rb ? [rb.entry_name, rb.relation, rb.note || "", ...rb.citations.map((c) => c.source_text)].join(" ") : "");
    const tlHayOf = (tl) => (tl ? [tl.entry_name, tl.relation, tl.note || "", ...tl.citations.map((c) => c.source_text)].join(" ") : "");
    for (const f of fangData.fangs) {
      const aliases = f.alias || [];
      const rb = ruibianByFang.get(f.id) || null;
      const tl = tangliangjingByFang.get(f.id) || null;
      const fangExtSources = [];
      if (rb) fangExtSources.push("類編長安志");
      if (tl) fangExtSources.push("唐兩京城坊考");
      searchIndex.push({
        type: "fang",
        ref: f,
        label: f.name,
        sub: `${positionLabel(f)}${aliases.length ? "／別名: " + aliases.join("・") : ""}${fangExtSources.length ? fangExtSources.map((s) => `・『${s}』出典`).join("") : ""}`,
        primary: normalizeSearchText(f.name),
        hay: normalizeSearchText([f.name, ...aliases, f.id, rbHayOf(rb), tlHayOf(tl)].join(" ")),
        extSources: fangExtSources,
        order: searchIndex.length
      });
    }
    for (const p of placesData.places) {
      const beiliCites = beiliPlaceCitationsByPlace.get(p.id);
      const extCites = externalSourcesByPlace.get(p.id) || [];
      const extSources = [...new Set(extCites.map((pc) => (EXT_SOURCE_META[pc.source_id] || {}).label || pc.source_name))];
      const extHay = extCites.length
        ? [
            ...extCites.flatMap((pc) => [pc.source_name, pc.entry_name, pc.section, pc.relation, pc.art_desc || "", ...pc.citations.map((c) => c.source_text)])
          ].join(" ")
        : "";
      const beiliHay = beiliCites
        ? [beiliCites.beili_name, beiliCites.relation, ...beiliCites.citations.map((c) => c.source_text)].join(" ")
        : "";
      // Issue #8: 『類編長安志』出典（元代の増補）も検索対象にする
      const rb = ruibianByPlace.get(p.id) || null;
      const rbHay = rbHayOf(rb);
      if (rb) extSources.push("類編長安志");
      // Issue #9: 『唐兩京城坊考』の出典（清代の考証書）も検索対象にする
      const tl = tangliangjingByPlace.get(p.id) || null;
      const tlHay = tlHayOf(tl);
      if (tl) extSources.push("唐兩京城坊考");
      const extSub = extSources.length ? `・『${extSources.join("』『")}』出典` : "";
      searchIndex.push({
        type: "place",
        ref: p,
        label: p.name,
        sub: `${p.kind}・${anchorLabel(p)}・確度: ${p.confidence}${p.fang_id && p.pos_in_fang && p.pos_in_fang !== "記載なし" ? "・" + p.pos_in_fang : ""}${p.area && p.pos_in_area && p.pos_in_area !== "記載なし" ? "・" + p.pos_in_area : ""}${beiliCites ? "・『北里志』" + beiliCites.beili_name : ""}${extSub}`,
        primary: normalizeSearchText(p.name),
        hay: normalizeSearchText([p.name, p.kind, p.note || "", p.id, beiliHay, extHay, rbHay, tlHay].join(" ")),
        extSources,
        order: searchIndex.length
      });
    }
    if (beiliData) {
      for (const p of beiliData.persons) {
        searchIndex.push({
          type: "beili-person",
          ref: p,
          label: p.name,
          sub: `『北里志』人物・${p.role}${p.alias ? "（" + p.alias + "）" : ""}・${p.zone_name}・確度: ${p.confidence}`,
          primary: normalizeSearchText(p.name),
          hay: normalizeSearchText([
            p.name, p.alias, p.role, p.role_short, p.zone_name, p.id, p.bio, p.anchor.source_text,
            "北里 三曲 北里志 平康坊 妓女 假母 客 官人 文人",
            ...p.episodes.map((e) => `${e.title} ${e.summary} ${e.anchor.source_text}`)
          ].join(" ")),
          order: searchIndex.length
        });
      }
      for (const z of beiliData.zones) {
        searchIndex.push({
          type: "beili-zone",
          ref: z,
          label: `北里 ${z.name}（${z.grade}・推定）`,
          sub: `『北里志』三曲模式区画・確度: ${z.confidence}・人物${beiliData.counts.by_zone[z.id] || 0}名`,
          primary: normalizeSearchText(`北里 ${z.name}`),
          hay: normalizeSearchText([z.name, z.grade, z.grade_label, z.id, z.basis, z.note, "北里 三曲 北里志 平康坊 曲 模式区画"].join(" ")),
          order: searchIndex.length
        });
      }
    }
    for (const u of placesData.unplaced_entries || []) {
      searchIndex.push({
        type: "unplaced",
        ref: u,
        label: u.name,
        sub: `${u.kind}・${u.status || "未配置"}${u.fang_hint ? "・" + u.fang_hint : ""}`,
        primary: normalizeSearchText(u.name),
        hay: normalizeSearchText([u.name, u.kind, u.fang_hint || "", u.status || "", u.id].join(" ")),
        order: searchIndex.length
      });
    }
    for (const s of streetsData.streets) {
      searchIndex.push({
        type: "street",
        ref: s,
        label: s.name,
        sub: `${s.road_class}・採用幅 ${fmt(s.width_m)}m・確度: ${s.confidence}`,
        primary: normalizeSearchText(s.name),
        hay: normalizeSearchText([s.name, s.road_class, s.from, s.to, s.id, "街路"].join(" ")),
        order: searchIndex.length
      });
    }
    for (const w of waterData.waterways) {
      searchIndex.push({
        type: "water",
        ref: w,
        label: w.name,
        sub: `${w.alias ? "別名 " + w.alias + "・" : ""}水系（推定経路）・確度: ${w.confidence}`,
        primary: normalizeSearchText(w.name),
        hay: normalizeSearchText([w.name, w.alias || "", "水路 水系 渠 推定経路", w.id].join(" ")),
        order: searchIndex.length
      });
    }
  }

  function runSearch(rawQuery) {
    const norm = normalizeSearchText(rawQuery || "").trim();
    const tokens = norm.split(/\s+/).filter(Boolean);
    if (!tokens.length) return { groups: [], items: [] };
    const flat = tokens.join("");
    const matched = searchIndex.filter((item) => tokens.every((t) => item.hay.includes(t)));
    const score = (item) => {
      if (item.primary === flat || item.primary === norm) return 0;
      if (item.primary.startsWith(flat)) return 1;
      if (item.primary.includes(flat)) return 2;
      return 3;
    };
    matched.sort((a, b) => score(a) - score(b) || a.order - b.order);
    const limits = { fang: 12, place: 24, "beili-person": 40, "beili-zone": 6, street: 6, water: 8, unplaced: 8 };
    const groups = [];
    const items = [];
    for (const [type, title] of [
      ["fang", "坊"],
      ["place", "施設"],
      ["beili-person", "北里（三曲）の人物（『北里志』由来）"],
      ["beili-zone", "北里（三曲）の区画（『北里志』由来）"],
      ["street", "街路"],
      ["water", "水系"],
      ["unplaced", "未配置（四坊別見・失坊名・城外）"]
    ]) {
      const all = matched.filter((item) => item.type === type);
      if (!all.length) continue;
      const shown = all.slice(0, limits[type]);
      const group = { type, title, allCount: all.length, items: [] };
      for (const item of shown) {
        const idx = items.length;
        items.push(item);
        group.items.push({ item, idx });
      }
      groups.push(group);
    }
    return { groups, items };
  }

  function hideSearchResults() {
    searchResults.hidden = true;
    searchResults.replaceChildren();
    currentSearchItems = [];
    searchActive = -1;
  }

  function updateSearchActive() {
    const buttons = searchResults.querySelectorAll(".search-result");
    buttons.forEach((btn, i) => {
      const isActive = i === searchActive;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", isActive ? "true" : "false");
      if (isActive && btn.scrollIntoView) btn.scrollIntoView({ block: "nearest" });
    });
  }

  function chooseSearchItem(item) {
    if (!item) return;
    searchInput.value = item.label;
    hideSearchResults();
    if (item.type === "fang") {
      focusOnFang(item.ref);
      showFangInfo(item.ref);
    } else if (item.type === "place") {
      focusOnPlace(item.ref);
      showPlaceInfo(item.ref, { focus: false });
    } else if (item.type === "beili-person") {
      setBeiliLayerVisible(true);
      focusOnBeiliPerson(item.ref);
      showBeiliPersonInfo(item.ref, { focus: false });
    } else if (item.type === "beili-zone") {
      setBeiliLayerVisible(true);
      focusOnBeiliZone(item.ref);
      showBeiliZoneInfo(item.ref, { focus: false });
    } else if (item.type === "street") {
      focusOnLine(item.ref.points);
      showStreetInfo(item.ref);
    } else if (item.type === "water") {
      focusOnLine(item.ref.points);
      showWaterInfo(item.ref);
    } else if (item.type === "unplaced") {
      showUnplacedInfo(item.ref);
    }
  }

  function renderSearchResults() {
    const raw = searchInput.value;
    if (!normalizeSearchText(raw).trim()) {
      hideSearchResults();
      return;
    }
    const { groups, items } = runSearch(raw);
    currentSearchItems = items;
    searchActive = -1;
    searchResults.replaceChildren();
    if (!items.length) {
      searchResults.append(htmlEl("p", "search-empty", "該当する坊・施設・北里（三曲）の人物・街路・水系はありません。新字体・異体字（観/觀、徳/德、逺/遠 など）も吸収して検索します。『寺塔記』『両京新記』『類編長安志』の出典は施設名・坊名・原文句からも検索できます。"));
      searchResults.hidden = false;
      return;
    }
    let resultIndex = 0;
    for (const group of groups) {
      const head = htmlEl("div", "search-group-label", `${group.title}（${group.items.length}${group.allCount > group.items.length ? " / " + group.allCount : ""}件）`);
      searchResults.append(head);
      for (const { item, idx } of group.items) {
        const btn = htmlEl("button", "search-result");
        btn.type = "button";
        btn.setAttribute("role", "option");
        btn.dataset.index = String(idx);
        if (item.type === "place") {
          btn.append(kindChip(item.ref.kind, "chip-search"));
          if (item.extSources && item.extSources.length) {
            for (const s of item.extSources) {
              btn.append(htmlEl("span", "search-ext-tag", `『${s}』出典`));
            }
          }
        } else if (item.type === "fang") {
          btn.append(htmlEl("span", "search-mark mark-fang", "坊"));
          if (item.extSources && item.extSources.length) {
            for (const s of item.extSources) {
              btn.append(htmlEl("span", "search-ext-tag", `『${s}』出典`));
            }
          }
        } else if (item.type === "beili-person") {
          const mark = htmlEl("span", "search-mark mark-beili", beiliGlyph(item.ref));
          mark.style.background = beiliRoleMeta(item.ref).color;
          btn.append(mark);
        } else if (item.type === "beili-zone") {
          btn.append(htmlEl("span", "search-mark mark-beili-zone", "曲"));
        } else {
          const marks = {
            fang: ["mark-fang", "坊"],
            unplaced: ["mark-unplaced", "未"],
            street: ["mark-street", "街"],
            water: ["mark-water", "水"]
          };
          const [cls, ch] = marks[item.type] || ["mark-unplaced", "未"];
          btn.append(htmlEl("span", "search-mark " + cls, ch));
        }
        const text = htmlEl("span", "search-text");
        text.append(htmlEl("span", "search-name", item.label), htmlEl("span", "search-sub", item.sub));
        btn.append(text);
        btn.addEventListener("click", (ev) => {
          ev.preventDefault();
          chooseSearchItem(item);
        });
        searchResults.append(btn);
        resultIndex += 1;
      }
    }
    if (groups.some((g) => g.allCount > g.items.length)) {
      searchResults.append(htmlEl("p", "search-more", "候補が多いため上位のみ表示しています。語を追加して絞り込んでください。"));
    }
    searchResults.hidden = false;
  }

  function setLegendOpen(open) {
    const panel = document.getElementById("legend");
    const btn = document.getElementById("legend-toggle");
    if (!panel) return;
    const isOpen = !!open;
    panel.classList.toggle("is-collapsed", !isOpen);
    if (btn) {
      btn.setAttribute("aria-expanded", isOpen ? "true" : "false");
      btn.textContent = isOpen ? "凡例を閉じる ▴" : "凡例・マーカー ▾";
    }
    updateScaleBar();
  }

  function setupLayerToggles() {
    const apply = () => {
      const gs = svg.querySelector(".layer-streets");
      const gw = svg.querySelector(".layer-water");
      const gb = svg.querySelector(".layer-beili");
      if (gs) gs.style.display = toggleStreets && toggleStreets.checked ? "" : "none";
      if (gw) gw.style.display = toggleWater && toggleWater.checked ? "" : "none";
      if (gb) gb.style.display = toggleBeili && toggleBeili.checked ? "" : "none";
      updateMarkerScaleAndVisibility();
    };
    if (toggleStreets) toggleStreets.addEventListener("change", apply);
    if (toggleWater) toggleWater.addEventListener("change", apply);
    if (toggleBeili) toggleBeili.addEventListener("change", apply);
    const legendPanel = document.getElementById("legend");
    const legendToggleBtn = document.getElementById("legend-toggle");
    if (legendToggleBtn) {
      legendToggleBtn.addEventListener("click", () => {
        setLegendOpen(!!legendPanel && legendPanel.classList.contains("is-collapsed"));
      });
    }
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && legendPanel && !legendPanel.classList.contains("is-collapsed")) {
        setLegendOpen(false);
      }
    });
    if (beiliZoomBtn) {
      beiliZoomBtn.addEventListener("click", () => {
        if (!beiliData) return;
        setLegendOpen(false);
        setBeiliLayerVisible(true);
        focusOnBeili();
        showBeiliLayerInfo();
      });
    }
    apply();
  }

  function setupSearch() {
    if (!searchInput || !searchResults) return;
    searchInput.addEventListener("input", () => {
      if (searchInput.value !== searchInput.dataset.chosen) {
        delete searchInput.dataset.chosen;
      }
      renderSearchResults();
    });
    searchInput.addEventListener("focus", () => {
      if (searchInput.value) renderSearchResults();
    });
    searchInput.addEventListener("keydown", (ev) => {
      if (ev.isComposing) return;
      if (ev.key === "Escape") {
        hideSearchResults();
        return;
      }
      if (!currentSearchItems.length) return;
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        searchActive = (searchActive + 1) % currentSearchItems.length;
        updateSearchActive();
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        searchActive = (searchActive - 1 + currentSearchItems.length) % currentSearchItems.length;
        updateSearchActive();
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        const idx = searchActive >= 0 ? searchActive : 0;
        chooseSearchItem(currentSearchItems[idx]);
      }
    });
    document.addEventListener("click", (ev) => {
      if (!ev.target.closest || !ev.target.closest(".search-wrap")) {
        hideSearchResults();
      }
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && !searchResults.hidden) hideSearchResults();
    });
  }

  // ---------- boot ----------

  async function boot() {
    try {
      // 公開用データは data/ ではなく js/public_data/（scripts/build_public.py が data/ から自動生成）を読む。
      const files = [
        ["fang", "js/public_data/fang.json"],
        ["areas", "js/public_data/areas.json"],
        ["places", "js/public_data/places.json"],
        ["streets", "js/public_data/streets.json"],
        ["water", "js/public_data/water.json"],
        ["beili", "js/public_data/beili.json"],
        ["external", "js/public_data/external_sources.json"],
        ["ruibian", "js/public_data/ruibian.json"],
        ["tangliangjing", "js/public_data/tangliangjing.json"]
      ];
      const responses = await Promise.all(files.map(([, path]) => fetch(path, { cache: "no-cache" })));
      for (let i = 0; i < files.length; i += 1) {
        if (!responses[i].ok) throw new Error(`${files[i][1]} の読み込みに失敗（HTTP ${responses[i].status}）`);
      }
      fangData = await responses[0].json();
      areasData = await responses[1].json();
      placesData = await responses[2].json();
      streetsData = await responses[3].json();
      waterData = await responses[4].json();
      beiliData = await responses[5].json();
      externalSourcesData = await responses[6].json();
      ruibianData = await responses[7].json();
      tangliangjingData = await responses[8].json();

      fangById = new Map(fangData.fangs.map((f) => [f.id, f]));
      areaById = new Map(areasData.areas.map((a) => [a.id, a]));
      placeById = new Map(placesData.places.map((p) => [p.id, p]));
      streetById = new Map(streetsData.streets.map((s) => [s.id, s]));
      waterById = new Map(waterData.waterways.map((w) => [w.id, w]));
      beiliPersonById = new Map(beiliData.persons.map((p) => [p.id, p]));
      beiliZoneById = new Map(beiliData.zones.map((z) => [z.id, z]));
      beiliPlaceCitationsByPlace = new Map(beiliData.place_citations.map((pc) => [pc.place_id, pc]));
      externalSourcesByPlace = new Map();
      for (const pc of externalSourcesData.place_citations) {
        if (!externalSourcesByPlace.has(pc.place_id)) externalSourcesByPlace.set(pc.place_id, []);
        externalSourcesByPlace.get(pc.place_id).push(pc);
      }
      ruibianByPlace = new Map();
      ruibianByFang = new Map();
      for (const it of ruibianData.items) {
        if (it.target_kind === "place") ruibianByPlace.set(it.gis_id, it);
        else if (it.target_kind === "fang") ruibianByFang.set(it.gis_id, it);
      }
      tangliangjingByPlace = new Map();
      tangliangjingByFang = new Map();
      for (const it of tangliangjingData.items) {
        if (it.target_kind === "place") tangliangjingByPlace.set(it.gis_id, it);
        else if (it.target_kind === "fang") tangliangjingByFang.set(it.gis_id, it);
      }
      placesByFang = new Map();
      placesByArea = new Map();
      for (const p of placesData.places) {
        if (p.fang_id) {
          if (!placesByFang.has(p.fang_id)) placesByFang.set(p.fang_id, []);
          placesByFang.get(p.fang_id).push(p);
        }
        if (p.area) {
          if (!placesByArea.has(p.area)) placesByArea.set(p.area, []);
          placesByArea.get(p.area).push(p);
        }
      }

      render();
      computeInitialView();
      setupInteractions();
      setupLayerToggles();
      setupSearch();
      buildSearchIndex();
      renderKindLegend();
      applyViewBox();

      const c = fangData.counts;
      const pc = placesData.counts;
      const sc = streetsData.counts;
      const wc = waterData.counts;
      const bc = beiliData.counts;
      const xc = externalSourcesData.counts;
      const rc = ruibianData.counts;
      const tc = tangliangjingData.counts;
      stats.textContent =
        `坊 ${c.total}（東 ${c.east}・西 ${c.west}）／施設 ${pc.total}（坊内 ${pc.fang_places}・区域 ${pc.area_places}）／未配置 ${pc.unplaced}／街路 ${sc.total}・水系 ${wc.total}／北里 ${bc.zones}区画・人物 ${bc.persons}名・エピソード ${bc.episodes}件／『寺塔記』『両京新記』出典 ${xc.places_total}施設／『類編長安志』出典 ${rc.items}件／『唐兩京城坊考』出典 ${tc.items}件`;
      stats.title =
        `『長安志』由来: 施設 ${pc.total}件（坊内 ${pc.fang_places}・区域 ${pc.area_places}、確度 高${pc.by_confidence.高}・中${pc.by_confidence.中}・低${pc.by_confidence.低}）。` +
        `未配置は四坊別見・失坊名・城外の${pc.unplaced}件。区域は外郭・宮城・皇城・大明宮・興慶宮・東西市・入苑・曲江・芙蓉園の${areasData.areas.length}区域。` +
        "外郭城門10門（明徳門・啓夏門・安化門・通化門・春明門・延興門・開逺門・金光門・延平門・光化門）は常時表示・門名ラベル付き。" +
        `主要街路は${sc.total}本（確度 高${sc.by_confidence.高}・中${sc.by_confidence.中}・低${sc.by_confidence.低}）、水系は${wc.total}本（すべて推定経路の破線）。` +
        `『北里志』由来（別レイヤー・平康坊）: 三曲${bc.zones}区画（確度 中${bc.zones_by_confidence.中}・低${bc.zones_by_confidence.低}）、主要人物${bc.persons}名（妓女${bc.by_role.妓女}・假母${bc.by_role.假母}・客・官人・文人${bc.by_role["客・官人・文人"]}）、エピソード${bc.episodes}件、既存施設への出典追加${bc.place_citations}件（菩提寺＝保唐寺）。人物確度は中${bc.by_confidence.中}・低${bc.by_confidence.低}。` +
        `『寺塔記』『両京新記』由来（既存施設カードへの出典追加・新規マーカーなし）: ${xc.places_total}施設（『寺塔記』${xc.by_source.sitaji}件・『両京新記』${xc.by_source.ryokyo}件）、原文句${xc.citations}件。` +
        `『類編長安志』由来（元・駱天驤・元代の考訂・増補・二次編纂。既存カードへの出典追加・新規マーカーなし）: ${rc.items}件（施設${rc.by_kind.place}・坊${rc.by_kind.fang}、対応${rc.by_status["対応"]}・推定同定（要確認）${rc.by_status["推定同定（要確認）"]}）、原文句${rc.citations}件。` +
        `『唐兩京城坊考』由来（清・徐松／張穆校補／程鴻詔校補記・清代の考証書。長安・巻一〜四。既存カードへの出典追加・新規マーカーなし）: ${tc.items}件（施設${tc.by_kind.place}・坊${tc.by_kind.fang}、対応${tc.by_status["対応"]}・推定同定（要確認）${tc.by_status["推定同定（要確認）"]}）、原文句${tc.citations}件（徐松原文${tc.by_source_layer["徐松原文"]}・張穆校補${tc.by_source_layer["張穆校補"]}・程鴻詔校補記${tc.by_source_layer["程鴻詔校補記"]}）。`;
      if (extZoomLegend) {
        extZoomLegend.textContent = `出典: 既存カードに表示 — 寺塔記・両京新記 82施設／類編長安志 147件（施設72・坊75）／唐兩京城坊考 592件（施設486・坊106）／新規マーカーなし`;
      }
      loading.hidden = true;
      document.body.dataset.ready = "true";
    } catch (err) {
      console.error(err);
      loading.hidden = false;
      loading.textContent =
        `地図データを読み込めませんでした（${err.message}）。` +
        "HTTP サーバ経由で開くか、js/public_data/ 配下の JSON 配置を確認してください。";
    }
  }

  boot();
})();

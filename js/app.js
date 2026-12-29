/* 唐長安ミクロGIS — Phase 3 + Issue #5 外郭城門 (T2-3/T2-4 + T3-1 街路・水系レイヤー)
 * データは data/areas.json・data/fang.json・data/places.json・data/streets.json・data/water.json を fetch して描画する。
 * 座標は朱雀門を原点とする城内ローカル座標（メートル、x東・y南）をそのまま SVG viewBox に使う。
 * 施設マーカーは坊/区域の矩形と rx/ry から絶対座標を計算し、拡大に応じて間引く。
 * 外郭城門（area-outer・kind=門）は間引き対象外・常時表示とし、門名ラベルを付ける。
 * 街路は採用幅の帯、水系は全線が推定経路のため破線で描画する。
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

  const MIN_VIEW_WIDTH = 260;
  const MAX_VIEW_WIDTH = 24000;
  const PADDING = 430;
  const ZOOM_MID_MAX = 6500;   // これ以下で中確度も表示
  const ZOOM_LOW_MAX = 3200;   // これ以下で低確度も表示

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
  let fangById = new Map();
  let areaById = new Map();
  let placeById = new Map();
  let streetById = new Map();
  let waterById = new Map();
  let placesByFang = new Map();
  let placesByArea = new Map();
  let markerNodes = new Map();
  let streetNodes = new Map();
  let waterNodes = new Map();
  let searchIndex = [];
  let currentSearchItems = [];
  let searchActive = -1;

  let view = { x: 0, y: 0, w: 10000, h: 10000 };
  let initialView = null;
  let viewBounds = null;
  let selected = { type: null, id: null };
  let dragState = null;
  let suppressClick = false;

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

    // 6. 外郭の城壁線（施設より前面、外郭城門はその上）
    const outerWall = svgEl("rect", {
      class: "outer-wall",
      x: outer.rect.x,
      y: outer.rect.y,
      width: outer.rect.w,
      height: outer.rect.h
    });

    svg.append(outerBase, gFangs, gAreas, gStreets, gWater, gAreaLabels, gPlaces, outerWall, gGates);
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
    if (!markerNodes.size) return;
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

    svg.addEventListener("pointerdown", (ev) => {
      if (ev.pointerType === "mouse" && ev.button !== 0) return;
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
      "坊・区域・施設マーカー・主要街路・水系をクリックすると、『長安志』の原文・校注・確度を表示します。ドラッグで移動、ホイールで拡大・縮小できます。施設マーカーは拡大に応じて間引きますが、外郭城門10門は門名ラベル付きで常時表示します。街路は採用幅の帯、水系は推定経路の破線で描画します。"
    );
    info.replaceChildren(p);
  }

  function clearSelectedClasses() {
    for (const node of svg.querySelectorAll(".selected")) node.classList.remove("selected");
  }

  function select(type, id) {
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

  // ---------- search (T2-4) ----------

  function buildSearchIndex() {
    searchIndex = [];
    for (const f of fangData.fangs) {
      const aliases = f.alias || [];
      searchIndex.push({
        type: "fang",
        ref: f,
        label: f.name,
        sub: `${positionLabel(f)}${aliases.length ? "／別名: " + aliases.join("・") : ""}`,
        primary: normalizeSearchText(f.name),
        hay: normalizeSearchText([f.name, ...aliases, f.id].join(" ")),
        order: searchIndex.length
      });
    }
    for (const p of placesData.places) {
      searchIndex.push({
        type: "place",
        ref: p,
        label: p.name,
        sub: `${p.kind}・${anchorLabel(p)}・確度: ${p.confidence}${p.fang_id && p.pos_in_fang && p.pos_in_fang !== "記載なし" ? "・" + p.pos_in_fang : ""}${p.area && p.pos_in_area && p.pos_in_area !== "記載なし" ? "・" + p.pos_in_area : ""}`,
        primary: normalizeSearchText(p.name),
        hay: normalizeSearchText([p.name, p.kind, p.note || "", p.id].join(" ")),
        order: searchIndex.length
      });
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
    const limits = { fang: 12, place: 24, street: 6, water: 8, unplaced: 8 };
    const groups = [];
    const items = [];
    for (const [type, title] of [
      ["fang", "坊"],
      ["place", "施設"],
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
      searchResults.append(htmlEl("p", "search-empty", "該当する坊・施設・街路・水系はありません。新字体・異体字（観/觀、徳/德、逺/遠 など）も吸収して検索します。"));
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

  function setupLayerToggles() {
    const apply = () => {
      const gs = svg.querySelector(".layer-streets");
      const gw = svg.querySelector(".layer-water");
      if (gs) gs.style.display = toggleStreets && toggleStreets.checked ? "" : "none";
      if (gw) gw.style.display = toggleWater && toggleWater.checked ? "" : "none";
    };
    if (toggleStreets) toggleStreets.addEventListener("change", apply);
    if (toggleWater) toggleWater.addEventListener("change", apply);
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
        ["water", "js/public_data/water.json"]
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

      fangById = new Map(fangData.fangs.map((f) => [f.id, f]));
      areaById = new Map(areasData.areas.map((a) => [a.id, a]));
      placeById = new Map(placesData.places.map((p) => [p.id, p]));
      streetById = new Map(streetsData.streets.map((s) => [s.id, s]));
      waterById = new Map(waterData.waterways.map((w) => [w.id, w]));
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
      stats.textContent =
        `坊 ${c.total}（東 ${c.east}・西 ${c.west}）／施設 ${pc.total}（坊内 ${pc.fang_places}・区域 ${pc.area_places}）／未配置 ${pc.unplaced}／街路 ${sc.total}・水系 ${wc.total}`;
      stats.title =
        `施設は T2-1/T2-2 抽出 ${pc.total}件（確度 高${pc.by_confidence.高}・中${pc.by_confidence.中}・低${pc.by_confidence.低}）。` +
        "未配置は四坊別見・失坊名・城外の14件。区域は外郭・宮城・皇城・大明宮・興慶宮・東西市・入苑・曲江・芙蓉園の10区域。" +
        "外郭城門10門（明徳門・啓夏門・安化門・通化門・春明門・延興門・開逺門・金光門・延平門・光化門）は常時表示・門名ラベル付き。" +
        `主要街路は${sc.total}本（確度 高${sc.by_confidence.高}・中${sc.by_confidence.中}・低${sc.by_confidence.低}）、水系は${wc.total}本（すべて推定経路の破線）。`;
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

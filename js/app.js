/* 唐長安ミクロGIS — Phase 1 最小表示 (T1-5)
 * データは data/areas.json と data/fang.json を fetch して描画する。
 * 座標は朱雀門を原点とする城内ローカル座標（メートル、x東・y南）をそのまま SVG viewBox に使う。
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

  const MIN_VIEW_WIDTH = 260;
  const MAX_VIEW_WIDTH = 24000;
  const PADDING = 430;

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

  let fangData = null;
  let areasData = null;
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

  // ---------- rendering ----------

  function render() {
    const fangs = fangData.fangs;
    const areas = areasData.areas;
    const outer = areas.find((a) => a.id === "area-outer");
    if (!outer || !outer.rect) throw new Error("areas.json に外郭（area-outer）の矩形がありません");

    svg.replaceChildren();
    labelNodes.clear();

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

    // 5. 外郭の城壁線（最前面）
    const outerWall = svgEl("rect", {
      class: "outer-wall",
      x: outer.rect.x,
      y: outer.rect.y,
      width: outer.rect.w,
      height: outer.rect.h
    });

    svg.append(outerBase, gFangs, gAreas, gAreaLabels, outerWall);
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

  // ---------- viewBox / pan / zoom ----------

  function applyViewBox() {
    svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);
    updateScaleBar();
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
        moved: false
      };
      try {
        svg.setPointerCapture(ev.pointerId);
      } catch (_) {
        // 合成イベントなどでポインタキャプチャできない場合は無視
      }
      svg.classList.add("dragging");
    });

    svg.addEventListener("pointermove", (ev) => {
      if (!dragState || dragState.pointerId !== ev.pointerId) return;
      const dx = ev.clientX - dragState.lastX;
      const dy = ev.clientY - dragState.lastY;
      dragState.lastX = ev.clientX;
      dragState.lastY = ev.clientY;
      if (Math.hypot(ev.clientX - dragState.startX, ev.clientY - dragState.startY) > 3) {
        dragState.moved = true;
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
      dragState = null;
      svg.classList.remove("dragging");
      try {
        if (svg.hasPointerCapture && svg.hasPointerCapture(ev.pointerId)) {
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

    window.addEventListener("resize", updateScaleBar);
    if ("ResizeObserver" in window) {
      new ResizeObserver(updateScaleBar).observe(document.getElementById("stage"));
    }
  }

  // ---------- selection & info card ----------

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
    }
  }

  function clearSelection() {
    clearSelectedClasses();
    selected = { type: null, id: null };
    const p = htmlEl(
      "p",
      "info-default",
      "坊または区域をクリックすると、『長安志』の原文・校注・確度を表示します。ドラッグで移動、ホイールで拡大・縮小できます。"
    );
    info.replaceChildren(p);
  }

  function addInfoRow(dl, term, value, ddClass = null) {
    dl.append(htmlEl("dt", null, term), htmlEl("dd", ddClass, value));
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
    frag.append(dl);
    info.replaceChildren(frag);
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
    frag.append(dl);
    info.replaceChildren(frag);
  }

  // ---------- boot ----------

  async function boot() {
    try {
      const [fangRes, areasRes] = await Promise.all([
        fetch("data/fang.json", { cache: "no-cache" }),
        fetch("data/areas.json", { cache: "no-cache" })
      ]);
      if (!fangRes.ok) throw new Error(`data/fang.json の読み込みに失敗（HTTP ${fangRes.status}）`);
      if (!areasRes.ok) throw new Error(`data/areas.json の読み込みに失敗（HTTP ${areasRes.status}）`);
      fangData = await fangRes.json();
      areasData = await areasRes.json();

      render();
      computeInitialView();
      setupInteractions();
      applyViewBox();

      const c = fangData.counts;
      stats.textContent = `坊 ${c.total}（東 ${c.east}・西 ${c.west}）／区域 ${areasData.areas.length}　｜　座標: 朱雀門原点・メートル`;
      stats.title = "坊は通説109坊（東54・西55）。区域は外郭・宮城・皇城・大明宮・興慶宮・東西市・入苑・曲江・芙蓉園の10区域。";
      loading.hidden = true;
      document.body.dataset.ready = "true";
    } catch (err) {
      console.error(err);
      loading.hidden = false;
      loading.textContent =
        `地図データを読み込めませんでした（${err.message}）。` +
        "HTTP サーバ経由で開くか、data/fang.json・data/areas.json の配置を確認してください。";
    }
  }

  boot();
})();

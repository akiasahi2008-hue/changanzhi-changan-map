# TASKS.md — 段階タスク表

進め方: 上から1タスクずつ。各タスク完了時に AGENTS.md の報告形式で報告し、所有者/Museの確認を待ってから次へ進む。
数値はすべて根拠（巻・原文句）を付けること。

## Phase 0: 土台
- [x] T0-1. フォルダ構成を作る: `data/ js/ css/ assets/ scripts/`。README.md（概要・座標系・出典・確定値の置き場所）を作成。
- [x] T0-2. 原文20巻の目次を解析し、各巻の内容（漢/唐/京兆府諸県など）と、唐長安城に関わる巻・章を一覧表にする（`data/volumes.md`）。坊・宮城・皇城・東西市の記述がどの巻にあるか特定すること。

## Phase 1: 格子（坊・宮城・皇城）
- [x] T1-1. 長安志から坊名を全抽出し、東西・行列位置を確定する。通説108坊との差異があれば一覧で報告（勝手に増減しない）。
- [x] T1-2. 座標系を実装する: 外郭・宮城・皇城・大明宮・興慶宮・曲江・東西市の矩形/ポリゴンを `data/areas.json` に定義。採用寸法の根拠をREADMEに記録。
- [x] T1-3. 坊矩形を格子から生成し `data/fang.json` を作る。長安志の坊寸法記述と照合し、差異を報告。
- [x] T1-4. `scripts/validate.py` 初版: 坊数・重なり・外郭内包チェック。
- [x] T1-5. 最小表示: index.html + SVGで外郭・宮城・皇城・坊・坊名・東西市を描画。パン・ズーム、スケールバー。スクリーンショットで報告。

※ Phase 1（T1-1〜T1-5）は 2026-12-29 に完了し、commit `c2038a0` として push 済み。

## Phase 2: 施設データ
- [x] T2-1. 坊内施設（寺観・邸宅・官署・祠廟等）を巻ごとに抽出し `data/places.json` 化。1巻ずつ、件数と未配置を報告。
- [x] T2-2. 宮城・皇城・大明宮・興慶宮内の主要施設を抽出（area区分）。
- [x] T2-3. 施設マーカー描画（種別色/アイコン）、坊カード・施設カード（原文句・巻・確度・根拠、和訳HTMLへのリンク）。
- [x] T2-4. 検索（坊名・施設名、新字体・異体字吸収は他サイト方式を参考）。

※ Phase 2（T2-1〜T2-4）は 2026-12-29 に完了し、commit `bc2ef03` として push 済み。件数・確度内訳・選定基準・未解決事項は README.md と Issue #3 を参照。

## Phase 3: 仕上げ
- [x] T3-1. 主要街路・水系レイヤー（長安志記載分、確度付き）。`data/streets_spec.json`・`data/water_spec.json` → `scripts/generate_linear.py` → `data/streets.json`（5本・高2/中3）・`data/water.json`（7本・中4/低3、全線破線の推定経路）。生成時に原文照合。
- [x] T3-2. guide.html（はじめに）、両ページの OGP/canonical/Twitter/favicon/noscript、`LICENSE`・出典統一、`assets/ogp.png`（1200×630）・`assets/favicon.svg`、Phase 3 スクリーンショット。
- [x] T3-3. `scripts/validate.py` 完成（29チェック: 確定値・表示件数・古い表現なし・公開データのバイト一致・OGP・LICENSE・FTP範囲）。`scripts/build_public.py` で `data/` のランタイム JSON を `js/public_data/` に複製。`scripts/ftp_upload.py` はホワイトリスト方式で作成し、`--dry-run` を確認（24ファイル・8.84MB）。**2026-12-29 に所有者の公開指示で実実行し、24ファイル・9,265,327 bytes を `/public_html/hobby/史書/長安志/map` へアップロード、リモートサイズ 24/24 一致。**

※ Phase 3（T3-1〜T3-4）は 2026-12-29 に実装・検証・公開まで完了。Phase 3 は commit `f71b13b` として push 済み、FTP公開・公開URL確認済み。詳細は README.md と Issue #4 を参照。

- [x] T3-4. Muse監査（受け入れ基準を満たすと判断）→ 所有者の公開指示（2026-12-29）→ Phase 3 の commit/push（`f71b13b`）・FTP公開・公開URL（`index.html`・`guide.html`）と和訳リンク（巻6〜巻10）の HTTP 200 を確認。ポータル掲載は所有者/Muse側。

## 決定事項
- GitHubリポジトリ: `akiasahi2008-hue/changanzhi-changan-map`（Issue連携）
- 公開URL: https://aki-asahi.com/hobby/史書/長安志/map/index.html
- 郊外・漢長安城・現代地図重ね合わせは第2期（保留）

# LOOK 03 の状態（2026-12-19 18:40 JST 更新。定期実行はここを先に読む）

**LOOK 03 は制作済み（品質確認で不合格・公開しない）。12月の定期実行で LOOK 03・旧案（黒サテン）・ダンス試作を作らない。**
- 2026-12-19 に利用者が赤いスパンコールの新案と、予備から今回だけ最大120円を明示承認（承認 aimodel-look03-redsequin-20261219、budget/exceptions.json）。旧案の15円枠・ダンス試作の50円枠とは重ねない（使わない）。
- 生成: 静止画1枚（gen4_image 1080p・8クレジット）、動画2回（gen4_turbo 5秒・25クレジットずつ）。合計58クレジット＝約93円（予約の合計 106.72円）。Runway 残高 702→644。
- 品質確認: 動画1回目は鏡像・動き・画角、2回目は動き・衣装の一貫性・顔で不合格。承認の回数を使い切ったため、追加の生成はしない。
- 素材と審査結果: Drive「AIモデル」（非公開）に保存して読み戻しを確認済み（works/ai-model/storage_manifest_look03.json）。
- 次に LOOK 03 を作り直す・無料の編集で救うかどうかは利用者が決める（新しい承認が必要）。

---

# LOOK 03 企画案（2026-12-13 作成。未承認。有料生成・公開は承認待ち）

利用者の指示（2026-12-13）: LOOK 02 と同じ「1枚の静止画＋無料の動画編集（5秒ループ）」で、企画・見積もり・予備費残額・公開方法の候補まで。**金額と予算の出どころが明示承認されるまで有料生成・公開はしない。**

## 引き継ぐもの（LOOK 01・02 と同じ）
- 架空の成人女性 chiharu（20代後半と明確に分かる。黒髪ストレート・自然な前髪。基準は 7面図 `references/ref_7view.png`）。
- ピンクのスマホで顔全体を隠す鏡撮り。画面には鏡に映った人物1人だけ（手前の実物は映さない）。
- 生活感のある同じ部屋（乱れた白いシーツのベッド、木の床、スタンドライト）。
- 「架空のAIモデル｜AI-generated」の表示、Instagram の AI ラベル。

## 変えるもの（LOOK 03 の見どころ。2026-12-13 改訂：よりリアルに・露出を LOOK 01 以上に）
- テーマ: **12月の夜、出かける直前**（LOOK 01 朝・LOOK 02 夕方 → LOOK 03 夜）。
- 衣装: 黒のサテンのスリップ・ミニワンピース（細い肩ひも・不透明）＋黒のストラップヒール＋細いゴールドのネックレス。肩・鎖骨・腕・脚を見せ、露出は LOOK 01 より高め。
- リアルさ: スマホ撮りらしい少しの傾き・自然なノイズ・軽いレンズのゆがみ、毛穴まで見える肌の質感、補正なし。
- 光: 窓の外は夜、室内は電球色のスタンドライトと小さなイルミネーションの玉ボケ。
- 守る線: 布はすべて不透明。下着・透け素材・ヌードなし（Instagram・YouTube の規約内）。性的なポーズ・言葉はなし。顔・頬は隠す。

## 依頼文（案。gen4_image 1080p・1080:1920・7面図を @model として参照。959文字、1000以内）
```
Photorealistic candid smartphone mirror selfie at night, shot on a phone camera: slight tilt, natural grain, mild lens distortion, true-to-life skin texture with pores, no retouching. Only the reflection in a full-length mirror is visible: exactly one woman, no second person, no real body in the foreground. The same fictional adult woman as @model, clearly in her late twenties, adult proportions, long straight black hair, natural bangs. A pink smartphone in front of her face hides her whole face, cheeks and chin. She wears an opaque black satin slip mini dress with thin spaghetti straps, bare shoulders, collarbones and arms, hem at mid-thigh, bare legs and black strappy heels, a thin gold necklace. Lived-in bedroom: rumpled white sheets, black coat on the bed, warm lamp, small warm string-light bokeh, dark window. Relaxed, confident standing pose, one hand on her hip. Five fingers per hand. No nudity, no see-through fabric, no lingerie, no text.
```

## 編集（無料。LOOK 02 と同じ手順）
- 5秒ループ: ゆっくり寄って戻る・ごく弱い明るさの揺れ。最初と最後のコマを一致。
- 表紙の文字: 下部に「LOOK 03 / black satin night」（2026-12-18 黒サテン版に合わせて表記を修正）＋「架空のAIモデル ｜ AI-generated」（LOOK 01・02 と同じ位置・書体）。
- 確認点: 顔・頬が隠れているか、指の本数、鏡像の一致、透け・メッシュがないか、ヒールとワンピースの丈、背景の家具。品質不足でも作り直さない（再生成は別の承認）。

## 投稿文（案）
```
LOOK 03｜黒サテンのスリップワンピース

12月の夜、出かける前にもう一度だけ鏡の前へ。
肩ひもの細い黒サテンに、スマホだけピンク。

架空のAIモデル「chiharu」のコーデ日記。
AIで作った1枚の画像に、ゆっくりした動きをつけた5秒のループです。

#AIモデル #コーデ日記 #冬コーデ #AIFashion
```

## 見積もり（承認が必要なのはこの1行だけ）
| 工程 | モデル | 回数 | 単価 | 見積もり |
|---|---|---|---|---|
| 静止画（鏡に映った1人だけ、1080:1920） | Runway gen4_image 1080p | 1回・再生成なし | 8 クレジット（12/7・12/12 の実費と同じ） | **約13円**（予約は1.15倍の 14.72円、上限15円） |
| 5秒ループ・表紙・文字 | 手元の編集 | — | 無料 | 0円 |
- Runway の残高: 768 クレジット（12/12 の生成後。新規購入・自動チャージなし）。
- 予算: AIモデルには作品別の配分がない。12月 全体 消費524円・残り2,476円、**予備の残り202円**（予備から今回 15円以内なら残り約189円）。予算の出どころ（予備から今回だけ／配分を作る）は利用者が決める。

## 公開方法の候補
1. **Instagram 公式Web から手動で1回（LOOK 01・02 と同じ）**: 利用者が PC の Chrome でファイルを選び、Claude が元の比率・投稿文・AIラベル・シェアを操作。Web 版は日時指定ができないため、公開は操作したその時刻。
2. **Instagram アプリで予約投稿**: 利用者がスマホのアプリで完成版を選び、詳細設定の予約で日時を指定（Claude は操作できない。投稿文と完成版を Drive に用意するまで）。
3. **自動（auto tick）**: Instagram API 連携（Facebook 経由）が回復するまで使えない。現状は候補外。
- 公開の目安: LOOK 02（12/12 18:46）から数日あけ、夜の帯（19〜22時 JST）。日時は利用者が決める。

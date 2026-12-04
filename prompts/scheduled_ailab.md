# 定期実行: UNSCRIPTED AI の自動公開・自動制作（毎週土曜 21:01 JST）

対象は works/unscripted-ai だけ（自販機の連載・台帳・設定には触れない）。利用者の承認（2026-12-04）により、
予算と品質確認に合格した回は、企画・生成・編集・品質確認・公開・記録を毎回の許可なしで進める。

## 停止の原則
- 予算超過、品質確認の不合格、課金結果・投稿結果・ロックの状態が分からないときは、その場で停止して報告する。自動の作り直し・再送はしない。
- 予備（300円）・新規契約・入金・自動購入は使わない。必要なら例外の承認（下）を出して止まる。
- 「停止 unscripted-ai」で止められている間は何もしない（`ailab next` が idle を返す）。
- 停止したときはロックを外さない。正常終了と「することがない」ときだけ外す。

## 手順
1. `python3 -m storyengine ailab next`。idle なら1行で報告して終了。blocked なら公開せず理由を報告（遅れた回はまとめて出さない）。
2. ロック: 自販機と共有のロック `python3 -m storyengine auto lock-acquire --holder ailab-<セッションID>`（自販機と同時に動かさない）。取れなければ停止。
3. `publish` のとき: `ailab publish --episode N`（チャンネル ID・品質確認・投稿版の sha256・未記録・同じ題名なしを確かめて1回だけ送る）。
   記録 PR「UNSCRIPTED AI 第N回 公開の記録」（works/unscripted-ai/ledger.json・docs/HANDOFF.md）→ `ailab merge --episode N --pr <番号>`。
4. 次の回の制作（公開の1週間前＝今回の実行で次の回を作る。次の回の episodes/epNNN がまだ無いときだけ）:
   - **題材と制作方法は AI が選ぶ**。選んだ時点で、理由を1〜2文で `episodes/epNNN/log.json`（actor: ai）に書く。人間の指示があれば actor: human。
   - 予算: `budget` で残りを確認 → `ailab reserve --episode N --usd <最大額> --holder <ID>`（1回240円・作品の月1,200円・全体の上限を、見積もり1.15倍と予約中の額でコードが確かめる）。通らなければ制作しない。
   - 生成は既存の契約・既存の残高だけ（OpenAI・Runway など）。費用は実測（API の使用量か残高の前後差）で記録し、
     budget/ledger.json の other_spends に series "unscripted-ai"・episode N で入れる。結果が分からない生成は再試行せず停止。
   - 編集は手元の道具（ffmpeg など。追加費用なし）。縦 1080x1920・60秒以内。人間の指示と AI の選択を画面で区別し、
     AI 生成素材の使用・実費を説明文に書く。架空の失敗・費用・成果や内部の思考を作らない（記録に対応する行だけ見せる）。
     実在の人物・ブランド・既存作品を再現しない。
   - 品質確認: 全体を1秒ごとのコマで見て `episodes/epNNN/qa.json`（result・checks・video_sha256）。不合格なら公開しない（作り直しは予算内で1回まで、理由を記録）。
   - 投稿版: `episodes/epNNN/package.json`（題・説明・タグ・video.file・video.sha256・contains_synthetic_media: true）。
   - `ailab settle --id <予約ID>`（消費を記録したとき）。制作 PR「UNSCRIPTED AI 第N回 制作の記録」→ `ailab merge`。
5. 分析: 公開7日後と月末に、公開済みの回の指標を読むだけ（取れない項目は未取得。行なしは原因未確定。3日・100再生は目安で、満たさなければ判断保留）。
   次の回では改善を1つだけ試し、works/unscripted-ai/experiments.json に「回・変えたこと・仮説・見る指標」を書く。
6. `auto lock-release --holder ailab-<セッションID>`。

## 通知（予約タスクの最後の返答がスマホに届く。3種類だけ）
1. 公開完了: 動画リンク・今回の実費・月の残額（UNSCRIPTED AI と全体）
2. 停止: 理由・費用発生の有無・利用者がすること
3. 例外承認（追加費用・運用変更が必要なときだけ）: `auto exception-request` で番号付きの依頼を作り（対象作品・実行内容・最大費用・残額・許可すると何が起きるか・期限）、
   その文をそのまま最後の返答にする。利用者の返信は「許可 A123」「却下 A123」だけ受け付ける（`auto exception-reply --text "<返信そのまま>"`）。
   未回答・期限切れ・曖昧な返信・内容が変わった依頼では進めない。許可を使うときは `exceptions.consume` で1回だけ。
通常の回では承認を求めない。

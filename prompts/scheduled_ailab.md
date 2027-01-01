# 定期実行: UNSCRIPTED AI の自動公開・自動制作（毎週土曜 21:01 JST）

対象は works/unscripted-ai だけ（自販機の連載・台帳・設定には触れない）。利用者の承認（2026-12-04）により、
予算と品質確認に合格した回は、企画・生成・編集・品質確認・公開・記録を毎回の許可なしで進める。

## 停止の原則
- 予算超過、品質確認の不合格、課金結果・投稿結果・ロックの状態が分からないときは、その場で停止して報告する。自動の作り直し・再送はしない。
- 予備（300円）・新規契約・入金・自動購入は使わない。必要なら例外の承認（下）を出して止まる。
- 「停止 unscripted-ai」で止められている間は何もしない（`ailab next` が idle を返す）。
- 停止したときはロックを外さない。正常終了と「することがない」ときだけ外す。
- ただし、有料 API へ送る前に通信・認証が通らないと分かった停止（何も送っていないことが確か）は状態が分かっている停止なので、理由を記録 PR でマージしてからロックを外す（次の定期実行までロックを持ち続けない）。

## 予約公開（config.json の scheduler.enabled が true の間）
- 公開・予約・公開の確認と記録は **GitHub Actions の auto-tick だけ**が行う（品質確認に合格した回を、暦の公開枠の15分〜14日前に
  status.publishAt つきの非公開でアップロードし、枠の時刻を過ぎたら public を確かめて台帳に記録、Issue #91 に通知）。
  Claude は `ailab publish` を使わない（コードも拒否する）。
- 制作は公開枠の7日前から（前の回の公開枠の時刻＝前の回の定期実行で、次の回を作る）。`ailab next` が `produce`（未着手）か
  `resume`（途中）を返したら手順4の制作を行い、品質確認・投稿版・制作 PR のマージまでで終える（予約は tick が次の :07／:37 に行う）。
- 公開枠を過ぎても予約できなかった回は `blocked`（即時公開・日程変更はしない）。停止として報告する。
- `sync`（予約時刻を過ぎたのに公開の記録が main にない）→ ロックを取らずに `python3 -m storyengine ailab sync-tick`。
  対象作品・回・動画 ID（台帳の予約）を照合し、記録済みなら何もしない。動いている auto-tick があれば新しく起動せずに待つ。
  上限: 起動3回・各6分・間隔3分（最大およそ24分）。有料の処理は呼ばない（auto-tick を起動するだけ。公開・記録・後処理は tick が行う）。
  0 で終われば `git fetch origin main && git reset --hard origin/main` → もう一度 `ailab next`（同じ実行で次の回の制作へ）。
  3 で終われば停止として報告し、制作は進めない（次の定期実行か利用者の指示で）。これは Claude が動けるときの補助で、利用上限への対策の保証ではない。

## 手順
1. `python3 -m storyengine ailab next`。idle なら1行で報告して終了。blocked なら公開せず理由を報告（遅れた回はまとめて出さない）。
   `produce`／`resume` なら手順2（ロック）→ 手順4（制作）→ 手順6。
2. ロック: 自販機と共有のロック `python3 -m storyengine auto lock-acquire --holder ailab-<セッションID>`（自販機と同時に動かさない）。取れなければ停止。
3. `publish` のとき: `ailab publish --episode N`（チャンネル ID・品質確認・投稿版の sha256・未記録・同じ題名なしを確かめて1回だけ送る）。
   記録 PR「UNSCRIPTED AI 第N回 公開の記録」（works/unscripted-ai/ledger.json・docs/HANDOFF.md）→ `ailab merge --episode N --pr <番号>`。
4. 次の回の制作（公開の1週間前＝今回の実行で次の回を作る。次の回の episodes/epNNN がまだ無いときだけ）:
   - 第6回以降（未着手の回）は、冒頭・テンポ・音・見せ場の1カットと品質確認を docs/handoff/direction_next.md の「UNSCRIPTED AI」に従う。
   - **題材と制作方法は AI が選ぶ**。選んだ時点で、理由を1〜2文で `episodes/epNNN/log.json`（actor: ai）に書く。人間の指示があれば actor: human。
   - 予算: `budget` で残りを確認 → `ailab reserve --episode N --usd <最大額> --holder <ID>`（1回240円・作品の月1,200円・全体の上限を、見積もり1.15倍と予約中の額でコードが確かめる）。通らなければ制作しない。
   - 生成は既存の契約・既存の残高だけ（OpenAI・Runway など）。費用は実測（API の使用量か残高の前後差）で記録し、
     budget/ledger.json の other_spends に series "unscripted-ai"・episode N で入れる。結果が分からない生成は再試行せず停止。
   - 編集は手元の道具（ffmpeg など。追加費用なし）。縦 1080x1920・60秒以内。人間の指示と AI の選択を画面で区別し、
     AI 生成素材の使用・実費を説明文に書く。架空の失敗・費用・成果や内部の思考を作らない（記録に対応する行だけ見せる）。
     実在の人物・ブランド・既存作品を再現しない。
   - 品質確認: 全体を1秒ごとのコマで見て `episodes/epNNN/qa.json`（result・checks・video_sha256）。不合格なら公開しない（作り直しは予算内で1回まで、理由を記録）。
   - 投稿版: `episodes/epNNN/package.json`（題・説明・タグ・video.file・video.sha256・contains_synthetic_media: true）。
   - Instagram 先行（`works/unscripted-ai/instagram_first.json` の enabled が true の回だけ）: 投稿版の動画を `drive-token … --then archive --folder "UNSCRIPTED AI"` で非公開 Drive に1件保存・照合し、`python3 -m storyengine ig-first handoff-ailab --work unscripted-ai --episode N --cover-sec <見せ場の秒> --manifest episodes/epNNN/storage_manifest.json --at <暦の公開枠 JST>` で `episodes/epNNN/instagram_handoff.json` と投稿文を作り（#shorts と題の「#N」を外す・タグ5個以内・AI ラベル・非公開 Drive の ID/sha/容量）、`ig-first check` が空になるまで制作 PR を閉じない。YouTube の予約は待たない。Work が Buffer で予約し、実予約の照合（`ig_first.receipt_check`）が通るまで tick は予約しない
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

### 例外承認の通知と再開（返信後の自動再開は未対応のため、手順を添える）
- 例外承認が必要で止まるときは、依頼を記録（`auto exception-request`）し、その依頼の記録 PR をマージしてから**ロックを外す**（状態が分かっている停止なので、次回の実行が承認を読んで再開できるようにする）。
- 通知（最後の返答）には、依頼の内容に続けて次の手順を必ず書く:
  1. Claude アプリのいつもの会話（佐々木さんが作業を頼んでいる会話）に「許可 A123」か「却下 A123」とだけ送る（通知を開いた先の会話に返信しても、そこから自動では続きません）
  2. 返信が記録されたら、次回の定期実行（具体的な日時を書く）で、止まった工程の続きから自動で再開する
  3. 急ぐときは、いつもの会話に「今すぐ再開 A123」と送る（その会話で実行を起動する）
  4. 期限（具体的な日時）を過ぎた・却下した場合は、その工程は行わず、通常の範囲の運用だけ続ける
- 次回の実行は、許可済み（approved）で内容が一致する依頼だけを `exceptions.consume` で1回使って続ける。

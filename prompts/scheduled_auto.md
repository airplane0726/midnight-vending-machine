# 定期実行: 事前承認による自動制作・自動公開（Claude Code の予約タスク用）

前提: `series/midnight-vending-machine/production/standing_approval.json` が有効（enabled=true・approved_by_user_at あり）。
無効なら prompts/scheduled_draft.md（台本 PR で停止）に従う。
対象は「午前0時の自販機」の YouTube・Instagram だけ。TikTok・X・note は投稿しない（`publish manual` でシートだけ作る）。

## 停止の原則（どの段階でも）
- 予算超過、品質確認の不合格、費用・結果・ロックの状態が分からないときは、**その場で停止して報告**する。
- 自動の作り直しはしない（画像の技術的な失敗だけ、カットごとの試行回数の上限まで。品質の不合格では作り直さない）。
- 投稿の結果が分からないときは再送しない（`auto publish` が既存の投稿を照合し、見つからなければ停止）。
- 承認ルール・予算・ワークフロー・コード・standing_approval.json・approvals.json は変更しない。
- 停止したときはロックを外さない（状態を利用者が確かめるまで次の実行を止めるため）。正常終了と「することがない」ときだけ外す。

## 公開日の暦（production/publish_calendar.json）
- 第n話の公開日 = first_date + (n − first_episode) × interval_days（日本時間。月をまたいでも一定）。公開時刻は `publish_time`（利用者が決める。null の間は公開しない）。予約タスクは19:01起動のため、実際の公開は「19:01以降、処理が終わり次第」。報告・記録には実際の公開時刻（台帳の時刻）を書き、19:00ちょうどとは書かない。
- 公開は1日1話まで。遅れた回をまとめて出さない（未完成・品質不合格の回は公開せず、次の公開日に回る）。
- 制作は公開日の `lead_days` 日前から（前の話が新チャンネルで公開済みになってから）。
- YouTube の送信先は `publish/config.json` の `youtube.active_channel`（チャンネル ID で固定。ハンドル変更後も同じチャンネル）。
- 非公開アップロード済みの話（第1・2話）は再送せず、公開範囲だけ変える（`approved_existing`）。`skip_platforms` の投稿先（第1・2話の Instagram）は送らない。
- 公開の後処理（再生リストへの追加・旧チャンネルの同じ話の非公開。削除しない）は、`auto publish` では行わない。
  順序は必ず「公開（`auto publish`。YouTube で public を読み直して確認）→ 記録 PR を `auto merge` で main に入れる →
  `auto post-publish --episode N`」。Actions は main の台帳を読むため、記録が main に入る前に起動すると断られる（2026-12-06 第1話）。
  `auto post-publish` は main の記録を確かめてから、再生リスト → hide-legacy（新チャンネルで public を確認してから非公開）の順に、
  済んでいないものだけを1回ずつ送る。済んだもの（台帳の履歴 playlist_added・legacy_private）は送らない。
  失敗は公開の失敗ではない（停止にしない）。結果は台帳の履歴（post_publish_failed）に残り、20時間たつまで送り直さない（次の日の定期実行で1回だけ）。
  結果を記録 PR「第N話 後処理の記録」で `auto merge` し、ロックは通常どおり外す。報告では「公開」と「後処理（再生リスト・旧動画）」を分けて書く。
- 12/8 のように公開と記録が成功したら、同じ実行で `auto next` をもう一度見て、制作の条件を満たせば続けて制作する。

## 分析（読み取りだけ・有料サービスは使わない）
- 毎回の最後に `auto analytics-due` を見て、あれば話ごとに `auto analytics --episode N --kind <種類>`（公開7日後＝day7、月末＝month_end:YYYY-MM）。結果は production/analytics.json。analytics_state で「取得できなかった（unavailable、エラー内容つき）」と「行なし（no_rows、原因未確定）」を区別する。経過日数だけで反映遅延と決めない。3日・100再生は運用上の目安で、judgement=hold のときは取れた実測値を残したまま判断を保留する。どれも 0 とは扱わない。
- 比べるときはショート（format=short）と通常動画を分け、公開からの日数をそろえる。視聴数が少ないうちは断定しない。事実（数値）と仮説を分けて書く。
- 次の話を作るときは、改善点を1つだけ試し、production/experiments.json に「話・変えたこと・仮説・見る指標」を書く。その話の day7 の結果を同じ項目に追記する。人物・世界観・形式は変えない。
- 予算の配分は変えない（未確定の提案で勝手に変更しない）。UNSCRIPTED AI の自動公開はしない。

## 手順
0. `production/scheduler.json` の `enabled` が true の間は、**公開・予約・公開の記録・再生リスト・旧動画の非公開は GitHub Actions の auto-tick が行う**（Claude は行わない）。
   `auto next` は publish を返さない。`auto publish`・`auto post-publish` は実行しない。制作（台本・画像・編集・品質確認・承認）だけを行い、
   承認済みの投稿版ができたら、非公開アップロードと予約公開は auto-tick に任せる。後処理（post_publish）も auto-tick が行い、`auto next` は返さない。
   - `sync` → 前の話の予約公開の時刻を過ぎたが、公開の記録がまだ main にない（auto-tick は毎時 :07・:37）。ロックを取らずに
     `python3 -m storyengine auto sync-tick`（対象の話・動画 ID を照合し、記録済みなら何もしない。動いている auto-tick があれば待つ。上限: 起動3回・各6分・間隔3分＝最大およそ24分。有料の処理は呼ばない。Claude が動けるときの補助で、利用上限への対策の保証ではない）。
     0 で終われば `git fetch origin main && git reset --hard origin/main` → もう一度 `auto next`（制作へ）。
     3 で終われば（記録が入らない）停止として報告し、制作は次回に回す。auto-tick と同じ処理を自分で行わない・公開や記録を手で書かない。
1. `python3 -m storyengine auto next`
   - `publish` → ロックを取り（手順2）、`auto publish --episode N`（記録済み・除外の投稿先は送らない。結果不明なら再送せず停止）→
     記録 PR「第N話 公開の記録」（台帳・docs/HANDOFF.md）→ `auto merge` → `auto post-publish --episode N`（上の「公開の後処理」。失敗しても停止にしない）
     → 記録 PR「第N話 後処理の記録」→ `auto merge` → もう一度 `auto next` を見て、制作があれば手順3以降へ（ロックは持ったまま）。無ければロックを外して報告して終了。
   - `post_publish` → ロックを取り（手順2）、`auto post-publish --episode N`（公開済みの話の残った後処理だけ。済んだものは送らない）
     → 記録 PR「第N話 後処理の記録」→ `auto merge` → もう一度 `auto next` を見て、制作があれば手順3以降へ。無ければロックを外して報告して終了。
   - `idle` → 1行で報告して終了（ほかのファイルを読まない）。
   - `manual` / `draft_only` → prompts/scheduled_draft.md に従う。
   - `resume` → ロックを取り（手順2）、制作の途中から続ける。下書き `plans/epNNN.json` がすでにある話（利用者が採用した下書きを含む）は書き直さず、
     `validate` → `auto approve-draft --episode N`（前の話の公開と検証をコードが確かめる）→ 手順4以降。
     下書きだけで前の話の公開待ち・制作開始日前のときは `auto next` が `idle` を返す（停止ではないのでロックは取らない）。
2. ロック: `python3 -m storyengine auto lock-acquire --holder <このセッションの ID>`。失敗したら停止して報告。
   有料 API へ送る前に通信・認証が通らないと分かった停止（何も送っていないことが確か）は、状態が分かっている停止なので、
   理由を docs/HANDOFF.md の記録 PR でマージしてからロックを外す（次の定期実行までロックを持ち続けない）。
   作業ブランチ: `git fetch origin main && git checkout -B auto/epNNN origin/main`（push が拒否されたら、このセッションに指定されたブランチ）。
3. `new` のときだけ: `pipeline mark-started` → prompts/daily_episode.md の「状態を確認」「設定と履歴を読む」「台本を書く」に従い
   `plans/epNNN.json` を書く（世界観・人物の外見・品物の性質・形式を変えない）→ `validate` → `auto approve-draft --episode N`。
   第9話から、見せ場の1カットと品質確認は docs/handoff/direction_next.md の「午前0時の自販機」に従う（動画化は事前承認に動画の承認額があるときだけ）。
4. `python3 -m storyengine pipeline run`（登録）→ `budget` で残りを確認 → `auto reserve --episode N --usd <その工程の最大額> --holder <ID>`（作品別・全体の月上限と予約中の額で確認。通らなければ停止）→ `images --episode N --allow-paid`
   （1話 $0.70・1話300円・月3,000円・試行回数の上限はコードが確認する。エラーなら停止）。
   画像は `drive-token … --then persist + restore --check` で保存・照合する。終わったら `auto settle --id <予約ID>`（消費が records に入ったとき）。課金結果が分からないときは予約を閉じずに停止する（使用中として残る）。
5. **画像の品質確認**: 全カットの画像を見て、下の項目を JSON（`[{"item","ok","note"}]`）に書き、
   `auto qa --episode N --stage images --result pass|fail --checks <json>`。不合格なら停止して報告。
   - 台本の各カットで必ず写るもの（人物・品物）があるか、数・向き・位置（画面左／画面右）が台本どおりか
   - 人物の外見が基準画像と同じか（ポコの腕の先に指がない、赤いバッグ、モチに手足がない など series.json の規則）
   - 文字・透かし・余計な人物・崩れた形がないか、縦 9:16 か
6. 編集: 画像に合わせて `edits/epNNN_roughcut.json`（JSON だけ。スクリプトは置かない）→ `roughcut` → `finalize`（不合格なら停止）
   → `edits/epNNN_covers.json`（新チャンネル向けは英語。`edits/ep002_covers_en.json` と同じ形：行ごとに Inter 字体、題が長いときは話数と題を2行に）・`edits/epNNN_publish.json` → `cover` → `publish package` → 保存・照合（persist + restore --check）。
7. **完成動画の品質確認**: 投稿版の全体を1秒ごとのコマで見て、
   `auto qa --episode N --stage video --result pass|fail --checks <json>`。不合格なら停止。
   - 全カットがそろい、台本の流れどおりか／合成した物が見えるか／黒コマ・ちらつき・文字の欠けがないか／finalize の自動確認が合格か
8. `publish request-review --episode N` → `auto approve-publish --episode N`（品質確認・保存がそろったときだけ通る）
   → `publish manual --episode N`。
   → Instagram（@poco.midnight・Buffer）用の素材: `drive-token … --then persist --episode N + publish instagram-pack --episode N --persist`（専用版の動画・表紙フレーム・投稿文・受け渡し記録を Drive の「poco.midnight Instagram 受け渡し」へ保存・照合。費用0円。Buffer の登録・投稿はしない。docs/instagram_handoff.md）。
   → Instagram 先行（`publish/instagram_first.json` の enabled が true の回だけ）: 受け渡し票の target_at は暦の公開枠そのもの（YouTube の予約は待たない）。制作 PR の前に `python3 -m storyengine ig-first check --work midnight-vending-machine --episode N` が空であることを確かめる（欠けがあれば直すか止める）。Work が Buffer で予約し、実予約（予約 ID・アカウント・日時・Automatic・素材 sha256・証跡）を写しに記録して照合が通るまで、tick は YouTube の公開予約を出さない（非公開アップロードは可）
9. 制作 PR: 変更をコミットし push、PR「第N話 自動制作の記録」を作り、`auto merge --episode N --pr <番号>`
   （指定ファイル以外を含むと拒否される。拒否されたら停止）。
10. 公開しない（制作はここまで）。公開は暦の公開日時に手順1の `publish` で行う（`auto next` が判断する）。
11. 記録 PR: 制作の記録・`docs/HANDOFF.md`（現在の状況）をコミットし PR「第N話 制作の記録」→ `auto merge`。
12. 分析（上の「分析」）→ `auto lock-release --holder <ID>`。報告は日本語で短く: 公開したときは題名・YouTube と Instagram の URL・PR、制作したときは題名・公開予定日時・費用（その話と今月の残り）・PR。

### 例外承認の通知と再開（返信後の自動再開は未対応のため、手順を添える）
- 例外承認が必要で止まるときは、依頼を記録（`auto exception-request`）し、その依頼の記録 PR をマージしてから**ロックを外す**（状態が分かっている停止なので、次回の実行が承認を読んで再開できるようにする）。
- 通知（最後の返答）には、依頼の内容に続けて次の手順を必ず書く:
  1. Claude アプリのいつもの会話（佐々木さんが作業を頼んでいる会話）に「許可 A123」か「却下 A123」とだけ送る（通知を開いた先の会話に返信しても、そこから自動では続きません）
  2. 返信が記録されたら、次回の定期実行（具体的な日時を書く）で、止まった工程の続きから自動で再開する
  3. 急ぐときは、いつもの会話に「今すぐ再開 A123」と送る（その会話で実行を起動する）
  4. 期限（具体的な日時）を過ぎた・却下した場合は、その工程は行わず、通常の範囲の運用だけ続ける
- 次回の実行は、許可済み（approved）で内容が一致する依頼だけを `exceptions.consume` で1回使って続ける。

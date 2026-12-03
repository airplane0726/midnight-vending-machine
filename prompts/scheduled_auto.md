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

## 手順
1. `python3 -m storyengine auto next`
   - `idle` → 1行で報告して終了（ほかのファイルを読まない）。
   - `manual` / `draft_only` → prompts/scheduled_draft.md に従う。
2. ロック: `python3 -m storyengine auto lock-acquire --holder <このセッションの ID>`。失敗したら停止して報告。
   作業ブランチ: `git fetch origin main && git checkout -B auto/epNNN origin/main`（push が拒否されたら、このセッションに指定されたブランチ）。
3. `new` のときだけ: `pipeline mark-started` → prompts/daily_episode.md の「状態を確認」「設定と履歴を読む」「台本を書く」に従い
   `plans/epNNN.json` を書く（世界観・人物の外見・品物の性質・形式を変えない）→ `validate` → `auto approve-draft --episode N`。
4. `python3 -m storyengine pipeline run`（登録）→ `budget` で残りを確認 → `images --episode N --allow-paid`
   （1話 $0.70・1話300円・月3,000円・試行回数の上限はコードが確認する。エラーなら停止）。
   画像は `drive-token … --then persist + restore --check` で保存・照合する。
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
9. 制作 PR: 変更をコミットし push、PR「第N話 自動制作の記録」を作り、`auto merge --episode N --pr <番号>`
   （指定ファイル以外を含むと拒否される。拒否されたら停止）。
10. 公開: `auto publish --episode N`（main 上の Actions で YouTube＝非公開→公開→再生リスト、Instagram＝公開。記録済みは送らない）。
11. 記録 PR: 台帳の変更・`docs/HANDOFF.md`（現在の状況）をコミットし PR「第N話 公開の記録」→ `auto merge`。
12. `auto lock-release --holder <ID>`。報告は完了時だけ、日本語で短く: 題名・YouTube と Instagram の URL・費用（その話と今月の残り）・PR。

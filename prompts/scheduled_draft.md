# 定期実行: 次話の台本を作り、承認待ちで止まる（Claude Code の予約タスク用）

外部 API・画像生成・SNS 投稿・有料処理はしない（OpenAI などの鍵が環境にあっても使わない）。PR を作ったら停止する。台本（下書き）を作って PR にし、利用者の承認待ちで止まる。

1. `python3 -m storyengine pipeline due` … `due` が false なら、何もせず1行で報告して終える。
2. `python3 -m storyengine pipeline next` … `action` が `skip` なら、理由を1行で報告して終える
   （制作中・承認待ちの話、既存の下書き・下書きブランチがあるときは次話を作らない）。
3. `write_draft` のとき:
   - `git fetch origin main && git checkout -B <branch> origin/main`（branch は next の出力）
   - `python3 -m storyengine pipeline mark-started`
   - prompts/daily_episode.md の「状態を確認」「設定と履歴を読む」「台本を書く」の内容に従って第N話を書く。
     ただし保存先は `series/midnight-vending-machine/plans/epNNN.json`。**commit（登録）・images・投稿はしない**
   - `python3 -m storyengine validate series/midnight-vending-machine/plans/epNNN.json` が通るまで直す
   - plans/epNNN.json・production/schedule.json・docs/HANDOFF.md（現在の状況）をコミットし、branch に push、
     PR の題名は必ず「第N話 台本（承認待ち）」（重複判定に使う）。branch への push が拒否されたら、このセッションに指定されたブランチを使う
4. 前の話の手動投稿用シートを作り直す: `python3 -m storyengine publish manual --episode <前の話>`（変わったら同じ PR に含める）
5. 報告（短く）: 題名・あらすじ1行・PR の URL・`pipeline status` の画像見積もり・利用者の次の操作
   （台本を承認するなら「第N話の台本を承認」と伝える → PR をマージし `pipeline approve-draft` → `pipeline run` で登録 → 有料生成の承認待ち）

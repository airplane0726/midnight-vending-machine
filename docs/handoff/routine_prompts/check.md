これは接続確認だけ。公開・投稿・有料生成・ワークフローの起動・PR作成・ロック取得・main への変更はしない。キー・トークンの値は表示しない。
1. git fetch origin main と git log -1 --oneline origin/main。
2. gh api repos/airplane0726/midnight-vending-machine --jq '.permissions.push' と gh api "repos/airplane0726/midnight-vending-machine/actions/runs?per_page=1" --jq '.total_count'。
3. python3 -m storyengine auto lock-status --remote（読み取りのみ）。
4. 一時ブランチ claude/access-check-<UTC日時> に空コミットを push し、直ちに git push origin --delete で削除し、git ls-remote で消えたことを確認。
5. 本文を出さずに HTTP ステータスだけ:
   curl -s -o /dev/null -w 'openai %{http_code}\n' https://api.openai.com/v1/models
   curl -s -o /dev/null -w 'runway %{http_code}\n' -H 'X-Runway-Version: 2024-11-06' https://api.dev.runwayml.com/v1/organization
最後に「GitHub読取=○/×、push=○/×、ロック読取=○/×、OpenAI=ステータス、Runway=ステータス、承認待ち=あり/なし、失敗の要点（403 プロキシ拒否か 401 認証か）」だけを返す。

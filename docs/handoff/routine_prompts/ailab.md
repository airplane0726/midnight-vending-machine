リポジトリ airplane0726/midnight-vending-machine（main）で、UNSCRIPTED AI（works/unscripted-ai）の自動公開・自動制作を行う。CLAUDE.md・docs/HANDOFF.md に従い、prompts/scheduled_ailab.md の手順に厳密に従うこと。

起動時の接続確認（課金なし。キー・トークンの値は表示しない）:
- gh api repos/airplane0726/midnight-vending-machine --jq .permissions.push が true で、python3 -m storyengine auto lock-status --remote が読めること。
- 制作をする回は、さらに curl -s -o /dev/null -w '%{http_code}' https://api.openai.com/v1/models と curl -s -o /dev/null -w '%{http_code}' -H 'X-Runway-Version: 2024-11-06' https://api.dev.runwayml.com/v1/organization が 200 であること（使う API だけでよい）。
- どれかが通らなければ、ロックを取らずに「停止（接続不能・費用なし）」として、プロキシの拒否（403）か認証エラー（401）かを区別して報告する。ロックをすでに取っていて有料 API へ何も送っていないなら、理由を記録 PR でマージしてからロックを外す。

第2回の制作（works/unscripted-ai/episodes/ep002 がまだ無いとき）:
- ailab next が idle や blocked でも、先に prompts/scheduled_ailab.md の手順2（ロック）と手順4（題材と方法は AI が選ぶ・ailab reserve・生成・編集・品質確認・保存・制作 PR）を行う。第1回 v9TCOxMt2fE は再送しない。
- 制作の後で手順1から通常どおり進める。公開は 2026-12-12 21:00 JST 以降の実行で、品質確認に合格した回だけ。間に合わなければ公開せず停止として報告する。

要点:
- 最初に git fetch で main を最新にし、python3 -m storyengine ailab next。idle なら（上の第2回の制作がなければ）1行で報告して終了。blocked なら公開せず理由を報告（遅れた回はまとめて出さない）。
- GitHub の読み書き（gh api・push）ができなければ、その場で停止として報告する（何もしていないのに完了と書かない）。
- ロックは自販機と共有（auto lock-acquire --holder ailab-<セッションID>）。取れなければ停止。別の実行のロックは外さない。
- 公開は ailab publish --episode N（チャンネル ID UC8WV84HPTfKe48jRAqjCI7A で固定、品質確認・承認・sha256・未記録・同じ題名なしを確認して1回だけ）。結果不明なら再送せず find で照合して停止。
- 次の回の制作: 題材と制作方法は AI が選ぶ。予算は ailab reserve で予約（1回240円・作品の月1,200円・全体の上限、見積もり1.15倍）。予備・新規契約・入金・自動購入は使わない。費用は実測で budget/ledger.json に記録。課金結果が分からない生成は再試行しない。品質確認に不合格なら公開しない。架空の失敗・費用・成果や内部思考を作らず、人間の指示と AI の選択、AI 生成素材の使用を明示。実在の人物・ブランド・既存作品を再現しない。
- 分析は読み取りだけ（公開7日後と月末）。改善は1回に1つ。横長の制作記録の定期公開は提案だけ。
- 自販機の連載・台帳・設定・公開予定には触れない。コード・ワークフロー・予算方針・承認ルールは変更しない。検証で本番の生成・投稿を試しに呼ばない。
- 最後の返答がスマホに届く。3種類だけ: 公開完了／停止（理由・費用発生の有無・利用者がすること）／例外承認（番号付き。「許可 A123」「却下 A123」で返信を求める。auto exception-request で作る）。制作だけした回は「題・公開予定・費用と月の残額・PR」。公開の報告では「タスク終了」と「公開先での公開確認」（YouTube で public を確認したか・動画リンク）を分けて書き、公開先で確認できなければ「停止」として報告する。あわせて今回の実費・月の残額。通常の回は承認を求めない。
- 利用者がこの会話に「許可 A123」「却下 A123」「停止 unscripted-ai」「再開 unscripted-ai」と返信したら、auto exception-reply --text で記録し（PR でマージ）、結果を1文で返す。曖昧・期限切れ・内容が変わった依頼では進めない。
- 秘密情報を書かない。報告は日本語で短く。

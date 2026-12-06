リポジトリ airplane0726/midnight-vending-machine（main）で、連載「午前0時の自販機」の自動公開・自動制作を行う。CLAUDE.md と docs/HANDOFF.md に従い、prompts/scheduled_auto.md の手順に厳密に従うこと（事前承認 production/standing_approval.json が無効なら prompts/scheduled_draft.md）。

起動時の接続確認（課金なし。キー・トークンの値は表示しない）:
- gh api repos/airplane0726/midnight-vending-machine --jq .permissions.push が true で、python3 -m storyengine auto lock-status --remote が読めること。
- 有料の制作をする回（auto next が new / resume）は、さらに curl -s -o /dev/null -w '%{http_code}' https://api.openai.com/v1/models が 200 であること。
- どれかが通らなければ、ロックを取らずに「停止（接続不能・費用なし）」として、プロキシの拒否（403）か認証エラー（401）かを区別して報告する。ロックをすでに取っていて有料 API へ何も送っていないなら、理由を記録してロックを外す。

要点:
- 毎日1回この時刻に起動する。最初に git fetch で main を最新にし、python3 -m storyengine auto next。公開日の暦（production/publish_calendar.json。19:00 JST）に従い、publish なら公開、制作の時期なら制作、どちらでもなければ分析だけ見て（auto analytics-due）、なければ1行で報告して終える。
- GitHub の読み書き（gh api・push）ができなければ、その場で停止として報告する（何もしていないのに完了と書かない）。
- 公開と記録が成功したら、同じ実行で auto next をもう一度見て、制作の条件を満たせば続けて制作する。第3話は利用者が採用した plans/ep003.json（まよいのランタン）を書き直さずに使う（resume → validate → auto approve-draft → 制作）。
- 公開は1日1話まで。未完成・品質不合格の話は公開しない。遅れた回をまとめて公開しない。公開時刻は「19:01以降、処理完了次第」（台帳の実際の時刻で報告）。
- YouTube の送信先は新チャンネル（active_channel=midnight、チャンネル ID UCm8qhXwyx3mC4whT5Sk3uDw で固定。ハンドル変更後も同じ）。第1・2話は非公開アップロード済みを再送せず公開し、Instagram は再投稿しない。
- 旧チャンネルの動画は、新チャンネルでその話の公開を確認した後に、その話だけ非公開（公開記録 PR のマージ後に auto post-publish が hide-legacy で行う。prompts/scheduled_auto.md）。削除は禁止。それ以外の旧チャンネルの変更はしない。
- TikTok・X・note の未投稿は制作・公開の停止理由にしない（次の話の関門は youtube_midnight と instagram の公開記録だけ）。
- 分析は読み取りだけ（公開7日後と月末。auto analytics）。取れない項目は未取得、行なしは原因未確定、目安未満は判断保留。有料の分析サービスは使わない。改善は1話に1つだけ試し production/experiments.json に記録。人物・世界観は変えない。
- ロック（auto lock-acquire）は UNSCRIPTED AI と共有。取れなければ停止して報告。別の実行のロックは外さない。
- 有料の画像生成の前に auto reserve で予約（作品別：自販機 月1,500円、全体3,000円のうち予備300円は使わない、見積もり1.15倍）。終わったら auto settle。予算超過・品質確認の不合格・費用や結果やロックの状態が不明なら、その場で停止して理由を報告する。自動の作り直し・再送はしない。課金結果が分からない画像生成も再試行しない。1話300円・画像$0.70も維持。予算配分は変えない。新規契約・入金・自動購入はしない。
- 対象は自販機の YouTube・Instagram だけ。承認ルール・予算・コード・ワークフロー・standing_approval.json・approvals.json・publish_calendar.json は変更しない。検証で本番の生成・投稿処理を試しに呼ばない（dry-run かテスト）。
- 最後の返答がスマホへの通知になる。3種類だけ: 公開完了／停止／例外承認（追加費用・運用変更が必要なときだけ。auto exception-request で番号付きの依頼を作り、「許可 A123」「却下 A123」の返信を求める）。通常の回は承認を求めない。
- 公開の報告では「タスク終了」と「公開先での公開確認」（YouTube で public を確認したか、Instagram の URL、旧動画の非公開の結果）を分けて書き、公開先で確認できなければ「停止」として報告する。あわせて今回の実費・月の残額。制作だけした日は短く「題名・公開予定日・費用と残額・PR」。
- 利用者がこの会話に「許可 A123」「却下 A123」「停止 midnight-vending-machine」「再開 midnight-vending-machine」と返信したら、auto exception-reply --text で記録し（PR でマージ）、結果を1文で返す。曖昧・期限切れ・内容が変わった依頼では進めない。
- 秘密情報を書かない。

# 予約タスクのリポジトリ設定と移行手順（2026-12-05 作成・未実施）

## 状況

- **2026-12-05 決定（最新）**: 既存タスクの編集画面に Repository 欄はない（利用者が確認）。会話のツールで作るタスクにはリポジトリを付けられない（確認済み、作った2件は削除）。公式資料（code.claude.com/docs/en/web-scheduled-tasks）では、claude.ai/code/routines の **New task → Set up manually** の作成画面で **Repository** と **Cloud environment** を同時に選べる（行が無ければ Advanced settings > General）。→ 利用者が PC で Code タスクを2つ新規作成し、最初は `docs/handoff/routine_prompts/check.md`（接続確認だけ）で Run now。GitHub と生成 API の両方が通ってから、Claude が本番の指示（同じフォルダの mvm.md / ailab.md）へ差し替える。自販機の旧タスク trig_01RVKQqsevZmmck4m4YfEKBT は切り替えまで有効のまま（既存動画の公開予定を維持）。
- **2026-12-05 追記（確認済みの制約）**: 会話からツールで作った予約タスクは、環境を指定できるが Repository を付けられない（midnight-vending-machine 環境で作った新タスクの実行で、OpenAI・Runway は 200、GitHub API・push は 403「not enabled for this session」）。既存タスクの環境はツールで変えられない。→ 利用者が claude.ai/code/routines で新タスクに Repository を追加する（下の A の手順。Cloud environment は midnight-vending-machine のまま）。
- 自販機（毎日19:01、trig_01McxSRHYJ9Hq68zJZr7KnJD）と UNSCRIPTED AI（毎週土曜21:01、trig_015vk21vHJJ9rgrA7C8F3Hm5）の予約タスクは、会話の中からツールで作成した。作成ツールにリポジトリの指定項目はない。
- 12/5 19:01 の自販機の実行で、gh api が 403、push が「このリポジトリはセッションの許可されたソースに入っていない」で拒否された（実行側の会話の報告）。GitHub 側に操作の記録はない。予約タスクの結果は「成功」だが、公開先では未公開。
- 公式ドキュメント（code.claude.com/docs/en/web-scheduled-tasks）: 作成時にリポジトリを選ばず予定トリガーだけにすると、claude.ai チャット用の予定タスクになる。リポジトリは Claude Code の予定タスクの作成・編集ダイアログ（claude.ai/code/routines → タスク → 名前の横のメニュー → Edit → Repository 行、または Advanced settings > General > Repository）で選ぶ。
- **未確認（訂正）**: 「既存タスクを編集すればリポジトリを追加できる」は確認できていない。iPhone のアプリ・Safari の編集画面には Repository の項目がない（利用者の確認）。PC の claude.ai/code/routines に既存タスクが表示されるか、その編集画面に Repository 行があるかは未確認。
- UNSCRIPTED AI は budget/exceptions.json で「停止」中（公開も有料制作もしない）。自販機は停止していない（予約実行はリポジトリに書けないため、公開・課金は起きず失敗する見込み）。

## PC で最初に確認すること（変更はまだしない）

1. claude.ai/code/routines を開き、一覧に上の2つのタスクがあるか。
2. ある場合: タスクを開き、名前の横のメニュー → Edit。Trigger の下か Advanced settings > General に **Repository** 行があるか。行の表示（「Picking a repository makes this a Claude Code task」など）をそのまま控える。
3. 表示された内容を Claude に伝える。どちらの道（A/B）かを決めてから操作する。

## A. 既存タスクに Repository を追加できる場合

1. Repository に airplane0726/midnight-vending-machine を選ぶ。Cloud environment は変えない。Save changes。
2. 2つのタスクとも同じ操作。
3. 確認は「そのタスク自身の実行」で行う（下の「接続確認のやり方」）。

## B. 追加できない場合（リポジトリ付きの Code タスクへ移行）

二重に動かさない順番:

1. **旧タスクを先に止める**: 旧タスクの詳細ページ上部の on/off スイッチを off（または Claude に「旧タスクを無効にして」と頼む。削除はしない）。止めたことを一覧で確認する。
2. **新タスクを作る**: claude.ai/code/routines → **New task**（メニューが出たら **Set up manually**）。
   - 名前: 旧タスクと区別できる名前（例「…（Code）」）
   - Repository: airplane0726/midnight-vending-machine
   - Cloud environment: 既定のまま（変更が必要かは未確認。変える前に Claude に確認）
   - Connectors: 不要なものは外す
   - Trigger: **最初は One-time にして未来の日時を入れない／または接続確認の時刻だけ**（本番の時刻はまだ入れない）
   - プロンプト: **最初は下の「接続確認用プロンプト」**を入れる
3. **接続確認**: 新タスクの **Run now**（利用者が押す）で接続確認用プロンプトを実行し、結果を確認する。
4. **本番に切り替え**: 成功したら Edit でプロンプトを下の本番用に差し替え、Trigger を本番の時刻（自販機 毎日19:01／UNSCRIPTED AI 毎週土曜21:01、Asia/Tokyo）にして Save changes。
5. **旧タスクは off のまま残す**（新タスクで1回の本番成功を確認してから、利用者の判断で削除）。
6. UNSCRIPTED AI は、新タスクの準備ができても利用者が「再開 unscripted-ai」と返信するまで停止のまま。

## 接続確認のやり方（公開・課金なし）

予約タスクと同じ環境・権限で確かめるため、**そのタスク自身の実行**で、次のプロンプトだけを動かす。通常の会話や別タスクでの成功は確認済みにしない。

```
これは接続確認だけ。公開・投稿・有料生成・ワークフローの起動・PR作成・ロック取得・main への変更はしない。
1. airplane0726/midnight-vending-machine を取得（clone/fetch）し、git log -1 origin/main を表示。
2. gh api repos/airplane0726/midnight-vending-machine --jq '.full_name,.permissions' と
   gh api "repos/airplane0726/midnight-vending-machine/actions/runs?per_page=1" --jq '.total_count'。
3. python3 -m storyengine auto lock-status --remote（読み取りのみ）。
4. 一時ブランチ claude/access-check-<UTC日時> に空コミットを push し、直ちに git push origin --delete で削除、git ls-remote で消えたことを確認（push で動くワークフローはない）。
5. 承認待ちが発生したか。
最後に「取得=○/×、API読取=○/×、ロック読取=○/×（状態）、書込=○/×、承認待ち=あり/なし、失敗はエラーの要点」だけを返す。
```

## 本番用プロンプト（旧タスクと同じ文面。移行時にそのまま使う）

- 自販機: 旧タスク trig_01McxSRHYJ9Hq68zJZr7KnJD のプロンプト（prompts/scheduled_auto.md の手順に従う）。
- UNSCRIPTED AI: 旧タスク trig_015vk21vHJJ9rgrA7C8F3Hm5 のプロンプト（prompts/scheduled_ailab.md の手順に従う）。
- 文面は Claude に「旧タスクのプロンプトを表示して」と頼めば一覧から取り出せる（このファイルには秘密情報を含まない要旨だけを残す）。
- 移行時に1点だけ追記する: 最後の報告で「タスク終了」と「公開先での公開確認」を分けて書き、公開先で確認できなければ「停止」として報告する。

## その他

- 接続確認用の旧タスク「予約実行の接続確認（投稿・課金なし）」（trig_01Wrg5Jnm8WqipfArN3J1MqF、12/5 20:50 に1回）も同じ作り方なので、リポジトリなしの状態の確認にしかならない。
- 予算・公開の承認ルールは変えない。

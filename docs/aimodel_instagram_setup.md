# AIモデル（moyur）の Instagram 連携と認証の登録手順

実装（PR #138〜#140）に合わせた手順。**利用者の操作**は【本人】と書いた所だけ。
トークン・パスワード・確認コードはチャットや Git に書かない（GitHub の Actions シークレットにだけ置く）。

## 実装が前提にしていること
- 方式: **Instagram Login**（`works/ai-model/config.json` の `login_mode: "instagram"`）。API は `graph.instagram.com`。
  権限は `instagram_business_basic`（名前・ID・投稿一覧）と `instagram_business_content_publish`（投稿）。
- 認証は Actions シークレットの2つだけ: `INSTAGRAM_AIMODEL_ACCESS_TOKEN`・`INSTAGRAM_AIMODEL_USER_ID`。
  自販機（`INSTAGRAM_*`）・UNSCRIPTED AI（`INSTAGRAM_AILAB_*`）のシークレットは読まない・上書きしない。
- 送り先の確認: Actions はトークンの持ち主（/me の user_id・username）と `INSTAGRAM_AIMODEL_USER_ID` を照合し、
  ユーザー名が config の候補（moyur.looks → moyur.lookbook）と違えば何もしない。

## 1. Instagram を「プロアカウント」にする【本人・iPhone】
- 開設したアカウントで「設定」→「アカウントの種類とツール」→「プロアカウントに切り替える」→ **クリエイター**（または ビジネス）。
  API で投稿できるのはプロアカウントだけ。Facebook ページとのリンクは Instagram Login では不要。
- 表示名「moyur｜AIコーデ日記」、自己紹介に「架空のAIモデルによるコーデ日記」。
- 二段階認証をオンにし、連絡先はモデル用のメール（iCloud「AIモデル」フォルダに振り分け済み）にする。

## 2. Meta の開発者アプリを用意する【本人・PC 推奨】
- **既存の「moyrr_s Auto Publisher」は使わない**: 自販機用（統合ログイン）で、Meta の公式資料では1つのアプリに置ける
  API 設定は1種類だけ。さらに 12/9 から API access blocked が続いている。
- developers.facebook.com →「マイアプリ」→「アプリを作成」→ 用途で「Instagram でメッセージとコンテンツを管理」→
  名前は例「moyur Publisher」。ビジネスポートフォリオは選ばなくてよい（選ぶなら Moyrrs 以外を推奨。Moyrrs 側の制限の影響を避ける）。
  ※ Facebook（Hieto Musya）は 12/10 に回復した直後。開発者画面で警告・制限が出たら、その文言を Claude に伝えて止める。
- 左メニュー「Instagram」→「**API setup with Instagram login**（Instagramログインを使用したAPI設定）」。
- 「アクセストークンを生成」欄で「アカウントを追加」→ 開設した moyur のアカウントでログイン・許可。
  権限に instagram_business_basic と instagram_business_content_publish が入っていることを確認。
- 開発モードのアプリでは、アプリの「役割」に moyur の Instagram をテスターとして追加し、Instagram 側の
  「設定」→「ウェブサイトのアクセス許可」→「アプリとウェブサイト」→「テスターへの招待」で承諾が必要な場合がある。

## 3. トークンと ID を GitHub に登録する【本人・PC】
- 同じ画面の「トークンを生成」でアクセストークン（長期・約60日有効）をコピー。**チャットに貼らない**。
- ユーザー ID: 同じ画面のアカウント欄に表示される Instagram のユーザー ID（数字）。
- GitHub → airplane0726/midnight-vending-machine →「Settings」→「Secrets and variables」→「Actions」→「New repository secret」:
  - `INSTAGRAM_AIMODEL_ACCESS_TOKEN` = コピーしたトークン
  - `INSTAGRAM_AIMODEL_USER_ID` = ユーザー ID（数字）
- 既存の同名シークレットがあれば上書きせず止めて Claude に伝える。
- 登録したら「登録した」とだけ Claude に伝える（値は伝えない）。

## 4. Claude が行う照合と初回投稿（LOOK 01 は手動で1回だけ）
1. Actions `aimodel-instagram` mode=inspect（読み取り）→ 実際のユーザー名・ID が候補と一致するか確認し、
   config の username・verified_username・verified_user_id に記録（main に入れる）。
2. mode=list で投稿一覧を確認（同じ1行目の投稿がないか）。
3. `python3 -m storyengine aimodel ig-post --post look01`（Actions mode=publish を1回だけ）。
   送信前に承認（動画・表紙・投稿文の sha256）と台帳（未送信）を確認する。結果が分からなければ再送せず list で照合する。
4. プロフィールからリールを開けることを確認し、公開 URL・投稿 ID・日本時間の投稿日時を `works/ai-model/ledger.json` に記録。

## 注意
- アプリ画面から作ったトークンは約60日で切れる（公式資料）。実装には自動更新がないので、期限前に作り直して登録し直す。
- Instagram の「AIで作成」ラベルは API で付けられないため、投稿文で AI の架空の人物であることを明記している。
- 画面の名前（日本語表記）は Meta の英語資料からの訳で、実際の表示と少し違うことがある。

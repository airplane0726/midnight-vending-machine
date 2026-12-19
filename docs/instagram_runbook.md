# Instagram 3アカウントの本人操作の手順（2026-12-13 作成）

本人の操作の前に、Claude が用意できる準備をまとめたもの。認証はアカウントごとに分け、混ぜない。
トークン・パスワード・確認コードはチャット・ログ・この文書に書かない。新しいアカウント作成・権限の追加・再投稿・追加課金はしない。

| アカウント | 作品 | シークレット（GitHub Actions） | Actions | 台帳 |
|---|---|---|---|---|
| @moyrr_s | 午前0時の自販機 | `INSTAGRAM_ACCESS_TOKEN`・`INSTAGRAM_USER_ID`（登録済み） | instagram-publish | series/midnight-vending-machine/publish/ledger.json `posts.instagram` |
| @moyrr_ailab | UNSCRIPTED AI | `INSTAGRAM_AILAB_ACCESS_TOKEN`・`INSTAGRAM_AILAB_USER_ID`（未登録） | ailab-instagram | works/unscripted-ai/ledger.json `posts.instagram_ailab` |
| @chiha_rur | AIモデル chiharu | `INSTAGRAM_AIMODEL_ACCESS_TOKEN`・`INSTAGRAM_AIMODEL_USER_ID`（未登録） | aimodel-instagram | works/ai-model/ledger.json `posts.<look>.instagram` |

## ① @moyrr_s：公式の復旧と API 制限の再確認

現状（記録）: 2026-12-09 から instagram-publish の最初の読み取りが HTTP 400・code 200・subcode 5258005「API access blocked」。
アプリ `moyrr_s Auto Publisher`（ビジネスポートフォリオ `Moyrrs`）の管理者の Facebook アカウントは本人確認が通らずロック中。
**因果は未確定**（時期は重なるが、subcode 5258005 の意味を公式資料で確認できていない。アプリ側の停止か Instagram アカウントの制限かは API の結果だけでは区別できない）。

本人の操作:
1. Instagram アプリで @moyrr_s にログインできるか、制限・警告の通知が出ていないかを見る（削除済みとは扱わない。新しいアカウントは作らない）。
2. Facebook は公式の回復手順だけで進める。本人確認（コード・自撮りなど）は本人が行う。2つ目の個人アカウントは作らない。
3. 回復できたら「回復した」とだけ Claude に伝える（値は送らない）。

Claude の確認（読み取りだけ）:
1. `instagram-publish` を inspect で起動 → ID とユーザー名が moyrr_s か。
2. 通れば find で投稿一覧と台帳（第1・2話 posted）を照合。未投稿の第3話から古い順に、auto tick の instagram_backlog が1本ずつ送る（1日5回の接続確認は継続中）。
3. まだ「API access blocked」なら、Meta の開発者画面でアプリ・ポートフォリオの状態（制限の通知）を本人と一緒に見る。トークンの作り直しは状態が分かってから。

## ② @moyrr_ailab・@chiha_rur：専用の認証を別々に登録

前提: どちらも Meta の開発者画面（developers.facebook.com）への Facebook ログインが必要。①の Facebook 回復が先。自販機のアプリ・トークンは使わない。

### @moyrr_ailab
- 方式: 統合ログイン（graph.facebook.com。コードは login_mode=unified）。
- 本人の操作: Meta の開発者画面で @moyrr_ailab 用にトークンを発行し、GitHub → Settings → Secrets and variables → Actions に `INSTAGRAM_AILAB_ACCESS_TOKEN`・`INSTAGRAM_AILAB_USER_ID`（数字の Instagram ID）の2つを新規登録。「登録した」とだけ伝える。
- アカウント照合（Claude）: `ailab ig-inspect` → ユーザー名が moyrr_ailab であること。合えば config の `instagram.verified_username` を記録（PR）。違えば何も送らない。
- 初回の予約テスト（合格条件）: 次の承認済み回（第3回、YouTube 公開の記録後）を `ig-check` → `ig-post` で1回だけ → 投稿 URL を確認 → 台帳 `posts.instagram_ailab` に記録。結果不明なら再送せず `ig-reconcile`。第1・2回は手動で記録済みのため送らない。

### @chiha_rur
- 方式: Instagram ログイン（graph.instagram.com、権限 instagram_business_basic・instagram_business_content_publish）。
- 本人の操作: Meta の開発者画面で chiharu 用のアプリ（自販機のアプリとは別）を作り、@chiha_rur を追加して権限を許可 → `INSTAGRAM_AIMODEL_ACCESS_TOKEN`・`INSTAGRAM_AIMODEL_USER_ID` の2つを登録。「登録した」とだけ伝える。
- アカウント照合（Claude）: `aimodel ig-inspect` → ユーザー名 chiha_rur と ID が一致すること。合えば config の `verified_username`・`verified_user_id` を記録（PR）。
- 初回の予約テスト（合格条件）: 次の承認済み LOOK（LOOK 03。費用承認待ち）に承認と publish_at を付け、時刻を過ぎた auto tick が1回だけ送る → URL 確認 → 台帳に記録。LOOK 01・02 は送らない。

## ③ アプリ内の日時指定（2アカウントとも実機で未確認）

- 公式ヘルプ「How to create and manage scheduled posts and Reels on Instagram」（help.instagram.com/iphone-app/439971288310029）の検索結果の抜粋で確認した条件（2026-12-13。本文はこの環境から全文を開けなかった）: プロアカウントが必要・1日25件まで・75日先まで。商品タグ・コラボ投稿・Facebook への同時投稿などは予約と併用できない。
- 確認項目:
  - アカウントの種類（設定 →「アカウントの種類とツール」）: @chiha_rur はクリエイターとして作成（記録）、@moyrr_ailab は未確認。
  - リールの投稿画面の「詳細設定（その他のオプション）」に「予約設定」が出るか、日時を選べるか。
  - 予約後に作成メニューの「予約済み」で一覧・変更・取り消しができるか。
- 予約はアプリでの本人操作（Claude は操作できない）。公開後に Claude が URL を確認して台帳に記録する。

## 承認済み素材がそろったときの受け渡し
- 置き場所: Google ドライブの作品別フォルダ（「UNSCRIPTED AI」「AIモデル」、自販機は既存の保存先）に、動画（承認版、sha256 を記録）・表紙・投稿文（コピー用のテキスト）を1か所にまとめる。
- 本人への連絡は1通: 投稿先アカウント・ファイル名・投稿文・予約する日時・AI ラベルの指定だけ。

## 参考: chiharu の YouTube（候補の確認まで。作成しない）
- 現状: youtube-publish の送信先は legacy・midnight・ailab の3つだけで、chiharu 用チャンネルの登録はない。
- 候補（空き状況は未確認）: チャンネル名「chiharu｜AIコーデ日記」、ハンドル @chiha_rur（Instagram と同じ）／@chiharu.looks。作るかどうか・作成は本人の判断。作った場合も認証は既存の YOUTUBE_* とは別のシークレットにする。

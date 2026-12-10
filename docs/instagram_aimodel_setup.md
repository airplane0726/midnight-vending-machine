# AIモデル「moyur」の Instagram 連携（専用。2026-12-10）

実装: `storyengine/aimodel_instagram.py`・Actions `aimodel-instagram`（PR #138〜#140）。
自販機（@moyrr_s）・UNSCRIPTED AI（@moyrr_ailab）の認証は読まない・使わない。トークン・パスワード・確認コードはチャットに書かない。

## 実装が前提にしていること
- 認証方式: **Instagram Login**（`works/ai-model/config.json` の `login_mode: instagram`。API は graph.instagram.com）。
  権限は **instagram_business_basic**（読み取り）と **instagram_business_content_publish**（投稿）。利用者の指定どおり。
  Meta の公式資料はこの環境から開けないため照合していない。画面名・手順は Meta 側で変わることがある。
- シークレットは2つだけ（GitHub Actions）:
  - `INSTAGRAM_AIMODEL_ACCESS_TOKEN` … 新アカウント用のアクセストークン
  - `INSTAGRAM_AIMODEL_USER_ID` … 新アカウントの Instagram アカウント ID（数字だけ）
- 照合: Actions が `/me` を読み、返った user_id がシークレットの ID と同じで、ユーザー名が moyur.looks か moyur.lookbook のときだけ先へ進む。
  違えば何もしない（ID が違うときは、実際の ID をエラー文に出す。ID は秘密ではない）。
- 動画の受け渡しは既存の Drive 用シークレット（GOOGLE_*）を使う。触らない。

## 本人の操作（順番どおり）
1. **Instagram アプリ（iPhone）**: 新アカウントを開設（表示名「moyur｜AIコーデ日記」、プロフィール「架空のAIモデルによるコーデ日記」）。
   設定 →「アカウントの種類とツール」→「プロアカウントに切り替える」→ クリエイター（またはビジネス）。Facebook ページとのリンクは不要（Instagram Login のため）。
2. **developers.facebook.com（パソコンのブラウザ推奨）**: 新しいアプリを作る（自販機の「moyr_s Auto Publisher」は使わない。名前の例「moyur Publisher」）。
   ユースケースで Instagram（Instagram API ／ Instagram ログイン）を選び、「API の設定（Instagram ログイン）」で新アカウントを追加。
   - Facebook へのログインを求められ、ロック中のアカウントの回復画面（「回復方法を選択」など）が出たら、コードを送らずに止めて Claude に知らせる。
   - 「Instagram テスター」として新アカウントを追加した場合は、Instagram アプリ側で招待を承認する（設定 →「ウェブサイトのアクセス許可」→「アプリとウェブサイト」→「テスターへの招待」）。
   - 権限 instagram_business_basic・instagram_business_content_publish を許可してトークンを発行する。画面に出るアカウント ID（数字）を控える。
3. **GitHub（Safari のデスクトップ用サイト、またはパソコン）**: リポジトリ → Settings → Secrets and variables → Actions → New repository secret。
   名前を正確に `INSTAGRAM_AIMODEL_ACCESS_TOKEN`・`INSTAGRAM_AIMODEL_USER_ID` として2つ登録（既存の INSTAGRAM_*・INSTAGRAM_AILAB_* は変更しない）。
4. Claude に「登録した」と、開設したユーザー名だけを伝える（値は送らない）。

## Claude が行うこと（登録の連絡の後）
1. `aimodel ig-inspect` で実際のユーザー名と ID を読む → config の username・verified_username・verified_user_id に記録（PR）。
2. `aimodel ig-list`・`ig-find --post look01` で投稿一覧に LOOK 01 がないことを確認。
3. `aimodel ig-post --post look01` で1回だけ投稿 → プロフィールから開ける URL・投稿 ID・日本時間の投稿日時を `works/ai-model/ledger.json` に記録。
   結果が分からなければ再送せず、投稿一覧を読み直して照合する。
- トークンの有効期限: Instagram Login のトークンは期限付き（期限・更新方法は発行画面で確認）。期限が切れたら同じ名前のシークレットを上書きするだけ（コードの変更は不要）。

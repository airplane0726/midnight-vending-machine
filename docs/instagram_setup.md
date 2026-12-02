# Instagram 自動投稿の準備（2026-12-02 更新）

完成動画を利用者が承認してから投稿し、公開 URL を記録する。今回接続した方式は **Instagram API with Unified Login（統合ログイン）**。

## 接続済みの設定

- Instagram: `@moyrr_s`（ID `17841413071791671`）
- Meta アプリ: `moyrr_s Auto Publisher`（ID `2942563016107410`）
- ビジネスポートフォリオ: `Moyrrs`（ID `1154643450783111`）
- ログイン設定: `1478344041103211`
- 許可した権限: `instagram_basic`、`instagram_content_publish`、`instagram_manage_messages`
- メッセージ権限は現在の統合ログイン設定で必須。投稿プログラムでは DM を読まず、送らない。
- 広告の権限・広告アカウントはログイン設定から除外した。
- テスター招待の承諾、Moyrrs へのアカウント追加、ログインでの権限許可を完了。
- `INSTAGRAM_ACCESS_TOKEN` と `INSTAGRAM_USER_ID` を GitHub Actions の暗号化シークレットに保存済み。値はこの文書・コードに記載しない。

## 統合ログインへの対応

統合ログインの API ホストは `graph.facebook.com`。`/me` は Instagram 本人ではなく Business Integration System User を指すため、`INSTAGRAM_USER_ID` を必須にして、`/{instagram-id}?fields=id,username` で投稿先を確認する。ID とユーザー名を確認できなければ停止する。

API バージョンは `v27.0`（2026-12-02 の公式資料に合わせたもの）。旧 Instagram ログインを使う場合だけ `INSTAGRAM_LOGIN_MODE=instagram` とし、`graph.instagram.com` と旧 `/me` を使用する。Actions は明示的に `unified` を指定する。

トークンの有効期限は発行時の設定による。旧 Instagram ログインの「60日」「refresh_access_token」を統合ログインに適用しない。期限・更新方式は Meta のログイン設定と公式の Authentication 資料で確認する。

## 接続確認（公開・動画送信なし）

Actions の `instagram-publish` を次の入力で **手動** 起動する。

- mode: `inspect`（既定値）
- request_id: 任意の16進32文字
- episode / sha: 空欄でよい

`inspect` は Instagram のアカウント情報と `content_publishing_limit` に GET を送るだけ。Google ドライブのシークレットを渡さず、動画の取得・公開リンクの作成・コンテナ作成・投稿・承認台帳の変更をしない。結果はトークンを含まない `INSTAGRAM_RESULT <依頼ID> <JSON>` に出す。

ローカルでは `python3 -m storyengine instagram inspect --request-id <ID>`。実際の認証情報は Actions にだけ置く。

## 投稿の手順

1. 利用者が投稿版を確認し、`publish approve` で sha256 に結び付けて承認する。
2. `instagram plan` で話数・sha・保存先を確認する。
3. Actions の mode=`check` で承認済み・未投稿・動画の一致を確かめる。
4. mode=`container` で取り込みだけを確認する（公開しない）。Google ドライブの投稿版・表紙に一時的な公開リンクを付け、終了時に外す。
5. 利用者が「投稿してよい」と明示してから mode=`publish` を起動する。
6. 結果の URL と ID を `instagram record` で台帳へ記録する。二重記録は拒否する。

`check` / `container` / `publish` は話数と承認済み sha256 の先頭16文字以上が必要。スケジュール実行は追加していない。失敗時の自動再送・再生成はしない。

## 未確認の範囲

- 実アカウントでの `inspect` 成功は Actions の実行結果で確認する。
- Google ドライブの公開リンクから Meta が動画を取得できるか、開発モードでの取り込み・実公開はまだ未確認。
- 読み取り確認だけでは投稿権限の実際の動作までは証明できない。

## 公式資料

- [Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/)
- [Get started（アカウント ID と /me の違い）](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started)
- [Authentication and access tokens](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication)
- [Content Publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing)


## 実行記録（2026-12-02）

15:18 JST、修正ブランチ 6d6dacb で inspect を1回実行し成功。@moyrr_s、login_mode=unified、status=inspected、quota_total=100、quota_usage=0 を確認した。Post to Instagram はスキップ。動画送信・公開・公開リンク作成・台帳変更は行っていない。

実行: https://github.com/airplane0726/midnight-vending-machine/actions/runs/46823581341
依頼 ID: ad029fed3471450e9ee3b86cb327d902

検証: Instagram 関連13件成功。全体146件中142件成功、4件は実行環境の指定フォント ipag.ttf 不在で停止（表紙・投稿パッケージ関連）。

## 第1話の公開とプロフィール整備（2026-12-02）

利用者がプロフィール修正後の第1話公開を承認。表示名を moyrr_s、自己紹介を作品用の137文字に変更。トプ画は本人指定で維持。以前の写真6件は本人確認後に一括アーカイブし、投稿一覧が空になったことを確認した。専用リンク欄は Web 編集不可（スマホアプリでの変更が必要）なので未追加。

- PR #8 を main へ反映（193336642b20d604c9b06b71714c04076b8c6b3a）。
- check は1回成功。動画の sha256 と承認を照合。https://github.com/airplane0726/midnight-vending-machine/actions/runs/46858942894
- publish は1回実行して成功。取り込みを待ってから公開し、一時共有リンクの解除失敗の警告はなし。https://github.com/airplane0726/midnight-vending-machine/actions/runs/46859319654
- 公開 URL: https://www.instagram.com/reel/DgcUWxWzUQ9/
- media_id: 18106232528374711 / container_id: 18184575478435727
- request_id: 7ba902dec31840ed95c245033235a37f
- 投稿ページで @moyrr_s と第1話の投稿文を確認。生成や動画の作り直しなし。
- ローカルに動画がなく instagram record は停止したため、Actions の公開成功結果に含まれる sha256・話数・作者名を承認台帳と manifest に照合し、実際の公開ページも確認してから台帳に記録した。秘密情報は保存していない。

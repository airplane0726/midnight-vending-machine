# 新チャンネル用 YouTube トークンの暗号化発行（youtube-token）

自販機の新チャンネル「午前0時の自販機」（`UCm8qhXwyx3mC4whT5Sk3uDw`、@moyrr_midnight）の
リフレッシュトークンを、既存の OAuth クライアント（Actions シークレット `YOUTUBE_CLIENT_ID` / `YOUTUBE_CLIENT_SECRET`）で発行し、
新しいシークレット `YOUTUBE_MIDNIGHT_REFRESH_TOKEN` に登録するための仕組み。

既存のクライアントのシークレットは Google Cloud で再表示できないため、OAuth Playground には入れられない。
そこで「認可コードの交換」だけを Actions の中で行い、入出力をすべて暗号化する。

- ワークフロー: `.github/workflows/youtube-token.yml`（手動起動のみ）
- 補助ページ: `docs/oauth-site/youtube-token.html`（＋ `youtube-token-crypto.js`、`youtube-token-page.js`）
- テスト: `tests/test_youtube_token.py`（ワークフローの Python と補助ページの暗号処理を、そのまま模擬サーバーで往復させる）

## 秘密情報がどこを通り、どこに保存されるか

| 情報 | 通る場所 | 保存される場所 | ログ・入力・成果物 |
|---|---|---|---|
| クライアント ID・シークレット | Actions のシークレット → ランナーの環境変数 → Google のトークン窓口 | 既存の Actions シークレットのまま（読むだけ。変更しない） | 出さない |
| 認可コード（使い捨て・約10分） | Google → OAuth Playground のアドレス欄 → 補助ページ（伏せ字の入力欄）→ **ランナーの公開鍵で暗号化** → Issue コメント（暗号文）→ ランナーで復号 → Google | どこにも保存しない（コメントは読んだら削除。入力欄は暗号化後に消す） | 暗号文だけ |
| アクセストークン（1時間） | Google → ランナーのメモリ（チャンネル ID の確認にだけ使う） | 保存しない | 出さない |
| リフレッシュトークン | Google → ランナーのメモリ → **依頼者の公開鍵で暗号化** → ログ（暗号文）→ 補助ページで復号 → クリップボード → 利用者が GitHub に貼る | Actions シークレット `YOUTUBE_MIDNIGHT_REFRESH_TOKEN` だけ | 暗号文だけ。画面にも出さない |
| ランナーの秘密鍵（RSA 3072） | ランナー内で作成 | ランナーの一時ディレクトリ（権限 700）。終了時に削除 | 出さない（公開鍵だけログへ） |
| 依頼者の秘密鍵（RSA 3072） | 補助ページで作成（Web Crypto、取り出し不可 `extractable=false`） | そのタブのメモリだけ。閉じると消える | 出さない |

ワークフローの権限は `issues: write`（暗号化コメントを読む・消すため）だけ。リポジトリの中身・シークレット・成果物・キャッシュには触れない。
GITHUB_TOKEN にはシークレットを書き込む権限がないため、登録は必ず利用者が画面で行う。

## 鍵の受け渡し

1. **依頼者 → ランナー（公開鍵）**: 補助ページが依頼者の鍵を作り、公開鍵（PEM を base64）を Actions の入力 `public_key` に渡す。公開してよい値。
2. **ランナー → 依頼者（公開鍵）**: ランナーが実行ごとに使い捨ての鍵を作り、公開鍵だけをログに `YT_RUNNER_PUBKEY <依頼ID> <base64>` と出す。
3. **依頼者 → ランナー（認可コード）**: 補助ページがランナーの公開鍵で認可コードを暗号化し、`YT_CODE_ENVELOPE <依頼ID> <暗号文>` を作る。
   利用者が指定の Issue にコメントする。ランナーはリポジトリ所有者のコメントだけを読み、復号したらコメントを削除する。
4. **ランナー → 依頼者（トークン）**: ランナーが依頼者の公開鍵でトークンを暗号化し、`YT_TOKEN_ENVELOPE <依頼ID> <暗号文>` をログに出す。
   補助ページが秘密鍵で開き、チャンネル ID と権限を照合してからクリップボードへ入れる。

暗号の形式（両方向とも同じ。drive-token と同じ形）: 64バイトの鍵を RSA-OAEP（SHA-256）で包み、本文は AES-256-CBC、
改ざん検出は HMAC-SHA256（暗号化してから MAC）。依頼 ID・用途・発行時刻を MAC の対象に入れ、別の依頼や古い暗号文を拒否する。

## 確認していること（どれかが合わなければ、得た値を捨てて止まる）

失敗したときは、得た値を返さず・保存せず、ランナーのメモリから捨てて止まる。**Google の revoke（取り消し）は自動では呼ばない。**
Google の案内では、取り消しは同じクライアント（プロジェクト）のほかの認証にも影響しうるため。
誤ったチャンネルで許可してしまった場合など、連携を外したいときは利用者が Google アカウントの
「サードパーティ製のアプリとサービス」で判断して外す（そのときは旧チャンネル・Drive への影響を先に確認する）。


- 交換で得た権限に `youtube.upload`・`youtube.readonly`・`youtube.force-ssl` の3つがそろっている
- リフレッシュトークンが発行されている（許可画面は `access_type=offline`・`prompt=consent`）
- `channels.list?mine=true` のチャンネル ID がちょうど `UCm8qhXwyx3mC4whT5Sk3uDw` の1つだけ
  （旧チャンネル `UCGznhN3RnFBtcNFat21hQNA` や UNSCRIPTED AI を選んだ場合は、値を捨てて失敗）
- 戻り先 URL の `state` が依頼 ID と一致する（補助ページで確認）

交換は1回だけで、失敗しても自動で再試行しない。待ち時間は最大15分（コメントが来なければ失敗で止まる）。

## 手順（実行は利用者の了承後）

1. 補助ページを開く。モジュールのスクリプトを使うため `file://` では動かない。
   GitHub Pages で `docs/oauth-site` を公開していればその URL、なければ手元で
   `python3 -m http.server -d docs/oauth-site 8000` → `http://localhost:8000/youtube-token.html`。
2. 「作る」で依頼 ID と公開鍵を作る。
3. 受け渡し用の Issue を1つ作る（本文は空でよい）。
4. Actions の youtube-token を、request_id・public_key・issue_number を入れて起動する。
5. ログの `YT_RUNNER_PUBKEY …` の行を補助ページに貼る。
6. 補助ページにクライアント ID を入れて「許可の画面を開く」→ **「午前0時の自販機」を選んで許可** → 戻り先の URL を補助ページの伏せ字欄に貼る。
   （戻り先の OAuth Playground は自分のクライアントで交換しようとして失敗するが、影響はない）
7. 「暗号化してクリップボードへ」→ Issue にそのままコメントする（15分以内）。
8. ログに `YT_TOKEN_OK channel=UCm8qhXwyx3mC4whT5Sk3uDw` と `YT_TOKEN_ENVELOPE …` が出たら、その行を補助ページに貼って「開いてクリップボードへ」。
9. GitHub → Settings → Secrets and variables → Actions → New repository secret。名前 `YOUTUBE_MIDNIGHT_REFRESH_TOKEN`
   （同じ名前がもうあれば上書きせず止める）。値にクリップボードを貼って保存し、クリップボードを別の文字で上書きする。補助ページのタブを閉じる。
10. 確認は youtube-publish の whoami（channel=midnight、読み取りだけ）で行う。アップロード・公開はしない。

失敗したときは、そのまま止める。もう一度行うときは 2 からやり直す（鍵・依頼 ID は毎回新しく作る）。

## 利用者の操作を最少にする進め方（Claude in Chrome とクラウドのセッションで代行する場合）

補助ページの処理を Claude in Chrome がタブの中に直接読み込んで動かす。ページの公開（GitHub Pages）やローカルのサーバーは不要。
秘密の値（認可コード・トークン・秘密鍵）は、それぞれのタブの中だけで扱い、Claude の会話・ログには公開鍵・暗号文・チャンネル ID・成否だけが出る。

| 順 | 誰が | 内容 |
|---|---|---|
| 0 | 利用者 | PR をマージしてよいと伝える（ワークフローは main にないと起動できない） |
| 1 | Claude | 受け渡し用の Issue を作る（クラウドのセッション、所有者のアカウント） |
| 2 | Claude | GitHub の新しいシークレットの画面を開き、名前に YOUTUBE_MIDNIGHT_REFRESH_TOKEN を入れる（同名があれば止める）。このタブに補助処理を読み込み、依頼者の鍵（取り出し不可）を作る。公開鍵と依頼 ID だけを受け取る |
| 3 | Claude | youtube-token を起動し、ログから YT_RUNNER_PUBKEY の行を受け取る |
| 4 | Claude | 別のタブで Google Cloud のクライアント画面からクライアント ID をタブの中だけで読み、許可の画面へ移る（ID は会話に出さない） |
| 5 | **利用者** | **「午前0時の自販機」を選んで許可する** |
| 6 | Claude | 戻り先（OAuth Playground）のタブの中で、アドレス欄の code をランナーの公開鍵で暗号化し、暗号文だけを受け取って Issue にコメントする |
| 7 | Claude | ログの YT_TOKEN_OK と YT_TOKEN_ENVELOPE を確認し、2 のタブの中で復号・照合して、値の欄に入れる（値は会話に出さない。画面の撮影もしない） |
| 8 | **利用者** | **「Add secret」を押す**（値をクリップボード経由で自分で貼りたい場合は、7 で欄に入れずクリップボードへ移す） |
| 9 | Claude | 名前が一覧にあることだけ確認し、補助処理を読み込んだタブを閉じる。youtube-publish の whoami（channel=midnight、読み取りだけ）は、利用者の了承後に行う |

利用者の操作は 0・5・8 の3回。失敗したらその場で止まり、自動ではやり直さない。

## 失敗したときの手がかり（2026-12-04 追加）

- 交換に失敗すると、ログに `token endpoint HTTP <番号> error=<種類> (not retried)` と出る。種類は既知の名前（invalid_grant、invalid_client、redirect_uri_mismatch など）だけで、それ以外は `other`。Google のエラー本文や説明文は出さない。
- 実行の最初に `YT_TOKEN_INFO client_fp=<8桁>` を出す。これは Actions シークレットのクライアント ID の SHA-256 の先頭8桁で、認可 URL に使ったクライアント ID のハッシュと比べて、同じクライアントかを確かめる（ID そのものは出さない）。
- 認可コードは数分で失効し、1回しか使えない。許可して Playground に戻ったら、すぐに暗号化して Issue に送る。途中でブラウザーの接続が切れたら、その回は使わずに止める。

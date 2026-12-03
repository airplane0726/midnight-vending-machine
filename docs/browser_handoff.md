# ブラウザー側（Claude in Chrome のサイドパネル）への引き継ぎ

作業者: 利用者の PC の Chrome で動く Claude（サイドパネル）。クラウド側の作業は GitHub の docs/HANDOFF.md を正とする。

## 守ること
- パスワード・確認コード・2段階認証・規約への同意・本人確認は**利用者が入力・操作する**。Claude はその画面で止まって利用者に渡す
- 秘密情報（パスワード、トークン、確認コード）をチャット・メモ・GitHub に書かない
- 本人用の Google／Apple のログインメールは変更しない。個人用 Facebook や Apple／Google の情報を一括変更しない
- 動画・再生リスト・投稿を削除しない。チャンネルやアカウントを重複して作らない（先に一覧で確かめる）
- 新規契約・購入・広告・有料機能の申し込みをしない
- 画面で確かめられなかったことは「未確認」と書く（完了扱いにしない）

## 1. iCloud のメールエイリアス（確認だけ。作り直さない）
icloud.com → メール → 設定 → アカウント（または iPhone/Mac のメール設定）で、次の2つがあり有効か確かめる。
- 自販機用: moyrr.midnight@icloud.com
- AI 実験用: moyrr.ailab@icloud.com
各エイリアス宛ての確認メール（下の手順で届くもの）が同じ受信箱に届くことも確かめる。

## 2. YouTube（同じ Google アカウント内で3チャンネル）
1. youtube.com → アカウント切り替え →「すべてのチャンネル」で一覧を記録（名前・ハンドル・チャンネル ID・登録者数・動画数）。
   チャンネル ID は YouTube Studio → 設定 → チャンネル → 詳細設定、または youtube.com/account_advanced
2. UNSCRIPTED AI（ID UC8WV84HPTfKe48jRAqjCI7A）の実際の名前とハンドルを記録
3. 本人用: 今 @moyrr_s のチャンネル（第1・2話がある）のハンドルを s_moyur に変更できるか確認し、利用者の了承を得てから変更
   （youtube.com/handle）。**動画・再生リストは消さない**
4. 自販機用: 「チャンネルを作成」（ブランドアカウントの新チャンネル）。名前の案「午前0時の自販機」。
   ハンドルは @moyrr_s が使えるならそれ（Instagram と説明文のリンクがそのまま正しくなる）。使えなければ候補を利用者に示して止まる
5. 各チャンネルの YouTube Studio → カスタマイズ → 基本情報 → 連絡先（ビジネス用メール）:
   自販機用 = moyrr.midnight@icloud.com、UNSCRIPTED AI = moyrr.ailab@icloud.com。本人用は変えない
6. 結果をまとめて、クラウド側（Claude Code のセッション）へ貼る: チャンネル名・ハンドル・ID（秘密情報は含めない）

## 3. YouTube の送信用トークン（自販機の新チャンネル。サイドパネルが操作し、ログイン・同意だけ利用者）
前提: 2 で自販機用の新チャンネルができていること。既存の `YOUTUBE_REFRESH_TOKEN`（旧チャンネル）・Drive 用の `GOOGLE_*` は触らない。
1. https://developers.google.com/oauthplayground を開く → 右上の歯車 →「Use your own OAuth credentials」にチェック。
   クライアント ID とシークレットは既存のもの（GitHub には保存済みで読み出せない）。**利用者がその場で入力する**（Claude は入力しない・読まない）
2. Step 1 の入力欄に `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.force-ssl` を入れて（force-ssl は公開範囲の変更・再生リストに必要。2026-12-03 に API の公式定義で確認）「Authorize APIs」
3. **利用者**が Google アカウントを選び、チャンネル選択で**自販機の新チャンネル**を選んで許可（本人用・UNSCRIPTED AI を選ばない）
4. Step 2 の「Exchange authorization code for tokens」を押す
5. 別のタブで GitHub → airplane0726/midnight-vending-machine → Settings → Secrets and variables → Actions →
   New repository secret、名前 `YOUTUBE_MIDNIGHT_REFRESH_TOKEN`（既存の名前と同じなら止まる。上書きしない）
6. Playground の Refresh token 欄をクリック → 全選択・コピー（キーボード操作）→ GitHub の値の欄に貼り付け → Add secret。
   **トークンの文字列を読み上げ・要約・メモ・チャットに書かない**。GitHub の再認証（パスワード・2段階）は利用者
7. Playground の歯車で「Use your own OAuth credentials」を外し、タブを閉じる。完了したら「登録した」とだけクラウド側へ伝える
   （クラウド側が読み取りだけの whoami で新チャンネルの ID を確かめる）
UNSCRIPTED AI 用（`YOUTUBE_AILAB_REFRESH_TOKEN`）は、公開の承認後に同じ手順で（3 で UNSCRIPTED AI を選ぶ）。

## 4. Instagram
1. @moyrr_s（自販機用として維持）: 設定 → アカウントセンター → 個人の情報 → 連絡先情報 で moyrr.midnight@icloud.com を追加し、
   届いた確認コードを利用者が入力。確認できたら旧メールの扱い（残す／外す）を利用者に聞く。Facebook の情報は変えない
2. UNSCRIPTED AI（新規）: ログアウト状態または「アカウントを追加」→ 新規登録、メール moyrr.ailab@icloud.com。
   表示名 UNSCRIPTED AI。ユーザー名は YouTube のハンドルと同じものを優先（空いていなければ候補を示して止まる）。
   パスワード・誕生日・規約同意・確認コードは利用者が入力。プロアカウント（クリエイター）への切り替えは利用者に確認してから
3. 結果（ユーザー名・表示名・登録メールの変更ができたか）をクラウド側へ貼る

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

## 3. YouTube の送信用トークン（自販機の新チャンネル。利用者の操作）
docs/youtube_setup.md の手順（OAuth Playground）で、**ログイン後のアカウント選択で自販機の新チャンネルを選んで**
リフレッシュトークンを発行し、GitHub → Settings → Secrets and variables → Actions に
`YOUTUBE_MIDNIGHT_REFRESH_TOKEN` として利用者が貼る。既存の `YOUTUBE_REFRESH_TOKEN`（旧チャンネル）は上書きしない。
トークンはチャットに貼らない。UNSCRIPTED AI 用（`YOUTUBE_AILAB_REFRESH_TOKEN`）は公開の承認後でよい。

## 4. Instagram
1. @moyrr_s（自販機用として維持）: 設定 → アカウントセンター → 個人の情報 → 連絡先情報 で moyrr.midnight@icloud.com を追加し、
   届いた確認コードを利用者が入力。確認できたら旧メールの扱い（残す／外す）を利用者に聞く。Facebook の情報は変えない
2. UNSCRIPTED AI（新規）: ログアウト状態または「アカウントを追加」→ 新規登録、メール moyrr.ailab@icloud.com。
   表示名 UNSCRIPTED AI。ユーザー名は YouTube のハンドルと同じものを優先（空いていなければ候補を示して止まる）。
   パスワード・誕生日・規約同意・確認コードは利用者が入力。プロアカウント（クリエイター）への切り替えは利用者に確認してから
3. 結果（ユーザー名・表示名・登録メールの変更ができたか）をクラウド側へ貼る

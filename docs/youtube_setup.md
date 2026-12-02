# YouTube 投稿の準備（2026-11-30 時点）

目標: 「完成動画を利用者が承認 → GitHub Actions から **非公開** でアップロード → 利用者が YouTube の画面で確認して公開」。
追加費用は 0 円。Google ドライブ用の認証（GOOGLE_* のシークレット）は変更しない。

## しくみ

```
利用者が承認（publish approve）
  ↓
GitHub Actions「youtube-publish」を手動で起動（入力: 話数・sha・段階・依頼ID）
  1. 承認台帳を確認（承認済み・sha 一致・未投稿でなければ止める）
  2. Google ドライブから投稿版を取り寄せ、承認した中身と sha256 で照合（Drive 用のシークレットを使う）
  3. YouTube 用のリフレッシュトークンで短時間のアクセストークンを得る（YouTube 用のシークレットを使う）
  4. 送り先のチャンネル（@moyrr_s）を確認
  5. 段階が upload のときだけ、非公開でアップロード（タイトル・説明・タグは publish/epNNN/youtube.md）
  ↓
結果の1行（YOUTUBE_RESULT）に動画の URL。利用者が YouTube Studio で確認して公開したら、publish record で記録
```

段階（mode）: `check`（確認だけ・動画は送らない）／`upload`（非公開でアップロード）。失敗しても自動で作り直さない。

## 認証の方式（スマホで完結）

Google の **OAuth 2.0 Playground** に、作成中のウェブ アプリケーションのクライアントを設定して承認し、
**リフレッシュトークン** を GitHub の Actions シークレットに保存する。Google ドライブと同じ方式。

- 登録するリダイレクト URI（承認済みのリダイレクト URI）: **`https://developers.google.com/oauthplayground`**
- 承認済みの JavaScript 生成元: 空欄でよい
- スコープ（必要最小限）:
  - `https://www.googleapis.com/auth/youtube.upload`（動画のアップロード）
  - `https://www.googleapis.com/auth/youtube.readonly`（送り先のチャンネル名の確認）
- GitHub の Actions シークレット（Drive 用とは別の名前。値は会話に貼らない）:
  - `YOUTUBE_CLIENT_ID`
  - `YOUTUBE_CLIENT_SECRET`
  - `YOUTUBE_REFRESH_TOKEN`

## 利用者の操作（1つずつ）

1. **OAuth クライアントを作る**（Google Cloud コンソール → API とサービス → 認証情報 → OAuth クライアント ID を作成）
   - 種類: ウェブ アプリケーション、名前: 例「moyrr-youtube」
   - 承認済みのリダイレクト URI に `https://developers.google.com/oauthplayground` を1つだけ追加して作成
   - 表示されたクライアント ID とシークレットを、その場で GitHub の Actions シークレット `YOUTUBE_CLIENT_ID`・`YOUTUBE_CLIENT_SECRET` に登録
     （シークレットは作成直後にしか表示されない場合がある）
2. **同意画面にスコープを追加する**（Google Auth Platform → データアクセス）
   - `youtube.upload` と `youtube.readonly` を追加して保存
   - 対象（オーディエンス）は Drive と同じ設定のままでよい。テスト中の外部向けアプリの場合はリフレッシュトークンが7日で切れるので、
     その場合は知らせてください（Drive で確認した設定と同じなら問題なし）
3. **スマホで承認する**（ブラウザで https://developers.google.com/oauthplayground を開く。表示が崩れる場合は「PC版サイト」表示）
   - 右上の歯車 →「Use your own OAuth credentials」にチェック → 1 のクライアント ID とシークレットを入力（Google のページへの入力。会話には貼らない）
   - Step 1 の入力欄に、上の2つのスコープを空白区切りで入れて「Authorize APIs」
   - Google アカウントを選び、**チャンネル @moyrr_s** を選んで許可（ブランドアカウントの場合、チャンネルの選択画面が出る）
   - Step 2 で「Exchange authorization code for tokens」→ 表示された **Refresh token** を GitHub の `YOUTUBE_REFRESH_TOKEN` に登録
4. **このブランチを main に取り込む**（ワークフローは main にあるときだけ起動できる）
5. **check 段階で確認**: youtube-publish を check で起動し、チャンネルが @moyrr_s と表示されることを確かめる（動画は送らない）
6. **投稿してよいと伝えた後**で upload を起動 → 非公開の動画を YouTube Studio で確認 → 公開 → URL を伝える（記録する）

## 注意（接続時に公式資料で再確認）

- 未審査の API プロジェクトからのアップロードが「非公開」に制限されるかは、資料により記述が食い違う。この流れは常に非公開で送るので影響しない。
- 1日の投稿回数には割り当てがある（数値は接続時に確認。3日に1本なら十分の見込み）。
- `status.containsSyntheticMedia`（現実と見間違う改変・合成の申告）は送っていない。作品はアニメ調でこの対象ではない見込みだが、
  YouTube Studio の表示で必要なら利用者が設定する。説明文には AI 利用の説明を日英で入れている。
- 連携の解除: Google アカウントの「サードパーティ製のアプリとサービス」からいつでも解除できる。

## 実施記録

- 2026-12-02: check 成功（認証 OK、接続先 @moyrr_s。チャンネル名の表示は「moyu」）。
- 2026-12-02: 第1話を非公開で1回アップロード（動画 ID hzKXg3_BOXo、https://youtube.com/shorts/hzKXg3_BOXo）。
  承認台帳の uploads.youtube に記録。公開・予約公開はしていない。記録後の同じ話の再アップロードはコードで拒否する
  （この拒否は、承認台帳とコードが main に取り込まれてから Actions でも有効になる）。

## 公開範囲の変更（publish）— 2026-12-02 追加

- 承認台帳に記録済みのアップロード（動画 ID は台帳から読む）だけを、**再アップロードせずに** public に変える。
  公開前に「承認済み・記録の sha256 が承認と一致・自分のチャンネルの動画・予約公開なし」を確かめ、公開後に実際の状態を取り直して確認する。
  他の status の値（埋め込み・ライセンス・子ども向けの設定など）はそのまま保つ。
- 結果を `youtube record` で記録すると、承認台帳の posts.youtube に URL が入る（公開済みの記録。二度目は拒否）。
- **追加の権限が必要**: 公式資料では videos.update に `youtube.force-ssl`・`youtube`・`youtubepartner` のどれかが必要。
  いちばん狭い `https://www.googleapis.com/auth/youtube.force-ssl` を使う（動画の編集・削除もできる権限なので、コードでは公開範囲の変更だけを行う）。

### 追加の認証操作（1回だけ）
1. Google Auth Platform → データアクセス で `youtube.force-ssl` を追加して保存。
2. OAuth Playground（歯車で自分のクライアント ID と最新のシークレット）で、次の3つのスコープを空白区切りで入れて承認し、@moyrr_s を選ぶ:
   `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.force-ssl`
3. 新しい Refresh token で GitHub の `YOUTUBE_REFRESH_TOKEN` を上書き（クライアント ID・シークレットはそのまま）。

- 2026-12-02: youtube.force-ssl を含む3つの権限で再認証。check 成功（@moyrr_s）。
- 2026-12-02: 第1話（動画 ID hzKXg3_BOXo）を publish モードで公開（再アップロードなし。公開範囲 private → public、
  変更後の取り直しで public・処理済みを確認）。https://youtube.com/shorts/hzKXg3_BOXo 。承認台帳の posts.youtube に記録。

## 実際の設定（2026-12-02 inspect で取得。変更はしていない）

| 項目 | 実際の値 |
|---|---|
| タイトル | The Rain Cube｜中だけ雨が降る立方体を逆さにしたら…｜午前0時の自販機 第1話 #shorts（投稿文と一致） |
| 説明 | 英語 → 日本語、AI 利用の説明は両言語、作者リンク（投稿文と一致） |
| タグ | 11個（投稿文と同じ。並び順だけ YouTube 側で変わる） |
| カテゴリ | 1＝映画とアニメ |
| 公開範囲 | public（処理済み） |
| 視聴対象 | 子ども向けではない（madeForKids=false、自己申告 false） |
| AI・合成の申告（containsSyntheticMedia） | 未設定（現実と見間違う改変・合成が対象。アニメ調のため対象外の見込み） |
| 言語 | 既定の言語 ja、音声の言語 ja（YouTube の自動設定） |
| ライセンス・埋め込み | 標準の YouTube ライセンス・埋め込み可 |
| 長さ・画質 | PT21S・HD |
| チャンネル | 名前 moyrr_s、@moyrr_s、紹介文は空ではない（この時点では中身を確認していなかった）、バナーあり、キーワード・国は未設定 |
| 再生リスト | なし（連載の再生リスト「The Midnight Vending Machine｜午前0時の自販機」は未作成） |

- 2026-12-02: playlist を1回実行。公開の再生リスト「The Midnight Vending Machine｜午前0時の自販機」は作成されたが、
  作った直後に中身の一覧を読んだところ 404（作成直後は読めない）で止まり、第1話は未追加。自動の再実行はしていない。
  inspect で、再生リストは1つだけ・0本、第1話は未登録を確認。コードは「新規作成した直後は一覧を読まずに追加する」よう修正（ブランチ）。
- 2026-12-02: inspect で API が返すチャンネル紹介文の中身を確認（moyrr_s の紹介文。旅行・飛行機の内容ではない）。
  利用者が紹介文を変更済み（解決）。
- 2026-12-02: 既存の再生リストを使って playlist を1回実行（新規作成なし）。第1話を追加。
  inspect で、再生リストは1つ（公開・1本）、第1話は登録済みを確認。https://www.youtube.com/playlist?list=PLRTPFMg6wfhc

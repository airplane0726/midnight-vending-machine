# 午前0時の自販機 — 引き継ぎ（2026-12-05 時点）

共通ルール（予算台帳・ロック・認証の分離）は [README.md](README.md)。最新の自動実行の結果は `docs/HANDOFF.md` の「現在の状況」。

## 最初に確認する（読み取りだけ）
```bash
python3 -m storyengine status
python3 -m storyengine auto status
python3 -m storyengine publish status
python3 -m storyengine budget
```

## 現状
- 第1話「雨のしかく」・第2話「にじのはしっこ」: 旧チャンネル（本人用 moyrr_s）と Instagram @moyrr_s で公開済み。
- 新チャンネル「午前0時の自販機」（@moyrr_midnight、ID `UCm8qhXwyx3mC4whT5Sk3uDw`）へ第1・2話を非公開でアップロード済み（第1話 DIKnz_27SOU、第2話 pU4mapdGeCA）。
- 公開の暦（`series/midnight-vending-machine/production/publish_calendar.json`）: 19:00 JST、3日ごと。第1話 12/5・第2話 12/8・第3話 12/11・以後3日ごと。
  - 12/5 19:01 の第1話公開と、旧チャンネルの第1話の非公開化（削除しない）は、この文書の作成時点で**未確認**（20:00 に確認の予約あり）。
- 第3話: 「まよいのランタン」を利用者が採用（2026-12-05、PR #41 マージ、plans/ep003.json・未登録）。第2話の公開後（12/9 19:01 以降）に登録・制作、12/12 公開予定。
- TikTok・X・note: 第1・2話とも未記録（手動投稿。URL を受け取ったら `publish record`）。

## 素材の保存先
- 正本: `series/midnight-vending-machine/`（episodes・plans・edits・publish・production・media/epNNN/records.json）
- 画像・動画の実体: Google ドライブ（`persist` で保存、`restore --check` で照合）。リポジトリには入れない。
- 英語表紙（新チャンネル用）: `edits/ep00N_covers_en.json` → `media/ep00N/covers/`（承認済み投稿版とは別）

## 投稿先
| 投稿先 | 送り方 | 台帳の名前 |
|---|---|---|
| YouTube 新チャンネル UCm8qhXwyx3mC4whT5Sk3uDw | Actions youtube-publish（channel=midnight、ID で固定） | youtube_midnight |
| YouTube 旧チャンネル UCGznhN3RnFBtcNFat21hQNA | 新チャンネルで公開を確認した話だけ非公開（hide-legacy）。それ以外は変更しない | youtube |
| Instagram @moyrr_s | Actions instagram-publish（第1・2話は再投稿しない） | instagram |
| TikTok・X・note | 手動（利用者） | tiktok / x / note |

## 承認範囲
- 事前承認（`production/standing_approval.json`、2026-12-04 利用者）: 予算と品質確認に合格した話は、制作・公開まで毎回の承認なしで進む。
- 予算: 作品の月 1,500円・1話 300円・画像 $0.70。予備 300円は使わない。超える・運用を変えるときは例外承認（「許可 A123」）。
- 承認しないもの: 旧チャンネルの動画の削除、第1・2話の再送、承認済み投稿版・表紙の作り直し。

## 予約タスク（変更しない）
- 「午前0時の自販機 自動公開・制作（毎日19:01）」trig_01McxSRHYJ9Hq68zJZr7KnJD: **有効**。手順 `prompts/scheduled_auto.md`。
- 「第1話 初回自動公開の確認（12/5）」trig_014xd2aUdiTcSvjuUeVbueUA: 12/5 20:00 JST、読み取りだけ。
- 「YouTubeハンドル入れ替え（本人用→@s_moyur）」trig_01WYeoxg7Ajq8Y6oK3MjiJpM: 12/8 15:00 JST、**有効**。Chrome が使えない会話では通知だけ。
  最終形は 本人用 = @s_moyur、自販機 = @moyrr_s（14日後に移す。@moyrr_midnight は仮）。リンクはチャンネル ID の URL で統一済み。
- 「自販機チャンネル作成の再試行」trig_01CSWnD21sbyESUTC59jfBMB: 停止（作成済みのため不要）。

## 認証（名前だけ）
`YOUTUBE_MIDNIGHT_REFRESH_TOKEN`（新）・`YOUTUBE_REFRESH_TOKEN`（旧。上書きしない）・`YOUTUBE_CLIENT_ID/SECRET`・`INSTAGRAM_*`・`GOOGLE_*`

## 次の作業
0. （2026-12-05）第3話は「まよいのランタン」を採用（PR #41 をマージ、plans/ep003.json）。`auto next` は下書きだけの話を、前の話の公開待ち・制作開始日（公開日の3日前）前なら idle にする（毎日の停止とロック保持を防ぐ修正）。予定: 第1話 12/6・第2話 12/9・第3話 12/12（制作開始 12/9、第2話の公開後）、以後3日ごと、19:01以降。予約タスクの環境の切り替えは docs/HANDOFF.md の 2026-12-05 の項（新タスク trig_01XZoc7zB78vMuVKbfMqkCFL は Repository 追加待ちで無効、旧タスク trig_01RVKQqsevZmmck4m4YfEKBT が有効）。第3話の画像生成には新タスクへの切り替えが必要（旧タスクの環境では OpenAI が 403）。
1. 12/5 の第1話公開と旧動画の非公開化の結果を確認（予約の報告、または `docs/HANDOFF.md`）。
2. PR #41（第3話の下書き）をどうするか利用者に確認。
3. 12/8: 第2話の公開（自動）・第3話の制作開始（自動）・ハンドル変更（Chrome で利用者）。
4. ハンドル変更後: Instagram 2アカウントのリンク（スマホのアプリ）、本人用 moyrr_s の説明文の書き換え（移行後）。
5. TikTok・X・note の手動投稿と記録。

## 関連
PR #41（第3話の下書き）、docs/youtube_migration.md、docs/publishing.md、docs/automation.md、prompts/scheduled_auto.md

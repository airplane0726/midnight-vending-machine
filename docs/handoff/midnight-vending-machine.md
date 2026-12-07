# 午前0時の自販機 — 引き継ぎ（2026-12-05 時点）

共通ルール（予算台帳・ロック・認証の分離）は [README.md](README.md)。最新の自動実行の結果は `docs/HANDOFF.md` の「現在の状況」。

## 最初に確認する（読み取りだけ）
```bash
python3 -m storyengine status
python3 -m storyengine auto status
python3 -m storyengine publish status
python3 -m storyengine budget
```

## 現状（2026-12-07）
- 第1話: 新チャンネル（@moyrr_midnight、ID `UCm8qhXwyx3mC4whT5Sk3uDw`）DIKnz_27SOU で 12/6 公開、再生リスト追加済み、旧チャンネル hzKXg3_BOXo は非公開。
- 第2話: 新チャンネル pU4mapdGeCA を非公開のまま publishAt 2026-12-09T10:00:00Z（19:00 JST）で予約済み（台帳 uploads.youtube_midnight.publish_at）。公開後に旧チャンネル NSBSIQM1miA を非公開化。
- 第3話「まよいのランタン」（plans/ep003.json）: 12/9 19:01 以降に制作、12/12 19:00 公開予定。
- 公開の暦: 19:00 JST・3日ごと（first_date 2026-12-06）。
- 公開・予約・後処理は Actions の auto tick（毎時 :07・:37、`production/scheduler.json` enabled）。通知は Issue #91。詳細は docs/HANDOFF.md の 2026-12-07 の項。
- TikTok・X・note: 未記録（手動投稿。URL を受け取ったら `publish record`）。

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

## 定期実行
- Actions「auto-tick」（毎時 :07・:37）: 予約公開の設定・公開の確認と記録・後処理（再生リスト・旧チャンネル非公開）・通知。止めるときは `production/scheduler.json` の enabled を false（Claude の定期タスクの従来の公開手順に戻る）。
- Claude「午前0時の自販機（Code）」trig_01FprX5AVtJWfunGTNEjUEBQ（毎日 19:01）: 制作だけ（scheduler 有効中）。
- 「YouTubeハンドル入れ替え」trig_01WYeoxg7Ajq8Y6oK3MjiJpM: 有効のまま（12/8）。

## 認証（名前だけ）
`YOUTUBE_MIDNIGHT_REFRESH_TOKEN`（新）・`YOUTUBE_REFRESH_TOKEN`（旧。上書きしない）・`YOUTUBE_CLIENT_ID/SECRET`・`INSTAGRAM_*`・`GOOGLE_*`

## 次の作業
1. 12/9 19:00 以降: Issue #91 に第2話の公開完了が来ること・台帳の posts.youtube_midnight を確認。
2. 12/9 19:01: 第3話の制作（Claude 定期タスク）。まだ公開の記録が無ければ `auto next` が sync を返し、`auto sync-tick` で auto-tick を起動して記録を待ってから制作（最大およそ15分）。投稿版の承認は事前承認の範囲で自動。
3. TikTok・X・note の手動投稿と記録。

## 関連
PR #41（第3話の下書き）、docs/youtube_migration.md、docs/publishing.md、docs/automation.md、prompts/scheduled_auto.md

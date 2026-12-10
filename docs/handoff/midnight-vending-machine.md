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
- 第2話: 新チャンネル pU4mapdGeCA を非公開のまま publishAt 2026-12-09T10:00:00Z（19:00 JST）で予約済み（台帳 uploads.youtube_midnight.publish_at）。利用者が YouTube Studio で 12/9 19:00 JST の公開予約を確認済み（2026-12-09 の報告）。公開後に、既存の手順（auto tick の hide-legacy）で旧チャンネルの同じ話 NSBSIQM1miA だけを非公開にする（削除しない）。公開・記録は 2026-12-09 09:23 JST 時点で未（台帳に posts.youtube_midnight なし）。
- 第2話（2026-12-10 追記）: pU4mapdGeCA は public（12/9 19:00 予約公開・記録済み）、再生リスト PLVK70r-WHOhQ に追加済み。旧チャンネル NSBSIQM1miA の非公開化は旧チャンネル用 YOUTUBE_REFRESH_TOKEN の失効（invalid_grant）で失敗・未確認（削除なし）。利用者がこのトークンだけを発行し直すまで進まない。
- 第3話「まよいのランタン」（plans/ep003.json）: 12/9 19:01 に画像5枚（約66円）を生成。画像の品質確認は位置・虹のずれで不合格 → 2026-12-10 に編集（edits/ep003_roughcut.json：カット5のポコを切り抜いて共通の背景に置き、夜空の虹を消し、2つ目の虹とランタンを合成）で直し、images の品質確認を pass で記録し直した（追加課金なし）。2026-12-10 に利用者承認で修正生成4枚（カット2〜4・ランタン、実費約53円）を作り、全て採用した新版 ep003-final-eda5ec0231e2622a.mp4 に差し替え（旧版 e8ab77b25fbb325f も保存）。表紙・投稿版・完成動画の確認は次回の定期タスク。12/12 19:00 公開予定。
- 第3話（2026-12-10 04:20 追記）: 切り替えを1コマにして二重見えを解消、投稿版 ep003-post-27126e5cb9443146.mp4 を承認済み。制作の記録とロック解除は PR #137（利用者のマージ待ち）。Instagram は暦 manual_fallback により、自動投稿が失敗したら今回だけ手動（C）へ切り替え・自動再送なし（PR #136）。
- 公開の暦: 19:00 JST・3日ごと（first_date 2026-12-06）。
- 公開・予約・後処理は Actions の auto tick（毎時 :07・:37、`production/scheduler.json` enabled）。通知は Issue #91。詳細は docs/HANDOFF.md の 2026-12-07 の項。
- Instagram の接続確認（2026-12-09、利用者の依頼、投稿・動画送信なし）: Actions instagram-publish inspect（run 48272082794、依頼 ID e3e5ca7a1d28e062a32bb7d9109aaf67）が **HTTP 400 OAuthException code=200 sub=5258005「API access blocked」** で失敗。認証（INSTAGRAM_ACCESS_TOKEN）は読めているが、Meta 側でアプリの API アクセスが止められている。原因は未確定（同じ日に利用者の Facebook ログインで本人確認の画面が出ており、関係するかは未確認）。このままだと 12/12 第3話の Instagram 自動投稿は失敗し、関門（youtube_midnight＋instagram）により第4話の制作が止まる。YouTube の予約公開には影響しない。関門・設定は変えていない（利用者の判断待ち）。
  - 2026-12-09 18:41 JST 利用者の報告: **Facebook のアカウント**（@moyrr_s の投稿に使う Meta のアプリ・ビジネスポートフォリオにつながるもの）が「不正アクセスの可能性」でロックされ、回復方法はセルフィー動画だけ。セルフィーの本人確認は「完了できませんでした」（Instagram @moyrr_s 自体のロックではない、と利用者が訂正）。API access blocked がこのロックによるかは未確定。連絡先は変更していない。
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
- 「YouTubeハンドル入れ替え（本人用→@s_moyur）」trig_01WYeoxg7Ajq8Y6oK3MjiJpM: 1回限りの予約で 12/8 15:00 JST に実行済み・終了（無効）。2026-12-09 の読み取り確認で、ハンドル関連の有効な Claude 側の予約はない（有効なのは上の自販機（Code）と UNSCRIPTED AI（Code）の2件だけ）。12/22 の予約は ChatGPT 側にあるので、**Claude 側で同じ予約を作らない**（下の「本人用チャンネルとハンドル移行」）。

## 本人用チャンネルとハンドル移行（2026-12-09 利用者の報告）
本人用の YouTube（旧チャンネル）は変更済み。利用者が ChatGPT 側で保存・再読み込みを確認した内容（**Claude はこの環境から YouTube を開いて確かめていない**）:

| 項目 | 現在 |
|---|---|
| チャンネル ID | UCGznhN3RnFBtcNFat21hQNA（変わらない） |
| 表示名 | moyu |
| ハンドル | @s_moyur |
| 自己紹介 | 旅と日常、ときどき音楽。 |
| 外部リンク | SoundCloud（https://soundcloud.com/s_moyur）のみ |
| アイコン | 深緑の S・M ＋ s_moyur |
| ヘッダー | 森の道（大きな moyu の文字なし） |

- Instagram・TikTok・X・note のユーザー名・URL は変更していない（brand.json の公式リンク moyrr_s はそのまま。変更しない）。
- ハンドル移行: ChatGPT 側に **12/22 14:11 JST の事前通知**と **15:11 JST の自販機のハンドル（@moyrr_s）取得の試行**を予約済み。**Claude 側で同じ予約を追加しない**。自販機のチャンネル ID UCm8qhXwyx3mC4whT5Sk3uDw は変わらない（送信先は ID で固定、説明文・brand.json のリンクもチャンネル ID の URL なので、ハンドルが変わってもコード・設定の変更は不要）。
- 未確認: ChatGPT 側の予約の中身（Claude からは見えない）、12/22 に @moyrr_s が取得できるか、プロフィールの各項目の外部からの確認。
- 本人用チャンネルの旧ハンドル・旧表示名（moyrr_s／@moyrr_s、紹介文「眠い。けど、まだ起きてる。」）は過去の記録にだけ残る（現在の値ではない）。

## 認証（名前だけ）
`YOUTUBE_MIDNIGHT_REFRESH_TOKEN`（新）・`YOUTUBE_REFRESH_TOKEN`（旧。上書きしない）・`YOUTUBE_CLIENT_ID/SECRET`・`INSTAGRAM_*`・`GOOGLE_*`

## 次の作業
1. 12/9 19:00 以降: Issue #91 に第2話の公開完了が来ること・台帳の posts.youtube_midnight を確認。
2. 12/9 19:01: 第3話の制作（Claude 定期タスク）。まだ公開の記録が無ければ `auto next` が sync を返し、`auto sync-tick` で auto-tick を起動して記録を待ってから制作（最大およそ15分）。投稿版の承認は事前承認の範囲で自動。
3. TikTok・X・note の手動投稿と記録。

## 関連
PR #41（第3話の下書き）、docs/youtube_migration.md、docs/publishing.md、docs/automation.md、prompts/scheduled_auto.md

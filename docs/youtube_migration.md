# 自販機の YouTube 新チャンネルへの移行（準備・承認待ち）

予約タスクは停止中（新チャンネルへの移行が終わるまで停止を続ける）。旧チャンネルの動画・再生リスト・投稿記録は削除しない。

## 仕組み（2026-12-03 に用意、課金・投稿なしでテスト済み）
- 送信先チャンネルを `--channel legacy|midnight|ailab` で選ぶ（Actions の youtube-publish にも入力 channel を追加）
- トークンはチャンネルごとに別の Actions シークレット: 旧 `YOUTUBE_REFRESH_TOKEN`（変更しない）／
  自販機の新チャンネル `YOUTUBE_MIDNIGHT_REFRESH_TOKEN`／UNSCRIPTED AI `YOUTUBE_AILAB_REFRESH_TOKEN`。
  指定したチャンネルのトークンが無いときは、別のチャンネルのトークンで代用せず止まる
- `publish/config.json` の `youtube.channels.midnight.expected_channel_id` に新チャンネルの ID を登録するまでは、
  新チャンネルへは `whoami`（どのチャンネルのトークンか確かめるだけ）以外を拒否。登録後は、認証したチャンネルの ID が
  登録と違えば何もしない
- 承認台帳では、旧チャンネルの記録は投稿先名 `youtube`（第1・2話の公開記録はそのまま）、新チャンネルは `youtube_midnight` として
  別に記録する。第1・2話は承認済みの投稿版（sha256 の一致を確認）をそのまま使い、作り直さない

## チャンネル
| | 名前 | ハンドル | ID | 状態 |
|---|---|---|---|---|
| 旧（本人用へ） | moyrr_s | @moyrr_s | UCGznhN3RnFBtcNFat21hQNA | 2026-12-03 whoami で確認・登録 |
| 新（自販機用） | 午前0時の自販機 | @moyrr_midnight | UCm8qhXwyx3mC4whT5Sk3uDw | 2026-12-03 ブラウザーで確認（whoami は未実施・expected_channel_id は未登録）。機能: 標準 有効／中級・上級 利用資格あり（未有効） |
| UNSCRIPTED AI | UNSCRIPTED AI | @moyrr_ailab | UC8WV84HPTfKe48jRAqjCI7A | 2026-12-03 ブラウザーで確認。機能: 標準 有効／中級 有効／上級 保留（動画認証の審査待ち） |

## 移行する動画の版（作り直さない）
| 話 | 投稿版 | sha256（先頭16） | 旧チャンネルの URL |
|---|---|---|---|
| 第1話 The Rain Cube | media/ep001/videos/ep001-post-24fa0afd687c3ea5.mp4 | e267b707af45d97f | https://youtube.com/shorts/hzKXg3_BOXo |
| 第2話 Someone Was Watching | media/ep002/videos/ep002-post-77bd6c3e2dd6bccb.mp4 | 977ad1f451273f29 | https://youtube.com/shorts/NSBSIQM1miA |

注意: 説明文の作者リンクは https://www.youtube.com/@moyrr_s。新チャンネルが @moyrr_s を取れればそのまま正しい。
取れない場合は brand.json のリンクを直して投稿パッケージを作り直す必要があり（動画ファイルは同じ）、承認のやり直しになる。

## 承認後の手順（この順で。各段階で止めて結果を確認）
1. 新チャンネルの whoami（channel=midnight）→ ID を確認し、利用者の承認後に expected_channel_id を登録
2. 第1・2話を新チャンネルへ「非公開」でアップロード（channel=midnight, mode=upload）→ 記録（`youtube record --channel midnight`）
3. 利用者が非公開の動画を確認 → 公開（mode=publish）→ 再生リスト（mode=playlist）
4. 旧チャンネルの第1・2話: 残す／非公開にする（利用者が選ぶ。削除はしない）
5. 自動制作の送信先を新チャンネルへ（`youtube.active_channel=midnight`、次の話へ進む条件を youtube_midnight＋instagram に、
   自動公開の処理を新チャンネルに対応）→ テスト → 予約タスクを有効に戻す

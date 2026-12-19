# Instagram（@poco.midnight・Buffer）への素材の受け渡し

自販機の Instagram は Buffer で本人（または承認を受けた Dot）が予約する。Claude 側は**素材を作って Drive に置き、受け渡し記録を残すまで**。Buffer の登録・公開・既存リールの削除・旧 @moyrr_s への投稿はしない。追加の API キーや Meta 認証は作らない。

## 作り方（各話。費用 0円・PC 不要）
YouTube 用の投稿版の承認（`auto approve-publish`）が済んだ話について、クラウドで次の1行を実行する（Drive 用トークンは既存の drive-token の流れ）:

```
python3 -m storyengine drive-token finish --request-id <ID> --log <ログ> --then persist --episode N + publish instagram-pack --episode N --persist
```
（原版が手元にない新しい環境では、先頭に `restore --episode N +` を足す）

できるもの:
| もの | 場所 | 内容 |
|---|---|---|
| Instagram 専用版の動画 | `media/epNNN/videos/epNNN-post-instagram-<key>.mp4`（生成記録 post_instagram） | Drive 照合済みの原版（final）に作者表記 `poco.midnight`（`publish/config.json` の instagram_target.username）を重ねたもの。YouTube 版の旧ロゴは使わない。静止イントロは足さない（原版と同じ長さ） |
| 表紙フレームの候補 | `media/epNNN/covers/ig-frame-XX.XXs.png` と `…-grid3x4.png` | 動画内のフレーム（秒・フレーム番号・タイムコード）。別画像を指定できない Buffer でも、カバーの選択で同じフレームを選べる。grid3x4 はプロフィール一覧の切り抜きの確認用 |
| 投稿文 | `publish/epNNN/instagram_poco.txt` | `publish/epNNN/instagram.md` をもとに、AI 使用の明記を確認し、ハッシュタグを5個以内にしたもの |
| 受け渡し記録 | `publish/epNNN/instagram_handoff.json` | ファイル・sha256・Drive の識別子とリンク・推奨の表紙フレーム・投稿先・品質確認・投稿候補日時 |

Drive の保存先: フォルダ「poco.midnight Instagram 受け渡し」（非公開）。ファイル名は `epNNN__<名前>`。保存後にダウンロードして sha256 を照合済み。受け渡し記録（instagram_handoff.json）も同じフォルダに入る。

## 予約してよい条件（Dot・本人が確認すること）
1. `instagram_handoff.json` の `qa.ok` が true。
2. `schedule.status` が `adopted`（利用者が採用した枠。`schedule.entry.at` の日時で予約してよい）か `ready`（候補1つ）。`split` のときは、別の話の公開と同じ日時のため**予約せず**、候補（`schedule.candidates`）から本人が選ぶ。`already_queued` なら予約しない（二重予約防止）。
3. 動画は Drive の `epNNN__epNNN-post-instagram-….mp4`（sha256 が記録と一致するもの）。YouTube 用（`…-post-….mp4`、moyrr_s 表記）は使わない。
4. カバーは `cover.recommended` の秒・フレームを選ぶ。
5. 投稿先は @poco.midnight だけ。リール。AI 情報のラベルは投稿時に付ける（Buffer で付けられなければ投稿後にアプリで付ける）。

## 予約の写し（publish/instagram_queue.json）
投稿候補日時は、この写しと公開暦（YouTube の各話の公開日時）から決める。Buffer に予約したら、その話・日時を Claude に伝える（Dot の読み取り結果でもよい）。Claude がこのファイルに追記する（Buffer そのものは操作しない）。公開後はリール URL を確認して `publish record --platform instagram` で台帳に記録する。

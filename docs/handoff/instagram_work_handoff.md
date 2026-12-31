# Instagram の受け渡し（PC なし・Work が唯一の予約担当）

Claude・auto-tick は Instagram を予約しない。Work だけが Buffer に予約する。受け渡しは次の1セット（票）で行い、
`storyengine/ig_handoff.py` の `validate` で欠け・食い違いがないことを確かめてから渡す。欠けていれば渡さない（Work は予約しない）。

| 項目 | 内容 | 取り出し元 |
|---|---|---|
| work / episode / account | 作品・回・投稿先（自販機 @poco.midnight／UNSCRIPTED AI @moyrr_ailab） | 台帳 |
| drive_file_id | 承認済みの Instagram 用 MP4 の Drive ファイル ID | 自販機: publish instagram-pack --persist の受け渡し記録／UNSCRIPTED AI: 制作の保存記録 |
| sha256 / approved_sha256 / size_bytes | Drive から読み戻した MP4 の sha256・容量。承認済みの版の sha256 と一致すること | 保存の照合結果・承認台帳 |
| drive_sharing | `private`（非公開のまま。公開共有に変えない） | Drive の共有設定 |
| cover_sec | 表紙にするコマの秒 | 表紙の記録 |
| caption / hashtags | 投稿文（ハッシュタグは混ぜない）と、# で始まる5個以内のタグ | 承認済みの題・説明（UNSCRIPTED AI は #shorts を外す） |
| ai_label | true（AI 生成の表示を ON） | 固定 |
| youtube_video_id / youtube_publish_at | YouTube の予約の動画 ID・公開日時（auto-tick の記録） | 台帳 uploads |
| instagram_at | Instagram の予定（YouTube の公開以降） | 公開暦 |

- Work 側で確かめること: Buffer に Drive から直接取り込めるか（Work の連携で確認。Claude は確かめていない）。取り込めない場合も、Drive の共有範囲は変えない。
- 予約したら、Work は Buffer の予約 ID を、公開後はリール URL を報告し、Claude が既存の記録先（自販機: publish/instagram_queue.json、UNSCRIPTED AI: ledger の instagram_ailab）へ反映する。
- 同じ作品・回・投稿先の票は1つだけ（二重予約の防止）。Buffer のキュー・送信済みに同じ回がないことを Work が確かめる。

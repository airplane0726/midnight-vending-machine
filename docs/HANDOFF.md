# 引き継ぎ

**作品別の引き継ぎ（2026-12-05〜）**: 3作品は別々の会話で扱う。最初に `docs/handoff/README.md` と、その作品の文書（`docs/handoff/midnight-vending-machine.md`・`unscripted-ai.md`・`ai-model.md`）を読む。この文書は全作品の自動実行の記録として続ける（場所は変えない）。

主な作業担当は Claude Code。作業の区切りごとに、この「現在の状況」を更新する（秘密情報は書かない）。

## 現在の状況
- 2026-12-30 16:30 JST 自販機 第9話の見せ場1カットの動画化を、もゆ本人が承認（第9話に限り追加上限110円、gen4.5・5秒・1回、不合格なら再生成せず合成版）。standing_approval.json の video_episode_approvals["9"] に記録し、video-trial が第9話だけ gen4.5・上限 $0.69 を使い、5秒以外・2回目・again を拒否するよう実装（テスト付き、全389件合格）。生成は第9話の制作（第8話の公開記録の後、定期実行）の中で行う。この時点の費用0円。第10話以降は含まない。
- 2026-12-30 JST 演出方針（自販機・UNSCRIPTED AI。もゆ本人が main 反映を承認）: docs/handoff/direction_next.md を追加し、prompts/scheduled_auto.md（第9話から）と prompts/scheduled_ailab.md（第6回から）から参照。Runway gen4.5 の見積もり（12クレジット/秒、公式の料金表と API で確認）を storyengine/runway_video.py に追加。既存の失敗テスト（test_openai_images、実際の台帳の公開関門に左右されていた）を修正し、全385件合格。費用0円。自販機の動画化は事前承認に動画の承認額（1話 $0.69≒110円）が必要で未承認のため、承認されるまでは合成で作り込む。第8話・UNSCRIPTED AI 第5回（Work の Instagram 予約を含む）・chiharu には触れていない。
- 2026-12-29 17:00 JST AIモデル chiharu LOOK 03 最小案（もゆ本人の承認 aimodel-look03c-still-20261229、静止画1枚・上限15円）: **生成したが品質確認で不合格・作り直さない・動画化なし**。ロック・ほかの実行なしを確認、7面図は目録と一致。gen4_image 1080p 1枚＝8クレジット（約13円、予約 14.72円）、Runway 575→567。髪（暗めのブラウン・薄い前髪）・顔の隠れ方・衣装（不透明・切り抜きなし）は合格。手が3本（スマホを両手で持ち、腕のつながらない手がクラッチを持つ）とブーツの丈（ひざ上）で不合格。静止画と比較画像は Drive「AIモデル」に非公開で保存・読み戻し済み（storage_manifest_look03c.json）。12月の消費 1,178円・予備の残り 84円。準備ブランチ claude/look03c-still に main を取り込み（予算台帳の衝突は両側の追加分を合わせて解消）。
- 2026-12-19 18:40 JST AIモデル chiharu LOOK 03（赤いスパンコール新案。利用者が 15:20 JST に明示承認、予備から今回だけ最大120円・承認 aimodel-look03-redsequin-20261219）: **制作済み・品質確認で不合格・公開しない**。7面図を Drive から archive-restore で取り出し完全一致（2,561,600 バイト）。静止画1枚（8クレジット）＋動画2回（25クレジットずつ）＝58クレジット・約93円（予約 106.72円、予備の残り 110円、12月の全体 921/3,000円）。Runway 702→644。動画1回目は鏡像（背中を向けてもスマホが映る）・約180度回転・画角の寄り、2回目は動き（向き替えなし）・衣装の一貫性（スパンコールが薄れ裾とブーツが変わる）・顔が見える、で不合格。承認回数を使い切ったので追加生成なし。途中で作業環境が入れ替わり手元の素材が消えたが、同じ task の出力を無料で再取得（sha256 一致）。2回目の予約 de80f8df は未送信のため解放。素材と審査結果は Drive「AIモデル」に保存・読み戻し済み（works/ai-model/storage_manifest_look03.json）。予約の機能 `reserve-one-off`（budget/exceptions.json の reserve_approvals に記録された単発承認だけ）を追加。12/24 の定期実行は LOOK 03・旧案・ダンス試作を作らない（plans/look03.md 冒頭）。表示上 ai-model の月の枠が -90円になるのは予備からの充当も作品に数えるため（12月の ai-model の自動制作は止まる。1月は新しい枠）。次: 作り直すか・無料編集で救うかは利用者が決める。
- 2026-12-29 19:10 JST 自販機 定期実行（制作・公開なし、分析だけ。費用0円）:
  - `auto next` は idle（第8話の公開待ち）。第8話「とおみの筒」は YouTube へ非公開アップロード済み（1ek3klnvBNU）で、**12/30 19:00 JST の公開予約を auto-tick が設定済み**（台帳の記録で確認。まだ公開前）。Instagram（@poco.midnight・Buffer）の予約は確認担当の担当で、この実行からは確認していない。
  - 分析 第6話 day7（公開から7.71日）: 取得成功、再生3・平均視聴率244.05%・高評価0・コメント0。目安未満のため判断保留。
  - 第7話は公開保留のまま（承認・公開・予約・PR #218 のマージはしていない）。
  - 12月 全体 残り1,941円、自販機 残り875円。次: 第8話の公開記録が main に入った後、第9話（2027-01-02 公開予定）の制作。
- 2026-12-28 19:25 JST 自販機 **第8話「とおみの筒」を制作・承認済み**（定期実行、事前承認 standing_approval）。公開予定 **12/30 19:00 JST**。YouTube への非公開アップロードと予約は、この記録が main に入りロックが外れた後に auto-tick が行う（この時点では未アップロード）:
  - 予算の上限（12月: 全体3,000・自販機1,400・予備300円）が承認額と一致することを確認 → ロック取得 → 予約 836e681ddf3729bb（$0.6928、127.48円）→ 画像5枚（すべて1回目、作り直しなし）→ settled。最初の実行は Drive トークンなしで生成前に停止（API への送信なし・費用0円）、drive-token を通して実行し直した。
  - 内容: 階段の上の丸い窓で影が動く → 下段・画面左から2つ目のボタン → 小さな真鍮の筒 → のぞくと窓がすぐ近くに見え、横に空の鉤 → 窓の影も筒でこちらを見ていた。第7話（公開保留のまま）を見ていなくても分かる流れにした。改善の試み（1つ）: 最後の引きを冒頭へつなげる（experiments.json）。
  - 画像が台本と違った点は無料の編集で直した: 花7つ→6つ以内、カット3の丸くない窓→丸い窓、カット4に写り込んだ自販機・時計・灯った街灯→丸い視界の外。残る軽微な点: ランタンと鈴を置く動きは映していない、カット2の糸がポコ自身の右の腕先の陰に入る。音は数値だけで確認（試聴なし）。
  - 品質確認 images・video とも pass。投稿版 ep008-post-bdf67b19c1a6f501.mp4（sha256 先頭 1650dfc7537f）、原版 ep008-final-81078e7cc0e48f22.mp4。Drive 保存・照合済み。
  - Instagram（@poco.midnight）用の素材も Drive に保存・照合済み（候補 12/30 19:00 JST）。Buffer への登録は確認担当（Claude は予約していない）。
  - 実費 **65円（$0.4055）**。12月 全体 消費1,059円・残り1,941円、自販機 消費525円・残り875円。未マージの PR #204（約106円）はこの全体額に含まない。
  - **テスト: 379件中1件が失敗**（test_openai_images の test_cli_requires_allow_paid_and_shows_estimate）。main では合格し、第8話を登録すると失敗する。原因はテストの準備が next_episode_gate を上書きして held_episodes（第7話の保留）を消すこと。動画・実際の関門には影響しない。コードは定期実行で変更しない決まりのため直していない（次の修正作業で held_episodes を残すようにする）。
  - 分析: analytics-due は該当なし（第6話 day7 は次回以降）。
- 2026-12-28 JST 自販機 **第7話の公開保留と第8話 12/30 への準備（もゆ決定・方針 A／Issue #222。この PR は本人の承認でマージ）**:
  - 第7話「あかりのたね」は素材・Drive 保存・台帳の記録（awaiting_review）をすべて保持したまま **公開保留**（publish/config.json の `next_episode_gate.held_episodes: [7]`）。保留中の話は `auto approve-publish`・publish_due・tick（予約・公開・未完成の通知）の対象外で、次の話へ進む関門からも外す。**以下の「12/27 19:01 に第7話を承認」は取り消し。第7話を承認・公開しない。PR #218 はマージしない。**
  - 公開暦の開始日を 2026-12-06 → 12/09 に変更: 第7話（保留）12/27・**第8話 2026-12-30 19:00 JST（YouTube @moyrr_midnight・Instagram @poco.midnight 同時、本人承認）**・第9話 2027-01-02。公開済みの第1〜6話と第5話の date_overrides は影響なし。
  - 次の操作: 定期実行で第8話を制作（auto next は new / ep8）→ 12/29 19:00 までに完成・承認 → tick が YouTube を 12/30 19:00 に予約 → 確認担当（チャット）が Buffer の poco.midnight に 12/30 19:00 で1件予約（担当は確認担当に一本化）。
- 2026-12-24 19:30 JST 自販機 第7話「あかりのたね」を制作（定期実行、事前承認 standing_approval）。**完成・確認待ち（publish の承認は未記録）。公開はまだ**:
  - 公開日時 12/24 19:00 JST に完成が間に合わなかった（この回の起動が 19:01。12/21〜12/23 の定期実行の記録はリポジトリになく、理由は未確認）。auto-tick は 12/24 00:09 JST に「この回は公開しない」と通知済み。
  - **`auto approve-publish --episode 7` を意図して実行していない**: 公開日時を過ぎた話を承認すると、auto-tick が次の実行で即時公開するため（tick.plan → publish_due）。規則「未完成の回は次の公開日に回る」に従い、**12/27（次の公開日）19:01 の定期実行で** `auto approve-publish --episode 7` → 記録 PR を main へ → ロック解除 → auto-tick が公開、の順に進める。**12/25・12/26 の定期実行は、利用者の指示がない限り承認せず、制作もせずに終了する**（auto next は resume を返すが、残りは承認だけ）。
  - 影響: 第8話の暦の枠も 12/27 19:00。第8話の制作は第7話の公開後にしか始められないため、暦を変えなければ同じ遅れが続く。暦の変更（例: 第7話 12/27、第8話 12/30…と1回ずつ後ろへ）は利用者の判断待ち（publish_calendar.json は変更していない）。
  - 予算の上限（12月: 全体3,000・自販機1,400・予備300円）が承認額と一致することを確認 → ロック取得（session_01Jd9Qi6k58QxRdMXmfm8Lfn）→ 予約 b5c7efeaa0626cf0（$0.6928、127.48円）→ 画像5枚（すべて1回目、作り直しなし）→ settled。
  - 内容: 街灯が消えて道が暗くなる → 下段・画面右端のボタン → 種を石畳に置くと灯りの花が階段の方へ6つ咲く → ポコが階段の上り口へ → 丸い窓に小さな影。改善の試み（1つ）: 最初の1秒に異変（production/experiments.json）。
  - 無料の編集で直した点: カット2の丸い鈴を登録どおりの形へ差し替え、カット4の花を8つから6つへ、カット4の糸を描き足し、カット5の余分な糸を消した。残る軽微な点: カット2・3で糸がポコ自身の右の腕先の陰に入って見える。
  - 品質確認 images・video とも pass。投稿版 ep007-post-286f2cb94970701b.mp4（sha256 先頭 f486eb81ec05）、原版 ep007-final-31309b4f440a3dc4.mp4。Drive 保存・照合済み。テスト 356件合格。
  - Instagram（@poco.midnight）用の素材も Drive に保存済み。計算上の候補は 12/25 19:00 だが、YouTube が未公開のため Buffer への登録は利用者・Dot の判断（Claude は予約していない）。
  - 実費 **69円（$0.4304）**。12月 全体 消費994円・残り2,006円、自販機 消費460円・残り940円。未マージの PR #204（chiharu LOOK 03、約106円）はこの全体額に含まない。
  - 分析 第4話 day7: 再生1・平均視聴率1.05%。判断保留。
- 2026-12-25 19:05 JST 自販機 定期実行（**停止: 第7話は 12/25 19:00 JST に公開されていない**。この項目は、未マージの PR #218 と競合しないよう上の項目の後に置いた）:
  - 12/25 19:00 への公開日変更と承認は PR #218 にあり、main に入っていない（19:01 JST 時点で未マージ・競合なし）。暦の変更を含み自動マージの対象外のため、マージも承認の代行もしていない。
  - 利用者の判断待ち: (1) PR #218 をマージする → 19:00 を過ぎているため、予約ではなく次の auto-tick で即時公開になる。(2) 何もしない → 上の方針どおり 12/27 19:01 の定期実行で承認する。
  - 第8話（12/27 19:00 JST）の制作は第7話の公開記録の後。間に合わせるには 12/26 19:01 の定期実行より前に第7話の公開が必要。
  - 接続確認: push 権限・lock-status --remote・OpenAI 200。有料の制作はしていない（費用0円）。12月 全体 残り2,006円、自販機 残り940円。
  - 分析 第5話 day7（公開から7.97日）: 取得成功、再生0・高評価0・コメント0。目安未満のため判断保留（原因は未確定）。
- 2026-12-24 13:50 JST UNSCRIPTED AI 第4回「A paper crane that unfolds itself」を制作（定期実行 UNSCRIPTED AI（Code）、事前承認 standing_approval）:
  - 接続確認: push 権限・lock-status --remote・Runway 200。**OpenAI は 401（認証エラー。プロキシの拒否ではない）**。今回は OpenAI を使わないため制作を続けた。自販機の画像生成は OpenAI を使うので、次の制作の前に確認が必要。
  - 12月の上限（全体3,000・自販機1,400・UNSCRIPTED AI 1,200・chiharu 100・予備300円）が承認額と一致することを確認 → ロック取得（ailab-session_01Jd9Qi7WgkAqGqdc7VV3kCK）→ 予約 391d015e6877bb1c（$1.22、1.15倍で224.48円）。
  - AI の選択: お題「折り鶴が自分でほどけて1枚の紙に戻る」、方法「始まりと終わりの静止画（gen4_image）を最初と最後のコマにして kling3.0_standard 5秒」。静止画2枚・動画1回とも1回目を採用、作り直しなし（鶴の足・紙に残った頭は画面と説明文で明示）。
  - 品質確認 pass（22.42秒、-19.7 LUFS、video sha256 35592093…）。改善の試み（1つ）: 生成した動画を0秒目から見せる（experiments.json）。テストは全27ファイル合格。
  - 実費 **Runway 61クレジット＝$0.61（98円）**（残高 636→575）、settle 済み。12月 UNSCRIPTED AI 消費437円・残り763円、全体 消費926円・残り2,074円。この全体額には未マージの PR #204（chiharu LOOK 03、66クレジット＝約106円）を含まない。
  - 次: マージ後、Actions の auto tick が 12/26 21:00 JST の枠へ非公開＋publishAt で予約し、公開後に public を確認して記録。即時公開はしない。
  - 分析: 第2回の公開7日後の指標は未取得（ailab に読み取りのコマンドがない）。第3回は 12/26 以降。
  - chiharu: 試作済みのため見送り・追加費用0円（利用者の指示。生成 API・予約・PR なし）。
- 2026-12-19 14:50 JST 第6話 Instagram の枠を **12/24 19:00 JST に採用**（佐々木さん経由・もゆ本人。@poco.midnight の第5話の次。第7話の YouTube と同時刻だが Instagram 側は第6話の順序を優先）。publish/instagram_queue.json に status=adopted で記録（Buffer 登録は Dot 側。Claude は予約しない）。受け渡し記録に全14ファイルの完全な sha256・バイト数を追加し、Drive を読み戻して全件一致（ファイル ID は前回と同じ・作り直しなし）。費用0円。PR #199 を main に反映。
- 2026-12-19 14:10 JST 自販機 第6話の **Instagram（@poco.midnight・Buffer）用の素材を用意**（もゆ本人の依頼。費用0円。Buffer の登録・公開・既存リールの削除・旧 @moyrr_s・YouTube LhUKFKXbo6o には触れていない）: 新コマンド `publish instagram-pack`（docs/instagram_handoff.md）で、Drive 照合済みの原版 ep006-final-9f84e79bc16e43e1.mp4 から作者表記 poco.midnight の専用版 ep006-post-instagram-30329b2c74148918.mp4（sha256 d335f00aff2df37a…、20.000秒・静止イントロなし・自動確認合格）、表紙フレーム候補6つ（推奨 9.3秒＝フレーム279・00:00:09:09、鈴を鳴らすポコと糸巻きのモチ。3:4 の一覧切り抜きでも収まることを目視確認）、投稿文 publish/ep006/instagram_poco.txt（AI 明記・ハッシュタグ5個）、受け渡し記録 publish/ep006/instagram_handoff.json を作成。Drive「poco.midnight Instagram 受け渡し」に保存し読み戻しで全件一致。投稿候補は **split**（12/24 19:00 は第7話の YouTube 公開と同じ日時のため予約しない／12/25 19:00）。Buffer の既存予約（第1〜5話 12/19〜23 各19:00、Dot の読み取り報告）は publish/instagram_queue.json に写した。今後の各話は prompts/scheduled_auto.md の手順8で同じ素材を作る（PC 不要）。共有ロックは作業中だけ取得し、終了時に解除。
- 2026-12-19 13:40 JST 照合と予約（費用0円）: 自販機 第6話は定期実行のセッションが無料修正・承認・ロック解除まで完了（#192・#193）。ロック保持中に失敗していた auto-tick（exit 3）を手動で2回起動し、**YouTube LhUKFKXbo6o を非公開アップロード → 12/21 19:00 JST（2026-12-21T10:00:00Z）に予約**（main 44fbbb7・77c2b72）。音楽 @s_moyur はパソコン上の会話の照合結果を docs/handoff/plan_2026-12-18.md 4章に反映（rhythmey は 12/18 20:00 公開済み、preflight 不合格＝公開用の認証が未登録、表紙3枚は適用記録なし、次は 04 thinking・最短 12/25 20:00）。この会話から moyu-music-automation は読めない（GitHub アプリ対象外）。
- 2026-12-19 JST 自販機 第6話「こだまの鈴」を**無料の編集で仕上げ、承認済み**（もゆ本人の承認。追加費用 0円。有料の再生成・別の制作起動なし）:
  - edits/ep006_roughcut.json（既存の画像だけ）: 不合格のカット3の画像は使わず、カット2の画像（鈴の受け渡しは鈴をカット4の画像から切り抜いて合成）とカット4の画像の寄りでつないだ（左右反転なし）。全編でランタンと光る輪＝ポコ自身の左の腕先、鈴＝ポコ自身の右の腕先。カット2〜4はモチの糸巻きからポコの体の陰へ光る糸を描き足した。ボタンの灯り・消灯、窓の灯りの揺れは合成。
  - 音: 音楽は7.0〜12.6秒で止め、鈴2回（8.4・9.1秒）と遅れて返る音2回（11.6・12.3秒）をその間に収めた（台本のカット4の1.7・2.5秒を0.6・1.3秒に早めた）。音声解析で確認済み。
  - final ep006-final-9f84e79bc16e43e1.mp4（自動確認すべて合格、sha256 c5fd4e9654eb…）、投稿版 ep006-post-3ee9b83b41a5ccfd.mp4（moyrr_s ロゴ、sha256 03f0a32bbe54…）、表紙 EN-A-bell（英語、Inter）・EN-B-window・静止画6枚。Drive に保存し restore --check で第6話の全件が一致（verified）。
  - auto qa images pass（再記録、カット3不使用）・video pass → request-review → auto approve-publish（approved・03f0a32bbe5490a4）→ publish manual。
  - YouTube: #192 のマージ後にロックを外し、auto-tick が非公開アップロード（動画ID LhUKFKXbo6o、2026-12-19 13:23 JST、投稿版 sha256 03f0a32bbe54… と一致）→ 予約公開を設定（publishAt 2026-12-21T10:00:00Z＝**12/21 19:00 JST**、Actions の結果で確認、13:24 JST に台帳へ記録）。重複なし。Instagram・別作品は変更していない。
  - 費用: 第6話 66円（画像のみ。今回の編集は0円）。12月 全体 消費828円・残り4,172円、自販機 消費391円。
- 2026-12-19 13:00 JST 確認（利用者「再度お願いします」。費用0円・変更は PR #189 の追従だけ）: パソコン moyur_paso の moyu フォルダは引き続きクラウドから使えない（not_available）ため、音楽 @s_moyur の照合は未実施。自販機 第6話の無料修正は、ロックを持つ定期実行のセッション（session_01Jd9Qi4d782h241DwbYTMxu）がウェブ側の指示（もゆ本人承認）で 12:54 JST に再開しているため、この会話では手を出さない（重複防止）。PR #189 を main（#191 まで）に追従させ、全 348 件のテスト成功を確認。マージは利用者の返答待ち。
- 2026-12-18 19:15 JST 自販機 第6話「こだまの鈴」の制作を開始し、**画像の品質確認で不合格・停止**（定期実行、事前承認 standing_approval）:
  - 接続確認（push 権限・lock-status --remote・OpenAI 200）→ auto next=new（暦: 公開予定 12/21 19:00 JST、制作は 12/18 から）→ ロック取得（session_01Jd9Qi4d782h241DwbYTMxu）。`pipeline mark-started` は旧来の3日間隔（schedule.json の前回 12/16）で「まだ開始日時ではない」と出たが、暦（publish_calendar.json）が有効な間は auto next がこれを使わないため、記録せずに進めた（schedule.json は変更していない）。
  - plans/ep006.json を作成（第5話と同じ夜の続き。新しい品物「こだまの鈴」：振った回数だけ、少し遅れて遠くから同じ音が返る。階段の上から2回返り、丸い窓の灯りが揺れる。モチが糸を引いて送り出し、ポコは階段の方へ2歩）→ validate → auto approve-draft → 登録 → 予約 d26df94e804c6616（$0.6928）→ drive-token 経由で画像5枚生成・Drive に保存 → settle。
  - 改善の試み（1つ）: 音を結果にする（7〜12.5秒は音楽を止め、返ってくる鈴の音で待たせる）。見る指標は平均視聴率・リピート。品質確認の対策として、持ち物の左右を全カットで固定し、カット2・3は寄りで雨のしかくを画面の外にした。
  - 実費 **約66円（画像5枚、$0.4139）**。12月 全体 消費828円・残り4,172円、自販機 消費391円。
  - 品質確認（auto qa images fail）: **カット3**でランタンがポコ自身の右の腕先・鈴が左の腕先（台本は逆。カット2・4とつながらない）、光る糸と輪がなく糸巻きはモチの前の棚。カット1・2・4・5、人物の外見、文字なしは合格（カット1・2・4でポコが階段ではなくカメラ向きなのは軽微）。
  - 規則どおり作り直さず停止。**ロックは保持**（費用確定・予約 settled・画像は保存済み）。公開予定 12/21 19:00 JST（承認済みの投稿版が 12/21 18:30 までに main に入れば auto-tick が予約）。直し方（第4・5話と同じ無料の編集＝カット3を使わずカット2/4の寄りと鈴の切り抜き合成でつなぐ、または有料の修正生成）は利用者の判断待ち。分析（analytics-due）は停止のため今回は見ていない。
- 2026-12-18 11:20 JST 滞っていた処理の解消（利用者「パソコン開いたから滞ってる処理全て行って」。費用0円。課金・予約・公開・再アップロード・認証変更・権限追加なし）: ①AIモデルの7面図を新しい環境へ取り出す `archive-restore` を追加（drive-token の --then で使う。Drive から取り出して sha256 照合。実地で取り出し・一致を確認）。12/24 の定期実行は、この変更が main に入っていれば LOOK 03 を見送らずに進められる（手順は docs/handoff/ai-model.md）。②main で失敗していたテスト 116件を修正（固定データが第2話以降の登録に追従していなかった・予算上限 5,000円への変更・分析記録の実データ）。PR #164 の内容を含む。全 348件成功。③パソコンの moyu フォルダは今もクラウドから使えない（not_available）ため、音楽 @s_moyur の照合はできていない。
- 2026-12-18 10:30 JST 先の段取りの整理（制作側。準備と照合だけ・費用0円。課金・予約・公開・再アップロード・認証変更・権限追加・PRマージなし）: `docs/handoff/plan_2026-12-18.md`。自販機 第6話は auto next=new、12/18 19:01 の定期実行で制作（起動していない）。第6〜10話の公開・制作・QA締切の表、第8話以降の候補（未確定の構想）、再利用素材。UNSCRIPTED AI 第3回 aHH8zoikjsg は 12/19 21:00 JST 予約済み（触らない）、第4回の候補（始まり＋終わりの2枚）。chiharu LOOK 03 は7面図が Git になく新しい環境で取り出せないため、12/24 の定期実行も見送りになる見込み → 取り出し方を利用者が選ぶ。音楽 @s_moyur（rhythmey の予約・preflight・アルバム表紙3枚）は、この環境から読める記録が見つからず未確認。
- 2026-12-17 16:40 JST 自販機 第5話 **YouTube（@moyrr_midnight）を今日 12/17 19:00 JST 公開に向けて準備**（もゆ本人の最新指示。Instagram の同時予約は前提にしない。追加費用 0円）:
  - 公開暦に話ごとの日付の例外 date_overrides（#181 と同じ仕組み）を入れ、第5話だけ 2026-12-17（第6話 12/21・第7話 12/24 は不変）。#181（12/19 案）はマージしない。
  - 投稿パッケージを #182 の保存済み修正版で作り直し（投稿版 ep005-post-8945e3fc55059d6d.mp4 sha256 85ce560a310b…、原版 6ec9927b…、表紙・静止画も新原版から作り直して Drive 保存・照合済み）。動画QA pass → request-review → auto approve-publish（approved・85ce560a310b8403）。
  - 共有ロックは session_01Jd9Qi751eo3t8AEfwAq1Fb が保持中（16:34 取得）。この PR が main に入ったらロックを外し、auto-tick が非公開アップロード（18:30 まで）→ 予約（18:45 まで）を行う。間に合わなければ予約は設定されない（即時公開はしない）。
  - Instagram は投稿先が確定するまで操作しない（@poco.midnight・旧 @moyrr_s とも）。
- 2026-12-17 JST 自販機 第5話の **Drive 保存をクラウド側で代行**（利用者の指示。追加費用 0円。マージ・承認・予約・投稿・有料生成はしていない。共有ロックは空きを確認し、取得していない）:
  - ウェブ側の修正版（roughcut 5fe77c49…・原版 c624523c…・Instagram 用 afea0d52…）はその環境だけにあり Drive 保存が HTTP 403 で失敗していたため取得できない。生成記録では status=unavailable にした（保存されていない）。
  - #171（#180 取り込み済み）の素材を Drive から restore し、同じ編集指示 ep005_roughcut.json で無料で再書き出し。エンコード環境の違いで SHA-256 は一致しないが、旧原版とのコマ比較で変化は 4.8〜12秒（糸巻きと糸）だけ、12秒以降は平均 45 dB で同じ絵。
  - 保存（Drive・読み戻しで SHA-256 一致）: 原版 ep005-final-a2007acc4362e4dd.mp4（sha256 6ec9927b06d5…、自動確認すべて合格）、YouTube 用 ep005-post-8945e3fc55059d6d.mp4（moyrr_s、sha256 85ce560a310b…）、Instagram 用 ep005-post-instagram-79ae33d88faacb79.mp4（poco.midnight、sha256 0ccc089530ab…）、表紙 A cover-A-thread-4f90b80e75d71115.png（既存・14.6秒は変更範囲外のため作り直さず、読み戻しで一致）。
  - 投稿パッケージ（manifest）と承認台帳は旧の投稿版（2ddb1c7d…）のまま。新しい投稿版で承認するには、#181（公開暦）の後に publish package → request-review → 承認が必要。
- 2026-12-17 16時台 JST 自販機 第5話 **糸巻きの縁なじませ（無料）と Instagram 用ロゴ「poco.midnight」（@なし）の書き出し**（利用者の方針。追加費用 0円。再生成・承認・マージ・投稿・予約はしていない）:
  - edits/ep005_roughcut.json: 糸巻きの切り抜き spool_m を糸巻きの形（傾きに合わせた上下のつば＋細い胴）に合わせ、ぼかし 1.5→2.5。カット3の光る糸を 170→200px に伸ばして胴まで届かせた。変化は 4.8〜12秒の糸巻きと糸の周りだけ（旧仮編集とのコマ比較で確認）。
  - 新しい原版 ep005-final-5d9847bc6cc84115.mp4（sha256 c624523c…、自動確認すべて合格）。Instagram 用 ep005-post-instagram-172121f2957f8e0a.mp4（sha256 afea0d52…、作者表記 poco.midnight、post_instagram 枠）。YouTube 用 post（moyrr_s 表記、sha 2ddb1c7d…）・brand.json・表紙・第4話は変更なし。表紙 A（14.6秒）は変更範囲外で作り直し不要。表紙 C（5.6秒）は旧原版のまま。
  - Drive への保存は、この環境からのアップロードが HTTP 403 で失敗（storage=upload_failed）。「保存完了」ではない。保存できる環境で persist --episode 5 が必要。
- 2026-12-17 JST 自販機 第5話 **Instagram 専用の投稿版（作者表記 @poco.midnight）を別ファイルで作成**（利用者の指示。追加費用 0円。brand.json・投稿版 post・表紙・投稿文・第4話は変更なし。承認・マージ・投稿・予約はしていない）:
  - ロゴなし原版 ep005-final-efcbf1d0df2a35ee.mp4 に、投稿版と同じ位置・字体・大きさ・不透明度で「@poco.midnight」を重ねた media/ep005/videos/ep005-post-instagram-8dbe012fbe6825ff.mp4（sha256 dbde62b8d3f040afe3906459ec88fb96f2d6c7a8dc21006bd2026fb79985cfe4）。生成記録の別枠 post_instagram に記録（承認・確認待ちの post＝sha256 2ddb1c7d48b5… は変えていない）。
  - 自動確認すべて合格（1080x1920・30fps・20.000秒・-15.7 LUFS・-1.8 dBTP・音声は原版と同一）、黒コマなし、1秒ごとのコマで映像は原版と同じ。Drive に保存し restore --check で一致。
  - 注意: 文字が長くなった分、カット2のボタンの寄り（約4秒）で作者表記が上段のボタンにかかる（半透明。光るボタンにはかからない）。
  - 自動の Instagram 送信（instagram-publish）は投稿版 post と brand.json を使うため、このファイルを送るには送信元の扱いを利用者が決める必要がある。
- 2026-12-17 JST 自販機 第5話「つなぎの糸巻き」を**無料の編集で仕上げ、品質確認に合格**（利用者の指示。追加費用 0円。Instagram 現行アカウント向けのリール素材まで。投稿・予約・YouTube の作業・PR のマージはしていない）:
  - edits/ep005_roughcut.json（既存の5枚だけ）: カット1に雨のしかく（カット5から切り抜き、2つの虹の画面左）とボタンの灯り、最後は光るボタンへ寄る／カット2は同じボタンの寄りから始めて引く（ランタンの持ち替えは寄りの間）、押す光・モチが押し出す糸巻き（カット3から切り抜き）・3.1秒で消灯／カット3は糸巻きをモチの前へ渡し（元の位置は自販機の面で埋めた）、腕先の輪から光る糸、最後は糸巻きへ寄る／カット4は糸巻きの寄りから引き、糸の合図の光／カット5は雨のしかくを虹の間から虹の画面左へ移し、糸の合図2回と階段の上の丸い窓の灯り。
  - final ep005-final-efcbf1d0df2a35ee.mp4（自動確認すべて合格）、投稿版 ep005-post-f7aefa20ec85e0ef.mp4（sha256 2ddb1c7d48b5…）、表紙 A-thread（日）・EN-A-thread（英）・静止画6枚・各投稿先の文章・手動投稿シート。Drive に保存し restore --check で第5話の全件一致。
  - auto qa images pass（再記録）・video pass → request-review（確認待ち）。**approve-publish は未実行**（承認後に main へ入ると auto-tick が YouTube へ送るため。今回の指示の範囲外）。
  - 注意: brand/brand.json の Instagram は moyrr_s。利用者の言う現行アカウント @poco.midnight は未登録（投稿版の作者ロゴ・note/YouTube の文章は moyrr_s）。brand.json は変えていない。
  - 費用: 第5話 66円（画像のみ）。12月 全体 消費656円・残り2,344円、自販機 消費325円・残り1,075円。
- 2026-12-17 14:00 JST AIモデル chiharu LOOK 03（定期実行の追加工程）: **見送り（送信前・費用0円）**。共有ロックは空いていたが、依頼文が参照する基準の7面図 `works/ai-model/references/ref_7view.png` が公開リポジトリに入っておらず（in_git false、Drive「AIモデル」gdrive://1xKmzsXp… にだけ保存）、この新しい環境に取り出す既存の storyengine コマンドがない（restore・import-zip は連載の画像用）。基準画像なしで送ると承認済みの依頼文（@model 参照）と条件が変わるため生成しない。コードは変更していない。LOOK 03 が未生成のため、ダンス試作（gen4_turbo）も行わない。予約・ロックの取得なし。次: 7面図を取り出す手段（例: drive-token の --then で使える取り出しコマンドの追加、または利用者がこの環境へ渡す）を利用者が決める。
- 2026-12-17 13:55 JST UNSCRIPTED AI 第3回「Sugar that un-melts」を制作（定期実行 UNSCRIPTED AI（Code）、事前承認 standing_approval）:
  - 接続確認（push 権限・lock-status --remote・OpenAI 200・Runway 200）→ ailab next=produce（第3回・12/19 21:00 枠）→ ロック取得（ailab-session_01Jd9Qi4X6iKydKzuQJpefMt）→ 予約 c911e40d1bf4c852（$1.00、1.15倍で184円）。
  - AI の選択: お題「紅茶の中で溶けた砂糖が角砂糖に戻る」、方法「始まりの静止画1枚（gen4_image）＋ gen4_turbo 5秒、終わりの形は文章だけで指示。作り直しは各1回まで」。
  - 結果: 静止画1枚目は不採用（泡のよう）、2枚目を採用。動画は2回とも指示どおりにならず（1回目は手袋の手、2回目はトングが外から立方体を入れる）。上限に達したので生成を止め、2本を生成したまま見せる回に編集（24.9秒）。品質確認 pass（qa.json、video sha256 7ccfd506…）、投稿版 package.json。
  - 改善の試み（1つ）: 生成した動画を2.4秒目から見せる・25秒以内（experiments.json）。
  - 実費 **Runway 66クレジット＝$0.66（106円）**、settle 済み。12月 全体 消費762円・残り4,238円、UNSCRIPTED AI 消費339円・残り861円。
  - 次: 制作 PR のマージ後、Actions の auto tick が 12/19 21:00 JST の枠へ非公開＋publishAt で予約し、公開後に public を確認して記録。即時公開はしない。
  - 注: 全テストは main（3238f1d）の時点で既に失敗あり（test_budget の上限値など、#174 の予算変更後）。この作業ではコードを変更していない。
- 2026-12-16 19:05 JST 自販機 第5話「つなぎの糸巻き」の制作を開始し、**画像の品質確認で不合格・停止**（定期実行、事前承認 standing_approval）:
  - 接続確認（push 権限・lock-status --remote・OpenAI 200）→ auto next=new → ロック取得（session_01Jd9Qi6JNYg9neBJjJzFhqG）→ mark-started → plans/ep005.json を作成（第4話と同じ夜の続き。新しい品物「つなぎの糸巻き」：糸の端と糸巻きを別々の者が持つと光って切れずに伸び、引いた回数だけ相手に伝わる）→ validate → auto approve-draft → 登録 → 予約 fb13c77fcf6b99d8（$0.6928）→ drive-token 経由で画像5枚生成・Drive に保存（storage 未保存 0/5）→ settle。
  - 改善の試み（1つ）: 最後の1秒に、階段の上の丸い窓に灯りがともる小さな引き。見る指標は平均視聴率・リピート（第1話 day7 は再生2で判断保留）。
  - 実費 **約66円（画像5枚）**。12月 全体 消費656円・残り2,344円、自販機 消費325円・残り1,075円。
  - 品質確認（auto qa images fail）: カット1に雨のしかくがない／カット2・3でランタンがポコ自身の右の腕先（台本は左。カット3は糸巻きも左右逆）で、カット1→2・3→4でランタンが画面の左右を入れ替わる／カット5で雨のしかくが2つの虹の間（正史は虹の画面左）。人物の外見・ボタン位置（下段・画面左から3つ目）・カット4・文字なしは合格。
  - 規則どおり作り直さず停止。**ロックは保持**（費用確定・予約 settled・画像は保存済み）。公開予定 12/18 19:00 JST。直し方（第4話と同じ無料の編集＝雨のしかくの切り抜き合成と寄りでの持ち替え、または有料の修正生成）は利用者の判断待ち。
- 2026-12-13 02:10 JST 自販機 第4話「ふるさとの切手」を**無料の編集（A）で仕上げ、承認済み**（利用者の指示。追加費用 0円）:
  - edits/ep004_roughcut.json（既存の5枚だけ）: カット2に2つの虹（カット1の石畳から写す。雨のしかくの画面右）、カット3にボタンの灯り（1.9秒で消灯）とモチの額→ポコの腕先への切手の受け渡し、カット3の終わりは切手へ寄り、カット4は台本どおりの寄りでランタンの切手から始めて引く（同じ物でつなぎ、左右の入れ替わりを寄りの中に収める）、カット4・5の切手に「上へ続く石の階段と暖かな丸い窓」の絵（図形）、カット5に雨のしかく（カット2から切り抜き、2つの虹の画面左の石畳）。カット2の光るボタンは画像どおり下段・画面左から2つ目（前回の品質確認の『左端』は見誤り）。
  - final ep004-final-8653ab0dcccbee42.mp4（自動確認すべて合格）、投稿版 ep004-post-d066b8b73e453fa0.mp4（sha256 3c04490368a4…）、表紙 A-stamp（日）・EN-A-stamp（英）・静止画6枚・各投稿先の文章。Drive に保存し restore --check で全件一致。
  - auto qa images pass（再記録）・video pass → request-review → auto approve-publish（approved）→ publish manual。
  - 費用: 第4話 66円（画像のみ）。12月 全体 消費590円・残り2,410円、自販機 消費259円・残り1,241円。
  - 次: 記録 PR のマージ後にロックを外し、auto-tick が YouTube へ非公開アップロード → 12/15 19:00 JST（2026-12-15T10:00:00Z）の予約公開。テストの固定データ（第4話登録後に壊れた3件）と英語表紙 edits/ep004_covers_en.json は自動マージの対象外のため別 PR。
- 2026-12-13 01:40 JST 自販機 第4話「ふるさとの切手」の制作を開始し、**画像の品質確認で不合格・停止**（利用者の「進めることは進めて良い」、事前承認 #158）:
  - ロック取得（session_01Jd9Qi751eo3t8AEfwAq1Fb）→ validate → auto approve-draft（standing_approval）→ 登録 → 予約 add953ad210ba34a（$0.6928）→ 画像5枚生成（初回は Drive のトークン未取得で送信前に停止・費用なし、drive-token 経由で再実行）→ Drive に保存し restore --check で全件一致 → settle。
  - 実費 **$0.4121（約66円）**。12月 全体 消費590円・残り2,410円、自販機 消費259円・残り1,241円、第4話 66円。
  - 品質確認（auto qa images fail）: カット5の切手の絵が雨雲（台本は石の階段と丸い窓＝結末）・雨のしかくなし／カット2は光るボタンが下段の画面左端（台本は左から2つ目）・虹なし／カット3→4でポコが自販機の画面右側から左側へ移る。カット1・3・4・人物の外見・文字なしは合格。
  - 規則どおり作り直さず停止。**ロックは保持**（状態は把握済み：費用確定・予約 settled・画像は保存済み）。公開予定 12/15 19:00。直し方（無料の編集か、有料の修正生成か）は利用者の判断待ち。
- 2026-12-13 01:20 JST YouTube 認証を本番環境で再発行（利用者の指示。費用0円）:
  - Google Auth Platform（midnight-vending-machine）を本番環境へ切り替えた後、YOUTUBE_MIDNIGHT_REFRESH_TOKEN・YOUTUBE_AILAB_REFRESH_TOKEN を youtube-token（Issue #155 経由の暗号化受け渡し）で再発行し、利用者が GitHub で更新。値は会話・ログに出していない。
  - 読み取りで照合: whoami midnight → @moyrr_midnight（UCm8qhXwyx3mC4whT5Sk3uDw）、第3話 XHtPk9AZKUY public・processed。whoami ailab → @moyrr_ailab（UC8WV84HPTfKe48jRAqjCI7A）、ailab find 第2回 oEk53-ldS-8 public。auto-tick selftest ok:true、dry-run は plan 空（エラーなし）。
  - 利用者の指示「4は続きは作って」で第4話の一時停止（#157）を解除する PR #158（standing_approval enabled=true）。マージは利用者の承認待ち。第4話は plans/ep004.json（#145「ふるさとの切手」）を使う。
  - UNSCRIPTED AI 第3回（12/19 枠）は未制作（ailab next = produce）。次の定期実行は 12/19 21:01 のため、それまでに制作するかは利用者の判断待ち。
- 2026-12-11 02:30 JST 予約の照合（利用者の依頼、読み取りだけ）:
  - 自販機 第3話「まよいのランタン」: PR #137 は利用者がマージ済み（13e3a63）。共有ロックは解放済み（holder null、last_holder session_01Jd9Qi751eo3t8AEfwAq1Fb。この作業の費用は0円、修正生成の予約は settle 済み）。実行中の Actions なし。tick が非公開アップロード（8170f64）と予約（92d2822）を記録。
    YouTube で読み直し（youtube-publish status run 48605351404）: **XHtPk9AZKUY・private・publishAt 2026-12-12T10:00:00Z（= 12/12 19:00 JST）・processed**。投稿版 sha256 3ff01bff0745… は承認と一致。アップロードは完了（再送なし）。
  - UNSCRIPTED AI 第2回（ailab find run 48605423527）: **oEk53-ldS-8・private・publishAt 2026-12-12T12:00:00Z（= 12/12 21:00 JST）**。
  - Instagram 第3話（@moyrr_s）は 12/12 の公開時に自動を1回試み、失敗なら手動（C）に切り替え（PR #136）。
- 2026-12-10 04:50 JST 画面との照合の依頼（Claude in Chrome、読み取りだけ）: この会話（クラウド）からは利用者の Chrome・PC に接続できず（Claude in Chrome のツールなし、接続できる PC なし）、Instagram・Facebook/Meta・YouTube Studio の**画面は未確認**。代わりに API で読み取り:
  - 自販機 新チャンネル（UCm8qhXwyx3mC4whT5Sk3uDw・@moyrr_midnight）: 第1話 DIKnz_27SOU public（run 48378953004）、第2話 pU4mapdGeCA public（run 48378825201）・再生リスト「The Midnight Vending Machine｜午前0時の自販機」（公開・2本）に入っている（inspect run 48379025010）。第3話は**未アップロード・未予約**（PR #137 のマージ待ち。マージ後に tick が非公開アップロードと 12/12 19:00 の予約を行う）。
  - 旧チャンネル NSBSIQM1miA: 旧チャンネル用トークン失効のため API で読めない。台帳は 12/9 Studio で非公開（PR #135、画面で確認した記録）。
  - UNSCRIPTED AI（UC8WV84HPTfKe48jRAqjCI7A）: 第1回 v9TCOxMt2fE public、第2回 oEk53-ldS-8 private・publishAt 2026-12-12T12:00:00Z（= 12/12 21:00 JST）（ailab find run 48378825001・48379124664）。
- 2026-12-10 04:20 JST 自販機 第3話の仕上げと Instagram の切り替え準備（利用者の指示。追加の有料生成なし）:
  - **第3話「まよいのランタン」20秒版を完成・承認**: 通常速度で、生成画像と合成の切り替え（0.35〜0.45秒のクロスフェード）でポコが二重に見えたため、切り替えをすべて1コマ（0.04秒）に変更（edits/ep003_roughcut.json）。final ep003-final-9f3a6530d0ed605a.mp4（自動確認すべて合格。旧版 e8ab77b2・eda5ec02 も保存）。表紙 A-lantern（日）・EN-A-lantern（英）、投稿版 ep003-post-27126e5cb9443146.mp4（sha256 3ff01bff0745…）、publish/ep003/ の各投稿先の文章。Drive に保存し restore --check で照合。動画QA pass → request-review → 事前承認で approved。費用 0円。
  - **制作の記録は PR #137（利用者のマージ待ち）**: `auto merge` は edits/ep003_covers_en.json が許可外のため停止し、通常のマージはこの環境では拒否された。PR #137 には共有ロックの解除（production/lock.json）も含む。**マージされるまで、ロックが残るため定期タスク・auto tick は第3話を進めない。12/12 19:00 公開には 12/12 の公開前（できれば 12/11 中）のマージが必要**。マージ後、tick が YouTube へ非公開でアップロード → 12/12 19:00 の予約公開。
  - **Instagram 第3話の扱い（利用者の決定: 復旧すれば自動、間に合わなければ今回だけ C）**: PR #136（マージ済み）で、暦 manual_fallback {"3": ["instagram"]} を追加。12/12 の公開時に自動投稿を1回だけ試み、失敗して既存投稿も見つからなければ、台帳 history に manual_pending を記録して以後は自動で再送しない。Issue #91 に「手動投稿へ切替」を通知。利用者がプロフィールで未投稿を確かめて手動投稿し、返したリール URL を `publish record --episode 3 --platform instagram --url <URL>` で記録すると解除され、関門（youtube_midnight＋instagram）が満たされる。
  - **Instagram の再確認（読み取りだけ、12/10 04:00 JST 頃）**: 自販機 @moyrr_s の instagram-publish inspect（run 48378197927）は引き続き HTTP 400 code=200 sub=5258005「API access blocked」。UNSCRIPTED AI @moyrr_ailab の ailab-instagram inspect（run 48378266889）は INSTAGRAM_AILAB_* 未登録で通信前に停止（自動投稿は無効のまま）。プロフィールはこの環境から確認できない。
  - 旧チャンネル第2話 NSBSIQM1miA は利用者の指示で Studio から非公開化済み（PR #135）。旧チャンネル用 YOUTUBE_REFRESH_TOKEN は失効のまま（第3話以降は旧チャンネルを使わないので急ぎではない）。
  - 予算: 今回 0円。12月 全体 消費511円・残り2,489円、自販機 消費193円・残り1,307円、第3話 119円。
- 2026-12-10 03:10 JST Instagram の状態確認（2作品、利用者の依頼。読み取りだけ・投稿/再投稿/設定変更なし）:
  - 自販機 @moyrr_s: 台帳では第1話 https://www.instagram.com/reel/DgcUWxWzUQ9/（12/2 10:18Z、post_id 18106232528374711）・第2話 https://www.instagram.com/reel/Dgc2GD3BGkL/（12/2 15:12Z、post_id 18511728133103050）が posted。既存の認証で inspect（run 48369845313）・find 第1話（48369945600）・find 第2話（48370014219）を実行したが、3件とも最初の読み取り（アカウント情報）で HTTP 400 OAuthException code=200 sub=5258005「API access blocked」。12/9 の inspect（run 48272082794）から続いている。投稿の送信・失敗の記録はない（第3話以降はまだ送る時刻前）。プロフィール上のリールは API でもこの環境の Web（instagram.com に接続不可）でも**未確認**。判別: 投稿権限ではなく、アプリ（moyrr_s Auto Publisher）またはその管理側（Facebook アカウント・ビジネスポートフォリオ Moyrrs）で API 全体が止められている可能性が高い（読み取り1回目から拒否されるため）。Instagram アカウント自体の制限かは API からは判別できない。管理者の Facebook アカウントはロック中（本人確認不成立）。
  - UNSCRIPTED AI @moyrr_ailab: 台帳 works/unscripted-ai/ledger.json に第1回の Instagram 記録なし（YouTube v9TCOxMt2fE だけ）。ailab-instagram inspect（run 48370095155）・find 第1回（48370163256）とも「INSTAGRAM_AILAB_ACCESS_TOKEN／INSTAGRAM_AILAB_USER_ID が未登録」で通信前に停止。認証先のユーザー名は未確認、config の verified_username は null のため**自動投稿は無効**。自販機の認証は使っていない。プロフィール上の投稿の有無は未確認（手動で上げたものがあれば、認証登録後の find で照合できる）。
- 2026-12-10 03:15 JST 自販機 第3話の修正生成（利用者承認: カット2・3・4＋ランタンの1枚、自販機の12月予算から合計60円以内・各1回・最大4枚）:
  - 送信前に見込み（1枚 $0.0899 で上限側）を確認し、4枚とも1回ずつ送信。全て成功・失敗なし・再試行なし。実費 $0.3338（約53.4円）、予約 6d958c0bcd417df3 は settle。承認額は pipeline approve-paid で第3話 $0.79（既存 $0.4121＋今回の上限）として記録。
  - 生成: カット5の画像を配置の参照にして同じ画角でそろえた。fix_cut02（左列の真下で腕を真上、腕先は下段まで）・fix_cut03（腕先が中段・画面左端の光るボタンに触れる瞬間）・fix_cut04（着地、足元に2つ目の虹、第1話の虹と同じ質感）・fix_lantern（持ち手と左へ傾く火が見える大きさ、ボタン消灯）。夜空の虹なし。
  - 比較: 旧版（合成だけ、ep003-final-e8ab77b25fbb325f.mp4）と並べ、4枚とも改善したので全て採用。編集（edits/ep003_roughcut.json）は合成の動き（歩く・浮く・降りる・ランタンを渡す）から生成した絵へクロスフェード。新版 ep003-final-eda5ec0231e2622a.mp4（自動確認すべて合格）。旧版も残す。画像・動画とも Drive に保存し restore --check で全件照合済み。
  - images の品質確認を pass で記録し直した（修正生成の内容を記載）。残る点: カット1の虹はフェルトの虹（今回の対象外）、クロスフェードの途中で一瞬二重に見える。
  - 次: 表紙・投稿版・完成動画の確認は次回の定期タスク（12/10 19:01）。12/12 19:00 公開予定。旧チャンネル第2話の非公開化は旧チャンネル用トークンの発行し直し待ち、Instagram（API access blocked）の扱いは利用者の判断待ち（前項）。
  - 予算: 12月 全体 消費511円・残り2,489円、自販機 消費193円・残り1,307円、第3話 119円（1本の上限300円）。
- 2026-12-10 02:30 JST 自販機 第2話の後処理と第3話の無料修正（利用者の指示。追加課金なし・再アップロードなし・削除なし）:
  - **ロック**: 12/9 19:01 の制作タスク（session_01Jd9Qi4y2vFfzRThfpN6rJW）は終了済み（会話は待機・ターン終了）、画像5枚の実費 $0.4121（約66円）は records に記録済み・予約 1cf0d49eadfebbe9 は settle 済みを確認してから解除（PR #126）。その後この作業のために session_01Jd9Qi751eo3t8AEfwAq1Fb が取得（PR #127）し、この記録のマージ後に解除する。
  - **第2話の後処理**: 解除後の auto-tick（run 48355659999）で再生リスト追加は成功（playlist_added、PLVK70r-WHOhQ）。旧チャンネル第2話 NSBSIQM1miA の非公開化は **失敗**: 旧チャンネル用の認証 YOUTUBE_REFRESH_TOKEN が「invalid_grant: Token has been expired or revoked」（台帳 post_publish_failed、legacy）。読み直し: youtube-publish status（run 48355972832）で新チャンネル pU4mapdGeCA は **public**・処理済み、playlist（run 48356083978）は added=false・in_playlist（二重追加なし）。旧動画 NSBSIQM1miA は旧チャンネルの認証が通らないため**読めない（未確認）**。変更・削除はしていない（公開のままの可能性が高い）。
  - **利用者の作業**: 旧チャンネル用の YOUTUBE_REFRESH_TOKEN を OAuth Playground で発行し直し、Actions シークレットの YOUTUBE_REFRESH_TOKEN だけを更新（新チャンネル用・Drive 用・Instagram 用は触らない。docs/youtube_setup.md）。Google の OAuth 同意画面が「テスト中」だと7日で失効する。更新後は auto tick の再試行（POST_RETRY_HOURS 後）か、依頼があれば hide-legacy を1回だけ起動し、読み直して記録する。
  - **第3話「まよいのランタン」**: 画像は作り直さず、編集（edits/ep003_roughcut.json）で直した。カット5の画像（ポコがボタン盤の左列の真下）からポコを切り抜き、空いた所を同じ画像の自販機・壁・石畳で埋めた背景をカット2〜5で共通に使う → カット2は画面左から2歩で左列の真下へ・つま先立ち、カット3は同じ位置でまっすぐ浮いて中段・画面左端のボタンを押す（立方体は上下反転＋雨を上へ）、カット4は同じ位置へ着地して足元に2つ目の小さな虹、カット5は夜空の台本にない虹を空で埋めて消し、第1話の虹（画面左の床）と2つ目の虹の2つ。ランタンは画像にないため仮の合成（生成りの紙の玉＋木の持ち手＋左へ傾いた火）。roughcut → finalize（ep003-final-e8ab77b25fbb325f.mp4、自動確認すべて合格）。`auto qa --stage images` を **pass** で記録し直した（編集で直したことを各項目に記載）。費用 0円。
  - 第3話の残る判断（利用者）: (1) 押す・つま先立ちで腕を真上に伸ばす絵はなく、体の上下と光で見せている (2) カット1の虹はフェルトの虹、カット2以降は床に映る光の虹で見た目が違う (3) ランタンは仮の合成で、火の傾きは小さくて見えにくい (4) 浮いている間、ポコのいた場所の埋め跡（壁・自販機の模様のくり返し）が見える。いずれも有料の作り直しをするなら対象はカット2〜4（＋ランタンの見える1枚）で、承認なしには行わない。
  - 次: 制作の続き（表紙・投稿版・完成動画の品質確認・承認・保存）は次回の定期タスク（12/10 19:01）が auto next の resume で行う。12/11 19:00 までに投稿版ができれば 12/12 19:00 公開。Instagram は「API access blocked」のまま（第3話の Instagram の扱い A/B/C は利用者の判断待ち）。
  - 予算: 今回 0円。12月 全体 消費458円・残り2,542円、自販機 消費140円・残り1,360円。
- 2026-12-09 20:20 JST 自販機第2話の公開後の確認（利用者の依頼、読み取りだけ。再送・変更・課金なし）:
  - 確認済み: 新チャンネル pU4mapdGeCA は予約どおり公開（tick が YouTube で public を確認、台帳 posts.youtube_midnight 2026-12-09T10:02:30Z・published_by_schedule、commit 429098a）。Issue #91 に「公開完了」通知（10:02:32Z）。起動は 19:01 の Claude 定期タスクの auto sync-tick による auto-tick（run 48276865581、workflow_dispatch）で、schedule 起動による記録ではない。
  - **未完了: 再生リスト追加・旧チャンネル第2話 NSBSIQM1miA の非公開化**。19:51 の schedule tick（run 48285479349）は「共有ロックが session_01Jd9Qi4y2vFfzRThfpN6rJW に保持中のため見送り」。ロックは第3話の画像の品質確認不合格で停止した定期タスクが保持したまま（PR #124）。ロックが外れるまで後処理は進まない。旧動画は削除されていない（変更なし）。
  - 共有ロック: null ではない（上の保持中）。この確認では外していない（別の実行のロック）。
  - 第3話: 19:01 の定期タスクで制作を開始し、画像5枚（約66円）を生成したが品質確認で不合格・停止（12/12 公開に向けて利用者の判断待ち）。
- 2026-12-09 19:24 JST 定期タスク（自販機）: **停止（第3話 画像の品質確認が不合格）**。
  - 第2話: auto sync-tick で auto-tick（run 48276865581）を起動し、YouTube 新チャンネル pU4mapdGeCA の公開（台帳 2026-12-09T10:02:30Z、published_by_schedule）が main に記録された（commit 429098a）。再生リスト追加・旧チャンネル第2話（NSBSIQM1miA）の非公開は auto-tick の後処理待ち（この実行では未確認）。
  - 第3話「まよいのランタン」: 利用者採用の plans/ep003.json を書き直さず validate → auto approve-draft → 登録。予約 1cf0d49eadfebbe9（$0.70 上限）→ 画像5枚を生成（$0.4121＝約66円、settle 済み）。Drive への保存は images 内で persisted（restore --check は、persist が ep001/ep002 の表紙のローカル欠如で exit 1 になったため未実行）。
  - 画像の品質確認（auto qa images fail）: カット2〜4でポコの位置が台本（ボタン盤の左列の真下）と違う（カット2は自販機の画面左端、カット3は画面右の外、カット4は画面左の端で3→4の左右が逆）。第1話の虹がカット2〜4で消え、カット5は夜空に台本にない虹。人物の外見・9:16・文字なしは合格。
  - 自動の作り直しはしない。次の操作は利用者の判断: (a) 該当カットの作り直し（追加費用。例外承認が必要）、(b) このまま採用（品質確認の判断を利用者が変える）、(c) 第3話の公開（12/12 19:00）を見送る。12/11 19:00 までに投稿版がなければ tick が通知し、その回は公開しない。
  - ロックは停止のため保持（holder session_01Jd9Qi4y2vFfzRThfpN6rJW）。費用: 今回 約66円。12月 全体 消費458円・残り2,542円（自動で使える残り2,327円）、自販機 消費140円・残り1,360円。
- 2026-12-09 自販機の Instagram 接続確認（読み取りだけ）が「API access blocked」（HTTP 400 code=200 sub=5258005、run 48272082794）で失敗。詳細と影響は docs/handoff/midnight-vending-machine.md。
- 2026-12-09 15:05 JST UNSCRIPTED AI の Instagram（@moyrr_ailab）投稿を実装（PR #117・#118、費用 0円・投稿なし）: 利用者が第1回の投稿と、以後の承認済み各回の自動投稿を許可。専用の Actions `ailab-instagram`（INSTAGRAM_AILAB_* だけ。自販機の INSTAGRAM_* は渡さない）、ユーザー名 moyrr_ailab の確認（違えば送らない）、承認済み動画の sha256 全文照合、#shorts だけ外した承認済み投稿文、送る前と結果不明時の投稿一覧の照合、台帳 posts.instagram_ailab。auto tick は YouTube の公開記録後に1回だけ送り、失敗は tick の停止にしない（docs/instagram_ailab_setup.md）。**専用の認証が未登録**（inspect run 48240013474 で確認、送信なし）。**第1回は未投稿、自動投稿は無効**（config の instagram.verified_username が null）。次: 利用者が初回連携でシークレット2つを登録 → inspect でユーザー名確認 → verified_username を入れる → 第1回を check → 1回だけ publish → リール確認・記録。
- 2026-12-09 09:23 JST 引き継ぎの整理（利用者の報告を反映。課金・投稿・予約・認証・ネットワークの変更なし）: 本人用 YouTube（UCGznhN3RnFBtcNFat21hQNA）は表示名 moyu・@s_moyur などに変更済み（利用者が ChatGPT 側で確認。Claude は未確認）。12/22 のハンドル移行の通知・試行は ChatGPT 側で予約済みで、Claude 側には作らない（Claude 側のハンドル関連の有効な予約はないことを読み取りで確認）。利用者が YouTube Studio で自販機第2話 pU4mapdGeCA（12/9 19:00）と UNSCRIPTED AI 第2回 oEk53-ldS-8（12/12）の公開予約を確認済み。詳細は docs/handoff/midnight-vending-machine.md「本人用チャンネルとハンドル移行」・unscripted-ai.md。
- 2026-12-08 照合（利用者の指示・課金なし・変更なし）: 2026-12-06 の「UNSCRIPTED AI 第2回 停止（未制作・通信不可）」の記録は、旧タスク trig_014TMXtBAKWo2jaKRR2SAGSs の会話（組み込みの既定環境）での当時の事実で、**現在は古い**。その後、midnight-vending-machine 環境の Code タスク（trig_0142zN5SVVAVcfuZLL2cnnDy）で OpenAI 200・Runway 200 を確認（12/6）、第2回「ice that climbs」を制作（110円、qa pass、video sha256 7d64ae4e…）し、oEk53-ldS-8 を 2026-12-12 21:00 JST に予約（台帳 scheduled、利用者が YouTube Studio で予約を確認）。この会話の環境からは今も api.openai.com・api.dev.runwayml.com とも CONNECT 拒否（制作には使わない環境）。GitHub 書込・ロック読取（null）は可。第2回の再生成・再送・予約変更はしない。注意: 有効なタスク UNSCRIPTED AI（Code）の指示文（docs/handoff/routine_prompts/ailab.md と同じ）は「第2回の制作」「公開は ailab publish」が残る古い記述だが、ep002 があるので第2回の制作は起きず、公開はコード側で auto tick の予約公開に移っている。指示文の更新は利用者の判断待ち
- 2026-12-07 23:05 JST 自動化の最終確認と UNSCRIPTED AI 第2回の事前制作（PR #94〜#101）:
  - **成功の区別**: 「送信対象なしの tick 成功」（run 47828770957 など。何も送っていない）と「予約→公開確認→後処理までの成功」は別。後者は**まだ一度も通しで起きていない**。最初は 12/9 19:00 の自販機第2話（予約済み・公開待ち）。予約の設定と読み直しまでは本番で成功（自販機第2話 pU4mapdGeCA・UNSCRIPTED AI 第2回 oEk53-ldS-8。Actions の読み取り自己確認 run 47836453157 で両方 private＋正しい publishAt）。
  - **自販機: 公開確認→制作の連携**: 12/9 は 19:00 公開・19:01 Claude・19:07 以降 tick。Claude が先に起動すると記録がまだ無く、第3話の制作が翌日に回るおそれがあった。→ `auto next` が前の話の予約時刻経過・未記録なら `sync` を返し、`auto sync-tick` が auto-tick を起動して main の記録を待つ（最大3回・およそ15分、同時実行は concurrency で1本）。入らなければ停止として報告し制作は次回。scheduler 有効中は `auto publish`／`post-publish` をコードで拒否し、後処理待ちで制作を止めない。
  - **UNSCRIPTED AI**: 12/12 21:01 に制作を始めると同日 21:00 の枠に間に合わないため、公開は auto tick の予約公開（ailab-publish schedule。15分〜14日先の暦の枠だけ、結果不明は読んで照合し以後は送らない）に移し、制作は公開枠の7日前から（`ailab next` が produce）。第2回「Ice that climbs」を事前制作（AI がお題と方法を選択、Runway 69クレジット＝$0.69・110円、品質確認合格、PR #97）し、2026-12-12 21:00 JST へ予約済み（oEk53-ldS-8、PR #99）。予約条件（15分〜14日前）と公開枠（土曜 21:00）は矛盾しない。次の制作は第3回（12/19 枠）を 12/12 21:01 の定期タスクで。
  - **ジョブログ取得の失敗**: Actions の新しい gh は色の制御文字を含むログを出力しない（--allow-escape-sequences が必要）。初回 tick（自販機第2話）と UNSCRIPTED AI の予約 tick はこれで結果を読めずに止まった（YouTube 側は成功、結果行から記録・再送なし）。PR #100 で修正し、自己確認で実機確認。
  - **通知**: Issue #91 へのコメントは GitHub の通知（GitHub アプリ／メール。利用者の Watch・通知設定に従う）で、以前に到着を確認した **Claude の予約タスクのプッシュ通知とは別物**。通知テスト（12/7 22:28、github-actions[bot] のコメント、投稿・課金なし）を1回送った。iPhone への到着は**利用者の確認待ち**。通知の失敗はジョブの停止理由に入れてジョブを失敗にし、ジョブ概要に残す（握りつぶさない）。Actions の失敗メールも届く。
  - **定期実行（schedule）の実測（2026-12-08 02:47 JST 時点）**: schedule イベントによる auto-tick の起動を**確認した**（main 上、送信・記録なしの通常実行＝dry-run ではない、いずれも成功・停止なし・計画は空）。
    - 実行: 14:46Z（14:37 枠、9分遅れ）run 47845909764／16:13Z（16:07 枠、6分遅れ）run 47863653984／17:34Z（17:07 枠、27分遅れ）run 47880470215。
    - 起動しなかった枠: 13:37・14:07・15:07・15:37・16:37（17:37 は確認時点で未起動）。13:37〜17:37 の9枠のうち3枠だけ。取り消し・失敗の実行は残っていない。**原因は未確定**（GitHub の schedule は混雑時に遅延・間引きがあると説明されているが、この枠がそれによるかは確かめられない）。
    - 遅れの 6・9・27 分は**実測値**で、最大の遅れの保証ではない。
    - 設定: workflow は active、既定ブランチ main・公開リポジトリ・アーカイブなし、cron "7,37 * * * *"。Actions の権限設定（actions/permissions）はこの環境のプロキシから読めない（403）が、schedule の実行自体は成功しているので無効ではない。
    - 区別: 「schedule で起動した送信なしの tick」は確認済み。「schedule による 予約→公開確認→記録→後処理」はまだ（最初は 12/9 19:00 の自販機第2話）。**それを確認するまで自動運用は完成としない**。
    - 影響: 公開時刻は YouTube の publishAt が守るので変わらない。確認・記録・通知・後処理は、間引きで数十分〜1時間半ほど遅れうる。自販機は 12/9 19:01 の Claude 定期タスクが auto sync-tick で補う。UNSCRIPTED AI（12/12 21:00）の確認・記録は schedule 頼み。
    - 利用者の判断（2026-12-08）: cron は30分ごとのまま。外部サービスは使わない。UNSCRIPTED AI にも sync-tick の補助を追加（下）。
  - **sync-tick の補助（両作品）**: 予約時刻を過ぎたのに公開の記録が main にないときだけ、Claude の定期タスクが `auto sync-tick`（自販機）／`ailab sync-tick`（UNSCRIPTED AI）で auto-tick を起動して記録を待つ。作品・回・動画 ID を照合、記録済みなら何もしない、動いている auto-tick があれば起動せず待つ、上限は起動3回・各6分・間隔3分（最大およそ24分）、有料の処理は呼ばない。Claude が動けるときの補助で、利用上限への対策の保証ではない。あわせて、UNSCRIPTED AI は公開を記録した同じ日でも次の回の制作を止めないように直した（12/12 21:01 に第2回を確認→第3回の制作）。
  - **次の確認（新しい予約は作らない）**: 12/9 19:00 の自販機第2話の公開後に、公開状態・台帳の記録・旧チャンネル第2話（NSBSIQM1miA）の非公開化・再生リスト・ロックの解除をまとめて確認する（通知は Issue #91 と既存の Claude 定期タスクの報告）。
  - **重複防止**: 有効な Claude タスクは「午前0時の自販機（Code）」「UNSCRIPTED AI（Code）」の2件だけ（旧4件は無効を確認）。どちらも公開コマンドはコードで拒否され、公開・予約・記録は auto tick だけ。公開済みは二度記録しない、再生リストは追加前に有無を確認、後処理の失敗は公開の失敗にせず1回だけ再試行、結果不明は読んで照合してから。
  - **予算**: 台帳と一致を確認。12月の消費 379円（自販機 74・UNSCRIPTED AI 234・AIモデル 72（予備））、残り全体 2,621円、うち予備の残り 228円（自動では使わない）、自動で使える残り 2,393円。UNSCRIPTED AI の残り 966円。表示の「うち予備 300円」は誤りだったので直した（PR #94）。
  - **AIモデル 静止画（2026-12-07）**: gen4_image 1枚（予備から上限15円）を1回送信したが、依頼文の文字数超過で入力検証により拒否。生成なし・課金0（784→784）。再試行せず停止。利用者の承認で短縮版を1回だけ再送し成功（8クレジット＝約13円、予備から。784→776）。Drive「AIモデル」に保存・照合済み。12月の消費 392円・予備の残り 215円。採否は利用者の判断待ち（docs/handoff/ai-model.md）。
- 2026-12-07 22:20 JST 自動公開を Actions の定期処理（auto tick）へ移行（PR #89・#90・#92、費用 0円）:
  - **仕組み**: `.github/workflows/auto-tick.yml` が毎時 :07・:37 に `auto tick` を実行する（秘密情報なし・GITHUB_TOKEN だけ。Claude の利用上限に関係なく動く）。`production/scheduler.json` が enabled=true の間は、Claude の定期タスク（scheduled_auto.md）は公開・後処理・予約を行わず制作だけをする。
  - **YouTube**: 承認済みの非公開アップロードに status.publishAt（暦の 19:00 JST）を設定して読み直す（15分〜14日先だけ。過去日時・チャンネル ID 不一致・公開済み・別の予約ありは拒否。再アップロードなし）。台帳には「予約」（uploads.publish_at・history scheduled）と「公開」（posts、YouTube で public を確認してから）を分けて記録する。公開を確認した後の tick で、再生リスト追加と旧チャンネルの同じ話の非公開化を行う（再生リストの失敗は公開の失敗にしない。1回だけ再試行）。
  - **通知**: Issue #91「自動公開の通知（auto tick）」へのコメント（公開完了・停止）。同じ内容は二度書かない。停止があればジョブ自体も失敗になり、GitHub の失敗メールが届く。制約: Issue の通知は GitHub の通知設定（リポジトリの Watch・メール/アプリ）に従う。GitHub Actions の cron は数分〜数十分遅れたり、混雑時に飛ばされることがある（そのため予約は YouTube 側の publishAt で行い、cron の時刻には依存しない）。リポジトリに 60 日間変更がないと定期実行は自動で止まる。
  - **初回の本番実行（12/7 22:11）**: 第2話の予約は YouTube 上で成功（run 47827826803、pU4mapdGeCA・private・publishAt 2026-12-09T10:00:00Z）したが、tick が完了直後のジョブログを取れず、通知 Issue 作成直後の再取得でも失敗した。→ 修正（ログは間を置いて取り直す・作成応答の Issue 番号を使う・通知失敗で落ちない）。予約は再送せず、結果行から台帳に記録（PR #92）。修正後の本番 tick（run 47828770957）は成功、計画は空。
  - **第1話**: 新チャンネル DIKnz_27SOU public、再生リスト追加済み、旧チャンネル hzKXg3_BOXo 非公開済み、台帳は main（PR #87）、ロック解放（PR #88）。
  - **予定**: 第2話 12/9 19:00 JST に YouTube が自動公開 → tick が public を確認して記録・Issue に通知 → 再生リスト追加・旧チャンネル第2話（NSBSIQM1miA）の非公開化。第3話「まよいのランタン」の制作は 12/9 19:01 の Claude 定期タスク（第2話の公開記録の後）で、承認済み投稿版ができれば tick が非公開アップロード → 予約 → 12/12 19:00 公開。第3話の投稿版が 12/11 19:00（公開の24時間前）までに無ければ Issue に通知し、その回は公開しない。
  - **残る制約**: 制作（台本・画像・編集）は Claude の定期タスクに依存する。12/7 19:01 の実行は Claude の利用上限（USAGE_LIMIT_REACHED）で失敗した（この日はやることがなく影響なし）。上限に当たると制作が止まり、公開済みの話の公開・後処理だけが続く。Instagram は第1・2話を送らない設定（第3話以降は tick が公開時刻に送る）。
  - 費用 0円。12月の残り 全体 2,731円（うち予備の残り 228円）・自販機 1,426円・UNSCRIPTED AI 1,077円。UNSCRIPTED AI 第2回は未着手（ep002 なし・費用なし。12/12 21:01 の定期タスクで制作、240円以内）。
- 2026-12-06 19:16 JST 同じ実行の続き（PR #82 マージ後に各1回だけ起動・再送なし）: 再生リスト追加は YouTube API HTTP 409「The operation was aborted」で失敗（未追加の可能性。自動では再試行しない）。旧チャンネル第1話の非公開は、新チャンネル DIKnz_27SOU が public であることをワークフローが確認したうえで非公開化を送ったが、直後の読み直しが public のままで失敗扱い（反映遅れの可能性。削除なし・再試行なし）。利用者の確認事項: YouTube Studio で旧チャンネル第1話の公開範囲と、新チャンネルの再生リストに第1話が入っているか。第3話（plans/ep003.json まよいのランタン）は第2話の公開（12/9 19:00 JST の暦）待ちで idle。分析の対象なし。今回の費用 0円、12月の残り 全体2,731円（予備300円含む）・自販機1,426円。ロックは解放。
- 2026-12-06 19:06 JST 定期実行（Code タスク）: 第1話を新チャンネル（midnight、UCm8qhXwyx3mC4whT5Sk3uDw）で公開。非公開アップロード済み DIKnz_27SOU を再送せず公開範囲だけ変更（Actions 結果 privacy private→public、2026-12-06T10:06:35Z 記録）。https://youtube.com/shorts/DIKnz_27SOU 。Instagram は既存投稿のため送らず。再生リスト追加・旧チャンネル非公開は、台帳が main に入る前に起動したためワークフローが「公開済み記録なし」で拒否（何も変更されていない）→ この記録 PR のマージ後に1回だけ起動し直す。費用なし。
- 2026-12-06 05:30 JST 予約タスクを本番へ切り替え（利用者の指示、Claude in Chrome から操作・費用なし）: 既存のチャット型タスクの編集画面には Repository・Cloud environment の欄がないため、claude.ai/code/routines の手動設定で Code タスクを2件新規作成（Repository=airplane0726/midnight-vending-machine、Cloud environment=midnight-vending-machine、ブランチ欄なし・指示で毎回 git fetch で origin/main を使う）。「午前0時の自販機（Code）」trig_01FprX5AVtJWfunGTNEjUEBQ = 毎日19:01 JST・有効・指示は routine_prompts/mvm.md 全文・次回 12/6 19:01。「UNSCRIPTED AI（Code）」trig_0142zN5SVVAVcfuZLL2cnnDy = 毎週土曜21:01 JST・有効・指示は routine_prompts/ailab.md 全文・次回 12/12 21:01。各タスク自身の接続確認（check.md、12/6 05:12・05:13、誤操作で自販機側 05:17 にもう1回、いずれも公開・課金なし）: GitHub読取・push・ロック読取（null）○、OpenAI 200・Runway 200。旧タスク trig_01RVKQqsevZmmck4m4YfEKBT は実行中なし・切り替え前の公開なしを確認して一時停止。旧 UNSCRIPTED AI 2件・trig_01McxSRHYJ9Hq68zJZr7KnJD も一時停止のまま（削除なし）。各作品で有効な本番タスクは1件だけ、接続確認用の指示は本番タスクに残っていない。照合: 自販機の youtube_midnight は第1・2話とも uploaded private のみ（公開記録なし）→ 12/6・12/9 に再送せず公開する予定どおり。接続確認の「承認待ちあり」は next_episode_gate（第1・2話の youtube_midnight 公開待ち）と第3話の approve-draft（事前承認と plans/ep003.json で自動）を指し、利用者の判断待ちではない。UNSCRIPTED AI の台帳は第1回（v9TCOxMt2fE、found_public）だけで episodes に ep002 はなく、第2回は未制作（接続確認の「第1・2話は投稿済み」は誤り）〔**12/6 当時の記録。現在は古い**: 第2回は 12/7 に制作・12/12 21:00 へ予約済み。2026-12-08 照合の項を参照〕。第2回の制作は未開始（こちらからの Run now は権限で拒否。利用者が UNSCRIPTED AI（Code）の Run now を押すか、12/12 21:01 の定期実行で制作し品質合格時のみ公開）。第1回は再送しない。確認用ブランチ claude/access-check-20261205T201217Z・claude/access-check-20261205-201327・claude/access-check-20261205201801 は削除できず残っている（403。後で GitHub で削除してよい）

- 2026-12-05 21:00 JST 更新: 会話のツールで作った新タスク2件（リポジトリなし）は本番指示で起動させないよう無効化のうえ削除。予約は 自販機＝旧タスク trig_01RVKQqsevZmmck4m4YfEKBT（有効、12/6・12/9 の既存動画の公開用）、UNSCRIPTED AI＝なし（旧 trig_014TMXtBAKWo2jaKRR2SAGSs は無効）。利用者が PC で Repository＋midnight-vending-machine 環境の Code タスクを新規作成 → 接続確認だけ（docs/handoff/routine_prompts/check.md）→ 両方通ったら Claude が本番指示へ差し替え・自販機の旧タスクを無効化。手順は docs/handoff/scheduled_tasks_migration.md 冒頭。
- 2026-12-05 予約タスクの実行環境の切り替え（利用者の指示。**設定は途中・公開成功ではない**）:
  - 原因: 有効な2タスク（自販機 trig_01RVKQqsevZmmck4m4YfEKBT・UNSCRIPTED AI trig_014TMXtBAKWo2jaKRR2SAGSs）は組み込みの既定環境で動いていた（API の許可・鍵なし。第2回の CONNECT 403 の原因）。タスクの環境はツールで変えられない。
  - 新タスクを midnight-vending-machine 環境で作成: 自販機 trig_01XZoc7zB78vMuVKbfMqkCFL（毎日19:01・**無効**のまま）、UNSCRIPTED AI trig_01GyJgxk3mgMJ64M3W1imPke（毎週土曜21:01・有効）。旧 UNSCRIPTED AI タスクは無効、旧自販機タスクは 12/6 の第1話公開のため**有効のまま**（公開は GitHub Actions だけで行い API 鍵は不要。新旧を同時に有効にしない）。
  - 新タスク自身の接続確認（12/5 19:40 UTC、課金なし）: OpenAI 200・Runway 200・auto next=idle。ただし **GitHub API・push・ロック読取は 403**（ツールで作ったタスクにはリポジトリが付かない）。利用者が claude.ai/code/routines で2つの新タスクに Repository を追加する必要がある（docs/handoff/scheduled_tasks_migration.md）。
  - 追加後: 自販機は旧タスクを off・新タスクを on。UNSCRIPTED AI は新タスクの Run now で、接続確認 → 第2回の制作（ep002 が無いときは idle でも先に制作）まで進む。
  - 新タスクのプロンプトは旧タスクと同じ内容に、起動時の接続確認（通らなければロックを取らず停止）と、第3話は採用済みの plans/ep003.json を使う旨・第2回の先行制作を追記。予算・承認条件は変更なし。
- 2026-12-06 UNSCRIPTED AI 第2回の制作再開（利用者の指示: 第1回の問題解消までの保留を解除し、全自動の方針に戻す。12/12 21:01 以降の公開が目標）→ **停止**: この実行環境から OpenAI（api.openai.com）と Runway（api.dev.runwayml.com）への通信がプロキシで拒否（CONNECT 403）され、有料生成ができない。ロック取得・予算予約・生成・課金はしていない（費用なし）。利用者の選択:「通信を許可して再開」（0円の代替制作はしない）。利用者がすること: クラウド環境のネットワーク設定で2つの API を許可（変更は新しい会話から有効）。許可後、新しい会話か次の定期実行で、ロック → ailab reserve（240円以内）→ 生成 → 品質確認 → 投稿版 → 制作 PR の順に進める。12/12 21:01 までに品質確認に合格した投稿版がなければ、第2回は公開せず停止を通知する（ailab next は qa 不足で blocked）。自販機の予定は変更なし。第1回は再送しない

- 2026-12-05 22:55 UNSCRIPTED AI 第1回 **公開を確認**（利用者の指示で調査）: ailab-publish の find（読み取りだけ）で接続先 UC8WV84HPTfKe48jRAqjCI7A・動画 v9TCOxMt2fE（題名一致、承認版 sha256 d34da9da… をアップロードしたもの）が **public** であることを API で確認し、台帳に found_public として記録。停止の理由: 21:02 の auto はアップロード直後に公開範囲の変更（videos.update）を送り、エラーは返らなかったが、直後の再読込では private だった（処理中の動画に対する反映の遅れと見られる。自販機第2話は処理完了 processed の後に同じ変更をして直後に public を確認できている）。その後に公開へ反映されたのか、利用者が画面で操作したのかは未確認。再アップロード・再送・公開範囲の再変更はしていない。プラットフォーム側の制限（非公開に固定）は見られない。第2回の有料制作は利用者の指示で行っていない（費用発生なし）。ロックは記録の後に解除

- 2026-12-05 21:02 UNSCRIPTED AI 第1回の定期実行（trig_014TMXtBAKWo2jaKRR2SAGSs）: ailab publish で承認済みの再編集版（sha256 d34da9da…）を UNSCRIPTED AI（UC8WV84HPTfKe48jRAqjCI7A）へアップロード（動画 ID v9TCOxMt2fE）。ただし公開範囲が public にならず **private のまま**（Actions の結果: 公開範囲が public にならない（private））。手順どおり再送・作り直しをせず**停止**。台帳には uploaded_private として記録（公開済みにはしていない）。第2回の制作・予算の予約は行っていない（追加費用なし）。ロックは停止の原則に従い保持（holder ailab-session_01Jd9Qi59snT52JsZKvVVCmS）。利用者がすること: YouTube Studio で v9TCOxMt2fE の状態（API 経由のアップロードが非公開に固定されていないか等）を確認し、公開してよいか・どうするかを決める。決まったら会話で指示し、ロックを外す（auto lock-release --holder ailab-session_01Jd9Qi59snT52JsZKvVVCmS）

- 2026-12-05 20:45 利用者の指示: 自販機の暦を第1話12/6・第2話12/9・第3話12/12、以後3日ごと（publish_calendar.json の first_date=2026-12-06。制作開始は公開日の3日前）に変更し、新タスク trig_01RVKQqsevZmmck4m4YfEKBT を有効化。UNSCRIPTED AI は「再開 unscripted-ai」を記録し、案A（第1回を今夜12/5 21:01の定期実行で公開、第2回12/12）で新タスク trig_014TMXtBAKWo2jaKRR2SAGSs を有効化。旧タスクは無効のまま。予算・承認条件は変更なし

- 2026-12-05 20:45 予約タスクを移行（旧タスクは無効のまま残す。削除なし）: 新タスク「午前0時の自販機 自動公開・制作（毎日19:01・新）」trig_01RVKQqsevZmmck4m4YfEKBT と「UNSCRIPTED AI 自動公開・制作（毎週土曜21:01・新）」trig_014TMXtBAKWo2jaKRR2SAGSs。各タスク自身の1回目の実行で接続確認（公開・課金なし）: 取得・API読取（push=true）・ロック読取（なし）・書込（claude/access-check-mvm-202612051140 / claude/access-check-ailab-202612051141 を push）すべて成功、承認待ちなし。その後プロンプトを本番用（旧タスクと同じ内容＋「GitHub に書けなければ停止」「タスク終了と公開先での公開確認を分けて報告」）に差し替え、時刻を設定して**無効のまま**（利用者が公開日程を決めたら有効化）。旧タスク trig_01McxSRHYJ9Hq68zJZr7KnJD・trig_015vk21vHJJ9rgrA7C8F3Hm5・接続確認 trig_01Wrg5Jnm8WqipfArN3J1MqF は無効。UNSCRIPTED AI は作品の停止も継続。確認用ブランチ claude/access-check-* は削除できなかった（この会話から削除すると 403）。不要なら GitHub で削除してよい

- 2026-12-05 20:17 訂正: 「既存の予約タスクを編集すれば Repository を追加できる」は未確認（iPhone のアプリ・Safari の編集画面に Repository の項目はない）。PC で、既存タスクの変更で済むか、リポジトリ付きの Code タスクへの移行が必要かを確認する。二重に動かさない移行手順と接続確認のやり方は docs/handoff/scheduled_tasks_migration.md。UNSCRIPTED AI は停止を維持

- 2026-12-05 20:15 UNSCRIPTED AI を一時保留（利用者の指示）: 21:01 の予約実行環境の GitHub 権限を、公開・課金なしで確認する手段がない（予約タスクのリポジトリ設定はこちらから見えず、本番タスクの手動起動はできない・しない）。自販機の予約実行では gh api 403・push 拒否（許可されたソースにない）が実際に起きており、同じ作り方の UNSCRIPTED AI も同じ可能性が高い。そのため budget/exceptions.json で「停止 unscripted-ai」を記録（ailab next は idle になり、第1回の公開も第2回の有料制作も行わない）。予約タスク（trig_015vk21vHJJ9rgrA7C8F3Hm5）は削除・無効化していない。再開の手順: ① PC の claude.ai/code/routines で両タスクに Repository（airplane0726/midnight-vending-machine）を追加して Save changes、② その予約タスク自身の実行で GitHub 読み書きを確認、③ 利用者が「再開 unscripted-ai」と返信 → auto exception-reply で記録して main にマージ。再開後の暦: 第1回の公開予定時刻（12/5 21:00）は過ぎているので、再開後の最初の土曜 21:01 の実行で第1回を公開し、第2回はその後（遅れた回はまとめて出さない）。第1回を早く出す場合は利用者が日時を決める

- 2026-12-05 20:05 予約実行の権限不足（自販機 第1話が 12/5 19:01 に未公開）: 実行側の会話の報告では gh api が 403、push が「このリポジトリはセッションの許可されたソースに入っていない」で拒否。12/4・12/5 の 19:01 実行とも GitHub に操作の記録なし（ロック取得前に停止）。予約タスクは「成功」で終わったが公開先では未公開。予約タスクのソース（リポジトリ）と書き込み権限は、こちらのツールでは表示も設定もできない（予約タスクの設定画面で利用者が設定）。「自動で承認」は UNSCRIPTED AI＝有効、自販機＝設定なし（利用者が設定画面で確認）。接続確認用の予約タスク「予約実行の接続確認（投稿・課金なし）」（trig_01Wrg5Jnm8WqipfArN3J1MqF、12/5 20:50 に1回）を作成: クローン・API読取・ロック読取・一時ブランチの作成と削除だけを行い、公開・課金・PR・ロック取得はしない。公開予定・予算・認証は変更なし。手動の公開・再実行はしていない。今後の報告は「タスク終了」と「公開先での公開確認」を分ける

- 2026-12-05 05:24 利用者が UNSCRIPTED AI 第1回の再編集版（動画・題・説明）を承認。承認は episodes/ep001/approval.json に video_v2.mp4 の sha256（d34da9da…）と題・説明の sha256 で記録（ailab.qa_passed が一致を確認し、違えば送らない）。package.json / qa.json を v2 に切り替え、旧版は package_v1.json / qa_v1.json として保存（承認は流用しない）。hold_episodes を解除し、利用者の指示で初回を 12/5（土）21:00 以降へ前倒し（calendar.first_date 2026-12-05）。12/5 21:01 の定期実行で第1回を公開し、同じ実行で第2回を制作して 12/12 に公開する予定（以降は毎週土曜、全自動の方針は変更なし）。追加の有料生成なし。自販機の予定・予算は変更なし

- 2026-12-05 UNSCRIPTED AI 第1回を再編集（利用者の指示、B案「AIの挑戦を見せる」、追加の有料生成なし）: works/unscripted-ai/episodes/ep001/video_v2.mp4（33.8秒、sha256 d34da9da…）・package_v2.json（題・説明）・qa_v2.json（確認結果。実際の再生・試聴は未確認）。編集は works/unscripted-ai/tools/make_ep001_v2.py（PR #29 の既存素材だけ）。承認済みの旧版 video.mp4・package.json・qa.json は変更なし。**第1回は利用者の確認まで公開しない**（config.json の hold_episodes。ailab の品質確認で止まり、旧版・新版とも送らない）。利用者が確認したら: package.json を v2 に差し替え・品質確認をやり直し・hold を外し、初回を 12/5（土）21:01 以降へ前倒しする場合は calendar.first_date を 2026-12-05 に（21:01 を過ぎていたら即時公開せず日時を提示）。注意: 第2回の制作は「第1回を公開した定期実行」の中で行う手順のため、第1回を定期実行の外で公開したり、hold のまま 12/12 を迎えると第2回が作られず遅れる。前倒しは 12/5 21:01 の定期実行で公開される形にする（その実行で第2回を作り 12/12 公開）。間に合わなければ first_date は 12/12 のまま（第2回 12/19）

- 2026-12-04 UNSCRIPTED AI の自動化を実装（利用者が承認）: works/unscripted-ai（自販機とは別の台帳 ledger.json・投稿版 package.json・品質確認 qa.json）。第1回は PR #29 の英語版（sha256 6492c980…）と行動記録だけを取り込み、品質確認は合格（再生成なし）。公開は毎週土曜21:00以降・初回 12/12（ailab-publish、チャンネル ID UC8WV84HPTfKe48jRAqjCI7A で固定、同じ題名があれば送らない、結果不明は find で照合し再送しない）。第2回以降は AI が題材・制作方法を選ぶ（prompts/scheduled_ailab.md）。ロックは自販機と共有。例外の承認は番号付き（「許可 A123」「却下 A123」）、停止・再開は「停止 unscripted-ai」「再開 unscripted-ai」（budget/exceptions.json）。通知テスト（2026-12-04）: 予約タスクの完了通知（F330）は利用者の iPhone に**到着を確認済み**。承認の記録（「許可 F330」→承認・二度押しは無視・1回だけ使用）は**確認済み**。返信後の処理の**自動再開は未対応**（返信を受けた会話から自動で続きは動かない）。例外承認の通知には再開の手順を添える: いつもの会話に「許可 A123」と返信 → 記録 → 次回の定期実行で続きから再開（急ぐときは「今すぐ再開 A123」）。例外承認待ちで止まるときはロックを外す（状態が分かっている停止のため。次回の実行が承認を読んで再開できるように）

- 2026-12-04 利用者が予算配分を了承: 全作品 月3,000円＝自販機 1,500円＋UNSCRIPTED AI 1,200円（1企画240円）＋予備300円（自動では使わず申請制）。budget/policy.json に作品別上限・見積もり1.15倍・予約（budget/reservations.json）を実装。今月の197円は自販機74円・UNSCRIPTED AI 123円（strange-factory を UNSCRIPTED AI に集計、二重計上なし）。作品をまたいで同時に動かさない（ほかの作品のロックを確認）。YOUTUBE_AILAB_REFRESH_TOKEN を登録し、保存後の whoami で UNSCRIPTED AI（@moyrr_ailab, UC8WV84HPTfKe48jRAqjCI7A）を確認

- 2026-12-04 UNSCRIPTED AI の自動化の準備（docs/unscripted_ai_automation.md）。投稿用の認証 YOUTUBE_AILAB_REFRESH_TOKEN は未登録（whoami で確認）。youtube-token に target=ailab を追加（UC8WV84HPTfKe48jRAqjCI7A だけ受け付ける）。予算案: 自販機1,500円・UNSCRIPTED AI 1,200円・予備300円、UNSCRIPTED AI は週1回（土21:00）・1回240円上限。有料生成・公開・予約の有効化は利用者の了承後。自販機の公開予定は変更なし

- 2026-12-04 YouTube Analytics API をプロジェクト（midnight-vending-machine）で有効化。既存の認証（旧チャンネル）で読み取りが通った（403 なし。追加の権限・トークンの再発行は不要。投稿用トークンは変更なし・revoke なし）。第1話（旧チャンネル）は公開2日で Analytics の行なし（原因未確定。再生数7は取得できた）。指標は analytics_state（ok／no_rows＝原因未確定／unavailable）と judgement（目安: 3日・100再生。満たさなければ実測値を残して判断保留）で扱い、0 として扱わない。公開は19:01起動のため「19:01以降、処理完了次第」（利用者了承。19:00ちょうどとは記録しない）

- 2026-12-04 公開時刻を日本時間19:00に設定（利用者の指定）。旧チャンネルの各話は、新チャンネルで公開を確認した後にその話だけ非公開（hide-legacy。削除しない）。分析は公開7日後と月末に読み取りだけ（production/analytics.json）。改善は1話に1つ（production/experiments.json）。UNSCRIPTED AI の自動公開は承認に含まない
- 2026-12-04 誤実行の記録: 検証中に本番設定のまま `images --cuts 1`（第2話）を一度実行した。保存先（Google ドライブ）の空き容量確認で止まり、画像生成 API は呼ばれず費用なし・ファイル変更なし。以後の検証では本番の生成・投稿処理を呼ばず、モック（テスト）か dry-run を使う

- 2026-12-04 利用者が自販機の自動制作・自動公開を承認。公開日（日本時間）: 第1話 12/5・第2話 12/8・第3話 12/11、以後3日ごと（production/publish_calendar.json）。公開時刻は利用者が別途指定（publish_time が null の間は公開しない）。送信先は新チャンネル UCm8qhXwyx3mC4whT5Sk3uDw（active_channel=midnight、ID で固定）。第1・2話は新チャンネルの非公開アップロード（DIKnz_27SOU・pU4mapdGeCA）を再送せず公開、Instagram は再投稿しない。第3話からは公開日の3日前から制作し、公開日時に公開（未完成・不合格なら公開しない、1日1話）。次の話へ進む条件は youtube_midnight＋instagram の公開記録。予算は1話300円・画像$0.70・月3,000円のまま。旧チャンネルの動画は変更しない。予約タスク「午前0時の自販機 自動制作」は公開時刻が決まるまで停止中（決まったら毎日その時刻に起動するよう更新する）

- 2026-12-04 第1・2話を新チャンネル（UCm8qhXwyx3mC4whT5Sk3uDw）へ非公開でアップロード・記録（台帳 youtube_midnight。動画は承認済み投稿版のまま、説明の YouTube リンクはチャンネル ID の URL）。事前に find で既存なしを確認。第1話 https://youtube.com/shorts/DIKnz_27SOU（run 47204524683）、第2話 https://youtube.com/shorts/pU4mapdGeCA（run 47204690599）。次: 利用者が非公開の2本を確認 → 公開（mode=publish）→ 再生リスト → 旧チャンネルの第1・2話を非公開（削除しない）→ 送信先の切り替え → 予約再開。本垢のアイコンは保留

- 2026-12-04 ハンドルの方針（利用者が決定）: 最終形は 本人用（旧チャンネル UCGznhN3RnFBtcNFat21hQNA）= @s_moyur、自販機（新チャンネル UCm8qhXwyx3mC4whT5Sk3uDw）= @moyrr_s。@moyrr_midnight は仮。本人用を @s_moyur に変え、@moyrr_s が新チャンネルで取得できるようになってから移す（YouTube は変更前のハンドルを14日間保持するため、それまでは仮ハンドルを使う）。説明文・brand.json の YouTube リンクは、ハンドルが変わっても切れないチャンネル ID の URL（https://www.youtube.com/channel/UCm8qhXwyx3mC4whT5Sk3uDw）に統一（2026-12-04 利用者が指定。第1・2話のタイトル・説明文は利用者が了承済み）。UNSCRIPTED AI（@moyrr_ailab）は変更しない。新チャンネルの ID を expected_channel_id に登録し、第1・2話の説明は承認済みパッケージを変えずに description_replace で作者リンクだけ置き換える（動画は作り直さない）。旧チャンネルの第1・2話は、新チャンネルでの公開確認後に非公開にする（削除しない）。アップロード・公開は利用者の確認待ち

- 2026-12-04: 新チャンネルのトークン YOUTUBE_MIDNIGHT_REFRESH_TOKEN を登録（youtube-token、PR #42・#44。権限 upload・readonly・force-ssl。旧 YOUTUBE_REFRESH_TOKEN・Drive の認証は変更なし。revoke なし）。whoami（Actions youtube-publish、読み取りだけ、run 47199821694）で 午前0時の自販機 / @moyrr_midnight / UCm8qhXwyx3mC4whT5Sk3uDw を確認。expected_channel_id は未登録（利用者の承認待ち）。アップロード・公開・有料生成・予約再開はしていない。次: 利用者の判断 ①ID 登録 ②作者リンク（説明文の @moyrr_s）をどうするか ③旧動画の扱い → docs/youtube_migration.md の手順 2 以降

- 2026-12-03: チャンネル一覧をブラウザーで確認。moyrr_s（@moyrr_s, UCGznhN3RnFBtcNFat21hQNA）と UNSCRIPTED AI（@moyrr_ailab, UC8WV84HPTfKe48jRAqjCI7A）の2つだけ。自販機用の新チャンネルは未作成（本人確認動画の審査待ちで作成画面に進めない）。YOUTUBE_MIDNIGHT_REFRESH_TOKEN は未登録。審査後に作成 → トークン登録（PR #40 の3スコープ）→ whoami → 移行の提示。予約タスクは停止のまま。

- 2026-12-03: 新チャンネル用の英語表紙（第1・2話、Inter 字体、承認済み投稿版とは別）を作成。旧チャンネル分は変更なし。Instagram キャプションは本文に英語があれば英語紹介文を重ねず、AI 表示は末尾に日英1回ずつ（第3話以降。第1・2話の投稿版は作り直さない）。（2026-12-03 更新・チャンネル移行の準備）

**完了したこと**
- 第1話・第2話: YouTube・Instagram で公開・記録済み
- 次話の台本の自動作成（`pipeline next`・prompts/scheduled_draft.md）と手動投稿用シート（`publish manual`）を実装（PR #14）
- **事前承認を有効化（2026-12-02、第3話から）**: production/standing_approval.json（enabled=true）。予約タスクの指示を
  prompts/scheduled_auto.md に切り替え、名前を「午前0時の自販機 自動制作」に変更（ID trig_01McxSRHYJ9Hq68zJZr7KnJD、次回 2026-12-04 12:47 JST から。台本→画像→品質確認→編集→YouTube・Instagram 公開→記録）。
  ロックの同時取得の実地確認: 空きの状態から2つが同時に取得 → 片方だけ成功、もう片方はマージ競合で停止（負けた側の PR は自動で閉じる処理を追加。確認用ブランチ claude/midnight-vending-machine-automation-jq5kkr-race は確認用のロック変更1件だけで保存の必要なし。この環境からは削除できないため、GitHub の画面で削除してよい）。
  課金結果が不明な画像生成（費用の記録が無い失敗・送信後の記録なし）は再試行せず停止
- 事前承認による自動制作・自動公開を実装（PR #18・#19）: production/standing_approval.json、
  `auto` コマンド群、prompts/scheduled_auto.md。実地確認（課金・投稿なし）: ロックの取得→2本目拒否→解除、
  YouTube・Instagram の find で第2話の既存投稿を照合できた

- 2026-12-03 残高確認（課金なし）: Runway 975クレジット（$9.75、API で確認）。OpenAI は API キーでは残高を読めない
  （ダッシュボードのみ）＝未確認。12/4 の第3話の画像（OpenAI、最大 $0.70）は残高が足りなければ失敗し停止する。
  失敗の記録を「残高不足（insufficient_balance、課金なし）」と「課金結果不明（billing_unknown）」に分けた（どちらも再試行せず停止）
- へんな工場の実写風試作の確認（未実行）: 静止画 gen4_image（1080p 8クレジット）、動画 kling3.0_standard（音なし 9クレジット/秒、
  開始・終了の2画像指定に対応）。gen4_turbo・gen4.5 は開始画像のみ。$1.50 以内＝静止画4枚まで＋5秒動画2回まで（計122クレジット）
- **へんな工場の実写風試作を実行（2026-12-03、利用者承認 上限 $1.50）**: 静止画4枚＋5秒動画1回＝77クレジット（$0.77、123円）。
  終了画像は構図がそろわず、開始画像のみで動画化（成立したので2回目なし）。無料の合成（しずく→小さな雷）と音で8秒
  → ブランチ claude/strange-factory-prototype の prototypes/strange-factory/out/photoreal_trial.mp4（PR #29）。
  費用は budget/ledger.json の other_spends に記録（全作品合計の月上限に算入）。Runway 残高 898クレジット

- **2作品目の企画変更（2026-12-03）**: 「AIに予算だけ渡して、自由に動画を作らせてみた」。へんな工場は最初の挑戦として保存。
  運用ルール案・第1回の構成案（既存素材、0円）・行動記録（再構成、人間の指示と AI の選択を区別）→ PR #29 の prototypes/ai-budget-series/。
  提案（未承認）: 1回300円まで・月2回・手動開始・YouTube ショート（専用再生リスト）＋ note。有料生成・自動実行・公開は未開始

- **自販機の予約タスクを停止（2026-12-03、利用者の指示）**: 「午前0時の自販機 自動制作」（trig_01McxSRHYJ9Hq68zJZr7KnJD）を無効化。
  理由: 後日、新チャンネルへ移すため。既存動画は削除しない。事前承認・schedule.json・設定は変更なし。再開は予約タスクを有効に戻す

- **YouTube の新旧チャンネル分離の仕組み（2026-12-03、課金・投稿なし）**: `--channel legacy|midnight|ailab`、チャンネルごとの
  トークン（旧 YOUTUBE_REFRESH_TOKEN は変更しない／YOUTUBE_MIDNIGHT_REFRESH_TOKEN／YOUTUBE_AILAB_REFRESH_TOKEN）、新チャンネルの ID 登録までは
  whoami 以外を拒否、台帳は旧 youtube と新 youtube_midnight を分けて記録。手順と承認事項 docs/youtube_migration.md
- ブラウザー側（Claude in Chrome サイドパネル）への引き継ぎ: docs/browser_handoff.md（アカウント整理・チャンネル作成・トークン発行は利用者の操作）
- 旧チャンネルを whoami（読み取りだけ）で確認・登録: moyrr_s / @moyrr_s / UCGznhN3RnFBtcNFat21hQNA（PR #35・#36）
- **新チャンネル作成（2026-12-04、ブラウザー側）**: 午前0時の自販機 / @moyrr_midnight / UCm8qhXwyx3mC4whT5Sk3uDw（標準機能 有効・中級/上級 利用資格あり）。既存の OAuth クライアントのシークレットは再表示できないため、トークンは youtube-token（暗号化した認可コードを Actions 内で交換し、暗号化して返す）で発行する方式を実装（PR、未実行）。手順と秘密情報の経路は docs/youtube_token_exchange.md。シークレット YOUTUBE_MIDNIGHT_REFRESH_TOKEN は 2026-12-04 に登録済み
- UNSCRIPTED AI #1 の公開準備（題・説明・キャプション案、未公開）: PR #29 の prototypes/ai-budget-series/publish/ep001.md

**未完了・止まっている理由**
- TikTok・X・note: 第1話・第2話とも未記録（利用者の手動投稿と URL 待ち）
- 第3話: 未着手（予約タスク停止中。新チャンネルへの移行後に再開）

**次に行うこと**
- 定期実行（2026-12-02 有効化）: Claude Code の予約タスク「午前0時の自販機 自動制作」、毎月 1,4,7,…,31 日 12:47 JST、
  新しいセッション・環境 midnight-vending-machine・コネクタなし（ID trig_01McxSRHYJ9Hq68zJZr7KnJD、初回 2026-12-04 12:47 JST、終了時にスマホ通知）。手順 prompts/scheduled_draft.md（台本 PR を作って停止）。
  判定 `pipeline due`（3日、余裕12時間）・`pipeline next`（重複防止）。止めるときは予約タスクを無効化し schedule.json の enabled=false
- URL を受け取ったら: `publish record --episode N --platform tiktok|x|note --url <URL>`

**費用と残予算（budget/）**
- 2026-12: 消費 197円（$1.2308：自販機 第2話の画像 74円＋へんな工場の試作 123円）/ 上限 3,000円 / 残り 2,803円
- 定期実行（Claude Code の予約タスク）・台本作成: 外部 API の課金なし（プランの利用枠）

**承認待ち**
- 自販機の YouTube 移行（新旧チャンネル名と ID・移行する版・旧動画の扱い・再開内容）→ docs/youtube_migration.md。新チャンネルの作成とトークン登録が先
- UNSCRIPTED AI 第1回の公開（完成版の確認後）
- 2作品目の設定（1回の予算・頻度・公開先・第1回の制作開始）
- なし（事前承認の範囲内は自動で公開まで進む。停止したときは理由の報告を確認する）
- **止める方法**: 予約タスク「午前0時の自販機 自動制作」を無効にする（claude.ai の予約タスク、または Claude に依頼）。
  事前承認だけ止めるなら standing_approval.json の enabled を false（従来の承認制に戻る）。停止後に残ったロックは
  `python3 -m storyengine auto lock-status` で確認し、状況を確かめてから `auto lock-release --holder <持ち主>`
- （第3話の台本 PR ができたら）台本の承認 → 画像の有料生成の見積もり承認 → 公開承認

**関連 PR・投稿 URL**
- PR: #11（第2話の制作）、#12・#13（第2話の投稿記録）、#14（台本の自動作成）、#15（引き継ぎの定型）、#16（定期実行の有効化）、#17、#18・#19（事前承認の自動化。無効）
- 第1話: YouTube https://youtube.com/shorts/hzKXg3_BOXo / Instagram https://www.instagram.com/reel/DgcUWxWzUQ9/
- 第2話: YouTube https://youtube.com/shorts/NSBSIQM1miA / Instagram https://www.instagram.com/reel/Dgc2GD3BGkL/
- 再生リスト: https://www.youtube.com/playlist?list=PLRTPFMg6wfhc
- 手動投稿用: series/midnight-vending-machine/publish/ep00N/manual.md（Google ドライブのリンク＋コピペ文）

---

## 詳細（2026-12-02 時点の記録）

この文書とリポジトリだけで作業を続けられるようにまとめる。最初に次を実行して状態を確かめる（どれも読み取りだけ）。

```bash
python3 -m storyengine status          # 連載と履歴
python3 -m storyengine pipeline status # 次の話の工程ごとの状態と、止まっている理由
python3 -m storyengine publish status  # 投稿先ごとの記録
python3 -m storyengine budget          # 今月の制作費
```

## 状態

### 動作済み（実際に動かして確認）
- 第1話「雨のしかく」: 完成・承認済み。投稿版 `media/ep001/videos/ep001-post-24fa0afd687c3ea5.mp4`
  （sha256 `e267b707af45d97fc794af7f5fb19e5b110eeb312cf7a5526d0237060b4ae5fc`、Google ドライブ `gdrive://1hxqAct3s7gwnHasg0X-moh0q63ic3HS7`）
- YouTube: 公開済み https://youtube.com/shorts/hzKXg3_BOXo 、再生リスト https://www.youtube.com/playlist?list=PLRTPFMg6wfhc
- Instagram: 公開済み https://www.instagram.com/reel/DgcUWxWzUQ9/ （media_id 18106232528374711、統合ログイン、v27.0）
- 承認台帳（publish/ledger.json）に YouTube・Instagram の公開を記録済み。第1話の状態は approved のまま（下記の判断待ち）
- Google ドライブの保存・照合（drive-token）、YouTube（check/upload/publish/inspect/playlist）、Instagram（inspect/check/container/publish）

### 実装済み・実機では未検証
- `pipeline`（次の話の準備）: 状態確認・承認の記録・承認のそろった範囲だけの実行（登録と、承認額以内の画像生成）。模擬テスト済み
- 投稿記録の改善: 手元に投稿版が無くても、送信時に保存先の中身で照合した sha256（Actions の結果行）が承認と一致すれば記録できる
- 3日ごとの開始判定（`pipeline due / mark-started`）。**無効**（production/schedule.json の enabled=false）

### 次話の台本の自動作成（実装済み・無効）
- `pipeline next`・`prompts/scheduled_draft.md`・`publish manual`（docs/automation.md）。有効化は利用者の了承後

### 未実装
- TikTok・X・note の API 投稿（当面は手動投稿。文章は publish/ep001/ に用意済み。投稿後に URL を記録）
- 定期実行そのもの（docs/automation.md。方式と費用を利用者が確認してから）

## 利用者の判断が必要なこと
1. **次の話へ進む条件**: 2026-12-02 に A（`["youtube", "instagram"]`）に決定（publish/config.json）。TikTok・X・note は未投稿のまま台帳で管理し、投稿したら記録する。以下は当時の選択肢:
   第1話は TikTok・X・note の記録がそろうまで第2話に進めない。決め方は次のどれか（publish/config.json の
   `next_episode_gate.required_platforms` に書く。台帳の status は書き換えない、`--done` は使えない）:
   - A: `["youtube", "instagram"]`（動いている2つで進む。TikTok・X・note は後から記録）
   - B: `["youtube", "instagram", "tiktok"]`（TikTok の手動投稿の記録を待つ）
   - C: 現状のまま（5つすべて）
2. **第2話の画像の有料生成**: 見積もり 約 $0.46（5枚。作り直しの余裕込みで最大 約 $0.69 ≒ 111円）。承認するなら上限額を伝える
   → `python3 -m storyengine pipeline approve-paid --episode 2 --max-usd <額>`
3. 3日ごとの自動開始を使うか（docs/automation.md）

## 第2話「にじのはしっこ」
- 下書き: Draft PR #7（docs/ep002_draft.json ほか）。同じ内容を `series/midnight-vending-machine/plans/ep002.json` に置き、
  物語の内容を利用者が承認済みとして `production/approvals.json` に sha256 で記録（制作・有料生成・公開の承認ではない）
- この回だけの例外: 第1話直後の同じ夜の続き（シリーズ設定は変えない）。最後に別のボタンが光るが新しい品物はまだ出ない
- 身体表現: ポコの腕の先に指はない／モチに手足を生やさない（取り出し口の中から額をポコの腕の先に寄せる）／立方体は正しい向きで小さな虹のそば
- 2026-12-02: 画像5枚を生成（$0.4608、承認上限 $0.70 以内）。カット2〜5に立方体が無く、3と4がほぼ同じだったため、
  利用者の選択（1）で作り直さず、立方体を無料で合成（roughcut の glassbox）し、カメラの動きで差を付けた（edits/make_ep002_roughcut.py）
- 完成・確認待ち: 投稿版 `media/ep002/videos/ep002-post-77bd6c3e2dd6bccb.mp4`（sha256 先頭 977ad1f45127、自動確認 合格）、
  表紙 A-touch、Google ドライブ保存・照合済み。2026-12-02 承認・公開済み: YouTube https://youtube.com/shorts/NSBSIQM1miA 、Instagram https://www.instagram.com/reel/Dgc2GD3BGkL/ 。TikTok は利用者が手動投稿（URL を受け取ったら記録）
- 制作の流れ（関門が開いたら）: `pipeline run`（登録）→ 画像の承認 → `images --episode 2 --allow-paid` → 編集指示 `edits/ep002_roughcut.json`
  （Claude Code が画像に合わせて書く）→ `roughcut` → `finalize` → `publish package` → 保存・照合 → 利用者の公開承認 → 投稿

## TikTok
- アカウント https://www.tiktok.com/@moyrr_s 。第1話は利用者がスマホから手動投稿中（公開完了は未確認）
- 投稿 URL を受け取ったら記録する（再投稿しない）:
  `python3 -m storyengine publish record --episode 1 --platform tiktok --url <URL>`
  （手元に投稿版が無い場合は `--sha e267b707af45d97fc794af7f5fb19e5b110eeb312cf7a5526d0237060b4ae5fc` を付ける。承認と完全一致のときだけ記録）
- プロフィール（表示名・自己紹介）と以前の動画の非表示は、利用者の申告後に Web で表示名 m・自己紹介なしが残っていた。断定せず、利用者が画面で確認する

## 注意
- 第1話を YouTube・Instagram へ再送しない（台帳とコードの両方で二重投稿を防いでいる）
- 承認済みの投稿版・表紙を作り直さない（作り直すと承認が無効になる）
- 表紙・静止画のテストは字体 `/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf` が無い環境ではスキップと表示される（コードの不具合ではない）
- 秘密情報は GitHub の Actions シークレットだけ（Drive: GOOGLE_*、YouTube: YOUTUBE_*、Instagram: INSTAGRAM_*）。取り出して移さない

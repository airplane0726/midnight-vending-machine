# Instagram 先行の公開順（案・無効のまま）

本人の方針（2027-01-01 13:01 JST）: 「まずは Instagram をそろえて、そこから YouTube とそろえる」。
設定 `series/midnight-vending-machine/publish/instagram_first.json`（第10話から）・`works/unscripted-ai/instagram_first.json`（第6回から）。どちらも enabled=false。**有効化は本人の承認後**。1/2 の YouTube 2件（第9話・第5回）は対象外で触らない。

## いまの問題（main 4ca10fa 時点）
1. 自販機: tick の `plan` は、承認済み・非公開アップロード済みなら公開枠の15分〜14日前に YouTube の公開予約（schedule）を出す。Instagram の状態を見ない。
2. UNSCRIPTED AI: `plan_ailab` の予約（アップロード＋公開予約）も、品質確認と公開枠だけで出る。
3. Instagram は Work が後から予約するため、Work が予約しない・遅れると YouTube だけ公開され、Instagram 用の素材と予約が取り残される（第7話・第4回は明示保留のまま）。
4. 自販機の受け渡し票の予定日は「Buffer の既存予約の翌日以降・YouTube 公開以降」で決まり、公開枠からずれることがある。UNSCRIPTED AI は制作時に受け渡し票・Drive 保存を作らない。
5. 自販機の台帳（publish/ledger.json）の instagram の記録は第1・2話だけで、第3〜6・8話は写し（instagram_queue.json）にしかない。UNSCRIPTED AI は写しがなかった。

## 新しい順序（enabled=true の回）
1. 制作完了時（Claude）: 受け渡し票をそろえる。承認済み動画の非公開 Drive ID・sha256・容量、表紙秒、投稿文、タグ5個以内、AI ラベル、目標日時＝暦の公開枠（JST）。YouTube の予約は待たない。
2. Work（唯一の Instagram 予約担当）: 受け渡し票どおりに Buffer へ **目標日時・Automatic** で1回予約し、予約 ID・アカウント・日時・入れた素材の sha256・確認時刻を報告する。
3. Claude: 報告を受け渡し票・公開枠と照合して写しに記録（`ig_first.record_receipt`。アカウント違い・二重・不正値は拒否）。Buffer は操作しない。
4. tick: 写しの実予約が一致したときだけ、**同じ日時**で YouTube の公開予約を出す（`ig_first.receipt_check`）。非公開アップロード（自販機）は先にしてよい。
5. tick が YouTube の予約を記録したら、両方の ID（Buffer 予約 ID・YouTube 動画 ID）が台帳にそろう。

## 止める条件（YouTube の公開予約を出さず、1日1回だけ知らせる）
受け渡し票の欠け／実予約なし／同じ回の予約が2件以上／状態が unknown・failed など／予約 ID なし／Automatic でない／日時が公開枠と違う／素材の sha256 不一致・未報告／証跡なし。
明示保留（held_episodes）は知らせずに待つ。公開枠の15分前を過ぎたら YouTube は出さない（即時公開を防ぐ）→ 本人が日程を決める。

## 責任分界と証跡
| 工程 | 担当 | 証跡 |
|---|---|---|
| 受け渡し票・Drive 保存 | Claude（制作） | instagram_handoff.json、Drive の読み戻し照合 |
| Buffer 予約 | Work だけ | Buffer の予約 ID・日時・Automatic・素材 sha256・確認時刻 |
| 写しへの記録 | Claude（照合のみ） | instagram_queue.json（verified に確認者と時刻） |
| YouTube 公開予約 | GitHub Actions の tick だけ | 台帳 uploads.publish_at・scheduled_verification |

## #237 の受け渡し検証との比較
`ig_handoff.validate` は YouTube の動画 ID・公開日時を必須にし「Instagram が YouTube より前なら不可」とするため、新しい順序とは逆で、そのままは使えない。項目（sha256 の承認版一致・5タグ・AI ラベル・非公開）は `ig_first.handoff_errors` に取り込んだ。#237 の残高確認・繰越とは混ぜていない。

## 既存スケジュールの修正案（有効化のとき）
- 自販機: 第9話 1/2 19:00 は現行のまま。第10話（1/5 19:00 の枠）から有効。制作の定期実行（19:01）は受け渡し票まで、Work は当日 16時以降の既存の予約タスクで予約、tick は照合後に YouTube を予約（公開枠の15分前まで）。
- UNSCRIPTED AI: 第5回 1/2 21:00 は現行のまま（Buffer 予約 6b3702d94ded4d9c91b392c0 を写しに記録。素材 sha256 は未報告）。第6回（1/9 21:00 の枠）から有効。木曜 13:41 の制作で受け渡し票まで。
- Work の予約が公開枠の15分前までに確認できないときは、その回は公開しない（遅れた回をまとめて出さない）。

## Work → GitHub → tick の自動経路（2027-01-01 追加。会話の転送なし）
1. 制作（Claude の定期実行）: 完成時に `ig-first check` が空になるまで受け渡し票をそろえる（UNSCRIPTED AI は `ig-first handoff-ailab` で作る）。main に入った票が Work の入力。
2. Work（毎日 10/13/16/18/20時 JST）: main の受け渡し票を読み、Drive の非公開原本を取得 → sha256 を実測して票と一致を確認 → Buffer に目標日時・Automatic で1回予約 → Buffer の Queue で予約 ID・日時・アカウントを確認。
3. Work: GitHub Actions の **ig-receipt** を起動（まず dry_run=true で照合 → 通れば dry_run=false で記録）。入力:

| 入力 | 例 | 照合 |
|---|---|---|
| work | midnight-vending-machine / unscripted-ai | 作品の設定 |
| episode | 10 | 受け渡し票がある |
| buffer_post_id | 24文字の16進 | 形式 |
| account | poco.midnight / moyrr_ailab | instagram_first.json の account と一致 |
| at | 2027-01-05T19:00:00+09:00 | 受け渡し票の target_at と同じ時刻 |
| mode | Automatic | Automatic だけ |
| video_sha256 | 実測の64文字 | 受け渡し票の sha256 と一致 |
| verified | Work 2027-01-05T16:05+09:00 Buffer Queue で確認 | 空は不可（起動者と実行 URL を自動で付ける） |

   照合に通らない報告・同じ回の二重の記録は、書き込む前にジョブが失敗する。記録は写し（自販機 publish/instagram_queue.json、UNSCRIPTED AI instagram_queue.json）に1行。
4. tick（毎時 :07・:37）: 写しを読み、一致した回だけ同じ日時で YouTube の公開予約を出し、台帳に記録（両方の ID がそろう）。止めた理由は Issue の通知に1日1回。

- 権限: ig-receipt を起動できるのは、このリポジトリに書き込み権限がある GitHub の利用者（workflow_dispatch）。リポジトリは公開なので、Issue やコメントからの記録は受け付けない。秘密情報は使わない。
- Work の GitHub 権限（Actions の起動）は未確認。16時の初回で dry_run=true の起動ができるかを確かめる。できなければ有効化しない。
- 非公開の動画を GitHub（Actions の成果物など）に置かない（公開リポジトリのため）。

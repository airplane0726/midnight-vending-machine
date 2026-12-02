# 3日ごとの制作開始（2026-12-02 有効化）

## しくみ
- `series/<id>/production/schedule.json` に `enabled`・`interval_days`（3）・`last_started_at` を持つ。
- `python3 -m storyengine pipeline due` … 前回の開始から3日以上たっていて、enabled のときだけ `due: true`。
  「日付が3の倍数」ではなく前回の開始日時から数えるので、月境界でも間隔が変わらない。
- `python3 -m storyengine pipeline mark-started` … 開始したことを記録（同じ回の二重開始を防ぐ）。
- 開始した回は `pipeline status` → `pipeline run` で、承認のそろった範囲だけ進み、最初の承認待ちで止まる。
  利用者は都合のよいときに確認用パッケージを見て承認する（決まった時刻の操作は前提にしない）。

## 実行方式の候補と費用（未確定。有効にする前に利用者が確認）
| 方式 | 費用 | 注意 |
|---|---|---|
| Claude Code の予約タスク（claude.ai/code のクラウドセッションを定期的に起動） | 利用者の Claude プランの利用枠を使う見込み（外部 API の従量課金ではない）。プランの利用上限・条件は claude.ai の設定画面で確認が必要 | 毎日1回起動し、`pipeline due` が true のときだけ作業する。false ならすぐ終える |
| GitHub Actions の定期実行から Claude API を呼ぶ | **Claude API の従量課金が別にかかる**（既存の契約枠は使えない） | 採用しない（費用が増えるため） |
| 利用者が手動で「次の話を進めて」と頼む | 既存の契約枠 | 現在の方式 |

GitHub Actions を動かすだけでは Claude の契約枠は使えない。台本や編集指示を書くのは Claude Code のセッションなので、
自動化するなら Claude Code の予約タスクが最も費用を抑えられる見込み。

## 次話の台本を自動で作る（有効）
- 予約タスク「午前0時の自販機 台本の定期作成」: 毎月 1,4,7,…,31 日 12:47（Asia/Tokyo）、毎回新しいセッション、環境 midnight-vending-machine、コネクタなし。
  月末31日の翌日（1日）などは `due` が false ですぐ終わる。止めるときは予約タスクを無効にし、schedule.json の enabled を false に
- `pipeline next` … 次話の台本を今書いてよいかを判定（読み取りだけ）。前の話が YouTube・Instagram に公開済みでない、
  plans/epNNN.json が既にある、下書きブランチ `auto/epNNN-draft` が origin にある、確認できない、のどれかなら skip（重複防止）。
- 予約タスクの指示は `prompts/scheduled_draft.md`。台本を PR にして承認待ちで止まる。有料処理・投稿はしない。
- `publish manual --episode N` … TikTok・X・note の手動投稿用シート（Google ドライブの保存リンク＋コピペ文＋記録コマンド）。

## 有効にする手順（利用者の了承後）
1. production/schedule.json の `enabled` を true にして main へ（`last_started_at` は前回の開始。null なら初回すぐ）
2. Claude Code の予約タスクを作る（毎日1回、新しいセッション、指示は「prompts/scheduled_draft.md に従う」）。
   `due` が false の日はすぐ終わる。台本を書く日だけ利用枠を多めに使う

## 事前承認による自動制作・自動公開（実装済み・無効）
- 事前承認: `series/<id>/production/standing_approval.json`（話ごとの承認 approvals.json・ledger.json とは別。既存の記録は変えない）。
  enabled=true と approved_by_user_at がそろい、第 from_episode 話以降で、上限が budget/policy.json 以内のときだけ有効。
- 手順: `prompts/scheduled_auto.md`（台本 → 登録 → 画像 → 品質確認 → 編集 → 完成動画の品質確認 → 承認 → 公開 → 記録）。
- 関門（コード）: `auto approve-draft`（関門・検証）、画像は承認額（事前承認 $0.70）・1話300円・月3,000円・カットごとの試行2回・費用不明で停止、
  `auto qa`（ファイルの sha256 に結びつけた合否。変わったら無効）、`auto approve-publish`（両方の品質確認と保存・照合が必要）、
  `auto lock-*`（GitHub のタグ ref を原子的に作る。取られていれば奪わず停止）、`auto merge`（指定ファイルだけの PR）、
  `auto publish`（YouTube auto＝非公開→公開→再生リスト、Instagram publish。結果不明なら find で照合し再送しない）。

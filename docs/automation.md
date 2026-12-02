# 3日ごとの制作開始（準備済み・無効）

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

## 予約タスクに渡す指示（有効にするときに使う。今は作成しない）
```
午前0時の自販機の定期チェック。python3 -m storyengine pipeline due を実行し、due が false なら何もせず終える。
true なら pipeline mark-started → pipeline status を実行し、承認のそろった範囲だけ pipeline run で進める。
有料処理・公開は、承認記録が無ければ行わない。止まった工程と利用者がする操作を短く報告する。
```

# 作品別の引き継ぎ（2026-12-05 整理）

3作品は別々の会話で扱う。新しい会話では、最初に該当する文書を読んでから作業する。

| 作品 | 文書 | 新しい会話の最初のひとこと（例） |
|---|---|---|
| 午前0時の自販機 | [midnight-vending-machine.md](midnight-vending-machine.md) | 「docs/handoff/midnight-vending-machine.md を読んで続けて」 |
| UNSCRIPTED AI | [unscripted-ai.md](unscripted-ai.md) | 「docs/handoff/unscripted-ai.md を読んで続けて」 |
| AIモデル | [ai-model.md](ai-model.md) | 「docs/handoff/ai-model.md を読んで続けて」 |

## 全作品で共通（変えない）
- **予算台帳は1つ**: `budget/policy.json`（方針）・`budget/ledger.json`（消費と入金）・`budget/reservations.json`（予約）・`budget/exceptions.json`（例外の承認）。
  - 月の上限は**全作品合計 3,000円**。配分は自販機 1,500円・UNSCRIPTED AI 1,200円・予備 300円（自動では使わず、利用者へ申請）。AIモデルには配分なし（未承認）。
  - 確認: `python3 -m storyengine budget`（読み取りだけ）。有料処理の前に予約し、見積もりは 1.15 倍で見る。新規契約・入金・自動購入はしない。
- **排他ロックは1つ**: `series/midnight-vending-machine/production/lock.json`（`python3 -m storyengine auto lock-acquire|lock-status|lock-release`）。
  どの作品も、作業の前にロックを取り、取れなければ止まる。作品をまたいで同時に動かさない。
- **認証は作品ごとに分け、混同しない**（値は GitHub Actions のシークレットだけ。表示・記録・移動をしない）:
  - Google ドライブ: `GOOGLE_*`（保存・照合）
  - YouTube 共通のクライアント: `YOUTUBE_CLIENT_ID`／`YOUTUBE_CLIENT_SECRET`
  - YouTube 旧チャンネル（本人用 moyrr_s）: `YOUTUBE_REFRESH_TOKEN`／自販機の新チャンネル: `YOUTUBE_MIDNIGHT_REFRESH_TOKEN`／UNSCRIPTED AI: `YOUTUBE_AILAB_REFRESH_TOKEN`
  - Instagram（自販機 @moyrr_s）: `INSTAGRAM_*`
- **自動実行の記録**は従来どおり `docs/HANDOFF.md` の「現在の状況」に追記される（予約タスクの手順と自動マージの許可範囲がこのファイル名に依存しているため、場所は変えない）。
  作品別の文書を読んだあと、`docs/HANDOFF.md` の「現在の状況」で**その作品の最新の行**も確認する。
- ほかの作品の台帳・設定・予約・公開予定には触れない。秘密情報は書かない。確認できないことは「未確認」と書く。

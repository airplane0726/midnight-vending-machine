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
  - YouTube 旧チャンネル（本人用。2026-12-09 時点の表示名 moyu・@s_moyur、ID UCGznhN3RnFBtcNFat21hQNA）: `YOUTUBE_REFRESH_TOKEN`／自販機の新チャンネル: `YOUTUBE_MIDNIGHT_REFRESH_TOKEN`／UNSCRIPTED AI: `YOUTUBE_AILAB_REFRESH_TOKEN`
  - Instagram（自販機 @moyrr_s）: `INSTAGRAM_*`
- **自動実行の記録**は従来どおり `docs/HANDOFF.md` の「現在の状況」に追記される（予約タスクの手順と自動マージの許可範囲がこのファイル名に依存しているため、場所は変えない）。
  作品別の文書を読んだあと、`docs/HANDOFF.md` の「現在の状況」で**その作品の最新の行**も確認する。
- ほかの作品の台帳・設定・予約・公開予定には触れない。秘密情報は書かない。確認できないことは「未確認」と書く。

## 解決済み: ロックの取得・解除で作業ブランチの未保存コミットが外れる（2026-12-05 発生、同日修正）
- 起きたこと: AIモデルの初回で `auto lock-release --branch claude/ai-model-ep001` を実行したところ、同じブランチに積んでいた未マージのコミット2件がブランチから外れた
  （中身は reflog から別ブランチ `claude/ai-model-ep001-record` に移し、PR #64 で main に保存済み。失われた内容はない）。
- 原因: `storyengine/auto.py` の `_write_lock_and_merge` が、渡された作業ブランチを `git checkout -B <branch> origin/main` で main に戻し、
  `push --force-with-lease` で上書きしてからロックの PR を作る。作業ブランチを渡すと、その上の未マージの作業が外れる。
- 修正（2026-12-05、利用者の許可）: ロックは一時的な作業ディレクトリ（git worktree）とロック専用の新しいブランチ `lock/<持ち主>-<lock|unlock>-<時刻>` で変える。呼び出し元のブランチ・作業ツリーには触れない。強制 push なし。テスト `tests/test_auto.py` の TestLockKeepsWorkBranch（手元の一時リポジトリだけで確認）。マージ済みのロック専用ブランチは GitHub に残る（削除は任意）。
- 当初の修正案:
  1. ロック専用のブランチ名を内部で作る（例 `lock/<holder>-<時刻>`）。利用者の作業ブランチには一切触れない。新しい名前なので強制 push も不要。
  2. 作業ツリーを動かさない: `git worktree add` の一時ディレクトリ、または GitHub の contents API でロックの1ファイルだけを更新する。
  3. 保護: 呼び出し時に未コミットの変更、または origin/main に無いコミットが現在のブランチにあれば、ブランチを動かさずに止めて理由を出す。
  4. テスト: 未マージのコミットがあるブランチで取得・解除しても、そのコミットが残ることを確かめるテストを追加する。
- `--branch` は互換のために受け付けるが、使わない（修正前の回避策「ロック専用の新しいブランチ名を渡す」は不要になった）。

- 予約タスクのリポジトリ設定と移行手順: docs/handoff/scheduled_tasks_migration.md

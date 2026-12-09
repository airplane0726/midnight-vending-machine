# UNSCRIPTED AI — 引き継ぎ（2026-12-05 時点）

「AIに予算だけ渡して、自由に動画を作らせてみた」。共通ルールは [README.md](README.md)。最新の自動実行の結果は `docs/HANDOFF.md` の「現在の状況」。

## 最初に確認する（読み取りだけ）
```bash
python3 -m storyengine ailab next
python3 -m storyengine budget
```

## 現状
- 2026-12-07: 第2回「Ice that climbs」を事前制作（実費 $0.69・110円、品質確認合格、PR #97）し、Actions の auto tick で 2026-12-12 21:00 JST へ予約公開済み（oEk53-ldS-8・private＋publishAt、PR #99）。公開後は tick が public を確認して記録し Issue #91 に通知。`config.json` の scheduler が有効の間、公開・予約は tick だけ（`ailab publish` は拒否）、制作は公開枠の7日前から（`ailab next` が produce）。第3回は 12/12 21:01 の定期タスクで制作（12/19 枠）。
- 2026-12-09: 利用者が YouTube Studio で oEk53-ldS-8 の 12/12 の公開予約を確認済み（台帳 works/unscripted-ai/ledger.json の第2回は scheduled）。**再生成・再アップロード・予約解除はしない**。以前の「第2回は未制作」（12/6 の旧タスクの報告、docs/HANDOFF.md 12/6 05:30 の項）は古く、最新の台帳と照合して訂正済み（docs/HANDOFF.md の 2026-12-08 照合の項）。公開の確認・記録はまだ（12/12 21:00 以降に auto tick）。
- 第1回: 再編集版（B案「AIの挑戦を見せる」、33.8秒、英語基本）を利用者が 2026-12-05 05:24 に承認。
  承認は `works/unscripted-ai/episodes/ep001/approval.json`（video_v2.mp4 の sha256 d34da9da… と題・説明の sha256）。
  - 公開済み: v9TCOxMt2fE（2026-12-05、台帳 found_public）。上の「12/5 に第2回を制作」という当初の予定は実行されず、第2回は 12/7 に事前制作した（上）。
- 第2回以降: 題材と制作方法は AI が選ぶ（`prompts/scheduled_ailab.md`）。PR #29 の `prototypes/ai-budget-series/ep002_plan.md`（水滴が氷の階段になる案、見積もり上限 約195円）は参考の案で、240円の上限に合わせる必要がある。

## 素材の保存先
- 正本: `works/unscripted-ai/`（config.json・ledger.json・episodes/epNNN/{video*.mp4, package*.json, qa*.json, approval.json, log.json}・tools/）
- 最初の素材と試作: PR #29（ブランチ `claude/strange-factory-prototype`、未マージ）の `prototypes/strange-factory/`・`prototypes/ai-budget-series/`
- 承認済みの版は作り直さない（作り直すと承認が無効）。旧版は *_v1.json として残す。

## 投稿先
| 投稿先 | 送り方 | 台帳の名前 |
|---|---|---|
| YouTube UNSCRIPTED AI（@moyrr_ailab、ID `UC8WV84HPTfKe48jRAqjCI7A`） | Actions auto tick → ailab-publish schedule（ID で固定、暦の枠へ publishAt で予約、同じ題名があれば送らない、結果不明は find で照合し再送しない） | youtube_ailab |
| Instagram @moyrr_ailab | Actions ailab-instagram（専用の INSTAGRAM_AILAB_*。YouTube 公開の記録後に auto tick が1回だけ。docs/instagram_ailab_setup.md） | instagram_ailab |
| note（記事） | 未実装（案は PR #29 の article_ep001.md） | — |

## 承認範囲
- 運用: 週1回・土曜 21:00 以降に公開（1回の起動で1本まで、遅れた回をまとめない）。
- 予算: 作品の月 1,200円・1回 240円。予備 300円は使わない。
- 事前承認（`works/unscripted-ai/config.json` の standing_approval、2026-12-04 利用者）: 予算と品質確認に合格した回は、企画から公開・記録まで毎回の承認なし。
  追加費用・運用変更は例外承認（「許可 A123」）。止める・再開するときは「停止 unscripted-ai」「再開 unscripted-ai」。
- 守ること: 架空の失敗・費用・成果・内部思考を作らない。人間の指示と AI の選択を区別して表示。AI 生成の明示。実在の人物・ブランド・既存作品を再現しない。

## 予約タスク（変更しない）
- 「UNSCRIPTED AI 自動公開・制作（毎週土曜21:01）」trig_015vk21vHJJ9rgrA7C8F3Hm5: **有効**。手順 `prompts/scheduled_ailab.md`。

## 認証（名前だけ）
`YOUTUBE_AILAB_REFRESH_TOKEN`（2026-12-04 登録、whoami で UC8WV84HPTfKe48jRAqjCI7A を確認）・`YOUTUBE_CLIENT_ID/SECRET`

## 次の作業
1. 12/5 21:01 の第1回公開と、第2回の制作結果を確認する（予約の報告、または `docs/HANDOFF.md`）。
2. PR #29 をマージするか（試作素材の保存）を利用者に確認する。
3. 公開7日後と月末に分析（読み取りだけ）。改善は1回に1つ。
4. note へ広げるかは、反応を見てから提案する（未承認）。Instagram は 2026-12-09 に利用者が第1回からの投稿と自動投稿を許可（docs/instagram_ailab_setup.md）。

## 関連
PR #29、docs/unscripted_ai_automation.md、prompts/scheduled_ailab.md、budget/exceptions.json

## 記録: テストを本番データから分離（2026-12-05）
- 原因: `tests/test_ailab.py` は `works/unscripted-ai/` を丸ごと写してテストしていたため、第1回の公開記録（`ledger.json`）が入った後は「未公開」を前提にした 5 件が失敗していた。
- 修正: テストの台帳はテスト専用のデータに置き換える（既定は未公開。公開済み・非公開アップロードのみ・送信結果不明は関数で用意）。動画 ID はテスト専用の架空の値。本番の `ledger.json` は変更せず、テストの前後で sha256 が同じことも確かめる。
- 状態ごとの確認: 未公開（公開時刻後に公開対象）、公開済み（再送・二重記録しない、同日に2本目を出さない、次は第2回）、非公開アップロードのみ（止まり、再送しない）、送信結果不明（照合で公開を確認→1回だけ記録／非公開→記録して停止／見つからない→記録せず停止）。
- 全テスト 255 件成功。課金・投稿・予約の変更なし。

## 記録: 実行環境の切り替えと第2回（2026-12-05）
- 第2回の停止（CONNECT 403）の原因は、予約タスクが組み込みの既定環境で動いていたこと。新タスク trig_01GyJgxk3mgMJ64M3W1imPke（midnight-vending-machine 環境・毎週土曜21:01・有効）を作り、旧タスク trig_014TMXtBAKWo2jaKRR2SAGSs は無効。
- 新環境の接続: OpenAI 200・Runway 200（新タスク自身の実行で確認、課金なし）。GitHub はリポジトリ未設定で 403 → 利用者が Repository を追加するまで第2回の制作は始まらない（費用なし）。
- 追加後に新タスクを Run now すると: 接続確認 → 第2回の制作（AI が題材・方法を選ぶ、240円以内）→ 品質確認・保存・制作 PR。公開は 12/12 21:01 以降の定期実行で品質合格時だけ。第1回 v9TCOxMt2fE は再送しない。

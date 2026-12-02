# 残り作業（2026-12-02 更新）

> 現在の状態と次の操作は [HANDOFF.md](HANDOFF.md)。工程ごとの状態は `python3 -m storyengine pipeline status` で確認できる（読み取りだけ）。
> 以前の版にあった「動画は Runway で生成」「投稿は未実装」は古い。動画は無料の合成・編集（roughcut）、YouTube・Instagram への投稿は動作済み。

方針: 3日に1本。外部 API の制作費は月 3,000円以内・1本原則 300円（Claude などの既存の月額契約は別）。有料生成はその回の見積もりを、公開はその動画を、利用者が承認してから。

## 1本あたりの費用の目安
| 工程 | 方法 | 見込み |
|---|---|---|
| 台本・編集指示 | Claude Code（既存の契約の範囲） | 外部 API の追加費用なし |
| 画像 5枚 | OpenAI 画像（series.json の generation.image。実行前に公式資料で提供状況と単価を再確認） | 約 $0.46、作り直しの余裕込みで最大 約 $0.69（約 111円） |
| 動画・音・編集・書き出し | ffmpeg・標準ライブラリ（roughcut・soundtrack・finalize） | 0円 |
| 保存 | Google ドライブ（無料枠） | 0円 |
| 投稿 | YouTube Data API・Instagram API | 0円（料金の記載なし。接続時に再確認） |

## 残り
1. 第1話の残りの投稿先（TikTok・X・note）の扱いと、次の話へ進む条件（next_episode_gate）を利用者が決める
2. 第2話: 関門が開いたら登録（無料）→ 画像の見積もりを利用者が承認 → 画像生成 → 編集指示（edits/ep002_roughcut.json）→ 仮編集・書き出し・確認用パッケージ・保存 → 公開承認 → 投稿
3. TikTok・X・note の API 接続（公式の条件・料金を確認してから。当面は手動投稿と記録）
4. 3日ごとの自動開始（docs/automation.md。実行方式と費用を利用者が確認してから有効にする）

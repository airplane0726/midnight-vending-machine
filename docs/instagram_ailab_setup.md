# UNSCRIPTED AI の Instagram（@moyrr_ailab）自動投稿（2026-12-09）

利用者の指示（2026-12-09）: 第1回から Instagram の作品専用アカウント **@moyrr_ailab** にもリールとして投稿する。
第1回の投稿と、今後の承認済み各回の自動投稿を許可。自販機用の認証（`INSTAGRAM_ACCESS_TOKEN`／`INSTAGRAM_USER_ID`、@moyrr_s）には切り替えない。

## 仕組み
- コード: `storyengine/ailab_instagram.py`（自販機の `storyengine/instagram.py` のクライアント・取り込み待ちを流用）。
- 送信: Actions `ailab-instagram`（`.github/workflows/ailab-instagram.yml`）。渡すシークレットは `INSTAGRAM_AILAB_ACCESS_TOKEN`・`INSTAGRAM_AILAB_USER_ID`（と publish のときだけ動画の受け渡し用の `GOOGLE_*`）。自販機の `INSTAGRAM_*` は渡さない。
- どのモードも最初に読み取りでユーザー名が `moyrr_ailab`（`works/unscripted-ai/config.json` の `instagram.username`）であることを確かめ、違えば何も送らない。
  - `inspect`: 接続とユーザー名・投稿数の上限だけ（GET のみ）
  - `check`: 送る前の確認（送信なし）。YouTube の公開記録・承認済み動画の sha256 全文・投稿文・同じ回の有無
  - `find`: 投稿一覧から同じ回（投稿文の1行目＝題が同じ）を探す（読み取りだけ。手動で上げたものも見つける）
  - `publish`: 同じ回がなければ1回だけ公開。動画は非公開の Google ドライブ（フォルダ「UNSCRIPTED AI」）に置き、取り込みの間だけ公開リンクを付けて必ず外す
- 動画: YouTube に出したのと同じ承認済み投稿版（`package.json` の sha256 と全文一致、品質確認・承認記録の照合つき）。作り直さない。
- 投稿文: 承認済みの題・説明文から `#shorts` だけを外したもの（承認記録がある回は題・説明の sha256 も照合）。
- 台帳: `works/unscripted-ai/ledger.json` の各回 `posts.instagram_ailab`（post_id・url・published_at・account・video_sha256・verification）と history。二重に記録しない。
- 自動投稿: Actions の auto tick が、YouTube の公開を記録した回（Instagram 未記録の最も古い回）を1回だけ送る。
  - 結果が分からなければ再送せず `find` で照合（見つからなければ instagram_unknown を記録し、以後は照合だけ）。
  - エラーなら instagram_error を記録し、自動では作り直さない（利用者の判断待ち）。
  - Instagram の失敗は tick の停止に入れない（YouTube の公開・記録と自販機の運用は続く）。通知は Issue #91（停止／公開完了）。
  - 共有ロックが取られている間は送らない（次の tick で）。
  - 有効になる条件: `config.json` の `instagram.verified_username` が `moyrr_ailab`（初回連携で inspect が成功してから入れる）。null の間は自動投稿しない。

## 手動の操作（Claude）
```bash
python3 -m storyengine ailab ig-plan --episode 1      # 通信なしの確認（投稿文・sha256）
python3 -m storyengine ailab ig-inspect               # Actions で接続とユーザー名だけ確認
python3 -m storyengine ailab ig-check --episode 1     # Actions で送る前の確認（送信なし）
python3 -m storyengine ailab ig-post --episode 1      # 1回だけ送って記録（結果不明は照合だけ）
python3 -m storyengine ailab ig-reconcile --episode 1 # 結果不明の回を読み取りで照合
```

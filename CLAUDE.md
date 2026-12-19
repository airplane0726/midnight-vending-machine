# CLAUDE.md

このリポジトリは、せりふのない縦型ショート動画の連載を毎日制作するための土台です。
現在の連載は「午前0時の自販機」（`series/midnight-vending-machine/`）。

## 毎日の制作を頼まれたら

`prompts/daily_episode.md` の手順に従う（スラッシュコマンド `/daily-episode` も同じ）。
まず `python3 -m storyengine status` と `python3 -m storyengine brief` で設定と履歴を読んでから考えること。

## 構成

- `storyengine/` … 作品に依存しない処理（検証・履歴・Markdown/制作パッケージ生成・CLI）。作品固有の値を書かない。
- `series/<id>/series.json` … 作品固有の設定（前提、形式、人物・場所の外見、画風、制作ルール、初期の謎）。
- `series/<id>/episodes/epNNN/episode.json` … 登録済みの各話（**正本**）。`episode.md` と `production.json` はここから自動生成。
- `series/<id>/state.json` … 履歴（次の話数、確定した出来事、品物、関係、謎、構想）。**自動生成。手で編集しない。** `rebuild` で作り直せる。
- `series/<id>/drafts/` … 下書き（Git 管理外）。
- `series/<id>/references/` … 人物・場所の基準画像（Git 管理）。`series.json` の `reference_images` に登録。
- `series/<id>/media/epNNN/` … 生成素材（`images/` などは Git 管理外）と生成記録 `records.json`（Git 管理）。
- 素材のパスはすべて連載ディレクトリ（`series/<id>/`）からの相対パス。
- `prompts/daily_episode.md` … 毎日の制作手順。
- `tests/` … `python3 -m unittest discover -s tests`

## コマンド

```bash
python3 -m storyengine status                 # 次の話数・履歴の整合
python3 -m storyengine brief                  # 次の話を書くための要約
python3 -m storyengine scaffold               # 下書きひな形
python3 -m storyengine validate <draft.json>  # 検証のみ
python3 -m storyengine commit <draft.json>    # 検証→登録→履歴更新（冪等）
python3 -m storyengine render [--episode N]   # episode.md / production.json 再生成
python3 -m storyengine rebuild                # state.json 再生成
python3 -m storyengine images --dry-run       # 画像生成の対象・参照画像・保存先・再利用判定（書き込みなし）
python3 -m storyengine persist                # 生成済み画像を永続保存先（Google ドライブ）へ送り、復元を確認する
python3 -m storyengine restore [--check]      # 保存先から画像を取り戻す／全件を照合（生成はしない）
python3 -m storyengine import-zip <zip>       # 記録と一致する画像だけを ZIP から戻す（新しい環境で画像がないとき）
python3 -m storyengine archive-restore --manifest <目録> --base <基準> [パス…]  # archive で保存したファイル（例: AIモデルの7面図）をドライブから取り出し sha256 照合。drive-token finish の --then で使う
python3 -m storyengine drive-token begin|finish|cleanup  # Actions から暗号化した Drive 用トークンを受け取る（下記）
python3 -m storyengine budget [--episode N]   # 今月の制作費（消費）・上限・前払いの入金
python3 -m storyengine animatic --episode N   # 採用画像だけで構成確認用の動画（無料）
python3 -m storyengine roughcut --episode N   # 既存素材だけで合成・音・編集を入れた仮編集（無料。edits/epNNN_roughcut.json）
python3 -m storyengine finalize --episode N   # 投稿用MP4を書き出し、仕様・音量・音割れ・映像と音声の長さ・キーフレームを確認（無料）
python3 -m storyengine cover --episode N      # 完成動画の1コマ＋文字で表紙案（edits/epNNN_covers.json。無料）
python3 -m storyengine video-trial --episode N --cut C --dry-run  # カット単位の動画試作（技術確認）
python3 -m storyengine brand                  # 作者プロフィール・作品紹介・文字ロゴを brand/out に作る（brand/brand.json から）
python3 -m storyengine publish package --episode N  # 投稿版（作者ロゴあり）・表紙・静止画・各投稿先の文章・manifest
python3 -m storyengine publish status|request-review|approve|check|record  # 承認台帳（公開そのものはしない）
python3 -m storyengine site                   # 作品サイトのローカル下書き（site_draft/。公開しない）
python3 -m storyengine instagram plan --episode N --sha <先頭16文字>   # Instagram 送信計画（通信なし）。送信は Actions の instagram-publish（docs/instagram_setup.md）
python3 -m storyengine instagram record --episode N --log <ジョブログ> --request-id <ID>  # 公開結果を承認台帳に記録
python3 -m storyengine youtube plan --episode N --sha <先頭16文字>     # YouTube 送信計画（通信なし。常に非公開）。送信は Actions の youtube-publish（docs/youtube_setup.md）
python3 -m storyengine pipeline status       # 次の話の工程ごとの状態と止まっている理由（読み取りだけ。外部API・有料処理なし）
python3 -m storyengine pipeline next         # 次話の台本を今書いてよいか（重複防止。定期実行の入口。prompts/scheduled_draft.md）
python3 -m storyengine publish manual --episode N  # TikTok・X・note の手動投稿用シート（保存リンク＋コピペ文）
python3 -m storyengine publish instagram-pack --episode N [--persist]  # Instagram（@poco.midnight・Buffer）用の専用版・表紙フレーム・投稿文・受け渡し記録（投稿・予約はしない。docs/instagram_handoff.md）
python3 -m storyengine auto status|next|approve-draft|qa|approve-publish|publish|post-publish|merge|lock-*  # 事前承認による自動制作（post-publish＝公開記録が main に入ってから再生リスト→旧チャンネル非公開）（standing_approval.json。無効なら従来どおり。prompts/scheduled_auto.md）
python3 -m storyengine pipeline run          # 承認のそろった範囲だけ進める（登録と、承認額以内の画像生成）。最初の承認待ちで止まる
python3 -m storyengine pipeline approve-draft|approve-paid --episode N [--max-usd X]  # 利用者が明示したときだけ記録
python3 -m storyengine youtube record --episode N --log <ジョブログ> --request-id <ID>   # 非公開アップロードを承認台帳に記録（公開済みにはしない。記録後は再アップロードを拒否）
```

別の連載は `--series series/<id>` を付ける。標準ライブラリのみ（Python 3.10+）。

## 予算（budget/policy.json）

- 3日に1本。月の上限 3,000円（画像・動画・台本・音楽・編集・保存・投稿、失敗・作り直しを含む。既存の月額契約は別）。
- 1本は原則 300円以内。月の上限が常に優先。超える依頼は送らない（コードで確認している）。
- 前払いの入金（budget/ledger.json）と実際の消費（生成記録の cost_usd）を分けて記録する。入金額は事前に利用者が確認する。自動入金は OFF。
- 有料の処理の前に `budget` で残りを確認し、見積もりを利用者に示してから `--allow-paid` を付ける。自動の作り直しはしない。
- 制作は自動化してよいが、投稿は利用者が確認してから行う。

## 公開の関門（docs/publishing.md）

- 作者ブランドは `brand/brand.json` だけで管理する（名前の一括置換はここだけ）。確定済み: moyrr_s（作品専用アカウント。2026-11-27 に s_moyur から変更）。公式リンクは Instagram・TikTok・X・YouTube・note の moyrr_s（2026-11-27、本人申告で登録。外部アクセスによる確認は未実施と links_verification に記録。環境から開けないことだけを理由に「準備中」へ戻さない）。個人アカウント s_moyur（X・SoundCloud）は作品の公式リンクに使わない。未取得の URL・アカウントは null のまま。文章・サイトでは「準備中」と書き、実在するように見せない。
- 前の話が公開済み（published）か取り下げ（withdrawn）になるまで、次の話の登録・有料生成をしない（コードで確認している）。
- 承認（`publish approve`）は、利用者がその投稿版を確認したと明示したときだけ行う。承認は投稿版の sha256 に結びつき、作り直すと無効になる。仮のブランド名のままでは承認できない。
- 投稿の前に `publish check`、投稿したら `publish record`。同じ話を同じ投稿先へ二度記録しない。
- Instagram への送信は GitHub Actions の instagram-publish だけで行う（check → container → publish の順）。publish は利用者が「投稿してよい」と明示したときだけ起動する。失敗しても自動で作り直さない。Instagram のトークンは GitHub の Actions シークレットにだけ置く。
- YouTube への送信は GitHub Actions の youtube-publish だけで行い、常に「非公開」で送る。公開は、利用者が非公開の動画を確認して公開を承認したときだけ publish モード（記録済みの動画の公開範囲だけを変える。再アップロードしない）で行う。認証は OAuth Playground で発行したリフレッシュトークンを YOUTUBE_* の Actions シークレットにだけ置く（Drive 用の GOOGLE_* とは別。変更しない）。
- ロゴなしの原版（final）と投稿版（post）の両方を保存する。

## 引き継ぎ

作品別の会話では、最初に `docs/handoff/README.md` とその作品の文書（自販機 `docs/handoff/midnight-vending-machine.md`・UNSCRIPTED AI `docs/handoff/unscripted-ai.md`・AIモデル `docs/handoff/ai-model.md`）を読む。予算台帳（budget/）とロックは全作品で共通。次に `docs/HANDOFF.md` を読む（現在の状態・利用者の判断待ち・次の操作）。作業の区切りごとに、その「現在の状況」（完了・未完了と理由・次に行うこと・費用と残予算・承認待ち・関連 PR と投稿 URL）を更新する。秘密情報は書かない。利用者への通常の返答は「結果・承認が必要なこと・引き継ぎを保存した PR かコミットのリンク」だけにする。次の話へ進む条件は `publish/config.json` の `next_episode_gate`（利用者が決める）。承認台帳の status を手で書き換えない。`publish record --done` は使えない。

## 守ること

- 秘密情報（APIキー、トークン）をコード・JSON・コミットに入れない。環境変数で渡す（`.env.example` に名前だけ記載）。
- 外部APIの呼び出し、画像・動画生成、SNS投稿は、ユーザーが接続と費用を確認するまで行わない。`images` は `--dry-run` のみ使い、`--allow-paid` はユーザーがその回の見積もりを確認してから付ける。
- OpenAI の API キーはクラウド環境のネットワーク用シークレットに保存されている（通信経路で付与）。キーをファイル・コミット・会話に書かない。
- Google ドライブのリフレッシュトークンは GitHub Actions のシークレットにだけ置く。クラウド環境の環境変数・ファイル・会話に置かない。値を表示・記録しない。保存先の空き容量が確認できないときは有料生成をしない。
- Google ドライブのトークンは `drive-token` で受け取る: `begin --mode google` → GitHub 連携で `drive-token.yml` を main 上で起動（入力は request_id・public_key・mode）→ 実行名「drive-token <request_id>」の実行のジョブログを取得してファイルに保存 → `finish --request-id … --log … --then <コマンド>`。トークンは表示・保存しない。
- ダミー画像を生成素材として登録しない。永続保存先が未設定なら「保存完了」と報告しない。
- 左右は「画面左／画面右」と「ポコ自身の右腕・左腰」を区別して書く。
- 登録済みの話は書き換えない（最新話のみ `commit --replace` で差し替え可）。
- 品物の性質、人物の外見、形式は途中で変えない。変更が必要ならユーザーに確認する。
- 実際に起きた出来事（`new_facts`）と未確定の構想（`future_ideas`）を混ぜない。
- エンジンを変更したらテストを実行し、`series.json` で設定できる形を保つ。

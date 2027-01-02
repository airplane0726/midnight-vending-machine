# chiharu 一般向けファッション作品の Fanvue 販売（枠組み・未接続）

状態: **無効・ドライランだけ**（`works/ai-model/fanvue/config.json` の enabled=false・mode=dry_run）。外部 API・実投稿・アカウント作成・公開リンク・販売・支払・費用はなし。
コード `storyengine/fanvue_sales.py`、テスト `tests/test_fanvue_sales.py`（モックで成功・失敗・結果不明・重複・審査 NG を確認）。

## 扱うもの・分けるもの
- 一般向け・非性的な chiharu の写真・動画だけ（成人向けの方針とは別。明確に成人に見えることを確認）。
- 商品目録 `fanvue/catalog.json`・売上台帳 `fanvue/sales_ledger.json` は、Buffer の一般向け投稿（instagram_queue・ledger）や予算台帳と分ける。制作費は従来どおり budget/ に記録。
- 販売リンクの SNS 掲載は、Fanvue と Instagram 双方の規約確認と本人承認の3つがそろうまで不可（`link_allowed`）。

## 商品1件に必須の項目（`validate_product`）
product_id（fv-chiharu-<名前>-NNN、重複不可）／素材ごとの非公開 Drive の URI・照合済み・sha256（別商品・同一商品で重複不可）・QA 合格／AI 表示 ON／権利（AI 生成・実在人物に似せない・参照は自前）／価格（ドル、本人承認 ID 付き）／販売承認（承認した素材の sha256 と一致）。
当初候補「静止画4枚＋5秒動画、単品 $3」は**未承認**。

## 公式の公開情報と、実アカウントで確かめる事実を分ける（config.json）
- `official_public`（ウェブ確認担当が公開ページで確認、2026-12-31）: 標準手数料20%（legal.fanvue.com/creator-earnings-payouts）／出金は利用可能残高 $20 以上かつアップロード済みコンテンツ5件（地域差あり。help 9515801）／投稿単価 $3〜$500（help 7860554）／MassPay は日本円・国内銀行入金に対応（masspay.io）。
- `account_facts`（すべて未確認・null）: アカウント・KYC・本人の口座で MassPay 等が使えるか（help 9508853 では未確認）・利用可能残高・適格アップロード数。本人の聞き取り・支払い実績なし。

## 価格（`price_errors`）
数値（真偽値・文字列・NaN・無限は不可）／$3〜$500／小数第2位まで／本人の承認 ID。

## 送信の前提（`gate(send=True)`。1つでも欠ければ止める）
enabled／mode=send／docs_verified／account_facts の照合・KYC・受取方法／商品ごとの初回の実送信の個別承認（first_send_approval）。

## 試行記録（`attempts.json`。永続・重複なし）
- 試行キー＝product_id・素材の sha256・価格から計算。同じ product_id か同じキーの記録が1件でもあれば（sent・pending・unknown）送らない。
- 送信の前に pending を原子的に書く（書けなければ送らない）。途中の失敗・例外・処理中・応答欠落はすべて unknown にして止める。再試行しない。
- unknown・pending は `reconcile` で照合（読み取り）だけ。見つかれば sent、なければ unknown のまま本人の判断。
- 複数実行は `.attempts.lock`（排他作成）で防ぐ。使用中なら待たずに止め、他のロックは消さない。
- 環境をまたぐ重複防止のため、実送信の前に pending の記録を main に入れる（予算の予約と同じ運用）。

## 売上・出金の計測（`earnings_summary`）
- 推定（売上台帳から）: 総売上・返金・手数料（20%）・推定手取り。返金時の手数料の扱い・税金・チャージバック・為替は含めない。
- アカウントの値（画面・API で確かめるもの）: 利用可能残高・適格アップロード数。未入力は「未確認」。
- 出金条件の判定は、アカウントの値だけで行う（売れた数・推定手取りでは判定しない）。値がなければ「未確認」。

## 登録後の最小アクセス（それぞれ本人の承認が必要）
1. 公式文書を読むため、環境の許可ホストに api.fanvue.com だけを足す（読み取り）。
2. OAuth は読み取りの範囲だけで、アカウント照合・媒体一覧・売上・残高を確かめる。
3. 範囲と項目名を確かめてから、送信の範囲を付けて実装し、初回の実送信は1件ずつ別に承認。

## PC なしの手順（本人）
1. スマホで Fanvue に登録し、本人確認（KYC）と日本で受け取れる出金方法を確認する（Claude は行わない）。
2. 結果（アカウント名・KYC 完了・受取方法）を伝える → Claude が config に記録（秘密は書かない）。
3. 価格と最初の商品を承認する → 承認 ID を記録。
4. 開発者アプリの OAuth を本人が作り、トークンを Actions シークレットに置く（チャットに貼らない）。

## 実際の登録後の検証チェックリスト
- [ ] 公式文書で OAuth の範囲・媒体登録・投稿・予約・売上取得を確認し、docs_verified を true
- [ ] アカウント名が config と一致（account_verified）
- [ ] KYC 完了・日本の受取方法を本人の画面で確認
- [ ] AI 生成の表示の設定場所を確認
- [ ] 本人の画面で利用可能残高・適格アップロード数・受取方法を確認し account_facts に記録（official_public とは別）
- [ ] モックと同じ順序で、ドライラン（plan）の結果を本人に見せて承認
- [ ] 最初の1件だけ mode=send、結果を sales_ledger に記録。不明なら止める

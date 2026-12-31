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

## 送信の前提（`gate(send=True)`。1つでも欠ければ止める）
enabled／mode=send／公式 API 文書の確認（docs_verified）／アカウント照合／本人の KYC 完了／日本での受取方法の確認。
審査 NG・送信済み・結果不明の商品は再送しない（`run` は結果不明を unknown として記録して止める。自動の再試行なし）。

## 公式 API（未確認）
api.fanvue.com/docs（mcp-server・tutorials/uploading-media）はこの環境のネットワーク許可外で開けなかった（2026-12-31）。OAuth の範囲名・媒体登録の手順・投稿と予約・売上取得の項目名を確かめてから、`FanvueClient` の実装を別の PR で作る。読むには環境の許可ホストに api.fanvue.com を足す（本人の承認が必要）。
認証は専用の Actions シークレット（例 FANVUE_*）だけ。Drive・YouTube・Instagram の認証と混同しない。

## 売上の計測（`earnings_summary`）
総額・手数料（20%）・手取り・商品数・出金目安（手取り $20 かつ 5コンテンツ）。値は本人申告の目安で公式では未確認。税金・返金・チャージバック・為替・地域差は含めない。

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
- [ ] 価格の最低額・通貨・手数料・出金条件を公式で確認し、config の目安を更新
- [ ] モックと同じ順序で、ドライラン（plan）の結果を本人に見せて承認
- [ ] 最初の1件だけ mode=send、結果を sales_ledger に記録。不明なら止める

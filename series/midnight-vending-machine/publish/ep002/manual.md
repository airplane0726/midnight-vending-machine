# 第2話 手動投稿用（TikTok・X・note）

- 投稿版: `media/ep002/videos/ep002-post-77bd6c3e2dd6bccb.mp4`（sha256 先頭 977ad1f45127）
- ダウンロード（Google ドライブ。利用者のアカウントで開く）: https://drive.google.com/file/d/1g_fnX6BOie_E1K5_QOM-ET9ew9aNZ3VK/view
- 表紙 A-touch: https://drive.google.com/file/d/1idAkD2XLxr1H1fW9ZYjcAeePfEa5eMgT/view
- 承認台帳: approved（承認済みの投稿版だけを投稿する）

## tiktok（未投稿）

```
A tiny rainbow. Someone on the other side.
Ep. 2 “The Edge of the Rainbow” 🔊 Sound on
※Made from AI-generated images, then edited and composited.

ひとりで見ていた小さな虹。その向こうにも、こちらを見ている目があった。
第2話「にじのはしっこ」🔊音あり推奨
※この作品は、画像生成AIで作った絵をもとに、編集・合成で制作しています。

#午前0時の自販機 #ショートアニメ #ミニチュア #不思議 #shortfilm
```

投稿後: `python3 -m storyengine publish record --episode 2 --platform tiktok --url <URL>`

## x（未投稿）

```
A tiny rainbow. Someone on the other side. Ep. 2 “The Edge of the Rainbow” (20s, sound on)

ひとりで見ていた小さな虹。その向こうにも、こちらを見ている目があった。『午前0時の自販機』第2話「にじのはしっこ」

※AI-generated images, edited / 画像生成AIの絵を編集・合成
#午前0時の自販機
```

投稿後: `python3 -m storyengine publish record --episode 2 --platform x --url <URL>`

## note（未投稿）

```
# 『午前0時の自販機』第2話「にじのはしっこ」

*The Midnight Vending Machine — Ep. 2 “The Edge of the Rainbow”. A tiny rainbow. Someone on the other side.*

（ここに動画を埋め込む：YouTube または Instagram に公開した後、その URL を本文に貼る）

ひとりで見ていた小さな虹。その向こうにも、こちらを見ている目があった。

第1話と同じ夜、着地したポコの足元には小さな虹が残っている。雨のしかくをそっと置き、虹へ腕先を伸ばすと、取り出し口からのぞく白い生き物と目が合う。驚いて身を引くふたり。ポコが差し出した丸い腕先に、モチがそっと額を寄せる。ふたりが虹を眺める背後で、別のボタンがひとつだけ光る。

## この話の品物「雨のしかく」
透明なガラスのような立方体。一辺はポコの胴体の幅の半分ほどで、ポコが両腕で胸の前に抱えて持つ大きさ。中では細かな雨が降り続けている。

## 作品について
夜の小さな街にある古い自販機。午前0時になると、ボタンが1つだけ光り、不思議な品物が1つ現れる。小さな配達ロボットのポコは、毎晩その品物を受け取り、試してみる。

せりふのない20秒の連載ショートアニメです。3日に1話ずつ公開しています。

制作：moyrr_s
YouTube: https://www.youtube.com/@moyrr_s / Instagram: https://www.instagram.com/moyrr_s/ / TikTok: https://www.tiktok.com/@moyrr_s / note: https://note.com/moyrr_s / X: https://x.com/moyrr_s / Web: 準備中

※この作品は、画像生成AIで作った絵をもとに、編集・合成で制作しています。
※Made from AI-generated images, then edited and composited.
```

投稿後: `python3 -m storyengine publish record --episode 2 --platform note --url <URL>`

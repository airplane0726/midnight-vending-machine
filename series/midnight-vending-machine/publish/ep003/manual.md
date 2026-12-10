# 第3話 手動投稿用（TikTok・X・note）

- 投稿版: `media/ep003/videos/ep003-post-27126e5cb9443146.mp4`（sha256 先頭 3ff01bff0745）
- ダウンロード（Google ドライブ。利用者のアカウントで開く）: https://drive.google.com/file/d/145SrAlSgQjnPke9hcujVq6LLz3m7KCKL/view
- 表紙 A-lantern: https://drive.google.com/file/d/1bWGWuar9TjuoB1hHKIpnu_T8HXBOd-K8/view
- 承認台帳: approved（承認済みの投稿版だけを投稿する）

## tiktok（未投稿）

```
Too high to reach — unless the rain goes upside down.
Ep. 3 “The Wandering Lantern” 🔊 Sound on
※Made from AI-generated images, then edited and composited.

とどかないボタン。雨をさかさにすれば、届く。
第3話「まよいのランタン」🔊音あり推奨
※この作品は、画像生成AIで作った絵をもとに、編集・合成で制作しています。

#午前0時の自販機 #ショートアニメ #ミニチュア #不思議 #shortfilm
```

投稿後: `python3 -m storyengine publish record --episode 3 --platform tiktok --url <URL>`

## x（未投稿）

```
Too high to reach — unless the rain goes upside down. Ep. 3 “The Wandering Lantern” (20s, sound on)

とどかないボタン。雨をさかさにすれば、届く。『午前0時の自販機』第3話「まよいのランタン」

※AI-generated images, edited / 画像生成AIの絵を編集・合成
#午前0時の自販機
```

投稿後: `python3 -m storyengine publish record --episode 3 --platform x --url <URL>`

## note（未投稿）

```
# 『午前0時の自販機』第3話「まよいのランタン」

*The Midnight Vending Machine — Ep. 3 “The Wandering Lantern”. Too high to reach — unless the rain goes upside down.*

（ここに動画を埋め込む：YouTube または Instagram に公開した後、その URL を本文に貼る）

とどかないボタン。雨をさかさにすれば、届く。

第2話と同じ夜、中段のボタンが光ったまま。ポコはつま先立ちしても届かない。雨のしかくを逆さにして浮き上がり、ボタンを押す。着地した足元にもうひとつ小さな虹。モチが額で押し出したのは、小さな紙のランタン。中の火は、ポコがどちらを向いても、街角の奥の階段の方を指し続ける。

## この話の品物「まよいのランタン」
手のひらに乗るほどの小さな丸い紙のランタン。生成り色の紙、上に細い木の持ち手。中に豆粒ほどの橙色の火がともる。

## 作品について
夜の小さな街にある古い自販機。午前0時になると、ボタンが1つだけ光り、不思議な品物が1つ現れる。小さな配達ロボットのポコは、毎晩その品物を受け取り、試してみる。

せりふのない20秒の連載ショートアニメです。3日に1話ずつ公開しています。

制作：moyrr_s
YouTube: https://www.youtube.com/channel/UCm8qhXwyx3mC4whT5Sk3uDw / Instagram: https://www.instagram.com/moyrr_s/ / TikTok: https://www.tiktok.com/@moyrr_s / note: https://note.com/moyrr_s / X: https://x.com/moyrr_s / Web: 準備中

※この作品は、画像生成AIで作った絵をもとに、編集・合成で制作しています。
※Made from AI-generated images, then edited and composited.
```

投稿後: `python3 -m storyengine publish record --episode 3 --platform note --url <URL>`

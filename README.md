# 脱臭炭

AI が書いた日本語の不自然な言い回しを直すスキルです。Claude Code や Codex など、スキルに対応した AI エージェントで使えます。

AI が書いた文章を同じ AI に直してもらっても、同じ癖が残ることがあります。そこで、ブラウザで開いた Gemini の Carbon に書き換え案を出してもらい、良い言い回しだけを取り込みます。

次の表は、例文をこのスキルで直した結果です。

| 直す前 | 直した後 |
|---|---|
| 毎朝10分だけ机を片付けています。この小さな習慣こそが、集中できる環境への第一歩と言えるでしょう。 | 集中できるように、毎朝10分だけ机を片付けています。 |
| このアプリは、忙しい朝を支えてくれる頼れる相棒です。天気と電車の遅れを7時に通知してくれます。 | このアプリは、天気と電車の遅れを朝7時に通知してくれます。 |
| 日記が続かない原因は、意志の弱さではありません。実は、書く時間を決めていないことでした。 | 書く時間を決めていなかったので、日記が続きませんでした。 |

## インストール

使っている AI エージェントに、次のように URL を渡して頼みます。

> https://github.com/minorun365/unslop-ai-text のスキルを入れて

自分で入れるときは、次のコマンドを実行します。Node.js 22.20 以降と Python 3 が必要です。

```bash
npx skills add minorun365/unslop-ai-text -g
```

更新の方法と、インストールを頼まれた AI エージェント向けの手順は、[インストールの詳細](docs/install.md)にあります。

## 使い方

書き上がった文章を渡して、「この記事のAI臭さを取って」と頼みます。直す前と後が並んで表示されるので、採用するかを決めてください。「この言い方も検査に足して」と頼むと、直したい言い回しを増やせます。SNS の投稿では行頭の「・」や句点で終わる問いを残せます。検査項目を個別に外したり、SNS 向けの設定を使う方法は [SKILL.md](skills/unslop-ai-text/SKILL.md) にあります。

Gemini は、AI エージェントがログイン済みのブラウザを操作して使います。Claude Code では、Chrome に拡張機能の Claude in Chrome を入れておいてください。ブラウザを操作できないときは、[依頼文を自分で貼る方法](skills/unslop-ai-text/references/second-model.md#ほかの頼み方)もあります。書き換え案をほかの AI に頼むこともできます。

Gemini を使うと文章は Google に送られます。公開前の情報が入っているときは会社の決まりを、ブラウザの自動操作については Google の利用規約を確認してから使ってください。

## 参考にしたもの

- [『AIが書く文章の読みにくさ 書き手なき時代の文章論』](https://techbookfest.org/product/inB6XNVwTuHRm3Mf6J0fgi)（晴 著、[BOOTH 版](https://haru-44.booth.pm/items/9191242)）：AI と一緒に文章を書く人におすすめの本です
- [yomiyasu](https://github.com/nanaism/yomiyasu)（nanaism さん）：AI の文章を読みやすくするスキルです
- [nihongo](https://github.com/AnIT012/nihongo)（AnIT012 さん、MIT License）：検査の一部は、この辞書を参考に作りました

## License

Apache License 2.0. Copyright 2026 Minoru Onda

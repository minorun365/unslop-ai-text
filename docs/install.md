# インストールの詳細

## 更新

「unslop-ai-text を最新にして」と AI エージェントに頼むか、次のコマンドを実行します。自分で足した検査の項目は、更新しても残ります。

```bash
npx skills update unslop-ai-text -g
```

インストールや更新のあとは、新しいセッションを始めてください。

## インストールを頼まれた AI エージェントへ

1. `npx -y skills add minorun365/unslop-ai-text -g -y` を実行する。最新にするよう頼まれたときも同じ
2. Node.js が無いか古いときは、リポジトリを `git clone` し、`skills/unslop-ai-text` を自分のスキルのフォルダへコピーする。Claude Code は `~/.claude/skills/`、Codex や Gemini CLI は `~/.agents/skills/` に入れる。同じ名前があれば上書きする
3. Python 3 が入っているか確認する。追加のライブラリは要らない
4. 結果は、コマンドを見せずに、何が使えるようになったかと頼み方の例を平易な言葉で伝える

#!/usr/bin/env python3
"""別の AI に渡す依頼文を作り、返ってきた答えから本文だけを取り出す。

  python3 second_model.py make 文章.md 依頼文.txt [--kind 種類] [--keep 決まり] ...
  python3 second_model.py unwrap 答え.txt 案.md

  --kind  何の文章か（例: --kind "社内向けのお知らせ"）
  --keep  この文章だけの決まり。何度でも足せる（例: --keep "「みどり便り」は紙面の名前なので変えない"）
"""
import argparse
import json
import pathlib
import re

HERE = pathlib.Path(__file__).parent

PROMPT = """あなたは日本語の編集者です。このあとに載せる文章は{kind}で、AI が下書きしたものです。
人が書いたと感じられる自然な日本語に書き直してください。

守ること
- 書いてある内容を減らさず、足さない。例外、条件、期限、言い切りの強さ（必ず、だけ、まで、できる、など）も変えない。迷った文は元の言い方を残す。
- 数字、日付、固有名詞、製品名、ファイル名、コマンド、コード、URL、リンク先、画像、HTML タグは1字も変えない。
- `このような記号` で囲まれた部分は、記号ごと残す。コードブロックの中も変えない。
- 見出しの数と順番、段落の順番、表の行と列、箇条書きの項目の数を変えない。表の中身を別の段落へ移さない。
- 「確認」「調査」「修正」のように普段使う漢語を、和語へ言い換えない。
- 名詞を「・」でつないで詰めない。
- 外部の資料は探さず、この依頼文だけで作業する。
{keep}
見つけたら直してほしい言い回し
{smells}

答え方
- 書き直した文章の全体を、{fence}markdown の行で始まり {fence} の行で終わるコードブロック1つに入れる。前後に説明を書かない。{note}

ここから文章
{text}
"""


def fence_for(text):
    """文章の中のコードブロックより1つ多いバッククォート。同じ数だと、答えのコードブロックが途中で終わる。"""
    runs = [len(m) for m in re.findall(r'^[ \t>]*(`{3,})', text, re.M)]
    return '`' * (max(runs) + 1 if runs else 3)


def make(a):
    items = json.loads((HERE / 'patterns.json').read_text(encoding='utf-8'))['patterns']
    smells = '\n'.join(f"- {p['name']}。例「{p['hit'].rstrip('。')}」" for p in items if p['level'] == '直す')
    keep = ''.join(f'- {k}\n' for k in a.keep)
    text = pathlib.Path(a.src).read_text(encoding='utf-8')
    fence = fence_for(text)
    note = '' if len(fence) == 3 else f'文章の中にもコードブロックがあるので、外側の囲みは必ずバッククォート{len(fence)}つにする。'
    prompt = PROMPT.format(kind=a.kind, keep=keep, smells=smells, text=text, fence=fence, note=note)
    pathlib.Path(a.out).write_text(prompt, encoding='utf-8')
    print(f'{a.out} に依頼文を書きました（{len(prompt)}字）')


def body_of(reply):
    """答え全体を囲むコードブロックを外す。全体を囲んでいなければ、そのまま返す。"""
    lines = reply.strip().split('\n')
    start = next((i for i, l in enumerate(lines) if l.startswith('```')), None)
    if start is not None and re.fullmatch(r'`{3,}(markdown|md|text)?\s*', lines[start], re.I):
        fence = re.match(r'`+', lines[start]).group()
        inner = ''
        for i in range(start + 1, len(lines)):
            m = re.match(r'\s*(`{3,})(.*)', lines[i])
            if not m:
                continue
            if inner and m.group(1).startswith(inner) and not m.group(2).strip():
                inner = ''
            elif not inner and lines[i].strip() == fence:
                body = lines[start + 1:i]
                # 本文の途中にある短い例を、答えの全体と取り違えない
                around = ''.join(lines[:start] + lines[i + 1:])
                if len(around) <= len(''.join(body)) * 2:
                    return '\n'.join(body).strip('\n') + '\n', True
                break
            elif not inner:
                inner = m.group(1)
    return reply.strip('\n') + '\n', False


def unwrap(a):
    text, found = body_of(pathlib.Path(a.src).read_text(encoding='utf-8'))
    pathlib.Path(a.out).write_text(text, encoding='utf-8')
    print(f'{a.out} に本文を書きました' + ('' if found else '（コードブロックが無いので、答えの全文です）'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('make')
    p.add_argument('src')
    p.add_argument('out')
    p.add_argument('--kind', default='日本語で書かれた記事や説明文')
    p.add_argument('--keep', action='append', default=[])
    p.set_defaults(run=make)
    p = sub.add_parser('unwrap')
    p.add_argument('src')
    p.add_argument('out')
    p.set_defaults(run=unwrap)
    args = ap.parse_args()
    args.run(args)

#!/usr/bin/env python3
"""日本語の文章から、AI が書いた文に出やすい言い回しと形を探す。

  python3 check_text.py 文章.md [ほかのファイル ...] [--allow 語,語] [--quoted]
  python3 check_text.py --self-test      # 言い回しの一覧を、付属の例で試す

「直す」が1件でもあれば終了コード 1 を返す。「確認」は表示だけで、終了コードには影響しない。
言い回しの一覧は同じフォルダの patterns.json にある。自分用の項目は
~/.claude/unslop-ai-text-patterns.json に同じ形で書くと、一緒に調べる。

  --allow   文章の主題に必要な語を、検査の対象から外す（例: --allow 近道,生命線）
  --quoted  かぎかっこの中も調べる（通常は、引用や語の説明とみなして外す）

コードブロック、インラインコード、URL、front matter は調べない。
unslop-ignore と書いた行も外す（Markdown では <!-- unslop-ignore --> と書く）。
"""
import json
import pathlib
import re
import sys
import unicodedata

PATTERNS = pathlib.Path(__file__).with_name('patterns.json')
MINE = pathlib.Path.home() / '.claude/unslop-ai-text-patterns.json'
EMOJI = re.compile('[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]')
FOREIGN = re.compile('[\uAC00-\uD7A3\u1100-\u11FF\u0400-\u04FF]')
PARA_MAX = 220      # 段落の長さの目安（字）
BOLD_MAX = 3        # 本文の太字の数
EMOJI_MAX = 3       # 本文の絵文字の数


def items():
    out = []
    for f in (PATTERNS, MINE):
        if f.exists():
            out += json.loads(f.read_text(encoding='utf-8'))['patterns']
    return out


def load():
    return [(p['name'], p['level'], re.compile(p['pattern']), p['fix']) for p in items()]


def self_test():
    bad = 0
    for p in items():
        r = re.compile(p['pattern'])
        for ok, msg in ((r.search(p['hit']), '当たる例に当たらない'), (not r.search(p['ok']), '当たらない例に当たる')):
            if not ok:
                bad += 1
                print(f"{p['name']}: {msg}")
    print(f'{len(items())}項目を試して、間違い {bad}件')
    return 1 if bad else 0


def is_mark(c):
    return unicodedata.category(c)[0] in 'PS'


def broken_bold(line):
    """太字の記号がそのまま表示されてしまう並びを探す。"""
    s = re.sub(r'`[^`]*`', lambda m: 'x' * len(m.group()), line)
    pos = [m.start() for m in re.finditer(r'\*\*', s)]
    if len(pos) % 2:
        return '** の数が合わない'
    for k, p in enumerate(pos):
        before = s[p - 1] if p else ' '
        after = s[p + 2] if p + 2 < len(s) else ' '
        inner, outer = (after, before) if k % 2 == 0 else (before, after)
        if inner.isspace():
            return '** の内側に空白がある'
        if is_mark(inner) and not outer.isspace() and not is_mark(outer):
            return '太字の端が「」や（）で、すぐ隣が文字'
    return ''


def check(text, patterns, allow=(), quoted=False):
    """(行番号, 直す|確認, 内容) の一覧を返す。行番号 0 は文章全体。"""
    out = []
    text = re.sub(r'\A---\n.*?\n---\n', lambda m: '\n' * m.group().count('\n'), text, flags=re.S)
    fence = ''
    bolds = emojis = 0
    singles, single_start = 0, 0    # 1文だけの段落が続いた数
    for n, raw in enumerate(text.split('\n'), 1):
        s = raw.strip()
        m = re.match(r'(`{3,}|~{3,})', s)
        if m and (not fence or s.startswith(fence)):
            fence = '' if fence else m.group(1)
            singles = 0
            continue
        if fence or not s or 'unslop-ignore' in s:
            continue
        heading = re.match(r'#{1,6} +(.*)', s)
        bullet = re.match(r'(?:[-*+]|\d+[.)]) +(.*)', s)
        body = re.sub(r'`[^`]*`|<!--.*?-->|<[^>]+>', '', s)
        body = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', body)
        body = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', body)
        body = re.sub(r'https?://\S+', '', body)

        # 言い回し
        target = body if quoted else re.sub(r'「[^」]{0,40}」|『[^』]{0,40}』', '「」', body)
        for name, level, pat, fix in patterns:
            hits = [h.group() for h in pat.finditer(target) if not any(a in h.group() for a in allow)]
            if hits:
                out.append((n, level, f'{name}（{"、".join(dict.fromkeys(hits))}）→ {fix}'))

        # 見出し
        if heading:
            h = heading.group(1)
            if '、' in h:
                out.append((n, '確認', f'見出しに読点: {h} → 読点を外すか、節の中身が分かる名前にする'))
            if re.search(r'[:：]', body):
                out.append((n, '確認', f'見出しにコロン: {h} → 名詞だけにするか、普通の文にする'))
            if re.search(r'(です|ます|ました|でした)[。！!]?$', h):
                out.append((n, '確認', f'見出しが「です・ます」: {h} → 名詞か言い切りにする'))
            if re.fullmatch(r'(まとめ|おわりに|終わりに|最後に)', h.strip()):
                out.append((n, '確認', f'見出し「{h}」 → 前に書いたことの繰り返しなら、節ごと消す'))
            if EMOJI.search(h):
                out.append((n, '直す', f'見出しに絵文字: {h}'))
            singles = 0
            continue

        # 箇条書きと段落
        if bullet and re.match(r'\*\*[^*]+\*\*\s*[:：]|\*\*[^*]+[:：]\*\*', bullet.group(1)):
            out.append((n, '直す', '箇条書きの頭が太字の名前とコロン → 太字を外す。1段落で書ける内容なら文章に戻す'))
        if s.startswith('・'):
            out.append((n, '直す', '行頭が中点「・」 → 箇条書きの記号「- 」にする'))
        if FOREIGN.search(body):
            out.append((n, '直す', f'ほかの言語の文字が混ざっている（{FOREIGN.search(body).group()}）'))
        bold = broken_bold(raw)
        if bold:
            out.append((n, '直す', f'太字の記号がそのまま表示される: {bold}'))
        bolds += len(re.findall(r'\*\*[^*]+\*\*', body))
        emojis += len(EMOJI.findall(body))
        plain = not bullet and not s.startswith(('|', '>', '!', '<', '[', '    '))
        if plain and len(body) > PARA_MAX:
            out.append((n, '確認', f'段落が{len(body)}字（目安は{PARA_MAX}字まで） → 情報を減らすか、話題の変わり目で分ける'))
        if plain and len(re.findall(r'[。！？]', body)) == 1 and body[-1:] in '。！？':
            single_start = single_start if singles else n
            singles += 1
            if singles == 3:
                out.append((single_start, '確認', '1文ごとの改行が3つ以上続く → 関係のある文を1つの段落にまとめる'))
        else:
            singles = 0
    if bolds > BOLD_MAX:
        out.append((0, '確認', f'本文の太字が{bolds}か所 → 本当に目立たせたい{BOLD_MAX}か所までに減らす'))
    if emojis > EMOJI_MAX:
        out.append((0, '直す', f'本文の絵文字が{emojis}個 → {EMOJI_MAX}個までに減らす'))
    return sorted(out)


def main(argv):
    allow, quoted, files = [], False, []
    it = iter(argv)
    for a in it:
        if a == '--allow':
            allow = [w for w in next(it, '').split(',') if w]
        elif a == '--quoted':
            quoted = True
        elif a == '--self-test':
            return self_test()
        else:
            files.append(a)
    if not files or files[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if files else 2
    patterns, must = load(), 0
    for f in files:
        rows = check(pathlib.Path(f).read_text(encoding='utf-8'), patterns, allow, quoted)
        for n, level, msg in rows:
            print(f'{f}:{n or "全体"}: [{level}] {msg}')
        k = sum(level == '直す' for _, level, _ in rows)
        must += k
        print(f'{f}: 直す {k}件、確認 {len(rows) - k}件')
    return 1 if must else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

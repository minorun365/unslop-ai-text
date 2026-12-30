#!/usr/bin/env python3
"""日本語の文章から、AI が書いた文に出やすい言い回しと形を探す。

  python3 check_text.py 文章.md [ほかのファイル ...] [--allow 語,語] [--quoted]
  python3 check_text.py 投稿.txt --profile sns
  python3 check_text.py 文章.md --ignore-rule bullet-dot,question-without-mark
  python3 check_text.py --list-rules
  python3 check_text.py --self-test      # 言い回しの一覧を、付属の例で試す

「直す」が1件でもあれば終了コード 1 を返す。「確認」は表示だけで、終了コードには影響しない。
言い回しの一覧は同じフォルダの patterns.json にある。自分用の項目は
~/.config/unslop-ai-text/patterns.json に同じ形で書くと、一緒に調べる。

  --allow   文章の主題に必要な語を、検査の対象から外す（例: --allow 近道,生命線）
  --quoted  かぎかっこの中も調べる（通常は、引用や語の説明とみなして外す）
  --profile markdown|sns   SNS では行頭の中点と句点で終わる問いを許容する（既定: markdown）
  --ignore-rule ID,ID     指定した検査項目を外す（ID は --list-rules で確認）

コードブロック、インラインコード、URL、front matter は調べない。
unslop-ignore と書いた行も外す（Markdown では <!-- unslop-ignore --> と書く）。
"""
import argparse
import json
import pathlib
import re
import sys
import unicodedata

PATTERNS = pathlib.Path(__file__).with_name('patterns.json')
MINE = pathlib.Path.home() / '.config/unslop-ai-text/patterns.json'
EMOJI = re.compile('[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]')
FOREIGN = re.compile('[\uAC00-\uD7A3\u1100-\u11FF\u0400-\u04FF]')
PARA_MAX = 220      # 段落の長さの目安（字）
BOLD_MAX = 3        # 本文の太字の数
EMOJI_MAX = 3       # 本文の絵文字の数

# 正規表現以外の検査にも固定の ID を持たせる。
STRUCTURAL_RULES = {
    'heading-comma': ('確認', '見出しに読点'),
    'heading-colon': ('確認', '見出しにコロン'),
    'heading-polite-ending': ('確認', '見出しが「です・ます」'),
    'heading-summary': ('確認', 'まとめの見出し'),
    'heading-emoji': ('直す', '見出しに絵文字'),
    'bullet-bold-label': ('直す', '箇条書きの頭が太字の名前とコロン'),
    'bullet-dot': ('直す', '行頭が中点「・」'),
    'foreign-characters': ('直す', 'ほかの言語の文字'),
    'broken-bold': ('直す', '太字の記号がそのまま表示される'),
    'paragraph-too-long': ('確認', '長い段落'),
    'single-sentence-paragraphs': ('確認', '1文ごとの改行'),
    'too-many-bold': ('確認', '本文の太字の数'),
    'too-many-emoji': ('直す', '本文の絵文字の数'),
}
PROFILES = {
    'markdown': frozenset(),
    'sns': frozenset({'bullet-dot', 'question-without-mark'}),
}


def rule_id(p):
    # 以前から使っている自分用パターン（ID がないもの）も読み込める。
    return p.get('id') or f'custom:{p["name"]}'


def items():
    out = []
    for f in (PATTERNS, MINE):
        if f.exists():
            out += json.loads(f.read_text(encoding='utf-8'))['patterns']
    return out


def load():
    return [(rule_id(p), p['name'], p['level'], re.compile(p['pattern']), p['fix']) for p in items()]


def rule_catalog(patterns):
    rules = dict(STRUCTURAL_RULES)
    for rid, name, level, _, _ in patterns:
        if rid in rules:
            raise ValueError(f'検査項目 ID が重複しています: {rid}')
        rules[rid] = (level, name)
    return rules


def self_test():
    bad = 0
    patterns = items()
    try:
        rule_catalog(load())
    except ValueError as e:
        print(e)
        bad += 1
    for p in patterns:
        r = re.compile(p['pattern'])
        for ok, msg in ((r.search(p['hit']), '当たる例に当たらない'), (not r.search(p['ok']), '当たらない例に当たる')):
            if not ok:
                bad += 1
                print(f"{p['name']}: {msg}")
    print(f'{len(patterns)}項目を試して、間違い {bad}件')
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


def cell_spans(line):
    """エスケープされたパイプとコード内のパイプを避けて表のセル範囲を返す。"""
    if not line.strip() or line.startswith('    ') or line.lstrip().startswith('>'):
        return []
    pipes, ticks = [], 0
    i = 0
    while i < len(line):
        if line[i] == '`':
            end = i + 1
            while end < len(line) and line[end] == '`':
                end += 1
            run = end - i
            if not ticks:
                # 閉じる記号が無いバッククォートは普通の文字として扱う。
                if re.search(r'(?<!`)`{' + str(run) + r'}(?!`)', line[end:]):
                    ticks = run
            elif ticks == run:
                ticks = 0
            i = end
            continue
        if not ticks and line[i] == '\\':
            i += 2
            continue
        if not ticks and line[i] == '|':
            pipes.append(i)
        i += 1
    if not pipes:
        return []
    bounds = [-1, *pipes, len(line)]
    spans = [(a + 1, b) for a, b in zip(bounds, bounds[1:])]
    if not line[:pipes[0]].strip():
        spans.pop(0)
    if spans and not line[pipes[-1] + 1:].strip():
        spans.pop()
    return spans


def table_rows(lines):
    """見出しと区切り行がある Markdown 表だけを認識する。"""
    rows, active = set(), False
    prev = []
    for i, line in enumerate(lines):
        cells = cell_spans(line)
        delimiter = cells and all(re.fullmatch(r':?-+:?', line[a:b].strip()) for a, b in cells)
        if delimiter and prev and len(prev) == len(cells):
            rows.update((i - 1, i))
            active = True
        elif active and cells:
            rows.add(i)
        else:
            active = False
        prev = cells
    return rows


def mask_table_placeholder(line):
    """表のセル全体が欠損を示すダッシュなら、言い回し検査だけから外す。"""
    chars = list(line)
    for a, b in cell_spans(line):
        if line[a:b].strip() in ('―', '—'):
            chars[a:b] = ' ' * (b - a)
    return ''.join(chars)


def check(text, patterns, allow=(), quoted=False, profile='markdown', ignore_rules=()):
    """(行番号, 直す|確認, 内容) の一覧を返す。行番号 0 は文章全体。"""
    out = []
    disabled = PROFILES[profile] | frozenset(ignore_rules)

    def emit(rule, n, level, msg):
        if rule not in disabled:
            out.append((n, level, msg))

    text = re.sub(r'\A---\n.*?\n---\n', lambda m: '\n' * m.group().count('\n'), text, flags=re.S)
    fence = ''
    bolds = emojis = 0
    singles, single_start = 0, 0    # 1文だけの段落が続いた数
    lines = text.split('\n')
    tables = table_rows(lines)
    for n, raw in enumerate(lines, 1):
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
        target_line = mask_table_placeholder(raw).strip() if n - 1 in tables else s
        body = re.sub(r'`[^`]*`|<!--.*?-->|<[^>]+>', '', target_line)
        body = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', body)
        body = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', body)
        body = re.sub(r'https?://\S+', '', body)

        # 言い回し
        target = body if quoted else re.sub(r'「[^」]{0,40}」|『[^』]{0,40}』', '「」', body)
        for rid, name, level, pat, fix in patterns:
            hits = [h.group() for h in pat.finditer(target) if not any(a in h.group() for a in allow)]
            if hits:
                emit(rid, n, level, f'{name}（{"、".join(dict.fromkeys(hits))}）→ {fix}')

        # 見出し
        if heading:
            h = heading.group(1)
            if '、' in h:
                emit('heading-comma', n, '確認', f'見出しに読点: {h} → 読点を外すか、節の中身が分かる名前にする')
            if re.search(r'[:：]', body):
                emit('heading-colon', n, '確認', f'見出しにコロン: {h} → 名詞だけにするか、普通の文にする')
            if re.search(r'(です|ます|ました|でした)[。！!]?$', h):
                emit('heading-polite-ending', n, '確認', f'見出しが「です・ます」: {h} → 名詞か言い切りにする')
            if re.fullmatch(r'(まとめ|おわりに|終わりに|最後に)', h.strip()):
                emit('heading-summary', n, '確認', f'見出し「{h}」 → 前に書いたことの繰り返しなら、節ごと消す')
            if EMOJI.search(h):
                emit('heading-emoji', n, '直す', f'見出しに絵文字: {h}')
            singles = 0
            continue

        # 箇条書きと段落
        if bullet and re.match(r'\*\*[^*]+\*\*\s*[:：]|\*\*[^*]+[:：]\*\*', bullet.group(1)):
            emit('bullet-bold-label', n, '直す', '箇条書きの頭が太字の名前とコロン → 太字を外す。1段落で書ける内容なら文章に戻す')
        if s.startswith('・'):
            emit('bullet-dot', n, '直す', '行頭が中点「・」 → 箇条書きの記号「- 」にする')
        if FOREIGN.search(body):
            emit('foreign-characters', n, '直す', f'ほかの言語の文字が混ざっている（{FOREIGN.search(body).group()}）')
        bold = broken_bold(raw)
        if bold:
            emit('broken-bold', n, '直す', f'太字の記号がそのまま表示される: {bold}')
        bolds += len(re.findall(r'\*\*[^*]+\*\*', body))
        emojis += len(EMOJI.findall(body))
        plain = not bullet and not s.startswith(('|', '>', '!', '<', '[', '    '))
        if plain and len(body) > PARA_MAX:
            emit('paragraph-too-long', n, '確認', f'段落が{len(body)}字（目安は{PARA_MAX}字まで） → 情報を減らすか、話題の変わり目で分ける')
        if plain and len(re.findall(r'[。！？]', body)) == 1 and body[-1:] in '。！？':
            single_start = single_start if singles else n
            singles += 1
            if singles == 3:
                emit('single-sentence-paragraphs', single_start, '確認', '1文ごとの改行が3つ以上続く → 関係のある文を1つの段落にまとめる')
        else:
            singles = 0
    if bolds > BOLD_MAX:
        emit('too-many-bold', 0, '確認', f'本文の太字が{bolds}か所 → 本当に目立たせたい{BOLD_MAX}か所までに減らす')
    if emojis > EMOJI_MAX:
        emit('too-many-emoji', 0, '直す', f'本文の絵文字が{emojis}個 → {EMOJI_MAX}個までに減らす')
    return sorted(out)


def main(argv):
    parser = argparse.ArgumentParser(description='日本語の文章の言い回しと形を検査します。')
    parser.add_argument('files', nargs='*', metavar='文章.md')
    parser.add_argument('--allow', action='append', default=[], metavar='語,語', help='検査から外す語')
    parser.add_argument('--quoted', action='store_true', help='かぎかっこの中も調べる')
    parser.add_argument('--profile', choices=PROFILES, default='markdown', help='SNS では中点と句点付きの問いを許容')
    parser.add_argument('--ignore-rule', action='append', default=[], metavar='ID,ID', help='検査から外す項目 ID')
    parser.add_argument('--list-rules', action='store_true', help='検査項目 ID の一覧を表示')
    parser.add_argument('--self-test', action='store_true', help='検査の当たる例・当たらない例を試す')
    args = getattr(parser, 'parse_intermixed_args', parser.parse_args)(argv)
    if args.self_test:
        return self_test()
    patterns = load()
    try:
        rules = rule_catalog(patterns)
    except ValueError as e:
        parser.error(str(e))
    if args.list_rules:
        for rid, (level, name) in rules.items():
            print(f'{rid} [{level}] {name}')
        return 0
    if not args.files:
        parser.print_help()
        return 2
    allow = [w for value in args.allow for w in value.split(',') if w]
    ignored = {w.strip() for value in args.ignore_rule for w in value.split(',') if w.strip()}
    unknown = ignored - rules.keys()
    if unknown:
        parser.error('不明な検査項目 ID: ' + ', '.join(sorted(unknown)))
    must = 0
    for f in args.files:
        rows = check(pathlib.Path(f).read_text(encoding='utf-8'), patterns, allow, args.quoted,
                     profile=args.profile, ignore_rules=ignored)
        for n, level, msg in rows:
            print(f'{f}:{n or "全体"}: [{level}] {msg}')
        k = sum(level == '直す' for _, level, _ in rows)
        must += k
        print(f'{f}: 直す {k}件、確認 {len(rows) - k}件')
    return 1 if must else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

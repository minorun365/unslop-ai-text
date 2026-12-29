#!/usr/bin/env python3
"""直す前と後の文章を照合し、消えたり変わったりした数字・リンク・コードなどを出す。

  python3 compare.py 直す前.md 直した後.md [--diff]

見つかれば終了コード 1 を返す。--diff を付けると、言い回しの違いも [-消えた語-]{+増えた語+} の形で出す。

調べるもの: 数字と日付、リンク先と画像、インラインコード、コードブロック、front matter、
見出しの数、表の行と列、箇条書きの数、条件や強さを表す語（必ず、だけ、まで、午前、先着 など）、否定の数

人や場所の名前の変更、数字どうしの入れ替わり、文の意味の変化は見つけられない。--diff の出力を読んで確認する。
"""
import collections
import difflib
import pathlib
import re
import sys
import unicodedata

UNIT = '%|年|か月|ヶ月|月|日|時間|時|分|秒|週間|週|人|名|件|個|回|本|枚|冊|円|字|行|台|度|歳|倍|章|節|番|階|GB|MB|KB|px|cm|mm|km|kg|m|g|L'
NUMBER = re.compile(rf'\d+(?:[.,:/]\d+)*\s?(?:{UNIT})?')
KANJI_NUMBER = re.compile(r'[一二三四五六七八九十百千万]+(?:つ|人|件|個|回|本|枚|冊|円|日|月|年|割)')
STRENGTH = ['必ず', '必須', '任意', '原則', '禁止', 'だけ', 'のみ', 'まで', '以上', '以下', '未満', '以内', '以降',
            '午前', '午後', '先着', '毎日', '毎週', '毎月', '毎年', 'ただし', '例外', '除く', '除い', '場合', '初回', '最大', '最低', '少なくとも', 'おそらく', 'かもしれ', '可能性']
WEEKDAY = re.compile(r'[（(]([月火水木金土日])(?:[・、][月火水木金土日祝])*[）)]|([月火水木金土日])曜')
NEGATION = re.compile(r'ません|(?<!しれ)ない(?!し)|なかっ|(?<=[かさたならわがば])ず[、に]')
TOKEN = re.compile(r'[一-鿿々]+|[ぁ-ゟ]+|[ァ-ヿー]+|[A-Za-z0-9_]+|\s+|.', re.S)


def parts(text):
    """文章を、照合する項目ごとの一覧に分ける。"""
    front = (re.match(r'---\n.*?\n---\n', text, re.S) or [''])[0]
    rest = text[len(front):]
    # 字下げと空行の違いは無視し、中身だけを比べる
    blocks = ['\n'.join(l.strip() for l in m.group().split('\n')[1:-1] if l.strip())
              for m in re.finditer(r'^[ \t]*(`{3,}).*?^[ \t]*\1[ \t]*$', rest, re.S | re.M)]
    rest = re.sub(r'^[ \t]*(`{3,}).*?^[ \t]*\1[ \t]*$', '', rest, flags=re.S | re.M)
    links = re.findall(r'\]\(([^)\s]+)', rest) + re.findall(r'(?:src|srcset|href)="([^"]+)"', rest)
    links += re.findall(r'(?<![("])https?://[^\s）)」<>"]+', rest)
    codes = re.findall(r'`([^`\n]+)`', rest)
    plain = re.sub(r'\]\([^)]*\)|https?://\S+|<[^>]+>|`[^`\n]*`', ' ', rest)
    lines = rest.split('\n')
    rows = [l.strip() for l in lines if l.strip().startswith('|')]
    nums = unicodedata.normalize('NFKC', re.sub(r'^\s*\d+[.)] ', '', plain, flags=re.M))
    return {
        '数字と日付': [re.sub(r'\s', '', x) for x in NUMBER.findall(nums)] + KANJI_NUMBER.findall(nums),
        'リンク先と画像': links,
        'インラインコード': codes,
        'コードブロック': blocks,
        'front matter': [front] if front else [],
        '見出し': ['見出し' + str(len(m)) for m in re.findall(r'^(#{1,6}) ', rest, re.M)],
        '表の行': [f'{r.count("|") - 1}列の行' for r in rows],
        '箇条書き': ['項目' for l in lines if re.match(r'\s*(?:[-*+]|\d+[.)]) ', l)],
        '曜日': [(a or b) + '曜' for a, b in WEEKDAY.findall(plain)],
        '条件や強さの語': [w for w in STRENGTH for _ in range(re.sub('いただけ', '', plain).count(w))],
        '否定': ['否定' for _ in NEGATION.findall(plain)],
    }


def compare(before, after):
    a, b, out = parts(before), parts(after), []
    for name in a:
        ca, cb = collections.Counter(a[name]), collections.Counter(b[name])
        for label, diff in (('消えた', ca - cb), ('増えた', cb - ca)):
            if diff:
                shown = '、'.join((k.split('\n')[0][:60] or '（空）') + (f' ×{v}' if v > 1 else '') for k, v in diff.items())
                out.append(f'{name}: {label} {shown}')
    return out


def word_diff(before, after):
    """変わった行だけを、[-消えた語-]{+増えた語+} の印を付けて返す。"""
    x, y = TOKEN.findall(before), TOKEN.findall(after)
    lines, line, changed = [], '', False
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        pieces = [('', x[i1:i2])] if op == 'equal' else [('-', x[i1:i2]), ('+', y[j1:j2])]
        for mark, tokens in pieces:
            # 改行をまたぐ変更も、行ごとに印を付ける
            for k, part in enumerate(''.join(tokens).split('\n')):
                if k:
                    if changed:
                        lines.append(line)
                    line, changed = '', False
                if part and mark:
                    line += f'[-{part}-]' if mark == '-' else f'{{+{part}+}}'
                    changed = True
                else:
                    line += part
    if changed:
        lines.append(line)
    return '\n'.join(lines)


def main(argv):
    show = '--diff' in argv
    files = [a for a in argv if not a.startswith('-')]
    if len(files) != 2:
        print(__doc__)
        return 2
    before, after = (pathlib.Path(f).read_text(encoding='utf-8') for f in files)
    rows = compare(before, after)
    print('\n'.join(rows) if rows else '消えたり変わったりした項目はありません')
    print(f'文字数 {len(before)} → {len(after)}')
    if show:
        print('\n言い回しの違い\n' + (word_diff(before, after) or 'なし'))
    return 1 if rows else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

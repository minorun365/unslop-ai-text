import json
import pathlib
import re
import sys
import subprocess
import tempfile
import os
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/unslop-ai-text/scripts'
sys.path.insert(0, str(SCRIPTS))
import check_text  # noqa: E402
import compare  # noqa: E402
import second_model  # noqa: E402


def read(name):
    return (ROOT / 'examples' / name).read_text(encoding='utf-8')


class Patterns(unittest.TestCase):
    def test_examples(self):
        for p in json.loads((SCRIPTS / 'patterns.json').read_text(encoding='utf-8'))['patterns']:
            with self.subTest(p['name']):
                self.assertIn(p['level'], ('直す', '確認'))
                self.assertTrue(re.search(p['pattern'], p['hit']))
                self.assertFalse(re.search(p['pattern'], p['ok']))


class CheckText(unittest.TestCase):
    def rows(self, text, **kw):
        return check_text.check(text, check_text.load(), **kw)

    def test_garden(self):
        self.assertGreaterEqual(sum(r[1] == '直す' for r in self.rows(read('garden/broken.md'))), 10)
        self.assertEqual(self.rows(read('garden/fixed.md')), [])
        lost = compare.compare(read('garden/broken.md'), read('garden/fixed.md'))
        self.assertFalse([x for x in lost if x.startswith(('数字', 'リンク'))])

    def test_short(self):
        self.assertEqual(sum(r[1] == '直す' for r in self.rows(read('short/before.md'))), 6)
        self.assertFalse([r for r in self.rows(read('short/after.md')) if r[1] == '直す'])

    def test_skip(self):
        text = '```\n劇的に\n```\n`劇的に` は使わない。\n「劇的に」と書かない。\n劇的に <!-- unslop-ignore -->\n'
        self.assertEqual(self.rows(text), [])
        self.assertEqual(len(self.rows('「劇的に」と書かない。', quoted=True)), 1)
        self.assertEqual(self.rows('劇的に増えた。', allow=['劇的に']), [])
        self.assertEqual(len(self.rows('劇的に、一気に増えた。', allow=['劇的に'])), 1)

    def test_bold(self):
        self.assertTrue(check_text.broken_bold('これは**「苗」**です'))
        self.assertFalse(check_text.broken_bold('これは「**苗**」です'))

    def test_table_placeholders(self):
        plain = '| 鉢 | 収穫 |\n| --- | --- |\n| 1 | ― |\n| 2 | — |'
        self.assertEqual(self.rows(plain), [])
        self.assertEqual(self.rows(plain, profile='sns'), [])
        # 別のセルや表以外の文章のダッシュは残す。
        mixed = plain + '\n| 3 | 朝―葉が乾くからです。 |\n\n水やり―朝にします。'
        self.assertEqual([row[0] for row in self.rows(mixed) if 'ダッシュ' in row[2]], [5, 7])
        # 見た目がセル風でも、表の区切り行がなければ除外しない。
        self.assertTrue(self.rows('| 鉢 | ― |'))
        # 前後のパイプなし、エスケープ、コード内のパイプ。
        escaped = '鉢 | 収穫 | メモ\n--- | :---: | ---\n1\\|2 | ― | `a|b`'
        self.assertEqual(self.rows(escaped), [])
        self.assertTrue(self.rows('鉢 | 収穫\n--- | ---\n1 | ― でした'))

    def test_sns_profile(self):
        text = '・朝に水をやる。\nこの方法でよいでしょうか。\n劇的に増えた。'
        standard = self.rows(text)
        self.assertEqual(sum(r[1] == '直す' for r in standard), 3)
        sns = self.rows(text, profile='sns')
        self.assertEqual(sum(r[1] == '直す' for r in sns), 1)
        self.assertTrue(any('劇的に' in r[2] for r in sns))
        self.assertEqual(self.rows(text, profile='markdown'), standard)
        self.assertEqual(self.rows(text, profile='sns', ignore_rules=['exaggerated-adverb']),
                         [r for r in sns if r[1] != '直す'])

    def test_ignore_rule(self):
        text = '・朝に水をやる。\nこの方法でよいでしょうか。\n劇的に増えた。'
        ignored = self.rows(text, ignore_rules=['bullet-dot', 'question-without-mark'])
        self.assertEqual(sum(r[1] == '直す' for r in ignored), 1)
        self.assertTrue(any('劇的に' in r[2] for r in ignored))
        self.assertFalse([r for r in self.rows(text, ignore_rules=['bullet-dot', 'question-without-mark'], allow=['劇的に']) if r[1] == '直す'])
        self.assertTrue(self.rows('・朝に水をやる。', allow=['・']))  # 既存の語の除外はそのまま

    def test_cli(self):
        with tempfile.TemporaryDirectory() as home:
            path = pathlib.Path(home) / 'post.txt'
            path.write_text('・朝に水をやる。\nこの方法でよいでしょうか。', encoding='utf-8')
            env = dict(os.environ, HOME=home, USERPROFILE=home)
            def run(*args):
                return subprocess.run([sys.executable, str(SCRIPTS / 'check_text.py'), *args],
                                      env=env, capture_output=True, text=True)
            self.assertEqual(run(str(path)).returncode, 1)
            self.assertEqual(run(str(path), '--profile', 'sns').returncode, 0)
            self.assertEqual(run(str(path), '--ignore-rule', 'bullet-dot,question-without-mark').returncode, 0)
            result = run(str(path), '--ignore-rule', 'not-a-rule')
            self.assertEqual(result.returncode, 2)
            self.assertIn('not-a-rule', result.stderr)
            result = run('--list-rules')
            self.assertEqual(result.returncode, 0)
            self.assertIn('bullet-dot', result.stdout)
            self.assertIn('question-without-mark', result.stdout)

    def test_legacy_custom_pattern(self):
        # これまでの設定ファイルには ID がない。名前を固定の識別子として扱う。
        p = {'name': '自分用の検査', 'level': '直す', 'pattern': '水やり', 'fix': '確認する'}
        rid = check_text.rule_id(p)
        self.assertEqual(rid, 'custom:自分用の検査')
        patterns = [(rid, p['name'], p['level'], re.compile(p['pattern']), p['fix'])]
        self.assertIn(rid, check_text.rule_catalog(patterns))
        self.assertTrue(check_text.check('水やり', patterns))
        self.assertEqual(check_text.check('水やり', patterns, ignore_rules=[rid]), [])
        with self.assertRaises(ValueError):
            check_text.rule_catalog(patterns + patterns)


class Compare(unittest.TestCase):
    def test_same(self):
        self.assertEqual(compare.compare(read('readme/before.txt'), read('readme/final.txt')), [])

    def test_gemini(self):
        found = '\n'.join(compare.compare(read('readme/before.txt'), read('readme/gemini.txt')))
        self.assertIn('google.com/search', found)
        self.assertIn('インラインコード: 消えた', found)

    def test_small_changes(self):
        pairs = [('参加者は30名です。', '参加者は20名です。'), ('締め切りは1月15日までです。', '締め切りは1月15日です。'),
                 ('必ず水をやります。', '水をやります。'), ('11月14日（土）', '11月14日（日）'), ('午前9時', '午後9時'), ('肥料は足しません。', '肥料を足します。'),
                 ('| a | b |\n', '| a |\n'), ('苗を三本植えた。', '苗を二本植えた。')]
        for a, b in pairs:
            with self.subTest(a):
                self.assertTrue(compare.compare(a, b))
        self.assertEqual(compare.compare('苗を３本植えた。', '3本の苗を植えた。'.replace('の苗', '苗')), [])

        self.assertEqual(compare.compare('ご覧いただけます。', 'ご覧になれます。'), [])

    def test_diff(self):
        out = compare.word_diff('一つ目。\n\n二つ目。\n\n三つ目。\n\n残り。', '残り。')
        for w in ('一つ目', '二つ目', '三つ目'):
            self.assertIn(f'[-{w}', out.replace('一-][-つ', '一つ'))
        self.assertNotIn('残り', out)


class SecondModel(unittest.TestCase):
    def test_unwrap(self):
        inner = '# 題\n\n```bash\nls\n```\n\n終わり'
        self.assertEqual(second_model.body_of(f'書き直しました。\n\n```markdown\n{inner}\n```\n以上です。')[0], inner + '\n')
        self.assertEqual(second_model.body_of(inner), (inner + '\n', False))
        self.assertEqual(second_model.body_of(f'```Markdown\n{inner}\n```\n\n補足です。\n```\nx\n```')[0], inner + '\n')
        part = '長い本文が続きます。' * 10 + '\n\n```markdown\n# 例\n```\n\n終わり'
        self.assertEqual(second_model.body_of(part), (part + '\n', False))

    def test_fence(self):
        self.assertEqual(second_model.fence_for('本文だけの文章'), '```')
        for text, fence in (('# 題\n\n```bash\nls\n```\n\n終わり', '````'), ('- 手順\n  ```bash\n  ls\n  ```', '````'), ('````md\n```\nx\n```\n````', '`````')):
            with self.subTest(text):
                self.assertEqual(second_model.fence_for(text), fence)
                self.assertEqual(second_model.body_of(f'{fence}markdown\n{text}\n{fence}'), (text + '\n', True))


if __name__ == '__main__':
    unittest.main()

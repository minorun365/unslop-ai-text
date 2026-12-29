import json
import pathlib
import re
import sys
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

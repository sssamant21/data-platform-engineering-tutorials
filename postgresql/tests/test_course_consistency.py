"""Offline checks for the 100-chapter PostgreSQL review and course indexes."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CourseTests(unittest.TestCase):
    def test_section_evidence(self):
        for start in range(1, 101, 10):
            name = f'REVIEW-{start:03}-{start+9:03}.md'
            report = (ROOT / name).read_text(encoding='utf-8')
            chunks = re.split(r'^#+ .*?\]\(chapters/([^)]*)\).*$', report, flags=re.M)
            files = chunks[1::2]
            self.assertEqual(files, [p.name for p in sorted((ROOT / 'chapters').glob('*.md'))[start-1:start+9]])
            for file, table in zip(files, chunks[2::2]):
                with self.subTest(file=file):
                    chapter = (ROOT / 'chapters' / file).read_text(encoding='utf-8')
                    headings = re.findall(r'^## (.+)', chapter, re.M)
                    rows = re.findall(r'^\| (.*?) \|', table, re.M)
                    self.assertTrue(headings)
                    self.assertEqual(rows[1:], headings)
                    self.assertIn('https://www.postgresql.org/docs/18/', chapter)

    def test_index_order(self):
        for folder in ('chapters', 'labs'):
            paths = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / folder).glob('*.md'))]
            self.assertEqual([Path(p).name[:3] for p in paths], [f'{i:03}' for i in range(1, 101)])
            for name in ('README.md', 'MASTER-PLAN.md', 'PROGRESS.md', 'REFERENCE-REVIEW.md'):
                if folder == 'labs' and name in ('PROGRESS.md', 'REFERENCE-REVIEW.md'):
                    continue
                with self.subTest(folder=folder, index=name):
                    body = (ROOT / name).read_text(encoding='utf-8')
                    links = re.findall(rf'\]\(({folder}/\d{{3}}-[^)]+\.md)\)', body)
                    self.assertEqual(list(dict.fromkeys(links)), paths)

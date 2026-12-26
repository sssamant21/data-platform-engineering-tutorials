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

    def test_reference_sources_match_chapters(self):
        report = (ROOT / 'REFERENCE-REVIEW.md').read_text(encoding='utf-8')
        rows = re.findall(
            r'^\| \[(\d{3})\]\((chapters/[^)]+)\) \| [^|]+ \| '
            r'\[[^\]]+\]\((https://[^)]+)\) · `([^`]+)` \|$', report, re.M)
        self.assertEqual([n for n, *_ in rows], [f'{i:03}' for i in range(1, 101)])
        for number, path, url, term in rows:
            with self.subTest(chapter=number):
                self.assertTrue(Path(path).name.startswith(number + '-'))
                self.assertTrue(term.strip())
                body = (ROOT / path).read_text(encoding='utf-8')
                self.assertIn(url, re.findall(r'(?:\]\(|<)(https://[^\s>)]+)', body))

    def test_tracker_evidence_batches(self):
        body = (ROOT / 'PROGRESS.md').read_text(encoding='utf-8')
        rows = [line.split('|')[1:-1] for line in body.splitlines()
                if re.match(r'^\| \[\d{3}\]', line)]
        self.assertEqual(len(rows), 100)
        for index, row in enumerate(rows, 1):
            with self.subTest(chapter=index):
                self.assertEqual(len(row), 5)
                self.assertTrue(row[0].strip().startswith(f'[{index:03}](chapters/{index:03}-'))
                first = 10 * ((index - 1) // 10) + 1
                self.assertIn(f'(REVIEW-{first:03}-{first+9:03}.md)', row[2])
                self.assertTrue(row[3].strip(), 'Missing lab execution status')

    def test_isolated_execution_coverage(self):
        """Check the execution sections separately from the older source-review tables."""
        for first in range(1, 101, 10):
            path = ROOT / f'REVIEW-{first:03}-{first+9:03}.md'
            with self.subTest(report=path.name):
                report = path.read_text(encoding='utf-8')
                section = re.search(
                    r'^## Isolated lab execution[^\n]*\n(.*?)(?=^## |\Z)', report, re.M | re.S)
                self.assertIsNotNone(section)
                # Batch authors used table rows, headings and bold list labels.
                labels = re.findall(
                    r'^(?:\| |### (?:Chapter )?|(?:- )?\*\*)(\d{3})(?=[. *])',
                    section.group(1), re.M)
                self.assertEqual(set(labels), {f'{n:03}' for n in range(first, first+10)})

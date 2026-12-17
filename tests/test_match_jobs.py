import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin' / 'skills' / 'match-stem-jobs' / 'scripts'))
import match_jobs  # noqa: E402


class MatchJobsTest(unittest.TestCase):
    def test_title_match_is_kept_despite_many_listed_skills(self):
        job = {'id': '1', 'title': 'Chemist', 'url': 'u', 'province': 'AB', 'city': 'Edmonton',
               'description': 'XRD and HPLC', 'fields': ['chemistry-materials'],
               'skills': ['XRD', 'HPLC / UPLC', 'GMP / GLP', 'LIMS', 'ISO 17025', 'SOPs', 'Python', 'Excel']}
        with tempfile.TemporaryDirectory() as tmp:
            jobs = Path(tmp) / 'jobs.json'
            jobs.write_text(json.dumps({'updated': 'x', 'jobs': [job]}), encoding='utf-8')
            out = io.StringIO()
            with redirect_stdout(out):
                match_jobs.main(['--json', '--roles', 'chemist', '--skills', 'XRD',
                                 '--jobs-file', str(jobs), '--skills-file', str(ROOT / 'config' / 'skills.toml')])
        result = json.loads(out.getvalue())
        self.assertEqual(len(result['matches']), 1)
        self.assertIn('XRD', result['resume_skills'])


if __name__ == '__main__':
    unittest.main()

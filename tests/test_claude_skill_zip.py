import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_claude_skill as b  # noqa: E402


class ClaudeSkillZipTest(unittest.TestCase):
    def test_zip_matches_skill_folder(self):
        with zipfile.ZipFile(b.OUT) as z:
            names = sorted(z.namelist())
            expected = sorted('match-stem-jobs/' + p.relative_to(b.SKILL).as_posix() for p in b.skill_files())
            self.assertEqual(names, expected, 'Run python tools/build_claude_skill.py')
            for p in b.skill_files():
                self.assertEqual(z.read('match-stem-jobs/' + p.relative_to(b.SKILL).as_posix()), p.read_bytes(),
                                 f'{p.name} changed; run python tools/build_claude_skill.py')


if __name__ == '__main__':
    unittest.main()

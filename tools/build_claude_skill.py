"""Package the match-stem-jobs skill as a ZIP for upload to the Claude app.

Run from the repo root after changing anything in plugin/skills/match-stem-jobs:
    python tools/build_claude_skill.py
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'plugin' / 'skills' / 'match-stem-jobs'
OUT = ROOT / 'claude-app' / 'match-stem-jobs.zip'


def skill_files() -> list[Path]:
    return sorted(p for p in SKILL.rglob('*') if p.is_file() and '__pycache__' not in p.parts)


def build() -> Path:
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in skill_files():
            # The Claude app wants the skill folder at the top of the ZIP, not SKILL.md on its own.
            info = zipfile.ZipInfo(str(Path(SKILL.name) / path.relative_to(SKILL)).replace('\\', '/'),
                                   date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes())
    return OUT


if __name__ == '__main__':
    print(f'Wrote {build().relative_to(ROOT)}')

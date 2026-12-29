"""Link ten-chapter review batches without assigning individual lab credit."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BATCHES = (
    "foundations", "workspace", "storage", "quorum", "delivery", "observability",
    "admin", "recovery", "streams", "automation", "cloud", "capstone",
)


def batch_guide(chapter):
    if not 1 <= chapter <= 120:
        raise ValueError(chapter)
    first = (chapter - 1) // 10 * 10 + 1
    guide = ROOT / BATCHES[(chapter - 1) // 10] / "README.md"
    if f"{first:03}–{first + 9:03}" not in guide.read_text(encoding="utf-8").splitlines()[0]:
        raise ValueError(f"Unexpected evidence range in {guide}")
    return guide.relative_to(ROOT.parent.parent).as_posix()

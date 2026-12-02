"""The reference project must stay untouched.

`usaciv` (Karpathy's US strategy map) lives next to this repo and is used as a
design reference only. Every change in kenyaciv happens in its own directory;
this test fails the moment somebody edits the reference clone.
"""

import hashlib
import subprocess
import unittest
from pathlib import Path

FIXTURE = Path(__file__).with_name("fixtures") / "usaciv_tree_baseline.sha256"
USACIV = Path(__file__).resolve().parents[2] / "usaciv"


def tree_digest(root: Path) -> str:
    entries = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root)
        if rel.parts[0] == ".git" or rel.name == ".DS_Store":
            continue
        entries.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{rel.as_posix()}")
    return hashlib.sha256("\n".join(entries).encode()).hexdigest()


class TestReferenceUntouched(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A clean copy of this repo may be made without its sibling reference
        # clone. The integrity checks run wherever ../usaciv actually exists.
        if not USACIV.is_dir():
            raise unittest.SkipTest(f"reference clone not present at {USACIV}")

    def test_usaciv_reference_exists(self):
        self.assertTrue(USACIV.is_dir(), f"reference clone missing at {USACIV}")

    def test_usaciv_tree_is_byte_identical_to_the_baseline(self):
        expected = FIXTURE.read_text().split()[0]
        self.assertEqual(tree_digest(USACIV), expected, "the usaciv reference clone was modified")

    def test_no_commits_in_the_parent_repository(self):
        """The parent 'Doing' repo must stay free of kenyaciv commits."""
        parent = USACIV.parent.parent.parent  # .../Projects/Agents_Workflows -> Doing
        if not (parent / ".git").exists():
            self.skipTest(f"{parent} is not a git repository")
        log = subprocess.run(
            ["git", "-C", str(parent), "log", "--oneline"], capture_output=True, text=True
        )
        if log.returncode != 0:
            self.skipTest("parent repository has no commits yet")
        self.assertNotIn("kenyaciv", log.stdout.lower(), "a kenyaciv commit leaked into the parent repo")


if __name__ == "__main__":
    unittest.main()

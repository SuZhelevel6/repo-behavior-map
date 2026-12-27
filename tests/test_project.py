"""Project operations use temporary homes and disposable repos, never the actual install."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "repo-behavior-map"


class ProjectOperations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="项目 链接 ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "test home"
        self.repo = self.base / "repo"
        self.src = self.repo / "skills" / NAME
        self.dest = self.home / "skills" / NAME
        self.dest.parent.mkdir(parents=True)
        shutil.copytree(ROOT / "tools", self.repo / "tools")
        (self.src / "scripts").mkdir(parents=True)
        (self.src / "SKILL.md").write_text("first version")
        (self.src / "scripts/rbm.py").write_text("print('ok')\n")
        (self.src / "scripts/model.py").write_text("VERSION = '1.2.3'\n")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(CODEX_HOME=str(self.home), GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Local test",
                        GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_NAME="Local test",
                        GIT_COMMITTER_EMAIL="test@example.invalid")

    def invoke(self, *args, code=0):
        p = subprocess.run(args, cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout

    def install(self, *args, code=0):
        return self.invoke(sys.executable, "-B", "tools/install.py", *args, code=code)

    def release(self, *args, code=0):
        return self.invoke(sys.executable, "-B", "tools/release.py", *args, code=code)

    def test_live_edits_and_idempotence(self):
        self.install("--check", code=2)
        self.install()
        self.install()
        self.install("--check")
        self.assertTrue(self.dest.is_symlink())
        self.assertTrue(self.src.samefile(self.dest))
        (self.src / "SKILL.md").write_text("new version")
        self.assertEqual((self.dest / "SKILL.md").read_text(), "new version")
        self.install("--unlink")
        self.assertFalse(os.path.lexists(self.dest))
        self.assertEqual((self.src / "SKILL.md").read_text(), "new version")

    def test_matching_install_backup(self):
        shutil.copytree(self.src, self.dest)
        self.install(code=2)
        self.assertFalse(self.dest.is_symlink())
        self.install("--adopt")
        self.assertTrue(self.dest.is_symlink())
        backups = list((self.home / "skill-backups").glob("*/repo-behavior-map"))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / "SKILL.md").read_text(), "first version")

    def test_changed_install_never_overwritten(self):
        shutil.copytree(self.src, self.dest)
        (self.dest / "SKILL.md").write_text("personal edit")
        self.install("--adopt", code=2)
        self.install("--unlink", code=2)
        self.assertEqual((self.dest / "SKILL.md").read_text(), "personal edit")
        self.assertEqual((self.src / "SKILL.md").read_text(), "first version")

    def test_hidden_edits_and_foreign_links_preserved(self):
        shutil.copytree(self.src, self.dest)
        (self.dest / ".custom").write_text("mine")
        self.install("--adopt", code=2)
        self.assertTrue((self.dest / ".custom").exists())
        self.dest.rename(self.base / "original")
        self.dest.symlink_to(self.base / "original", target_is_directory=True)
        self.install("--repair", code=2)
        self.install("--adopt", code=2)
        self.install("--unlink", code=2)
        self.assertEqual((self.dest / ".custom").read_text(), "mine")

    def test_repair_only_dangling(self):
        self.dest.symlink_to(self.base / "old location", target_is_directory=True)
        self.install(code=2)
        self.assertFalse(self.dest.exists())
        self.install("--repair")
        self.install("--check")

    def test_backup_cannot_be_in_skills(self):
        shutil.copytree(self.src, self.dest)
        self.install("--adopt", "--backup-dir", self.dest.parent / "unsafe", code=2)
        self.assertFalse(self.dest.is_symlink())
        self.assertTrue(self.dest.samefile(self.dest.resolve()))

    def init_release(self):
        self.invoke("git", "init", "-q")
        (self.repo / "extra.txt").write_text("not for the Skill")
        self.invoke("git", "add", "skills", "extra.txt")
        self.invoke("git", "commit", "-q", "-m", "release fixture")
        self.invoke("git", "tag", "-a", "v1.2.3", "-m", "fixture tag")

    def test_reproducible_package_from_tag(self):
        self.init_release()
        self.release()
        artifact = self.repo / "dist" / (NAME + "-v1.2.3.zip")
        first = artifact.read_bytes()
        with zipfile.ZipFile(artifact) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {NAME + "/" + k for k in
                             ("SKILL.md", "scripts/model.py", "scripts/rbm.py")})
        self.release()
        self.assertEqual(first, artifact.read_bytes())
        (self.src / "SKILL.md").write_text("uncommitted version")
        self.release(code=2)
        self.release("--tag", "v1.2.3")
        self.assertEqual(artifact.read_bytes(), first)

    def test_existing_archive_and_version_guard(self):
        self.init_release()
        self.invoke("git", "tag", "v1.2.4")
        self.release("--tag", "v1.2.4", code=2)
        self.release("--tag", "../main", code=2)
        self.release("--out", str(self.src), code=2)
        self.release()
        artifact = self.repo / "dist" / (NAME + "-v1.2.3.zip")
        artifact.write_bytes(b"user file")
        self.release(code=2)
        self.assertEqual(artifact.read_bytes(), b"user file")


if __name__ == "__main__":
    unittest.main(verbosity=2)

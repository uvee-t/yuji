import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EnvBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "project with spaces"
        self.project.mkdir()
        for name in ("docker-build.sh", ".env.example"):
            shutil.copyfile(ROOT / name, self.project / name)
        self.env = self.project / ".env"
        self.template = self.project / ".env.example"

    def run_helper(self, *args, env=None):
        return subprocess.run(["sh", str(self.project / "docker-build.sh"), *args],
                              cwd=self.temp.name, env=env, capture_output=True, text=True)

    def test_init_creates_exact_private_copy(self):
        result = self.run_helper("--init-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.env.read_bytes(), self.template.read_bytes())
        self.assertEqual(stat.S_IMODE(self.env.stat().st_mode), 0o600)

    def test_existing_credentials_are_unchanged(self):
        self.env.write_bytes(b"GROQ_API_KEY=local-test-secret\n")
        result = self.run_helper("--init-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.env.read_bytes(), b"GROQ_API_KEY=local-test-secret\n")

    def test_missing_template_fails_without_creating_env(self):
        self.template.unlink()
        result = self.run_helper("--init-only")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.env.exists())

    def test_build_and_up_forward_to_compose_after_initialization(self):
        bin_dir = Path(self.temp.name) / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text('#!/bin/sh\nset -eu\ntest -f .env\nprintf "%s\\n" "$@"\n')
        docker.chmod(0o755)
        env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"])
        for args, expected in [((), "compose\nbuild\n"),
                               (("up", "-d", "--build"), "compose\nup\n-d\n--build\n")]:
            result = self.run_helper(*args, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.endswith(expected), result.stdout)


if __name__ == "__main__":
    unittest.main()

"""launcher/update.sh: automatic updates, against a stand-in GitHub and systemd."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[2] / "launcher"

# Remembers "enabled" in a file; everything else just succeeds.
SYSTEMCTL = """#!/bin/sh
echo "$*" >> "$HOME/systemctl.log"
case "$*" in
    *is-enabled*|*is-active*) [ -e "$HOME/timer-on" ] ;;
    *disable*) rm -f "$HOME/timer-on" ;;
    *enable*) touch "$HOME/timer-on" ;;
esac
"""


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        home, stubs = self.tmp / "home", self.tmp / "bin"
        home.mkdir()
        stubs.mkdir()
        for name, text in (("systemctl", SYSTEMCTL), ("notify-send", "#!/bin/sh\n")):
            (stubs / name).write_text(text)
            (stubs / name).chmod(0o755)
        self.env = {
            "HOME": str(home), "PATH": f"{stubs}:/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        self.service = home / ".config/systemd/user/kite-chart-update.service"
        self.calls = home / "systemctl.log"
        self.github = self.tmp / "github"
        (self.github / "launcher").mkdir(parents=True)
        shutil.copy(LAUNCHER / "update.sh", self.github / "launcher")
        (self.github / ".gitignore").write_text("data/\n")
        (self.github / "app.txt").write_text("old\n")
        self.git(self.github, "init", "-q", "-b", "main")
        self.commit()
        self.app = self.tmp / "app"
        self.git(self.tmp, "clone", "-q", str(self.github), str(self.app))

    def git(self, where, *args):
        subprocess.run(["git", *args], cwd=where, env=self.env, check=True, timeout=30)

    def commit(self):
        self.git(self.github, "add", "-A")
        self.git(self.github, "commit", "-q", "-m", "change")

    def publish(self):
        (self.github / "app.txt").write_text("new\n")
        self.commit()

    def update(self, *args, app=None):
        script = (app or self.app) / "launcher/update.sh"
        return subprocess.run(["bash", str(script), *args], env=self.env, timeout=30,
                              capture_output=True, text=True, check=False)

    def test_opening_the_app_turns_it_on_once(self):
        self.assertEqual(self.update("--auto").returncode, 0)
        self.assertIn(str(self.app / "launcher/update.sh"), self.service.read_text())
        self.calls.unlink()
        self.update("--auto")
        self.assertNotIn("restart", self.calls.read_text())

    def test_a_moved_folder_is_followed(self):
        self.update("--auto")
        moved = self.tmp / "new place"
        os.rename(self.app, moved)
        self.update("--auto", app=moved)
        self.assertIn(f'"{moved}/launcher/update.sh"', self.service.read_text())
        self.publish()
        self.update(app=moved)
        self.assertEqual((moved / "app.txt").read_text(), "new\n")

    def test_off_stays_off_until_turned_on(self):
        self.update("--auto")
        self.update("--off")
        self.update("--auto")
        self.assertFalse(self.service.exists())
        self.update("--on")
        self.assertTrue(self.service.exists())

    def test_a_zip_download_is_left_alone(self):
        shutil.rmtree(self.app / ".git")
        self.assertEqual(self.update("--auto").returncode, 0)
        self.assertFalse(self.service.exists())

    def test_permissions_changed_by_a_usb_stick_dont_stop_updates(self):
        (self.app / "app.txt").chmod(0o755)
        self.publish()
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.app / "app.txt").read_text(), "new\n")

    def test_a_changed_file_is_never_overwritten(self):
        (self.app / "app.txt").write_text("mine\n")
        self.publish()
        self.assertEqual(self.update().returncode, 1)
        self.assertEqual((self.app / "app.txt").read_text(), "mine\n")


if __name__ == "__main__":
    unittest.main()

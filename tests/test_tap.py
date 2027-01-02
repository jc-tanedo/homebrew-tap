import hashlib
import importlib.util
import json
import os
import pty
import select
import signal
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "cmd" / "brew-strata-uninstall"
UPDATE_PATH = ROOT / "scripts" / "update.py"
FIXTURE_FORMULA = '''class Strata < Formula
  homepage "https://github.com/Niko1221/Strata"
  url "https://github.com/Niko1221/Strata/releases/download/v0.2.46/strata-control-0.1.98-macos-arm64.tar.gz"
  version "0.2.46"
  sha256 "aa9f73125393211ec92d47bcfa2674061e8ffe5555bc99d72d2f08aec8054982"
  revision 2
end
'''
SPEC = importlib.util.spec_from_file_location("strata_update", UPDATE_PATH)
updater = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(updater)


class TapTests(unittest.TestCase):
    def test_release_metadata_uses_token_only_for_github_api(self):
        response = MagicMock()
        response.read.return_value = b"ok"
        with patch.object(updater.urllib.request, "urlopen", return_value=response) as urlopen:
            with patch.dict(os.environ, {"GH_TOKEN": "test-token"}):
                updater.fetch(updater.RELEASE_API)
                api_request = urlopen.call_args.args[0]
                self.assertEqual(api_request.unredirected_hdrs.get("Authorization"), "Bearer test-token")

                updater.fetch("https://github.com/Niko1221/Strata/releases/download/v0.2.47/file.tar.gz")
                asset_request = urlopen.call_args.args[0]
                self.assertNotIn("Authorization", asset_request.unredirected_hdrs)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp.name).resolve()
        self.home = self.tmp_root / "home"
        self.home.mkdir()
        self.bin = Path(self.tmp.name) / "bin"
        self.bin.mkdir()
        self.calls = Path(self.tmp.name) / "brew-calls"
        self.brew = self.bin / "brew"
        self.brew.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$BREW_CALLS\"\n"
            "if [ \"${1:-}\" = list ]; then\n"
            "  [ \"${BREW_ABSENT:-0}\" = 1 ] || printf '%s\\n' jc-tanedo/tap/strata\n"
            "fi\n"
            "[ \"${BREW_FAIL:-0}\" = 0 ]\n"
        )
        self.brew.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:/usr/bin:/bin", BREW_CALLS=str(self.calls))
        self.base = self.home / ".local" / "share" / "jc-tanedo-strata"
        self.models = self.base / "data" / "models"
        self.models.mkdir(parents=True)
        (self.models / "model.gguf").write_bytes(b"model")
        self.legacy_models = self.base / "Strata-data" / "models"
        self.legacy_models.mkdir(parents=True)
        (self.legacy_models / "legacy.gguf").write_bytes(b"legacy-model")
        self.legacy_unrelated = self.base / "Strata-data" / "notes.txt"
        self.legacy_unrelated.write_text("preserve")
        self.install = self.base / "install"
        self.install.mkdir(parents=True)
        (self.install / "keep.json").write_text("settings")
        self.strata_config = self.base / "config" / "strata"
        self.strata_config.mkdir(parents=True)
        (self.strata_config / "settings.json").write_text("settings")
        self.config_note = self.base / "config" / "unrelated-note"
        self.config_note.write_text("preserve")
        self.cached_model = self.base / "cache" / "custom-models" / "model.gguf"
        self.cached_model.parent.mkdir(parents=True)
        self.cached_model.write_bytes(b"custom")
        self.other = self.base / "user-notes"
        self.other.write_text("preserve")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cleanup(self, *args, input_text="", extra_env=None):
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        return subprocess.run([str(COMMAND), *args], input=input_text, text=True, capture_output=True, env=env)

    def test_dry_run_uninstalls_formula_but_preserves_all_files(self):
        result = self.run_cleanup("--dry-run", "--purge")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.models.joinpath("model.gguf").exists())
        self.assertTrue(self.install.joinpath("keep.json").exists())
        self.assertTrue(self.other.exists())
        self.assertIn("would remove", result.stdout.lower())
        self.assertIn(str(self.install), result.stdout)
        self.assertIn(str(self.models), result.stdout)
        self.assertIn(str(self.legacy_models), result.stdout)
        self.assertFalse(self.calls.exists())

    def test_dry_run_without_flags_lists_both_model_stores(self):
        result = self.run_cleanup("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.models), result.stdout)
        self.assertIn(str(self.legacy_models), result.stdout)
        self.assertFalse(self.calls.exists())

    def test_keep_models_removes_managed_app_data_only(self):
        result = self.run_cleanup("--keep-models")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.install.exists())
        self.assertFalse(self.strata_config.exists())
        self.assertTrue(self.config_note.exists())
        self.assertTrue(self.models.joinpath("model.gguf").exists())
        self.assertTrue(self.legacy_models.joinpath("legacy.gguf").exists())
        self.assertTrue(self.cached_model.exists())
        self.assertTrue(self.other.exists())

    def test_purge_removes_models_but_preserves_unknown_siblings(self):
        result = self.run_cleanup("--purge")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.install.exists())
        self.assertFalse(self.models.exists())
        self.assertFalse(self.legacy_models.exists())
        self.assertTrue(self.legacy_unrelated.exists())
        self.assertFalse((self.base / "components").exists())
        self.assertTrue(self.config_note.exists())
        self.assertTrue(self.cached_model.exists())
        self.assertTrue(self.other.exists())

    def test_uninstall_failure_never_deletes_data(self):
        result = self.run_cleanup("--purge", extra_env={"BREW_FAIL": "1"})
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.models.joinpath("model.gguf").exists())

    def test_symlinked_managed_target_is_not_followed_or_removed(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        marker = outside / "keep"
        marker.write_text("preserve")
        (self.base / "components").symlink_to(outside, target_is_directory=True)
        result = self.run_cleanup("--purge")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(marker.exists())
        self.assertTrue((self.base / "components").is_symlink())

    def test_cleanup_refuses_symlinked_home_ancestor(self):
        real_parent = self.tmp_root / "real-parent"
        real_parent.mkdir()
        linked_parent = self.tmp_root / "linked-parent"
        linked_parent.symlink_to(real_parent, target_is_directory=True)
        linked_home = linked_parent / "home"
        linked_home.mkdir()
        env = dict(self.env, HOME=str(linked_home))
        target = real_parent / "home" / ".local" / "share" / "jc-tanedo-strata"
        (target / "data" / "models").mkdir(parents=True)
        marker = target / "data" / "models" / "keep.gguf"
        marker.write_bytes(b"preserve")
        result = subprocess.run([str(COMMAND), "--purge"], text=True, capture_output=True, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(marker.exists())

    def test_cleanup_can_run_after_formula_is_already_uninstalled(self):
        result = self.run_cleanup("--purge", extra_env={"BREW_ABSENT": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already uninstalled", result.stdout)
        self.assertNotIn("uninstall --formula", self.calls.read_text())
        self.assertFalse(self.models.exists())
        self.assertFalse(self.legacy_models.exists())
        self.assertTrue(self.legacy_unrelated.exists())

    def test_keep_models_ignores_symlinked_model_parent(self):
        outside = self.tmp_root / "external-models"
        legacy_root = self.base / "Strata-data"
        legacy_root.rename(outside)
        marker = outside / "models" / "legacy.gguf"
        legacy_root.symlink_to(outside, target_is_directory=True)
        result = self.run_cleanup("--keep-models")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(marker.exists())

    def test_purge_refuses_symlinked_legacy_model_parent(self):
        outside = self.tmp_root / "external-models"
        legacy_root = self.base / "Strata-data"
        legacy_root.rename(outside)
        marker = outside / "models" / "legacy.gguf"
        legacy_root.symlink_to(outside, target_is_directory=True)
        result = self.run_cleanup("--purge")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(marker.exists())
        self.assertTrue(self.install.exists())
        self.assertFalse(self.calls.exists())

    def test_unknown_or_conflicting_args_fail_before_uninstall(self):
        for args in (("--wat",), ("--purge", "--keep-models")):
            with self.subTest(args=args):
                result = self.run_cleanup(*args)
                self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_updater_builds_formula_from_verified_release_assets(self):
        payload = b"signed upstream bytes"
        digest = hashlib.sha256(payload).hexdigest()
        release = {"tag_name": "v0.2.47", "assets": [{
            "name": "strata-control-0.1.99-macos-arm64.tar.gz",
            "browser_download_url": "https://github.com/Niko1221/Strata/releases/download/v0.2.47/strata-control-0.1.99-macos-arm64.tar.gz",
            "digest": f"sha256:{digest}",
        }]}
        old = FIXTURE_FORMULA
        rendered = updater.render_formula(old, release, lambda _url: payload)
        self.assertIn('version "0.2.47"', rendered)
        self.assertIn('strata-control-0.1.99-macos-arm64.tar.gz', rendered)
        self.assertIn(digest, rendered)
        self.assertNotIn("revision", rendered)

    def test_updater_rejects_bad_hash_missing_asset_and_downgrade(self):
        old = FIXTURE_FORMULA
        asset = {"name": "strata-control-0.1.99-macos-arm64.tar.gz", "browser_download_url": "https://github.com/Niko1221/Strata/releases/download/v0.2.47/strata-control-0.1.99-macos-arm64.tar.gz", "digest": "sha256:" + "0" * 64}
        release = {"tag_name": "v0.2.47", "assets": [asset]}
        with self.assertRaises(ValueError):
            updater.render_formula(old, release, lambda _url: b"not the published bytes")
        with self.assertRaises(ValueError):
            updater.render_formula(old, {"tag_name": "v0.2.47", "assets": []}, lambda _url: b"")
        with self.assertRaises(ValueError):
            updater.render_formula(old, {"tag_name": "v0.2.45", "assets": [asset]}, lambda _url: b"")
        with self.assertRaises(ValueError):
            updater.render_formula(old, {"tag_name": "v0.2.47", "assets": [asset, asset]}, lambda _url: b"")
        with self.assertRaises(ValueError):
            updater.render_formula(old + '  version "0.2.46"\\n', release, lambda _url: b"")
        with self.assertRaises(ValueError):
            updater.render_formula(old, {"tag_name": "v0.2.47", "prerelease": True, "assets": [asset]}, lambda _url: b"")

    def test_same_release_is_idempotent_only_when_asset_metadata_matches(self):
        old = FIXTURE_FORMULA
        asset = {
            "name": "strata-control-0.1.98-macos-arm64.tar.gz",
            "browser_download_url": "https://github.com/Niko1221/Strata/releases/download/v0.2.46/strata-control-0.1.98-macos-arm64.tar.gz",
            "digest": "sha256:aa9f73125393211ec92d47bcfa2674061e8ffe5555bc99d72d2f08aec8054982",
        }
        current = updater.render_formula(old, {"tag_name": "v0.2.46", "assets": [asset]}, lambda _url: self.fail("must not download"))
        self.assertEqual(old, current)
        asset["digest"] = None
        with self.assertRaises(ValueError):
            updater.render_formula(old, {"tag_name": "v0.2.46", "assets": [asset]}, lambda _url: b"")

    def test_uninstaller_defaults_to_preserving_data_without_a_tty(self):
        result = self.run_cleanup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.models.joinpath("model.gguf").exists())
        self.assertTrue(self.install.joinpath("keep.json").exists())
        self.assertTrue(self.legacy_models.joinpath("legacy.gguf").exists())
        self.assertIn("No interactive terminal", result.stdout)

    def test_interactive_answers_control_each_cleanup_group(self):
        pid, master = pty.fork()
        if pid == 0:
            os.execve(str(COMMAND), [str(COMMAND)], self.env)

        output = bytearray()
        status = None

        def read_until(needle):
            deadline = time.monotonic() + 5
            while needle not in output:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([master], [], [], remaining)[0]:
                    self.fail(f"Timed out waiting for prompt {needle!r}: {bytes(output)!r}")
                output.extend(os.read(master, 4096))

        try:
            read_until(b"Remove tap-managed settings/runtime data")
            os.write(master, b"y\n")
            read_until(b"Remove downloaded models")
            os.write(master, b"n\n")
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                waited, child_status = os.waitpid(pid, os.WNOHANG)
                if waited:
                    status = child_status
                    break
                if select.select([master], [], [], 0.1)[0]:
                    try:
                        output.extend(os.read(master, 4096))
                    except OSError:
                        pass
            else:
                self.fail("Interactive cleanup process did not exit")
            self.assertEqual(os.waitstatus_to_exitcode(status), 0, bytes(output).decode(errors="replace"))
            self.assertFalse(self.install.exists())
            self.assertTrue(self.models.joinpath("model.gguf").exists())
            self.assertTrue(self.legacy_models.joinpath("legacy.gguf").exists())
        finally:
            if status is None:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    os.waitpid(pid, 0)
                except ChildProcessError:
                    pass
            os.close(master)

    def test_cleanup_refuses_symlinked_data_parent(self):
        external = Path(self.tmp.name) / "linked-data"
        external.mkdir()
        marker = external / "keep"
        marker.write_text("preserve")
        self.models.joinpath("model.gguf").unlink()
        self.models.rmdir()
        (self.base / "data").rmdir()
        (self.base / "data").symlink_to(external, target_is_directory=True)
        result = self.run_cleanup("--purge")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(marker.exists())

    def test_custom_model_directory_is_not_touched(self):
        custom = Path(self.tmp.name) / "custom-models"
        custom.mkdir()
        marker = custom / "model.gguf"
        marker.write_bytes(b"custom")
        self.env["STRATA_DATA_DIR"] = str(custom)
        result = self.run_cleanup("--purge")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(marker.exists())

    def test_formula_declares_minimum_macos_as_symbol(self):
        formula = (ROOT / "Formula" / "strata.rb").read_text()
        constraints = [line.strip() for line in formula.splitlines() if line.strip().startswith("depends_on macos:")]
        self.assertEqual(constraints, ["depends_on macos: :sequoia"])

    def test_post_install_and_upgrade_guidance(self):
        formula = (ROOT / "Formula" / "strata.rb").read_text()
        readme = (ROOT / "README.md").read_text()
        self.assertNotRegex(formula, r"(?m)^[ \t]+def post_install\b")
        self.assertIn("post_install_steps do", formula)
        self.assertIn('run "/usr/bin/tar"', formula)
        self.assertNotIn("brew test strata", readme)
        self.assertIn("brew developer off", readme)

    def test_formula_post_install_caveat_documents_cleanup(self):
        formula = (ROOT / "Formula" / "strata.rb").read_text()
        for command in ("brew strata-uninstall", "--dry-run", "--keep-models", "--purge"):
            self.assertIn(command, formula)


if __name__ == "__main__":
    unittest.main()

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WorkflowTests(unittest.TestCase):
    def test_smoke_test_uses_current_apple_silicon_runner(self):
        workflow = (ROOT / ".github/workflows/test.yml").read_text()
        self.assertIn("runs-on: macos-26", workflow)
        self.assertIn("runs-on: ubuntu-latest", workflow)
        self.assertIn("run: bash scripts/smoke.sh", workflow)
        self.assertIn("test_sha:", workflow)
        self.assertEqual(workflow.count("ref: ${{ inputs.test_sha || github.sha }}"), 2)

    def test_verified_updates_publish_on_ubuntu_then_dispatch_smoke(self):
        workflow = (ROOT / ".github/workflows/update.yml").read_text()
        self.assertIn("runs-on: ubuntu-latest", workflow)
        self.assertNotIn("runs-on: macos-", workflow)
        self.assertIn("python3 -B scripts/update.py", workflow)
        self.assertIn("git diff --check", workflow)
        self.assertIn("contents: write", workflow)
        self.assertIn("actions: write", workflow)
        self.assertIn("gh workflow run test.yml --ref main", workflow)
        self.assertIn("steps.diff.outputs.changed == 'true'", workflow)
        update_job = workflow.split("  update:\n", 1)[1]
        self.assertIn("if: github.ref == 'refs/heads/main'", update_job)
        publish_step = workflow.split("      - name: Commit, publish and dispatch macOS smoke test\n", 1)[1]
        self.assertIn("if: steps.diff.outputs.changed == 'true'", publish_step)
        self.assertLess(publish_step.index("git push origin HEAD:main"), publish_step.index("gh workflow run test.yml --ref main"))
        self.assertIn("published_sha=$(git rev-parse HEAD)", publish_step)
        self.assertIn('-f test_sha="$published_sha"', publish_step)


if __name__ == "__main__":
    unittest.main()

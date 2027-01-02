# Homebrew Tap

Reusable Homebrew tap for Strata and future tools, maintained by [jc-tanedo](https://github.com/jc-tanedo).

## Strata on Apple Silicon

```sh
brew tap jc-tanedo/tap
brew install strata
strata launch
```

The formula installs Strata's standalone macOS ARM64 CLI; Strata fetches the matching Metal engine and model separately when launched. The CLI defaults its own data to `~/.local/share/jc-tanedo-strata`, keeping this tap's uninstall cleanup separate from other Strata installations. `STRATA_DATA_DIR`, `STRATA_INSTALL_DIR`, `STRATA_COMPONENTS_DIR` and XDG path variables can still override the defaults. Explicit/custom model locations are not removed by the cleanup command.

### Updates

GitHub Actions checks the official Strata releases daily on Ubuntu. It runs the updater/safety tests, verifies the release asset against GitHub's SHA-256 digest and checks formula syntax before publishing an update. After a changed formula is pushed, it separately dispatches the Apple Silicon smoke test on `macos-26`; the update does not wait for hosted Mac capacity. To update locally:

```sh
brew update
brew upgrade strata
```

The upgrade restores Strata's signed bundled Python runtime after Homebrew repairs binary linkage. Apple Silicon install/NumPy verification runs separately on `macos-26` after each formula update. If the smoke-test dispatch needs a retry, target the exact published commit:

```sh
git fetch origin main
gh workflow run test.yml --ref main -R jc-tanedo/homebrew-tap -f test_sha="PUBLISHED_COMMIT_SHA"
```

Replace `PUBLISHED_COMMIT_SHA` with the full SHA for the formula commit you want tested. You do not need `brew test` for routine upgrades; it turns on Homebrew developer mode and may install test-only Ruby gems. To check the native NumPy runtime without invoking `brew test`:

```sh
"$(brew --prefix strata)/libexec/python/bin/python3" -I -B -c 'import numpy; print(numpy.__version__)'
```

If you already ran `brew test` and Homebrew enabled developer mode automatically, turn it off when you are done:

```sh
brew developer off
```

### Uninstall and optional cleanup

Standard Homebrew uninstall preserves all Strata data:

```sh
brew uninstall strata
```

For guided cleanup, run the tap's external command (trust it if Homebrew asks):

```sh
brew trust --command jc-tanedo/tap/strata-uninstall
brew strata-uninstall
```

It asks separately about managed settings/runtime data and models before uninstalling the formula. Both prompts default to keeping data; if a selected cleanup path is unsafe, the command refuses before uninstalling. Noninteractive modes and a safe preview:

```sh
brew strata-uninstall --dry-run
brew strata-uninstall --keep-models
brew strata-uninstall --purge
brew strata-uninstall --dry-run --purge
```

`--keep-models` deletes only tap-managed settings, runtime state, component cache and install metadata. `--purge` also removes models under `~/.local/share/jc-tanedo-strata/data/models` and `~/.local/share/jc-tanedo-strata/Strata-data/models` (including older Strata model setup paths). Neither mode removes custom external model paths or unrelated files in either data root. Stop any running Strata server first. Review the command and preview destructive cleanup before using `--purge`.

## Add another formula

Add a formula under `Formula/`, document its lifecycle here, and extend tests in `tests/`. Keep release automation scoped to the formula whose upstream release is being tracked.

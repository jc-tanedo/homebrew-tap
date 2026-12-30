#!/bin/bash
set -euo pipefail

# Runs only on a disposable macOS CI runner; cleanup stays inside this temporary HOME.
test_home=$(mktemp -d)
test_home=$(cd "$test_home" && pwd -P)
trap 'rm -rf "$test_home"' EXIT
export HOME="$test_home"

brew trust --command jc-tanedo/tap/strata-uninstall
brew install jc-tanedo/tap/strata
brew test jc-tanedo/tap/strata

model_dir="$HOME/.local/share/jc-tanedo-strata/data/models"
legacy_model_dir="$HOME/.local/share/jc-tanedo-strata/Strata-data/models"
settings_dir="$HOME/.local/share/jc-tanedo-strata/config/strata"
mkdir -p "$model_dir" "$legacy_model_dir" "$settings_dir"
printf 'synthetic model marker\n' > "$model_dir/keep.gguf"
printf 'synthetic legacy model marker\n' > "$legacy_model_dir/legacy.gguf"
printf 'synthetic settings marker\n' > "$settings_dir/keep.json"
brew strata-uninstall --dry-run --purge
test -f "$model_dir/keep.gguf"
test -f "$legacy_model_dir/legacy.gguf"
test -f "$settings_dir/keep.json"
brew uninstall --formula jc-tanedo/tap/strata
test -f "$model_dir/keep.gguf"
test -f "$legacy_model_dir/legacy.gguf"
test -f "$settings_dir/keep.json"

#!/bin/bash

strata_path_is_safe() {
  local path="$1" rest component current=""
  [[ "$path" == /* && "$path" != / && "$path" != *"/./"* && "$path" != *"/../"* && "$path" != */.. ]] || return 1
  rest=${path#/}
  while [[ -n "$rest" ]]; do
    if [[ "$rest" == */* ]]; then
      component=${rest%%/*}
      rest=${rest#*/}
    else
      component=$rest
      rest=""
    fi
    [[ -n "$component" && "$component" != . && "$component" != .. ]] || return 1
    current="$current/$component"
    [[ ! -L "$current" ]] || return 1
  done
}

strata_remove_target() {
  local path="$1" dry_run="$2" label="$3" parent=${1%/*}
  if ! strata_path_is_safe "$parent"; then
    echo "Refusing unsafe cleanup path: $path" >&2
    return 1
  fi
  if [[ -L "$path" ]]; then
    echo "Skipping symlink: $path"
  elif [[ -e "$path" ]]; then
    if [[ "$dry_run" == 1 ]]; then
      echo "Dry run: would remove $path"
    elif rm -rf "$path"; then
      echo "Removed $label."
    else
      echo "Failed to remove $path" >&2
      return 1
    fi
  fi
}

strata_cleanup() {
  local mode="prompt" remove_data=0 remove_models=0 dry_run=0 arg base home installed path answer
  local -a data_paths model_paths
  for arg in "$@"; do
    case "$arg" in
      --dry-run) dry_run=1 ;;
      --keep-models)
        [[ "$mode" == "prompt" ]] || { echo "Choose only one of --keep-models or --purge." >&2; return 2; }
        mode="keep-models" ;;
      --purge)
        [[ "$mode" == "prompt" ]] || { echo "Choose only one of --keep-models or --purge." >&2; return 2; }
        mode="purge" ;;
      -h|--help)
        cat <<'HELP'
Usage: brew strata-uninstall [--dry-run] [--keep-models | --purge]

Uninstalls the Homebrew Strata formula. Without a mode flag, asks before
removing tap-managed settings/runtime data and downloaded models separately.
--keep-models removes managed settings/runtime data, but preserves models.
--purge also removes models stored in the tap-managed data directory.
--dry-run previews the selected action and does not uninstall or delete.
Custom model locations and unrelated files are never removed.
HELP
        return 0 ;;
      *) echo "Unknown option: $arg (try --help)" >&2; return 2 ;;
    esac
  done

  home=${HOME:-}
  if [[ -z "$home" ]] || ! strata_path_is_safe "$home"; then
    echo "Refusing cleanup: HOME must be an absolute, non-symlinked user path." >&2
    return 2
  fi
  base="$home/.local/share/jc-tanedo-strata"
  if ! strata_path_is_safe "$base"; then
    echo "Refusing cleanup: a managed root or one of its ancestors is a symlink." >&2
    return 2
  fi

  data_paths=("$base/install" "$base/components" "$base/config/strata" "$base/state/strata" "$base/cache/strata")
  model_paths=("$base/data/models" "$base/Strata-data/models")
  for path in "${data_paths[@]}"; do
    if ! strata_path_is_safe "${path%/*}"; then
      echo "Refusing cleanup: a managed path parent is a symlink or unsafe path." >&2
      return 2
    fi
  done

  if [[ "$mode" == "keep-models" ]]; then
    remove_data=1
  elif [[ "$mode" == "purge" ]]; then
    remove_data=1
    remove_models=1
  elif [[ "$dry_run" == 1 ]]; then
    echo "Dry run: default interactive mode would ask about these managed settings/runtime paths:"
    for path in "${data_paths[@]}"; do echo "  $path"; done
    echo "Dry run: it would separately ask about downloaded models at:"
    for path in "${model_paths[@]}"; do echo "  $path"; done
  elif [[ -t 0 ]]; then
    echo "Strata tap-managed data root: $base"
    printf "Remove tap-managed settings/runtime data and cached engine? [y/N] "
    IFS= read -r answer || answer=""
    [[ "$answer" == "y" || "$answer" == "Y" ]] && remove_data=1
    printf "Remove downloaded models at both %s and %s? [y/N] " "${model_paths[0]}" "${model_paths[1]}"
    IFS= read -r answer || answer=""
    [[ "$answer" == "y" || "$answer" == "Y" ]] && remove_models=1
  else
    echo "No interactive terminal; preserving all Strata data (use --keep-models or --purge)."
  fi

  if [[ "$remove_models" == 1 && "$dry_run" == 0 ]]; then
    for path in "${model_paths[@]}"; do
      if ! strata_path_is_safe "${path%/*}"; then
        echo "Refusing model cleanup: a model path parent is a symlink or unsafe path." >&2
        return 1
      fi
    done
  fi

  if [[ "$dry_run" == 0 ]]; then
    installed=$(brew list --formula --full-name) || {
      echo "Could not determine whether the Strata formula is installed; refusing cleanup." >&2
      return 1
    }
    if printf '%s\n' "$installed" | grep -Fxq "jc-tanedo/tap/strata"; then
      brew uninstall --formula jc-tanedo/tap/strata || {
        echo "Formula uninstall failed; no Strata data was removed." >&2
        return 1
      }
    else
      echo "Strata formula is already uninstalled."
    fi
  else
    echo "Dry run: would uninstall Homebrew formula jc-tanedo/tap/strata if installed."
  fi

  if [[ "$remove_data" == 1 ]]; then
    for path in "${data_paths[@]}"; do
      strata_remove_target "$path" "$dry_run" "${path#"$base"/}" || return 1
    done
  else
    echo "Keeping tap-managed settings/runtime data."
  fi
  if [[ "$remove_models" == 1 ]]; then
    for path in "${model_paths[@]}"; do
      strata_remove_target "$path" "$dry_run" "downloaded models at ${path#"$base"/}" || return 1
    done
  else
    echo "Keeping downloaded models and custom external model locations."
  fi
}

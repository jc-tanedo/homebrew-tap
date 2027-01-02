#!/usr/bin/env python3
"""Update the Strata formula from the official latest GitHub release."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
FORMULA = ROOT / "Formula" / "strata.rb"
RELEASE_API = "https://api.github.com/repos/Niko1221/Strata/releases/latest"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "jc-tanedo-homebrew-tap"})
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if url == RELEASE_API and token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def version_tuple(value: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+(?:\.\d+){1,3}", value):
        raise ValueError(f"Unsupported release version: {value}")
    return tuple(int(part) for part in value.split("."))


def replace_once(pattern: str, replacement: str, text: str, label: str) -> str:
    if len(re.findall(pattern, text, flags=re.MULTILINE)) != 1:
        raise ValueError(f"Expected exactly one formula {label} field")
    return re.sub(pattern, replacement, text, count=1, flags=re.MULTILINE)


def render_formula(current: str, release: dict, fetch_bytes=fetch) -> str:
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Refusing a draft or prerelease")
    tag = release.get("tag_name", "")
    if not re.fullmatch(r"v\d+(?:\.\d+){1,3}", tag):
        raise ValueError(f"Invalid upstream release tag: {tag!r}")
    version = tag[1:]
    version_match = re.search(r'^  version "([^"]+)"$', current, re.MULTILINE)
    if not version_match:
        raise ValueError("Formula has no standalone version field")
    old_version = version_match.group(1)
    if version_tuple(version) < version_tuple(old_version):
        raise ValueError(f"Refusing upstream downgrade from {old_version} to {version}")
    assets = [asset for asset in release.get("assets", [])
              if asset.get("name", "").startswith("strata-control-")
              and asset.get("name", "").endswith("-macos-arm64.tar.gz")]
    if len(assets) != 1:
        raise ValueError(f"Expected exactly one macOS ARM64 control archive, found {len(assets)}")
    asset = assets[0]
    name = asset["name"]
    if not re.fullmatch(r"strata-control-\d+(?:\.\d+){1,3}-macos-arm64\.tar\.gz", name):
        raise ValueError(f"Invalid control asset name: {name!r}")
    url = f"https://github.com/Niko1221/Strata/releases/download/{tag}/{name}"
    if asset.get("browser_download_url") != url:
        raise ValueError("Release asset URL is not the canonical upstream download URL")
    digest = asset.get("digest", "")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise ValueError("Upstream asset has no valid SHA-256 digest")
    expected = digest.removeprefix("sha256:").lower()
    old_url_match = re.search(r'^  url "([^"]+)"$', current, re.MULTILINE)
    old_sha_match = re.search(r'^  sha256 "([0-9a-fA-F]{64})"$', current, re.MULTILINE)
    if not old_url_match or not old_sha_match:
        raise ValueError("Formula has no unique URL and SHA-256 fields")
    if version == old_version and old_url_match.group(1) == url and old_sha_match.group(1).lower() == expected:
        return current

    actual = hashlib.sha256(fetch_bytes(url)).hexdigest()
    if actual != expected:
        raise ValueError("Downloaded release asset does not match GitHub's SHA-256 digest")

    current = replace_once(r'^  version "[^"]+"$', f'  version "{version}"', current, "version")
    if version_tuple(version) > version_tuple(old_version):
        current = re.sub(r'^  revision \d+\n', "", current, count=1, flags=re.MULTILINE)
    current = replace_once(r'^  url "[^"]+"$', f'  url "{url}"', current, "url")
    current = replace_once(r'^  sha256 "[0-9a-fA-F]{64}"$', f'  sha256 "{expected}"', current, "SHA-256")
    return current


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify whether a newer release exists without editing files")
    args = parser.parse_args()
    current = FORMULA.read_text()
    try:
        release = json.loads(fetch(RELEASE_API))
        rendered = render_formula(current, release)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Strata release check failed: {exc}", file=sys.stderr)
        return 1

    rendered_version = re.search(r'^  version "([^"]+)"$', rendered, re.MULTILINE).group(1)
    if rendered == current:
        print(f"Formula is current at {rendered_version}.")
    elif args.check:
        print(f"Verified newer Strata release {rendered_version} is available.")
    else:
        FORMULA.write_text(rendered)
        print(f"Updated Formula/strata.rb to {rendered_version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

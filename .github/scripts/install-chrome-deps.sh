#!/usr/bin/env bash
# Install the system libraries that headless Chrome (and therefore Remotion)
# needs, plus ffmpeg.
#
# Why this exists
# ---------------
# Ubuntu 24.04 (noble) carried out the 64-bit time_t transition and renamed a
# batch of shared libraries with a "t64" suffix. The old names were left
# behind as *virtual* packages, which apt refuses to install:
#
#   E: Package 'libasound2' has no installation candidate
#
# The renamed set includes libasound2, libatk1.0-0, libatk-bridge2.0-0,
# libcups2, libpango-1.0-0, libcairo2 and friends.
#
# Instead of guessing from the release version (which breaks whenever a new
# Ubuntu lands), probe apt for each package name and use whichever variant the
# runner actually has: "<name>" first, then "<name>t64".

set -euo pipefail

# Libraries required by headless Chrome / Chromium.
# This is the standard Puppeteer/Playwright dependency set — the same list
# those projects install on a bare Ubuntu runner.
CHROME_PKGS=(
  libasound2
  libatk-bridge2.0-0
  libatk1.0-0
  libatspi2.0-0
  libcairo2
  libcups2
  libdbus-1-3
  libdrm2
  libexpat1
  libfontconfig1
  libgbm1
  libglib2.0-0
  libnspr4
  libnss3
  libpango-1.0-0
  libx11-6
  libx11-xcb1
  libxcb1
  libxcursor1
  libxdamage1
  libxext6
  libxfixes3
  libxi6
  libxkbcommon0
  libxrandr2
  libxrender1
  libxss1
  libxtst6
)

# Always available in the apt cache (font + codec support).
BASE_PKGS=(
  ffmpeg
  fonts-liberation
  fonts-dejavu-core
)

APT_OPTS=(-y --no-install-recommends)

echo "::group::apt-get update"
sudo apt-get update -qq
echo "::endgroup::"

sudo apt-get install "${APT_OPTS[@]}" "${BASE_PKGS[@]}"

# Fast path: every name resolves as-is (Ubuntu 22.04 and older).
if apt-get install "${APT_OPTS[@]}" --dry-run "${CHROME_PKGS[@]}" >/dev/null 2>&1; then
  echo "::group::Installing Chrome libraries"
  sudo apt-get install "${APT_OPTS[@]}" "${CHROME_PKGS[@]}"
  echo "::endgroup::"
  exit 0
fi

# Otherwise resolve each package individually, trying the "t64" variant.
echo "Some libraries were renamed on this release (64-bit time_t transition)."
echo "Resolving each package individually..."

missing=()
for pkg in "${CHROME_PKGS[@]}"; do
  installed=""
  for candidate in "$pkg" "${pkg}t64"; do
    if apt-get install "${APT_OPTS[@]}" --dry-run "$candidate" >/dev/null 2>&1; then
      echo "  $pkg -> $candidate"
      sudo apt-get install "${APT_OPTS[@]}" "$candidate"
      installed="$candidate"
      break
    fi
  done
  if [ -z "$installed" ]; then
    echo "::warning::no installable candidate for $pkg (tried $pkg and ${pkg}t64)"
    missing+=("$pkg")
  fi
done

if [ ${#missing[@]} -gt 0 ]; then
  echo "::warning::could not install: ${missing[*]}"
fi

echo "Chrome libraries installed."

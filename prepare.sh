#!/bin/bash
# Build the pinned bgrep and regenerate the official log locally.
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD
version=0.0.22
revision=0d07ddcf89721ce27cff19f8a346029fc0f28937
case "$(uname -sm)" in
  'Darwin arm64') target=macos-arm64 ;;
  'Linux x86_64') target=linux-x86_64 ;;
  'Linux aarch64') target=linux-arm64 ;;
  *) echo "Unsupported platform: $(uname -sm)" >&2; exit 1 ;;
esac
archive="blood-$version-$target.tar.gz"
bin="$root/.local/blood/toolchains/v$version"
mkdir -p .local/downloads .local/home
if [ ! -f .local/src/tools/install/install.sh ]; then
  stage=$(mktemp -d "$root/.local/source.XXXXXXXX")
  gh api "repos/anomalyco/blood/tarball/$revision" |
    tar -xz --strip-components=1 -C "$stage"
  if [ -e .local/src ]; then
    echo "Incomplete .local/src. Start with a fresh checkout." >&2
    exit 1
  fi
  mv "$stage" .local/src
fi
if [ ! -x "$bin/blood" ]; then
  gh release download "v$version" --repo anomalyco/blood --dir .local/downloads \
    --pattern "$archive" --pattern SHA256SUMS.txt --skip-existing
  sh .local/src/tools/install/install.sh --version "$version" --no-default \
    --root "$root/.local/blood" --archive "$root/.local/downloads/$archive" \
    --checksums "$root/.local/downloads/SHA256SUMS.txt"
fi

export HOME="$root/.local/home"
export PATH="$bin:$PATH"
blood --version
patch=patches/bgrep.patch
if git apply --check --directory=.local/src "$patch" 2>/dev/null; then
  (
    cd .local/src
    blood load .
    blood build --release bgrep.main -o ../bgrep-original
  )
  git apply --directory=.local/src "$patch"
elif ! git apply --reverse --check --directory=.local/src "$patch"; then
  echo "Source tree differs from the expected revision. Use a fresh clone." >&2
  exit 1
fi
patch=patches/semantic.patch
if git apply --check --directory=.local/src "$patch" 2>/dev/null; then
  git apply --directory=.local/src "$patch"
elif ! git apply --reverse --check --directory=.local/src "$patch"; then
  echo "Unexpected semantic patch state. Use a fresh clone." >&2
  exit 1
fi
(
  cd .local/src
  blood load .
  blood check apps/bgrep/
  blood test apps/bgrep/
  blood build --release bgrep.main -o ../bgrep-candidate
)
(
  cd corpus
  blood load .
  blood lint .
  blood check .
  blood test .
  blood build --release bdev.main -o ../.local/generate
)
.local/generate
cp .local/bgrep-candidate .local/bgrep-ready
mv .local/bgrep-ready ./bgrep
./bgrep --version

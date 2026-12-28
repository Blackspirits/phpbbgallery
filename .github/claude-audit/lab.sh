#!/usr/bin/env bash
# Build before granting the credential. Only the pinned test suite and Gallery
# files enter the test image, never checkout credentials or the host workspace.
set -euo pipefail
test "$(git rev-parse HEAD)" = 18bee00c3210e1752057dcd096d5b662ae13866a
test "$(git -C .phpbb rev-parse HEAD)" = 10356c2c3be3804402c7616e18bb53d54c02f143
here="$RUNNER_TEMP/gallery-audit"
ctx="$here/context"
trusted="$PWD/.automation/.github/claude-audit"
mkdir -p "$ctx/gallery" "$ctx/phpbb"
cp "$trusted"/{server.py,measure.py} "$here/"
cp "$trusted/Dockerfile" "$ctx/"
git checkout-index --all --prefix="$ctx/gallery/"
git -C .phpbb checkout-index --all --prefix="$ctx/phpbb/"
cp -R "$ctx/gallery/.github/claude-audit/suite" "$ctx/"
(cd "$ctx/phpbb" && bash "$trusted/dependencies.sh")
if [[ "$PART" == ci || "$PART" == exif ]]; then
    git archive --format=zip -o "$ctx/gallery/git-archive.zip" HEAD
    curl -fsSL --retry 3 --max-time 80 "https://github.com/Blackspirits/phpbbgallery/archive/18bee00c3210e1752057dcd096d5b662ae13866a.zip" -o "$ctx/gallery/github.zip"
fi
docker build --iidfile "$here/image" "$ctx"
printf '%s\n' "$PART" > "$here/part"

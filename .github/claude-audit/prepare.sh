#!/usr/bin/env bash
# Executed before Claude receives its credential. Export only tracked files.
set -euo pipefail
test "$(git rev-parse HEAD)" = "$BASE"
test "$(git -C .phpbb rev-parse HEAD)" = 10356c2c3be3804402c7616e18bb53d54c02f143
here="$RUNNER_TEMP/gallery-audit"
ctx="$here/context"
mkdir -p "$ctx/gallery" "$ctx/phpbb"
cp -R .automation/.github/claude-audit/. "$here/"
git checkout-index --all --prefix="$ctx/gallery/"
git -C .phpbb checkout-index --all --prefix="$ctx/phpbb/"
# Leave only the release in the agent's working tree.
mv .automation "$RUNNER_TEMP/runner-source"
mv .phpbb "$RUNNER_TEMP/phpbb-source"
mv "$here/suite" "$ctx/suite"
cp "$here/Dockerfile" "$ctx/"
(
    cd "$ctx/phpbb"
    bash "$here/dependencies.sh"
)
docker build --iidfile "$here/image" "$ctx"
# Pre-pull both syntax checkers. Execution itself is entirely offline.
docker pull php:7.2-cli@sha256:42ffbc0798e4449bbd1e14fc4dcb87774aa1ad1900a09ef6a965bc0880aa2161
docker pull php:7.3-cli@sha256:bd6f2dc7a4e4537e927355c94a74c3022911aa504278f5f0fd94016c90dfaecc
printf '%s\n' "$BASE" > "$here/base"
printf '%s\n' "$BLOB" > "$here/blob"

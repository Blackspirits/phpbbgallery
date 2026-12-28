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
# Export the original tree, including test fixtures normally excluded from archives.
old=dd61f7e737f4aa99abb5c8d4fcc93d84299f9e62
git diff --exit-code "$old" d123ada0d5895763506c8fd102e8d5d9d192234c -- . ':(exclude).github'
git diff --no-ext-diff d123ada0d5895763506c8fd102e8d5d9d192234c "$BASE" -- > alteracoes-3.patch
mkdir original343
GIT_INDEX_FILE="$here/old.index" git read-tree "$old"
GIT_INDEX_FILE="$here/old.index" git checkout-index --all --prefix="$PWD/original343/"
mv "$ctx/gallery" "$here/pr3"
cp -R original343 "$ctx/gallery"
docker build --iidfile "$here/old-image" "$ctx"
mv "$ctx/gallery" "$here/old"
mv "$here/pr3" "$ctx/gallery"
python3 -I "$here/compare.py"

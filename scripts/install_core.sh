#!/usr/bin/env bash
# A released coreVersion (gradle.properties) comes from Maven Central, and this script does nothing. A development
# build is built from its commit: this script installs random-data-generator-core at coreRevision to Maven local as
# coreVersion, <X.Y.Z>-dev.<first 12 characters of coreRevision>, where X.Y.Z is core's next release (its
# development line without -SNAPSHOT, for example 0.2.0-dev.<sha12>), and the build finds it there
# (settings.gradle.kts). It builds a fresh clone of that commit: the sibling
# checkout ${RDG_CORE_DIR:-../random-data-generator-core} when it has the commit, else GitHub. The checkout itself
# is never touched. Core's own build and verification metadata produce the jar.
#
# It records the commit and the jar's SHA-256 next to the jar, and settings.gradle.kts refuses a core snapshot
# that does not match both, so a jar installed some other way is never used.
#
# Usage: scripts/install_core.sh        (does nothing when the installed jar already matches)
#        RDG_CORE_REINSTALL=1 scripts/install_core.sh
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
property() {
  sed -n "s/^$1=//p" "$repo_root/gradle.properties"
}
core_version="$(property coreVersion)"
core_revision="$(property coreRevision)"

if [[ "$core_version" != *-dev.* ]]; then
  echo "coreVersion $core_version is a release from Maven Central; nothing to install."
  exit 0
fi
if [[ ! "$core_revision" =~ ^[0-9a-f]{40}$ ]]; then
  echo "coreRevision in gradle.properties must be a full 40-character commit SHA, not '$core_revision'." >&2
  exit 1
fi
if [[ ! "$core_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+-dev\.${core_revision:0:12}$ ]]; then
  echo "coreVersion $core_version must be <X.Y.Z>-dev.${core_revision:0:12}, named after coreRevision," \
    "with X.Y.Z core's next release." >&2
  exit 1
fi

target="${HOME}/.m2/repository/io/github/frikit/random-data-generator-core/${core_version}"
jar="$target/random-data-generator-core-${core_version}.jar"
marker="$target/rdg-core-revision.txt"

sha256() {
  shasum -a 256 "$1" | cut -d' ' -f1
}

if [[ "${RDG_CORE_REINSTALL:-}" != 1 && -f "$marker" && -f "$jar" ]] &&
  [[ "$(cat "$marker")" == "$core_revision $(sha256 "$jar")" ]]; then
  echo "random-data-generator-core $core_version from $core_revision is already in Maven local."
  exit 0
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
core_dir="${RDG_CORE_DIR:-$repo_root/../random-data-generator-core}"
if [[ -d "$core_dir/.git" ]] && git -C "$core_dir" cat-file -e "${core_revision}^{commit}" 2>/dev/null; then
  echo "Building random-data-generator-core $core_revision from a clone of $core_dir"
  git clone --quiet --no-checkout "$core_dir" "$work/core"
else
  echo "Building random-data-generator-core $core_revision from a clone of GitHub"
  git clone --quiet --no-checkout https://github.com/frikit/random-data-generator-core.git "$work/core"
fi
# A pin names a commit on core's main, never a branch commit that a later force-push or branch deletion could lose.
if ! git -C "$work/core" merge-base --is-ancestor "$core_revision" origin/main; then
  echo "coreRevision $core_revision is not on the main branch of random-data-generator-core." >&2
  exit 1
fi
git -C "$work/core" -c advice.detachedHead=false checkout --quiet "$core_revision"

(cd "$work/core" && ./gradlew --no-daemon --quiet :core:publishToMavenLocal -PreleaseVersion="$core_version")

test -f "$jar" || {
  echo "Core's publishToMavenLocal left no $jar. The build needs the default Maven local repository," >&2
  echo "~/.m2/repository: remove a -Dmaven.repo.local option or a <localRepository> in ~/.m2/settings.xml." >&2
  exit 1
}
echo "$core_revision $(sha256 "$jar")" >"$marker"
echo "Installed random-data-generator-core $core_version from $core_revision to Maven local."

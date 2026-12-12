#!/usr/bin/env bash
# Records SHA-256 checksums in gradle/verification-metadata.xml for every jar the build resolves. Run it after
# changing a version in gradle/libs.versions.toml, review the diff (each added jar is explained by the change), then
# run scripts/check.sh, which verifies strictly. It fails if an existing jar gains a different checksum or a trust
# exception appears: investigate such a change instead of accepting it.
#
# Usage: scripts/update_verification_metadata.sh
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
metadata="$repo_root/gradle/verification-metadata.xml"
cd "$repo_root"

scripts/require_java21.sh
# A released core comes from Maven Central and needs nothing here. A development build of core must be in Maven
# local; scripts/install_core.sh builds it, and core's own build verifies what it resolves.
scripts/install_core.sh

if [[ ! -f "$metadata" ]]; then
  # The one trust entry: the core development build that scripts/install_core.sh installs, whose jar is built
  # locally and so has no fixed checksum; settings.gradle.kts checks its commit and SHA-256 instead.
  cat >"$metadata" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<verification-metadata xmlns="https://schema.gradle.org/dependency-verification" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="https://schema.gradle.org/dependency-verification https://schema.gradle.org/dependency-verification/dependency-verification-1.4.xsd">
   <configuration>
      <verify-metadata>true</verify-metadata>
      <verify-signatures>false</verify-signatures>
      <trusted-artifacts>
         <trust group="io.github.frikit" name="random-data-generator-core" version="[0-9]+\.[0-9]+\.[0-9]+-dev\.[0-9a-f]{12}" regex="true"/>
      </trusted-artifacts>
   </configuration>
   <components>
   </components>
</verification-metadata>
XML
fi

trust_exceptions() {
  grep -cE '<also-trust|<trusted-artifacts|<trust |<trusted-key|<ignored-key' "$metadata" || true
}

before="$(trust_exceptions)"
./gradlew --write-verification-metadata sha256 --console=plain spotlessCheck build
after="$(trust_exceptions)"
if ((after > before)); then
  echo "The update added $((after - before)) trust exception(s) to $metadata: an existing jar resolved to other" >&2
  echo "bytes. Do not commit the file until that is explained (git diff -- gradle/verification-metadata.xml)." >&2
  exit 1
fi

if git diff --quiet -- gradle/verification-metadata.xml 2>/dev/null; then
  echo "No changes: every resolved jar already has a recorded checksum."
else
  git diff --stat -- gradle/verification-metadata.xml 2>/dev/null || true
  echo "Review each added component, then run scripts/check.sh."
fi

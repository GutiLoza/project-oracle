#!/usr/bin/env bash
set -euo pipefail

# Build OracleCompanion-0.1.0.jar using javac + jar (no Maven/Gradle required).
# Usage:
#   ./scripts/build_oracle_companion.sh <minecraft-server-dir> [output-jar]
#
# Expects <minecraft-server-dir> to contain:
#   - libraries/io/papermc/paper/paper-api/26.3*/paper-api-26.3*.jar
#   - libraries/net/kyori/**/*.jar (Adventure API + MiniMessage + plain serializer)
#   - plugins/Citizens.jar
#   - plugins/Misiones-1.0.5.jar

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo "Usage: $0 <minecraft-server-dir> [output-jar]" >&2
    exit 2
fi

MC_DIR=$1
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)
SRC_ROOT="$REPO_ROOT/oracle_companion"
OUT_JAR=${2:-"$REPO_ROOT/build/OracleCompanion-0.1.0.jar"}

PAPER_API=$(find "$MC_DIR/libraries/io/papermc/paper/paper-api" -maxdepth 2 -name 'paper-api-26.3*stable*.jar' | sort -V | tail -n 1)
if [[ -z "$PAPER_API" ]]; then
    PAPER_API=$(find "$MC_DIR/libraries/io/papermc/paper/paper-api" -maxdepth 2 -name 'paper-api-26.3*.jar' | sort -V | tail -n 1)
fi
CITIZENS_JAR="$MC_DIR/plugins/Citizens.jar"
MISIONES_JAR=$(find "$MC_DIR/plugins" -maxdepth 1 -name 'Misiones-*.jar' | sort -V | tail -n 1)

if [[ -z "$PAPER_API" || ! -f "$PAPER_API" ]]; then
    echo "ERROR: paper-api-26.3*.jar not found under $MC_DIR/libraries" >&2
    exit 1
fi
if [[ ! -f "$CITIZENS_JAR" ]]; then
    echo "ERROR: Citizens.jar not found at $CITIZENS_JAR" >&2
    exit 1
fi
if [[ -z "$MISIONES_JAR" || ! -f "$MISIONES_JAR" ]]; then
    echo "ERROR: Misiones-*.jar not found under $MC_DIR/plugins" >&2
    exit 1
fi

LIB_JARS=$(find "$MC_DIR/libraries/net/kyori" "$MC_DIR/libraries/net/md-5" "$MC_DIR/libraries/org/jetbrains" -name '*.jar' 2>/dev/null | sort | paste -sd ':' -)
CLASSPATH="$PAPER_API:$LIB_JARS:$CITIZENS_JAR:$MISIONES_JAR"

WORK_DIR=$(mktemp -d)
trap 'rm -rf "$WORK_DIR"' EXIT
CLASSES_DIR="$WORK_DIR/classes"
mkdir -p "$CLASSES_DIR" "$(dirname "$OUT_JAR")"

javac --release 21 \
    -Xlint:all,-classfile \
    -encoding UTF-8 \
    -cp "$CLASSPATH" \
    -d "$CLASSES_DIR" \
    "$SRC_ROOT"/src/main/java/dev/oracle/companion/*.java

cp "$SRC_ROOT/src/main/resources/plugin.yml" "$CLASSES_DIR/"
cp "$SRC_ROOT/src/main/resources/config.yml" "$CLASSES_DIR/"

jar cf "$OUT_JAR" -C "$CLASSES_DIR" .
chmod 0644 "$OUT_JAR"

echo "Built: $OUT_JAR"
if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$OUT_JAR"
else
    shasum -a 256 "$OUT_JAR"
fi

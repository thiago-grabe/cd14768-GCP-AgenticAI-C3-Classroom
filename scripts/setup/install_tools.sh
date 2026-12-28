#!/usr/bin/env bash
# Download pinned binaries into .tools/bin (gitignored): MCP Toolbox and the
# Cloud SQL Auth Proxy. Records SHA-256 checksums on first download and verifies
# them on later runs.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd -P)"
# shellcheck disable=SC1091
. "$root/scripts/gcp/env.sh"

TOOLBOX_VERSION="1.21.0"
PROXY_VERSION="2.28.4"
bin="$root/.tools/bin"
sums="$root/.tools/SHA256SUMS"
mkdir -p "$bin"
touch "$sums"

os="$(uname -s | tr '[:upper:]' '[:lower:]')"
case "$(uname -m)" in
  arm64 | aarch64) arch="arm64" ;;
  x86_64) arch="amd64" ;;
  *) echo "unsupported architecture $(uname -m)" >&2; exit 1 ;;
esac

fetch() {
  local name="$1" url="$2" dest="$bin/$1"
  if [ ! -x "$dest" ]; then
    echo "downloading $name from $url"
    curl -fsSL -o "$dest.tmp" "$url"
    chmod +x "$dest.tmp"
    mv "$dest.tmp" "$dest"
  fi
  local sum
  sum="$(shasum -a 256 "$dest" | awk '{print $1}')"
  if grep -q " $name\$" "$sums"; then
    grep -q "^$sum  $name\$" "$sums" || { echo "checksum mismatch for $name" >&2; exit 1; }
  else
    echo "$sum  $name" >>"$sums"
  fi
  echo "ok  $name ($sum)"
}

fetch toolbox "https://storage.googleapis.com/mcp-toolbox-for-databases/v${TOOLBOX_VERSION}/${os}/${arch}/toolbox"
fetch cloud-sql-proxy "https://storage.googleapis.com/cloud-sql-connectors/cloud-sql-proxy/v${PROXY_VERSION}/cloud-sql-proxy.${os}.${arch}"

"$bin/toolbox" --version
"$bin/cloud-sql-proxy" --version

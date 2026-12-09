#!/bin/bash
# T1, P2, P3, P7, T13 in a clean Ubuntu container (CI, as root): one apt command installs the .deb,
# every bundled program finds its libraries, the sandbox helper and AppArmor profile are in place,
# and removing the package leaves the data folder. The test machines prove the rest (section 05).
#   tools/ci/deb_install_check.sh path/to/aios_<version>_amd64.deb
set -euo pipefail
deb=$(readlink -f "$1")
fail() { echo "FAIL $*"; exit 1; }
pass() { echo "PASS $*"; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq file >/dev/null  # for the check below, not needed by AIOS
apt-get install -y -qq "$deb" >/dev/null || fail "apt could not install the package (P2)"
pass "one apt command installs aios on $(. /etc/os-release && echo "$PRETTY_NAME")"

app=/opt/AIOS
test -x "$app/aios" || fail "the program is missing"
test "$(readlink -f /usr/bin/aios)" = "$app/aios" || fail "aios is not on PATH"
test -f /usr/share/applications/aios.desktop || fail "no launcher entry (P1)"
pass "program, PATH link and launcher entry"

test "$(stat -c '%U %a' "$app/chrome-sandbox")" = "root 4755" || fail "chrome-sandbox is not root 4755 (P3)"
test -f "$app/resources/apparmor/aios" || fail "AppArmor profile not shipped (P3)"
pass "sandbox helper and AppArmor profile (sandbox on, P3)"

missing=""
while IFS= read -r -d '' f; do
  if file -b "$f" | grep -q '^ELF'; then
    # The engines' own libraries sit next to them; the backend gives them LD_LIBRARY_PATH too.
    out=$(LD_LIBRARY_PATH="$(dirname "$f")" ldd "$f" 2>&1 || true)
    if grep -q "not found" <<<"$out"; then missing+="$f: $(grep 'not found' <<<"$out" | tr -s ' \t' ' ')"$'\n'; fi
  fi
done < <(find "$app" -type f \( -perm -u+x -o -name '*.so' -o -name '*.so.*' \) -print0)
test -z "$missing" || { printf '%s' "$missing"; fail "libraries missing on this release (P2)"; }
pass "every bundled program and library finds what it needs"

# The backend and the writer start on this release: a bad handshake is refused with code 2.
for program in backend/backend evidence-writer/evidence-writer; do
  set +e
  echo '{}' | "$app/resources/$program" >/dev/null 2>&1
  code=$?
  set -e
  test "$code" = 2 || fail "$program exited with $code, expected 2 (bad handshake)"
done
pass "backend and evidence writer start and refuse a bad handshake"

test -x "$app/resources/verifier/aios-verify" || fail "aios-verify missing (P9)"
pass "aios-verify is executable"

mkdir -p /root/.local/share/aios/data && echo keep > /root/.local/share/aios/data/marker
apt-get remove -y -qq aios >/dev/null
test ! -e "$app/aios" || fail "the program is still there after removal"
test ! -e /usr/bin/aios || fail "the PATH link is still there after removal"
test ! -e /etc/apparmor.d/aios || fail "the AppArmor profile is still there after removal"
test "$(cat /root/.local/share/aios/data/marker)" = keep || fail "removal touched the data folder (P7)"
pass "removal takes the program and leaves the data folder (P7, T13)"

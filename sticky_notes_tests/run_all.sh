#!/bin/bash
# Puni prolaz test suitea. Pokretanje iz korijena repoa:
#   sticky_notes_tests/run_all.sh
#   JOBS=1 sticky_notes_tests/run_all.sh     # jedan po jedan (staro ponašanje)
# Testovi se vrte JOBS odjednom (zadano = broj jezgri): svaki je zaseban proces
# s vlastitim privremenim HOME-om i vlastitim D-Busom, pa se ne vide međusobno
# (izmjereno 2026-12-02, review 2026-11 O-30: 258.7 s → ~45 s na 8 jezgri,
# 6 prolaza bez ijednog pada). Tablica se ispiše na kraju, po imenu.
# Exit 0 = sve zeleno: SVAKI test s popisa dao je rezultat i prošao. Test bez
# rezultata (njegov radni proces ubijen — xargs tada prestane pokretati ostale)
# broji se kao FAIL, kao i greška samog xargs-a (review 2026-11 K-115: runner
# je javio „1 PASS, 0 FAIL”, exit 0, a 7 od 9 testova nije ni pokrenuto).
# Svaki test ima vremensko ograničenje (SN_TEST_TIMEOUT, zadano 300 s): zavrtjeli
# test dobije SIGKILL cijele grupe procesa — aplikacija hvata SIGTERM/SIGINT i
# gasi se kroz Qt petlju, pa zaglavljen test nijedan drugi signal ne zaustavlja
# (review 2026-11 O-38) — i broji se kao „FAIL (vrijeme isteklo)”.
# (Iznimka za „okolinski” pad test_x11_symbols.py
# uklonjena: bila je greška testa, ne okoline — review 2026-11 K-114.)
set -u
cd "$(dirname "$0")/.." || exit 1
export PYTHONPATH="$PWD"
export LC_ALL=C
JOBS=${JOBS:-$(nproc)}
LOGS=${SN_TEST_LOGS:-/tmp}      # where each test's log goes (a test of this runner moves it)
export LOGS
LIMIT=${SN_TEST_TIMEOUT:-300}   # seconds per test (the slowest real one takes well under a minute)
export LIMIT

results=$(mktemp)
trap 'rm -f "$results"' EXIT
export results

run_one() {
  f=$1; name=$(basename "$f")
  log="$LOGS/sn_test_${name%.py}.log"
  s=$(date +%s%3N)
  # The user's settings are out of reach BEFORE the private bus starts: a test that
  # sets HOME itself is too late, because dconf reads through the test's HOME but
  # writes through dconf-service, which inherits the HOME given to dbus-run-session
  # (that replaced the user's real GNOME shortcuts on 2026-12-27, review T51).
  home=$(mktemp -d "${TMPDIR:-/tmp}/sn_home_XXXXXX")
  # timeout puts the test in its own process group and KILLs all of it on expiry
  env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME -u XDG_STATE_HOME \
      HOME="$home" GSETTINGS_BACKEND=memory \
      timeout -s KILL "$LIMIT" dbus-run-session -- python3 -u "$f" > "$log" 2>&1
  rc=$?
  rm -rf "${home:?}"
  e=$(date +%s%3N)
  if [ "$rc" -eq 0 ]; then
    st="PASS"
  elif [ "$rc" -eq 137 ] && [ $((e-s)) -ge $((LIMIT*1000)) ]; then
    st="TIMEOUT"
    echo "*** run_all.sh: prekinut nakon ${LIMIT} s (SN_TEST_TIMEOUT)" >> "$log"
  else
    st="FAIL"
  fi
  # one short line per test: concurrent appends of a line this size don't interleave
  echo "$name $st $((e-s))" >> "$results"
}
export -f run_one

tests=(sticky_notes_tests/tests/test_*.py sticky_notes_tests/tests/golden_suite.py)
# empty every log first: a test that never starts must not show a previous run's log
for f in "${tests[@]}"; do name=$(basename "$f"); : > "$LOGS/sn_test_${name%.py}.log"; done
total_start=$(date +%s%3N)
printf "%s\n" "${tests[@]}" \
  | xargs -P "$JOBS" -I{} bash -c 'run_one "$1"' _ {}
xargs_rc=${PIPESTATUS[1]}
total_end=$(date +%s%3N)

# every listed test must have a result line; one without never ran to the end
for f in "${tests[@]}"; do
  name=$(basename "$f")
  awk -v n="$name" '$1 == n { found = 1 } END { exit !found }' "$results" \
    || echo "$name NORESULT 0" >> "$results"
done

pass=0; fail=0
failed_names=()
while read -r name st ms; do
  case "$st" in
    PASS) pass=$((pass+1)); label="PASS" ;;
    NORESULT) fail=$((fail+1)); failed_names+=("$name"); label="FAIL (bez rezultata)" ;;
    TIMEOUT) fail=$((fail+1)); failed_names+=("$name"); label="FAIL (vrijeme isteklo)" ;;
    *) fail=$((fail+1)); failed_names+=("$name"); label="FAIL" ;;
  esac
  printf "%-46s %-22s %5d ms\n" "$name" "$label" "$ms"
done < <(sort "$results")

echo "------------------------------------------------------------"
printf "UKUPNO: %d PASS, %d FAIL — %d.%01d s (%d odjednom)\n" \
  "$pass" "$fail" "$(((total_end-total_start)/1000))" "$((((total_end-total_start)%1000)/100))" "$JOBS"
if [ "$xargs_rc" -ne 0 ]; then
  echo "xargs je završio s greškom ($xargs_rc) — prolaz nije potpun, ne računa se kao zelen."
fi
if [ "$fail" -gt 0 ] || [ "$xargs_rc" -ne 0 ]; then
  echo "PALI:"
  for name in "${failed_names[@]+"${failed_names[@]}"}"; do
    printf "  %s — log: %s/sn_test_%s.log\n" "$name" "$LOGS" "${name%.py}"
  done
  exit 1
fi
exit 0

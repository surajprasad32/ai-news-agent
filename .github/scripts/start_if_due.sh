#!/usr/bin/env bash
# Starts WORKFLOW once per time slot. GitHub starts scheduled jobs hours late and sometimes skips
# them, so timer.yml calls this many times a day, and whichever call arrives first in a slot does it.
#   WORKFLOW  file name of the workflow to start
#   SLOTS     "HHMM-HHMM ..." in the time zone TZ; one run is started in each
set -euo pipefail
now="${TEST_NOW:-$(date +%H%M)}"
for slot in $SLOTS; do
  from="${slot%-*}"; to="${slot#*-}"
  if (( 10#$now >= 10#$from && 10#$now < 10#$to )); then
    since="$(date -u -d "@$(date -d "today ${from:0:2}:${from:2:2}" +%s)" +%Y-%m-%dT%H:%M:%SZ)"
    # Runs of this slot that did the real work: a push only runs checks. Two tries at most, so a
    # broken run cannot use up the day's model quota.
    runs="$(gh run list --workflow "$WORKFLOW" --created ">=$since" --limit 50 --json event,status,conclusion \
      --jq '[.[] | select(.event != "push")] | "\(length) \([.[] | select(.status != "completed" or .conclusion == "success")] | length)"')"
    read -r tries fine <<< "$runs"
    if (( fine > 0 )); then echo "Slot $slot: already done or running."; exit 0; fi
    if (( tries >= 2 )); then echo "::warning::Slot $slot: two runs failed, not trying again."; exit 0; fi
    echo "Slot $slot: starting $WORKFLOW."
    gh workflow run "$WORKFLOW" --ref main
    exit 0
  fi
done
echo "Nothing is due at $now."

#!/usr/bin/env bash
# Post a message to Slack with a link to this CircleCI workflow.
# Needs SLACK_WEBHOOK_URL. A missing webhook or failed post never fails the job.
set -uo pipefail

if [[ -z "${SLACK_WEBHOOK_URL:-}" ]]; then
  echo "SLACK_WEBHOOK_URL is not set; no alert sent."
  exit 0
fi
link="https://app.circleci.com/pipelines/workflows/${CIRCLE_WORKFLOW_ID:-}"
# Logs are public and curl's own errors can contain the webhook address, so on failure print only
# curl's exit code, the HTTP status and Slack's one-word reason (such as no_service).
reply="$(jq -n --arg text "$1 ${link}" '{text: $text}' |
  curl -sS -m 20 -w '\n%{http_code}' -H 'Content-Type: application/json' -d @- "${SLACK_WEBHOOK_URL}" 2>/dev/null)"
code=$?
status="${reply##*$'\n'}"
reason="${reply%%$'\n'*}"
if [[ "${code}" = 0 && "${status}" = 200 ]]; then
  echo "Slack alert sent."
else
  [[ "${reason}" =~ ^[a-z_]{1,40}$ ]] || reason="none given"
  echo "Slack alert failed (curl exit ${code}, HTTP ${status:-none}, reason: ${reason})."
  echo "Check SLACK_WEBHOOK_URL in the CircleCI project settings. This does not affect the update."
fi
exit 0

#!/usr/bin/env bash
# Commit the reviewed GeoJSONs and PDF reports, tag the commit with the date of the last sample
# (such as 20261221), and push both to main using the repo's write deploy key.
# Runs in the CircleCI publish-update job after the approval step.
set -euo pipefail

names=(akk_wq_summary_main.geojson akk_wq_summary_subsites.geojson)
layers=("${names[@]/#/data/}")
candidates=("${names[@]/#/build/layers/}")   # built by prepare-update, passed on through the workspace

branch="${CIRCLE_BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
if [[ "${branch}" != "main" ]]; then
  echo "Refusing to publish from branch '${branch}' (only main is published)" >&2
  exit 1
fi

# PUSH_URL is only for testing against a local copy of the repo.
if [[ -z "${PUSH_URL:-}" ]]; then
  # Pick the write deploy key that add_ssh_keys installed (not CircleCI's read-only checkout key).
  mapfile -t keys < <(ls "${HOME}"/.ssh/id_rsa_* 2>/dev/null | grep -v '\.pub$' || true)
  if [[ ${#keys[@]} -ne 1 ]]; then
    echo "Expected exactly one additional SSH key in ~/.ssh (found ${#keys[@]})." >&2
    echo "Add the write deploy key under Project Settings > SSH Keys." >&2
    exit 1
  fi
  # Trust GitHub's published SSH host keys (no trust-on-first-use).
  curl -fsSL https://api.github.com/meta \
    | python3 -c 'import json,sys; [print("github.com", k) for k in json.load(sys.stdin)["ssh_keys"]]' \
    >> "${HOME}/.ssh/known_hosts"
  export GIT_SSH_COMMAND="ssh -i ${keys[0]} -o IdentitiesOnly=yes"
  PUSH_URL="git@github.com:ASU-GDCS/akk_water_quality.git"
fi

# Build on the latest main, but refuse if a published layer or report changed since the preview.
git fetch --quiet "${PUSH_URL}" main
if ! git diff --quiet "${CIRCLE_SHA1:-HEAD}" FETCH_HEAD -- "${layers[@]}" reports; then
  echo "The published layers or PDF reports changed on main since this update was prepared. Re-run the update." >&2
  exit 1
fi
git checkout --quiet -B main FETCH_HEAD

cp "${candidates[@]}" data/
cp build/reports/*.pdf build/reports/source.sha256 reports/
git add "${layers[@]}" reports
if git diff --cached --quiet; then
  echo "Nothing changed; nothing to commit."
  exit 0
fi

git config user.name "akk-water-quality-bot"
git config user.email "akk-water-quality-bot@users.noreply.github.com"
git commit --quiet -m "Update water quality layers and reports" \
  -m "Reviewed and approved in CircleCI: ${CIRCLE_BUILD_URL:-local run}"

# A correction without newer samples has the same date, so it becomes 20261221-2, then -3, ...
date="$(<build/layers/last_sample_date.txt)"
if [[ ! "${date}" =~ ^[0-9]{8}$ ]]; then
  echo "Unexpected last sample date '${date}'" >&2
  exit 1
fi
published_tags="$(git ls-remote --tags --refs "${PUSH_URL}" | sed 's|.*refs/tags/||')"
tag="${date}"
for ((n = 2; ; n++)); do
  grep -qxF -- "${tag}" <<< "${published_tags}" || break
  tag="${date}-${n}"
done
git tag -f -a "${tag}" -m "Water quality results through ${date:0:4}-${date:4:2}-${date:6:2}" > /dev/null

# Together or not at all
git push --quiet --atomic "${PUSH_URL}" HEAD:main "refs/tags/${tag}"
echo "Pushed $(git rev-parse --short HEAD) to main, tagged ${tag}"

#!/bin/bash
# Collect new jobs, then upload only the job data to GitHub main. Use: ./refresh.sh [--full]
set -euo pipefail
cd "$(dirname "$0")"
stop() { echo "NOT UPLOADED: $1"; exit 1; }
DATA=(data/jobs.js index.html llms.txt sitemap.xml jobs province work employer)
hand_written() { perl -0pe 's/(<!--(\w+):start-->).*?(<!--\2:end-->)/$1$3/gs'; }  # index.html without its job data

[ "$(git branch --show-current)" = main ] || stop "the folder is not on main"
git fetch -q origin main || stop "GitHub cannot be reached"
[ -z "$(git log origin/main..HEAD --format=%s | grep -v '^Refresh jobs' || true)" ] || stop "there are other commits waiting for the user"
git merge -q --ff-only origin/main || stop "main on GitHub has changes that do not fit this copy"
# Unfinished design edits must not reach the public site with the data.
[ -z "$(git status --porcelain -- . ':!data' ':!index.html' ':!llms.txt' ':!sitemap.xml' ':!jobs' ':!province' ':!work' ':!employer')" ] || stop "there are uncommitted edits: $(git status --short | head -5)"
[ "$(git show HEAD:index.html | hand_written)" = "$(hand_written < index.html)" ] || stop "index.html has uncommitted design edits"

python3.11 collect.py "$@"

git add -A -- "${DATA[@]}"
git commit -q -m "Refresh jobs $(date '+%Y-%m-%d %H:%M')" -- "${DATA[@]}"
git push -q origin main || stop "push failed, the next run will send it"

stamp=$(grep -o '"updated": *"[^"]*"' data/jobs.js | head -1)
for _ in $(seq 30); do
  live=$(curl -fsS "https://vachnet.github.io/jobs-60-plus-thailand/data/jobs.js?$(date +%s)" || true)
  if [[ $live == *"$stamp"* ]]; then echo "LIVE $stamp"; exit 0; fi
  sleep 10
done
echo "WARNING uploaded, but the live site still shows older data after 5 minutes"

#!/bin/sh
# Uploads a document to the running site, asks a question about it and deletes it again.
# Usage: sh scripts/live_check.sh https://chat-with-docs-six.vercel.app
set -eu
url=$1/api
jar=$(mktemp)
here=$(dirname "$0")
call() { curl -sS --fail-with-body --max-time 90 -b "$jar" -c "$jar" "$@"; }

for _ in 1 2 3 4 5; do health=$(call "$url/health") && break; sleep 10; done
echo "$health"
echo "$health" | grep -q '"status":"ok"'

id=$(call -F "file=@$here/../eval/corpus/ebike-manual.md" "$url/documents/upload" | sed 's/.*"id":"\([^"]*\)".*/\1/')
for _ in $(seq 60); do
  list=$(call "$url/documents")
  case $list in *'"ready"'*|*'"failed"'*) break;; esac
  sleep 1
done
echo "$list" | grep '"ready"'

call -N -H 'content-type: application/json' "$url/chat/stream" \
  -d '{"messages":[{"role":"user","content":"'"${QUESTION:-How long does the battery take to charge?}"'"}]}' > /tmp/answer.txt
call -X DELETE "$url/documents/$id"
grep -v '"type": *"sources"' /tmp/answer.txt | cut -c1-300 | head -60
if grep -q '"error"' /tmp/answer.txt; then exit 1; fi

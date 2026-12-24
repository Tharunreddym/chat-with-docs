#!/bin/sh
# Uploads a document to the running site, asks a few questions about it and deletes it again.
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

ask() { # question, pattern that the answer must contain
  call -N -H 'content-type: application/json' "$url/chat/stream" \
    -d "{\"messages\":[{\"role\":\"user\",\"content\":\"$1\"}]}" > /tmp/answer.txt
  text=$(sed -n 's/^data: {"type": "token", "content": "\(.*\)"}$/\1/p' /tmp/answer.txt | tr -d '\n' |
    sed 's/\xc2\xa0\|\xe2\x80\xaf/ /g')
  echo "Q: $1"
  printf 'A: %s\n' "$text"
  if ! printf '%s' "$text" | grep -qiE "$2"; then echo "   WRONG, expected $2"; failed=1; fi
}
failed=0
ask "How long does the battery take to charge?" "hour"
ask "How far can I ride in Turbo mode?" "40 *(km|kilomet)"
ask "What does the warranty cover?" "five years|5 years"
tail -3 /tmp/answer.txt
if grep -q '"quotes": {}' /tmp/answer.txt; then echo "   WRONG, no sentence is marked"; failed=1; fi
call -X DELETE "$url/documents/$id"
exit $failed

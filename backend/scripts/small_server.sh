#!/bin/sh
# Runs the image with 512 MB of memory and no swap, like a small free server,
# then indexes a long PDF and asks a question. Usage: sh scripts/small_server.sh <image>
set -eu
url=http://localhost:8010/api
trap 'docker rm -f small >/dev/null 2>&1' EXIT
docker run -d --name small --memory 512m --memory-swap 512m -p 8010:8000 "$1" >/dev/null

for _ in $(seq 60); do curl -sf $url/health >/dev/null && break; sleep 1; done
curl -sf $url/health | grep bge-small

docker exec small python -c "
import pymupdf
words = 'the committee reviewed how each station stores energy before the winter season and what every repair costs '.split()
doc = pymupdf.open()
for n in range(200):
    text = ' '.join(words[(i * (n + 3)) % len(words)] for i in range(420))
    doc.new_page().insert_textbox((50, 50, 550, 800), f'Page {n}. {text}. The code for station {n} is K{n * 37}.', fontsize=10)
doc.save('/tmp/long.pdf')"
docker cp small:/tmp/long.pdf /tmp/long.pdf >/dev/null

curl -sf -c /tmp/cookies -F file=@/tmp/long.pdf $url/documents/upload >/dev/null
started=$(date +%s)
for _ in $(seq 300); do
  list=$(curl -sf -b /tmp/cookies $url/documents)
  case $list in *'"ready"'*|*'"failed"'*) break;; esac
  sleep 1
done
echo "$list" | grep '"ready"'
echo "Indexed 200 pages in $(($(date +%s) - started)) seconds"

curl -sfN -b /tmp/cookies -H 'content-type: application/json' $url/chat/stream \
  -d '{"messages":[{"role":"user","content":"What is the code for station 120?"}]}' | grep -m1 -o K4440
docker exec small sh -c 'cat /sys/fs/cgroup/memory.peak' | awk '{printf "Peak memory: %d MB of 512 (file cache included)\n", $1 / 1048576}'
docker exec small sh -c 'grep VmHWM /proc/1/status'
test "$(docker inspect -f '{{.State.OOMKilled}} {{.RestartCount}}' small)" = "false 0"

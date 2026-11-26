#!/usr/bin/env bash
# Serve sample clips as fake cameras for live testing.
#
#   tools/fake_rtsp.sh [clip1.mp4 clip2.mp4 ...]     (default: every tools/samples/*.mp4)
#
# Preferred: mediamtx RTSP server + one looping ffmpeg publisher per clip:
#     rtsp://127.0.0.1:8554/cam1, rtsp://127.0.0.1:8554/cam2, ...
# mediamtx is taken from PATH or downloaded once from its GitHub release into tools/bin/,
# with the SHA-256 checked against the release's checksums.sha256 file.
#
# Fallback (download blocked / no checksum match / FALLBACK=mjpeg): ffmpeg serves each clip as
# MJPEG over HTTP, one port per camera (source_type "mjpeg"):
#     http://127.0.0.1:8081/cam1.mjpg, http://127.0.0.1:8082/cam2.mjpg, ...
# ffmpeg's `-listen 1` serves ONE client per process; the script restarts it after each
# disconnect, so reconnects work but two viewers of the same camera do not.
#
# Ctrl-C stops everything.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="$HERE/bin"
MTX_VERSION="${MTX_VERSION:-v1.21.4}"
RTSP_PORT="${RTSP_PORT:-8554}"
HTTP_BASE_PORT="${HTTP_BASE_PORT:-8081}"
mkdir -p "$BIN"

clips=("$@")
if [ ${#clips[@]} -eq 0 ]; then
  for f in "$HERE"/samples/*.mp4; do [ -e "$f" ] && clips+=("$f"); done
fi
if [ ${#clips[@]} -eq 0 ]; then
  echo "no clips: run tools/get_samples.sh first" >&2
  exit 1
fi
command -v ffmpeg >/dev/null || { echo "ffmpeg is required" >&2; exit 1; }

pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null; done; wait 2>/dev/null; }
trap cleanup EXIT INT TERM

get_mediamtx() {
  if command -v mediamtx >/dev/null; then command -v mediamtx; return 0; fi
  if [ -x "$BIN/mediamtx" ]; then echo "$BIN/mediamtx"; return 0; fi
  local arch
  case "$(uname -m)" in
    x86_64) arch=amd64 ;; aarch64|arm64) arch=arm64 ;; armv7l) arch=armv7 ;; *) return 1 ;;
  esac
  local name="mediamtx_${MTX_VERSION}_linux_${arch}.tar.gz"
  local base="https://github.com/bluenviron/mediamtx/releases/download/${MTX_VERSION}"
  local tmp; tmp="$(mktemp -d)"
  echo "downloading $name ..." >&2
  if ! curl -fsSL --max-time 300 -o "$tmp/$name" "$base/$name" \
     || ! curl -fsSL --max-time 60 -o "$tmp/checksums.sha256" "$base/checksums.sha256"; then
    echo "mediamtx download failed" >&2; rm -rf "$tmp"; return 1
  fi
  local want got
  want="$(grep -E " \*?$name\$" "$tmp/checksums.sha256" | awk '{print $1}')"
  got="$(sha256sum "$tmp/$name" | awk '{print $1}')"
  if [ -z "$want" ] || [ "$want" != "$got" ]; then
    echo "mediamtx checksum mismatch (want '$want', got '$got')" >&2; rm -rf "$tmp"; return 1
  fi
  tar -xzf "$tmp/$name" -C "$tmp" mediamtx && mv "$tmp/mediamtx" "$BIN/mediamtx" && chmod +x "$BIN/mediamtx"
  rm -rf "$tmp"
  echo "$BIN/mediamtx"
}

serve_rtsp() {
  local mtx="$1"
  # minimal config: RTSP only, any path may be published and read
  cat > "$BIN/mediamtx.yml" <<EOF
rtspAddress: :$RTSP_PORT
rtmp: no
hls: no
webrtc: no
srt: no
api: no
paths:
  all_others:
EOF
  "$mtx" "$BIN/mediamtx.yml" >"$BIN/mediamtx.log" 2>&1 &
  pids+=($!)
  sleep 1.5
  local i=1
  for c in "${clips[@]}"; do
    # the samples are H.264 already, so the stream is copied (no re-encode)
    ( while true; do
        ffmpeg -hide_banner -loglevel error -re -stream_loop -1 -c:v h264 -i "$c" -an -c:v copy \
          -f rtsp -rtsp_transport tcp "rtsp://127.0.0.1:$RTSP_PORT/cam$i" || sleep 2
      done ) &
    pids+=($!)
    echo "cam$i: rtsp://127.0.0.1:$RTSP_PORT/cam$i  ($(basename "$c"))"
    i=$((i + 1))
  done
}

serve_mjpeg() {
  local i=1
  for c in "${clips[@]}"; do
    local port=$((HTTP_BASE_PORT + i - 1))
    ( while true; do
        # force the native H.264 decoder: some distro builds default to a stub libopenh264
        ffmpeg -hide_banner -loglevel error -re -stream_loop -1 -c:v h264 -i "$c" -an -q:v 5 \
          -f mpjpeg -listen 1 "http://127.0.0.1:$port/cam$i.mjpg" || sleep 1
      done ) &
    pids+=($!)
    echo "cam$i: http://127.0.0.1:$port/cam$i.mjpg  (mjpeg, $(basename "$c"))"
    i=$((i + 1))
  done
}

if [ "${FALLBACK:-}" != "mjpeg" ] && mtx="$(get_mediamtx)"; then
  echo "serving ${#clips[@]} clip(s) over RTSP with $mtx"
  serve_rtsp "$mtx"
else
  echo "mediamtx unavailable: serving ${#clips[@]} clip(s) as MJPEG over HTTP with ffmpeg"
  serve_mjpeg
fi
echo "Ctrl-C to stop"
wait

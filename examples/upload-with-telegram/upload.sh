#!/usr/bin/env bash
# Jalankan sebagai user Linux yang sudah mengatur remote rclone.
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

mode="${1:-upload}"
case "$mode" in
  upload|--dry-run|--test-notification) ;;
  *) printf '%s\n' 'Pemakaian: bash upload.sh [--dry-run|--test-notification]' >&2; exit 2 ;;
esac
[[ "$#" -le 1 ]] || { printf '%s\n' 'Terlalu banyak argumen.' >&2; exit 2; }
[[ -f .env ]] || { printf '%s\n' 'Salin .env.example ke .env dan isi konfigurasinya.' >&2; exit 2; }

# .env berformat Bash; muat hanya file konfigurasi milik sendiri.
set -a
source .env
set +a

command -v python3 >/dev/null || { printf '%s\n' 'Python 3 belum tersedia.' >&2; exit 2; }
NOTIFY_ON="${NOTIFY_ON:-all}"
case "$NOTIFY_ON" in
  all|failed|success) ;;
  *) printf '%s\n' 'NOTIFY_ON harus all, failed, atau success.' >&2; exit 2 ;;
esac
if [[ "$mode" != '--dry-run' ]]; then
  : "${TELEGRAM_BOT_TOKEN:?Isi TELEGRAM_BOT_TOKEN di .env}"
  : "${TELEGRAM_CHAT_ID:?Isi TELEGRAM_CHAT_ID di .env}"
fi

notify() {
  # Token dibaca dari environment oleh Python, bukan argumen proses/URL di log.
  python3 - "$1" <<'PY'
import json
import os
import sys
import urllib.parse
import urllib.request

try:
    fields = {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": sys.argv[1]}
    topic = os.environ.get("TELEGRAM_MESSAGE_THREAD_ID", "")
    if topic:
        fields["message_thread_id"] = topic
    request = urllib.request.Request(
        "https://api.telegram.org/bot" + os.environ["TELEGRAM_BOT_TOKEN"] + "/sendMessage",
        data=urllib.parse.urlencode(fields).encode(),
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("ok") is not True:
        raise ValueError("Telegram rejected request")
except Exception:
    # Jangan cetak exception: URL request dapat berisi token bot.
    print("Notifikasi Telegram gagal. Periksa koneksi, token, Chat ID, dan izin bot.", file=sys.stderr)
    sys.exit(1)
PY
}

if [[ "$mode" == '--test-notification' ]]; then
  notify '✅ Tes notifikasi upload RustFS berhasil. Tidak ada file yang diupload.'
  exit 0
fi

command -v rclone >/dev/null || { printf '%s\n' 'rclone belum tersedia pada PATH.' >&2; exit 2; }
: "${SOURCE_DIR:?Isi SOURCE_DIR di .env}"
: "${DESTINATION:?Isi DESTINATION di .env}"
[[ "$SOURCE_DIR" == /* ]] || { printf '%s\n' 'SOURCE_DIR harus berupa path absolut.' >&2; exit 2; }
[[ "$DESTINATION" == ?*:?* ]] || { printf '%s\n' 'DESTINATION harus remote_name:bucket_name[/prefix].' >&2; exit 2; }
LOG_FILE="${LOG_FILE:-logs/upload.log}"
mkdir -p -- "$(dirname -- "$LOG_FILE")"
args=(copy "$SOURCE_DIR" "$DESTINATION" --progress --log-file "$LOG_FILE" --log-level INFO)
if [[ -n "${RCLONE_CONFIG_FILE:-}" ]]; then
  args+=(--config "$RCLONE_CONFIG_FILE")
fi
if [[ "$mode" == '--dry-run' ]]; then
  rclone "${args[@]}" --dry-run
  exit 0
fi

started_at=$(date +%s)
result=0
if rclone "${args[@]}"; then
  status='✅ Upload RustFS berhasil'
else
  result=$?
  status='❌ Upload RustFS gagal / belum selesai'
fi
duration=$(( $(date +%s) - started_at ))
printf '%s (exit code: %s, durasi: %s detik)\n' "$status" "$result" "$duration"

if [[ "$NOTIFY_ON" == all || ( "$NOTIFY_ON" == failed && "$result" -ne 0 ) || ( "$NOTIFY_ON" == success && "$result" -eq 0 ) ]]; then
  message="$status
Server: $(hostname)
Tujuan: $DESTINATION
Durasi: $duration detik
Exit code: $result"
  # Pertahankan exit code upload walaupun pengiriman Telegram gagal.
  if ! notify "$message"; then
    printf '%s\n' 'Hasil upload tetap mengikuti exit code rclone di atas.' >&2
  fi
fi

exit "$result"

#!/usr/bin/env bash
set -e

echo "=== ANTIGRAVITY CONVERSATION RESTORE HELPER ==="
echo "Kiểm tra tiến trình Antigravity..."

if pgrep -f "antigravity-ide" > /dev/null; then
    echo "⚠️  CẢNH BÁO: Antigravity IDE đang chạy!"
    echo "Vui lòng đóng hẳn Antigravity IDE (File -> Exit) trước khi chạy script này."
    echo "Nếu muốn đóng ngay lập tức bằng lệnh, bạn có thể chạy: pkill -f antigravity-ide"
    exit 1
fi

echo "Antigravity IDE đã đóng. Bắt đầu khôi phục index..."
python3 /home/tu/Documents/AutoCAB/cloud-impact-lab/rebuild_conversations_official.py
echo "✅ Hoàn tất! Hãy mở lại Antigravity IDE để xem kết quả."

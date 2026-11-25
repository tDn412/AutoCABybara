-- Sample notes for local runs (make seed). FAKE data only: no real names, phone numbers
-- or e-mails. Fixed ids + ON CONFLICT DO NOTHING: running it again changes nothing.
-- Note ...0001 is the example input of the note-resend task (modules/notes/dto.py).
INSERT INTO notes (note_id, title, body, created_by, created_at, updated_at) VALUES
  ('00000000-0000-4000-8000-000000000001', 'Báo cáo ca trực sáng',
   'Không có sự cố lớn. 2 cảnh báo nhiệt độ ở trạm HNI-001 đã tự hết.',
   'nguyen.van.a', now() - interval '1 hour', now() - interval '1 hour'),
  ('00000000-0000-4000-8000-000000000002', 'Lịch bảo dưỡng máy phát tháng 11',
   'Trạm HCM-014, HCM-022: thứ Ba và thứ Năm, 8h–11h.',
   'tran.thi.b', now() - interval '5 hours', now() - interval '4 hours'),
  ('00000000-0000-4000-8000-000000000003', 'Ghi chú họp giao ban',
   '- Rà soát cảnh báo lặp
- Cập nhật danh bạ trực đêm',
   'nguyen.van.a', now() - interval '1 day', now() - interval '1 day'),
  ('00000000-0000-4000-8000-000000000004', 'Checklist kiểm tra điều hòa',
   'Nhiệt độ phòng máy, lọc gió, tiếng ồn bất thường.',
   'le.van.c', now() - interval '2 days', now() - interval '2 days'),
  ('00000000-0000-4000-8000-000000000005', 'Mẫu dữ liệu 100% giả',
   'Dùng để thử ô tìm kiếm với ký tự đặc biệt: 100%, a_b, "ngoặc kép".',
   'nguyen.van.a', now() - interval '3 days', now() - interval '3 days'),
  ('00000000-0000-4000-8000-000000000006', 'Tổng kết sự cố mất điện lưới',
   'Thời gian mất điện 45 phút, máy phát chạy ổn định.',
   'pham.thi.d', now() - interval '6 days', now() - interval '6 days'),
  ('00000000-0000-4000-8000-000000000007', 'Kế hoạch thay ắc quy quý 4',
   '',
   'tran.thi.b', now() - interval '10 days', now() - interval '10 days'),
  ('00000000-0000-4000-8000-000000000008', 'Ghi chú cũ',
   'Bản ghi cũ hơn 7 ngày, không tính vào số liệu "7 ngày qua".',
   'admin.only', now() - interval '30 days', now() - interval '30 days')
ON CONFLICT (note_id) DO NOTHING;

import sqlite3
import unittest
from unittest.mock import MagicMock

from main import get_public_scheduled_requests


class PublicCalendarTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE HOC_PHAN (MaHocPhan, TenHocPhan);
            CREATE TABLE NHOM (MaNhom, TenNhom);
            CREATE TABLE NGUOI_DUNG (MaNguoiDung, TenNguoiDung);
            CREATE TABLE LOP_HOC_PHAN (MaLopHocPhan, MaGiangVien, MaHocKy, MaHocPhan, MaNhom);
            CREATE TABLE TUAN_HOC (MaTuanHoc, MaHocKy, NgayBatDau);
            CREATE TABLE LICH_THUC_HANH (
                MaLichThucHanh, MaLopHocPhan, MaTuanHoc, MaThu, MaBuoi,
                MaPhong, MaTrangThai, NgayThucHanh DATE
            );
            INSERT INTO HOC_PHAN VALUES (1, 'Tin hoc');
            INSERT INTO NHOM VALUES (1, '01');
            INSERT INTO NGUOI_DUNG VALUES (10, 'Giang vien A'), (20, 'Giang vien B');
            INSERT INTO LOP_HOC_PHAN VALUES (1, 10, 1, 1, 1), (2, 20, 1, 1, 1), (3, 10, 2, 1, 1);
            INSERT INTO TUAN_HOC VALUES (99, 1, '2026-11-02'), (11, 1, '2026-11-09'), (21, 2, '2027-01-04');
            INSERT INTO LICH_THUC_HANH VALUES
                (1, 1, 99, 3, 1, 101, 2, NULL),
                (2, 1, 11, 5, 2, 102, 2, '2026-11-12'),
                (3, 2, 99, 3, 1, 103, 2, NULL),
                (4, 3, 21, 2, 1, 101, 2, NULL),
                (5, 1, 99, 3, 1, 101, 0, NULL),
                (6, 1, 99, 4, 1, 101, 1, NULL),
                (7, 1, 99, 5, 1, 101, 3, NULL),
                (8, 1, 99, 6, 1, NULL, 2, NULL),
                (9, 1, 21, 2, 1, 101, 2, NULL);
        """)
        self.conn = MagicMock()
        self.cursor = self.conn.cursor.return_value

        def execute(query, params):
            result = self.db.execute(query.replace('%s', '?'), params)
            self.cursor.fetchall.return_value = [dict(row) for row in result]

        self.cursor.execute.side_effect = execute

    def test_only_scheduled_rooms_in_matching_semester_are_public(self):
        rows = get_public_scheduled_requests(self.conn, 1)
        self.assertEqual([row['MaYeuCau'] for row in rows], [1, 3, 2])
        self.assertEqual(rows[1]['TenGiangVien'], 'Giang vien B')
        self.assertEqual(rows[0]['NhomHocPhan'], '01')
        self.cursor.close.assert_called_once()

    def test_recurring_rows_are_scoped_to_their_actual_week(self):
        row = get_public_scheduled_requests(self.conn, 1)[0]
        self.assertTrue(row['LaLichDinhKy'])
        self.assertEqual(row['MaTuanHoc'], 99)
        self.assertEqual(row['MaTuanBatDau'], 99)
        self.assertEqual(row['MaTuanKetThuc'], 99)
        self.assertEqual(row['DanhSachThu'], '3')
        self.assertEqual(row['DanhSachNgay'], '')

    def test_specific_date_is_serializable_for_existing_calendar_script(self):
        row = get_public_scheduled_requests(self.conn, 1)[2]
        self.assertFalse(row['LaLichDinhKy'])
        self.assertEqual(row['DanhSachNgay'], '2026-11-12')
        self.assertEqual(row['MaPhong'], 102)

    def test_empty_semester(self):
        self.assertEqual(get_public_scheduled_requests(self.conn, 999), [])

    def test_cursor_closes_on_query_error(self):
        self.cursor.execute.side_effect = RuntimeError('query failed')
        with self.assertRaises(RuntimeError):
            get_public_scheduled_requests(self.conn, 1)
        self.cursor.close.assert_called_once()

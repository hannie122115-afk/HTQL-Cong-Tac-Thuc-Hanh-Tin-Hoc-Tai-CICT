from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from psycopg2.extras import RealDictCursor

from database import get_connection


def get_report_schedule_impact(report_id: int, *, today: date | None = None):
    """Compute current impacts; neither report snapshots nor highlight flags are saved."""
    today = today or datetime.now(timezone(timedelta(hours=7))).date()
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cursor.execute(
            """
                SELECT p.MaPhong AS "roomId", p.TenPhong AS "roomName",
                       p.TinhTrangPhong AS "roomStatus",
                       COUNT(mt.MaMayTinh) FILTER (WHERE mt.TinhTrangMay = 1)
                           AS "availableMachines"
                FROM BAO_CAO_TINH_TRANG bc
                JOIN PHONG p ON p.MaPhong = bc.MaPhong
                LEFT JOIN MAY_TINH mt ON mt.MaPhong = p.MaPhong
                WHERE bc.MaBaoCao = %s
                GROUP BY p.MaPhong, p.TenPhong, p.TinhTrangPhong
            """,
            (report_id,),
        )
        room = cursor.fetchone()
        if room is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy báo cáo.")
        cursor.execute(
            """
                SELECT lth.MaLichThucHanh AS "scheduleId",
                       (
                           SELECT MIN(original.MaLichThucHanh)
                           FROM LICH_THUC_HANH original
                           WHERE original.MaLopHocPhan = lth.MaLopHocPhan
                             AND original.LoaiYeuCau = lth.LoaiYeuCau
                             AND original.MaBuoi = lth.MaBuoi
                             AND original.NgayYeuCau = lth.NgayYeuCau
                             AND original.GhiChu IS NOT DISTINCT FROM lth.GhiChu
                             AND (CASE WHEN original.LoaiYeuCau = 'khac'
                                       THEN original.NgayThucHanh END)
                                 IS NOT DISTINCT FROM
                                 (CASE WHEN lth.LoaiYeuCau = 'khac'
                                       THEN lth.NgayThucHanh END)
                       ) AS "requiredId",
                       lth.MaPhong AS "roomId", lth.MaTuanHoc AS "weekId",
                       lth.MaThu - 2 AS "day", lth.MaBuoi AS "session",
                       hp.MaHocPhan AS "courseCode", hp.TenHocPhan AS "courseName",
                       nh.TenNhom AS "groupName", gv.TenNguoiDung AS "teacherName",
                       lhp.SiSo AS "classSize",
                       COALESCE(lth.NgayThucHanh, th.NgayBatDau + (lth.MaThu - 2)) AS "date",
                       th.TenTuanHoc AS "weekName", th.NgayBatDau AS "weekStart",
                       th.NgayKetThuc AS "weekEnd"
                FROM LICH_THUC_HANH lth
                JOIN LOP_HOC_PHAN lhp ON lhp.MaLopHocPhan = lth.MaLopHocPhan
                JOIN HOC_PHAN hp ON hp.MaHocPhan = lhp.MaHocPhan
                JOIN NHOM nh ON nh.MaNhom = lhp.MaNhom
                JOIN NGUOI_DUNG gv ON gv.MaNguoiDung = lhp.MaGiangVien
                JOIN TUAN_HOC th ON th.MaTuanHoc = lth.MaTuanHoc
                WHERE lth.MaPhong = %s AND lth.MaTrangThai = 2
                  AND COALESCE(lth.NgayThucHanh, th.NgayBatDau + (lth.MaThu - 2)) > %s
                  AND (%s <> 1 OR lhp.SiSo > %s)
                ORDER BY "date", lth.MaBuoi, lth.MaLichThucHanh
            """,
            (room["roomId"], today, room["roomStatus"], room["availableMachines"]),
        )
        schedules = [dict(row) for row in cursor.fetchall()]
        requests = {}
        weeks = {}
        for row in schedules:
            for field in ("date", "weekStart", "weekEnd"):
                if isinstance(row[field], date):
                    row[field] = row[field].isoformat()
            requests.setdefault(row["requiredId"], {
                key: row[key] for key in (
                    "requiredId", "courseCode", "courseName", "groupName", "teacherName", "classSize"
                )
            })
            weeks.setdefault(row["weekId"], {
                "id": row["weekId"], "name": row["weekName"],
                "start": row.pop("weekStart"), "end": row.pop("weekEnd"),
            })
        return {
            "reportId": report_id, "roomId": room["roomId"], "roomName": room["roomName"],
            "today": today.isoformat(), "requests": list(requests.values()),
            "schedules": schedules, "weeks": list(weeks.values()),
            "calendarUrl": f"/admin/calendar?report_id={report_id}" if schedules else None,
        }
    finally:
        cursor.close()
        conn.close()

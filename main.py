from fastapi import FastAPI, Request, Form
from fastapi.templating import Jinja2Templates
from database import get_connection
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from routers.auth import router as auth_router
from routers.admin import router as admin_router
from routers.staff import router as staff_router
from routers.teacher import router as teacher_router
from fastapi.staticfiles import StaticFiles
from psycopg2.extras import RealDictCursor

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
app.add_middleware(SessionMiddleware, secret_key="122115")
templates = Jinja2Templates(directory="templates")

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(staff_router)
app.include_router(teacher_router)


@app.get("/")
@app.get("/index.html")
def home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


# ================ LICH TOAN BO ===========


def get_public_scheduled_requests(conn, semester_id):
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cursor.execute(
            """
                SELECT
                    lth.MaLichThucHanh AS "MaYeuCau",
                    lth.MaPhong AS "MaPhong",
                    lth.MaTuanHoc AS "MaTuanHoc",
                    lth.MaThu AS "Thu",
                    lth.MaBuoi AS "BuoiThucHanh",
                    lth.NgayThucHanh AS "NgayThucHanh",
                    hp.TenHocPhan AS "TenHocPhan",
                    CONCAT(lhp.MaHocPhan, LPAD(lhp.MaNhom::text, GREATEST(2, LENGTH(lhp.MaNhom::text)), '0')) AS "MaLopHienThi",
                    n.TenNhom AS "NhomHocPhan",
                    CONCAT_WS(' ',
                    CASE WHEN nd.MaHocHam <> 0 THEN NULLIF(RTRIM(BTRIM(hh.TenVietTat), '.'), '') || '.' END,
                    CASE WHEN nd.MaHocVi <> 0 THEN NULLIF(RTRIM(BTRIM(hv.TenVietTat), '.'), '') || '.' END,
                    nd.TenNguoiDung) AS "TenGiangVien"
                FROM LICH_THUC_HANH lth
                JOIN LOP_HOC_PHAN lhp ON lhp.MaLopHocPhan = lth.MaLopHocPhan
                JOIN HOC_PHAN hp ON hp.MaHocPhan = lhp.MaHocPhan
                JOIN NHOM n ON n.MaNhom = lhp.MaNhom
                JOIN NGUOI_DUNG nd ON nd.MaNguoiDung = lhp.MaGiangVien
                LEFT JOIN HOC_HAM hh ON hh.MaHocHam = nd.MaHocHam
                LEFT JOIN HOC_VI hv ON hv.MaHocVi = nd.MaHocVi
                JOIN TUAN_HOC th ON th.MaTuanHoc = lth.MaTuanHoc
                WHERE lhp.MaHocKy = %s
                  AND th.MaHocKy = lhp.MaHocKy
                  AND lth.MaTrangThai = 2
                  AND lth.MaPhong IS NOT NULL
                ORDER BY th.NgayBatDau, lth.MaThu, lth.MaBuoi, lth.MaLichThucHanh
            """,
            (semester_id,),
        )
        schedules = cursor.fetchall()
        for schedule in schedules:
            practice_date = schedule.pop("NgayThucHanh")
            weekday = schedule.pop("Thu")
            # The public calendar still consumes these occurrence fields.
            schedule["LaLichDinhKy"] = practice_date is None
            schedule["MaTuanBatDau"] = schedule["MaTuanHoc"]
            schedule["MaTuanKetThuc"] = schedule["MaTuanHoc"]
            schedule["DanhSachThu"] = str(weekday) if weekday is not None else ""
            schedule["DanhSachNgay"] = (
                practice_date.isoformat() if practice_date else ""
            )
        return schedules
    finally:
        cursor.close()


@app.get("/calendar")
def show_public_calendar(request: Request):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
            SELECT MaHocKy, TenHocKy, NamHoc
            FROM HOC_KY
            WHERE CURRENT_DATE BETWEEN NgayBatDau AND NgayKetThuc
            LIMIT 1
        """)
    semester = cursor.fetchone()

    weeks = []
    scheduled = []
    if semester:
        cursor.execute(
            """
                SELECT MaTuanHoc, TenTuanHoc, NgayBatDau, NgayKetThuc
                FROM TUAN_HOC
                WHERE MaHocKy = %s
                ORDER BY NgayBatDau
            """,
            (semester[0],),
        )
        weeks = [
            {
                "id": week[0],
                "name": week[1],
                "start": week[2].strftime("%Y-%m-%d"),
                "end": week[3].strftime("%Y-%m-%d"),
            }
            for week in cursor.fetchall()
        ]

        scheduled = get_public_scheduled_requests(conn, semester[0])

    cursor.execute("SELECT MaPhong, TenPhong FROM PHONG ORDER BY TenPhong")
    rooms = cursor.fetchall()
    cursor.close()
    conn.close()

    sessions = [
        {"id": 1, "name": "Sáng", "icon": "fa-sun", "time": "07:00 - 11:00"},
        {"id": 2, "name": "Chiều", "icon": "fa-cloud-sun", "time": "13:30 - 17:00"},
        {"id": 3, "name": "Tối", "icon": "fa-moon", "time": "18:20 - 20:00"},
    ]
    for session in sessions:
        session["rooms"] = rooms

    return templates.TemplateResponse(
        request=request,
        name="calendar.html",
        context={
            "semester": semester,
            "weeks": weeks,
            "all_scheduled": scheduled,
            "calendar_sessions": sessions,
        },
    )

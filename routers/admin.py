from fastapi import APIRouter, Request, Form, Query, Body, HTTPException
from fastapi.templating import Jinja2Templates
from fastapi.responses import JSONResponse, RedirectResponse
from pwdlib import PasswordHash
from typing import List, Optional
from datetime import date
from datetime import datetime, timedelta
from psycopg2.extras import RealDictCursor
from psycopg2 import Error as DatabaseError
from psycopg2.errors import ForeignKeyViolation, UniqueViolation
from urllib.parse import quote
import re, secrets, string, hashlib, os, hmac
from datetime import datetime, date, timedelta

from email_service import send_account_email
from aiosmtplib.errors import SMTPAuthenticationError, SMTPConnectError, SMTPRecipientsRefused
from database import get_connection
from report_impact_service import get_report_schedule_impact
from notification_service import (
    NOTIFICATION_TYPE_SCHEDULE,
    NOTIFICATION_TYPE_SCHEDULE_REQUEST,
    NOTIFICATION_TYPE_STATUS_REPORT,
    get_unread_notification_types,
    get_schedule_notification_accounts,
    mark_notifications_read,
    notify_schedule_recipients,
    insert_notification,
)
from routers.authorization import has_permission

router = APIRouter()

def admin_notification_context(request: Request):
    if request.session.get("role") != 2:
        return {}
    unread = get_unread_notification_types(request.session.get("accountId"))
    return {
        "has_unread_reports": NOTIFICATION_TYPE_STATUS_REPORT in unread,
        "has_unread_requests": NOTIFICATION_TYPE_SCHEDULE_REQUEST in unread,
    }


templates = Jinja2Templates(directory="templates", context_processors=[admin_notification_context])


# ====================================Trang chu========================


def get_user_by_id(accountId):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT MaNguoiDung, TenNguoiDung, SoDienThoai, Email,
                   GioiTinh, NgaySinh, MaTaiKhoan, MaVaiTro
            FROM NGUOI_DUNG
            WHERE MaTaiKhoan = %s
                AND MaVaiTro = 2
        """,
        (accountId,),
    )

    user = cursor.fetchone()

    cursor.close()
    conn.close()

    return user


@router.get("/admin")
@router.get("/admin/index.html")
def show_admin(request: Request):
    if not has_permission(request, "xem_trang_chu_quan_tri"):
        return RedirectResponse(url="/login", status_code=303)

    user = get_user_by_id(request.session.get("accountId"))
    avt = request.session.get("avt")

    return templates.TemplateResponse(
        request=request,
        name="admin/index.html",
        context={
            "user": user,
            "avt": avt,
        },
    )


# ====================================Cau hinh may========================
def get_config(per_page, offset, keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT *
            FROM CAU_HINH
            WHERE 
                Cpu ILIKE %s
                OR Ram ILIKE %s
                OR OCung ILIKE %s
            ORDER BY MaCauHinh DESC
            LIMIT %s OFFSET %s
        """,
        (
            f"%{keyword}%",
            f"%{keyword}%",
            f"%{keyword}%",
            per_page,
            offset,
        ),
    )

    configs = cursor.fetchall()

    cursor.close()
    conn.close()

    return configs


def get_sum_config(keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT COUNT(MaCauHinh)
            FROM CAU_HINH
            WHERE 
                Cpu ILIKE %s
                OR Ram ILIKE %s
                OR OCung ILIKE %s
        """,
        (
            f"%{keyword}%",
            f"%{keyword}%",
            f"%{keyword}%",
        ),
    )

    config = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return config


def get_all_room():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT *
            FROM PHONG
        """,
    )

    rooms = cursor.fetchall()

    cursor.close()
    conn.close()

    return rooms


@router.get("/admin/config")
def show_admin_config(
    request: Request,
    page: int = 1,
    keyword: str = "",
):
    if not has_permission(request, "quan_ly_cau_hinh"):
        return RedirectResponse(url="/login", status_code=303)

    user = get_user_by_id(request.session.get("accountId"))
    avt = request.session.get("avt")
    success = request.session.pop("success", None)
    error = request.session.pop("error", None)

    per_page = 10  # moi bang hien 10 dong
    offset = (page - 1) * per_page
    configs = get_config(per_page, offset, keyword)
    amount = get_sum_config(keyword)

    return templates.TemplateResponse(
        request=request,
        name="admin/config.html",
        context={
            "configs": configs,
            "page": page,
            "user": user,
            "avt": avt,
            "amount": amount,
            "per_page": per_page,
            "keyword": keyword,
            "success": success,
            "error": error,
        },
    )


@router.post("/admin/config")
def add_config(
    request: Request,
    cpu: str = Form(""),
    ram: str = Form(""),
    hard_drive: str = Form(""),
    screen_card: str = Form(""),
):
    if not has_permission(request, "quan_ly_cau_hinh"):
        return RedirectResponse(url="/login", status_code=303)
    values = tuple(value.strip() for value in (cpu, ram, hard_drive, screen_card))
    if not all(values):
        request.session["error"] = "Vui lòng nhập đầy đủ thông tin cấu hình!"
        return RedirectResponse(url="/admin/config", status_code=303)
    if any(len(value) > limit for value, limit in zip(values, (100, 50, 100, 100))):
        request.session["error"] = "Thông tin cấu hình vượt quá độ dài cho phép."
        return RedirectResponse(url="/admin/config", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO CAU_HINH (Cpu, Ram, OCung, CardManHinh) VALUES (%s, %s, %s, %s)",
            values,
        )
        conn.commit()
        request.session["success"] = "Thêm cấu hình thành công!"
    except DatabaseError:
        conn.rollback()
        request.session["error"] = "Không thể thêm cấu hình. Vui lòng thử lại."
    finally:
        cursor.close()
        conn.close()
    return RedirectResponse(url="/admin/config", status_code=303)


@router.post("/admin/config/{config_id}/delete")
def delete_config(
    request: Request,
    config_id: int,
):
    if not has_permission(request, "quan_ly_cau_hinh"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            DELETE FROM CAU_HINH_PHAN_MEM
            WHERE MaCauHinh = %s
            """,
            (config_id,),
        )

        cursor.execute(
            """
            DELETE FROM CAU_HINH
            WHERE MaCauHinh = %s
            """,
            (config_id,),
        )

        if cursor.rowcount == 0:
            conn.rollback()
            request.session["success"] = "Cấu hình không tồn tại."
        else:
            conn.commit()
            request.session["success"] = "Xóa cấu hình thành công!"

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

    return RedirectResponse(
        url="/admin/config",
        status_code=303,
    )


# ====================================Chi tiet cau hinh may========================


def get_program(keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT *
            FROM PHAN_MEM
            WHERE 
                TenPhanMem ILIKE %s
                OR NhaPhatHanh ILIKE %s
            ORDER BY MaPhanMem DESC
        """,
        (
            f"%{keyword}%",
            f"%{keyword}%",
        ),
    )

    programs = cursor.fetchall()

    cursor.close()
    conn.close()

    return programs


def get_sum_config_program(config_id, keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT COUNT(*)
            FROM CAU_HINH_PHAN_MEM chpm
            JOIN PHAN_MEM pm
                ON chpm.MaPhanMem = pm.MaPhanMem
            WHERE chpm.MaCauHinh = %s
            AND (
                pm.TenPhanMem ILIKE %s
                OR pm.NhaPhatHanh ILIKE %s
            )
        """,
        (
            config_id,
            f"%{keyword}%",
            f"%{keyword}%",
        ),
    )

    amount = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return amount


def get_config_program(
    config_id,
    per_page,
    offset,
    keyword,
):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT pm.*
            FROM CAU_HINH_PHAN_MEM chpm
            JOIN PHAN_MEM pm
                ON chpm.MaPhanMem = pm.MaPhanMem
            WHERE chpm.MaCauHinh = %s
            AND (
                pm.TenPhanMem ILIKE %s
                OR pm.NhaPhatHanh ILIKE %s
            )
            ORDER BY pm.MaPhanMem DESC
            LIMIT %s OFFSET %s
        """,
        (
            config_id,
            f"%{keyword}%",
            f"%{keyword}%",
            per_page,
            offset,
        ),
    )

    config_programs = cursor.fetchall()

    cursor.close()
    conn.close()

    return config_programs


@router.get("/admin/config/{config_id}")
def show_admin_config_detail(
    request: Request,
    config_id: int,
    keyword: str = "",
    page: int = 1,
):
    if not has_permission(request, "quan_ly_cau_hinh"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT *
            FROM CAU_HINH
            WHERE MaCauHinh = %s
        """,
        (config_id,),
    )
    config = cursor.fetchone()

    cursor.execute(
        """
            SELECT MaPhong, TenPhong, MaCauHinh
            FROM PHONG
            WHERE 
                MaCauHinh = %s
                OR MaCauHinh IS NULL
            ORDER BY TenPhong
            """,
        (config_id,),
    )
    select_rooms = cursor.fetchall()

    cursor.execute(
        """
            SELECT MaPhong, TenPhong, MaCauHinh
            FROM PHONG
            ORDER BY TenPhong
        """,
    )
    rooms = cursor.fetchall()

    user = get_user_by_id(request.session.get("accountId"))
    avt = request.session.get("avt")

    success = request.session.pop("success", None)

    per_page = 5  # moi bang hien 5 dong
    offset = (page - 1) * per_page
    # table program full
    programs = get_program("")
    # table config program
    config_programs = get_config_program(
        config_id,
        per_page,
        offset,
        keyword,
    )
    amount = get_sum_config_program(
        config_id,
        keyword,
    )
    cursor.execute(
        "SELECT MaPhanMem FROM CAU_HINH_PHAN_MEM WHERE MaCauHinh = %s",
        (config_id,),
    )
    selected_program_ids = [row[0] for row in cursor.fetchall()]

    cursor.close()
    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/config-detail.html",
        context={
            "config": config,
            "user": user,
            "avt": avt,
            "rooms": rooms,
            "select_rooms": select_rooms,
            "success": success,
            "page": page,
            "amount": amount,
            "per_page": per_page,
            "keyword": keyword,
            "programs": programs,
            "config_programs": config_programs,
            "selected_program_ids": selected_program_ids,
        },
    )


@router.post("/admin/config/{config_id}")
def update_config(
    request: Request,
    config_id: int,
    cpu: str = Form(""),
    ram: str = Form(""),
    hard_drive: str = Form(""),
    screen_card: str = Form(""),
    rooms: List[int] = Form([]),
):
    if not has_permission(request, "quan_ly_cau_hinh"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE CAU_HINH
        SET Cpu = %s,
            Ram = %s,
            OCung = %s,
            CardManHinh = %s
        WHERE MaCauHinh = %s
        """,
        (
            cpu,
            ram,
            hard_drive,
            screen_card,
            config_id,
        ),
    )

    cursor.execute(
        """
        UPDATE PHONG
        SET MaCauHinh = NULL
        WHERE MaCauHinh = %s
        """,
        (config_id,),
    )

    if rooms:
        for room_id in rooms:
            cursor.execute(
                """
                UPDATE PHONG
                SET MaCauHinh = %s
                WHERE MaPhong = %s
                """,
                (
                    config_id,
                    room_id,
                ),
            )

    conn.commit()
    cursor.close()
    conn.close()

    request.session["success"] = "Cập nhật cấu hình thành công!"

    return RedirectResponse(
        url=f"/admin/config/{config_id}",
        status_code=303,
    )


@router.get("/admin/config/{config_id}/program/{program_id}/delete")
def delete_program_from_config(
    request: Request,
    config_id: int,
    program_id: int,
):
    if not has_permission(request, "quan_ly_cau_hinh"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            DELETE FROM CAU_HINH_PHAN_MEM
            WHERE MaCauHinh = %s
            AND MaPhanMem = %s
        """,
        (
            config_id,
            program_id,
        ),
    )

    conn.commit()
    cursor.close()
    conn.close()

    request.session["success"] = "Đã xóa phần mềm tương thích với cấu hình!"

    return RedirectResponse(
        url=f"/admin/config/{config_id}",
        status_code=303,
    )


@router.get("/admin/config/{config_id}/program/search")
def search_config_programs(request: Request, config_id: int, keyword: str = ""):
    if not has_permission(request, "quan_ly_cau_hinh"):
        raise HTTPException(
            status_code=403, detail="Bạn không có quyền quản lý cấu hình."
        )
    conn = get_connection()
    cursor = conn.cursor()
    try:
        term = f"%{keyword.strip()}%"
        cursor.execute(
            "SELECT MaPhanMem FROM PHAN_MEM WHERE TenPhanMem ILIKE %s "
            "OR PhienBan ILIKE %s OR NhaPhatHanh ILIKE %s "
            "OR ('PM' || MaPhanMem::text) ILIKE %s ORDER BY MaPhanMem DESC",
            (term, term, term, term),
        )
        return {"programIds": [row[0] for row in cursor.fetchall()]}
    finally:
        cursor.close()
        conn.close()


@router.post("/admin/config/{config_id}/program/save")
def save_config_program(
    request: Request,
    config_id: int,
    program_ids: list[int] = Form(default=[]),
):
    if not has_permission(request, "quan_ly_cau_hinh"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            DELETE FROM CAU_HINH_PHAN_MEM
            WHERE MaCauHinh = %s
        """,
        (config_id,),
    )

    for program_id in program_ids:
        cursor.execute(
            """
                INSERT INTO CAU_HINH_PHAN_MEM
                (MaCauHinh, MaPhanMem)
                VALUES (%s, %s)
            """,
            (config_id, program_id),
        )

    conn.commit()
    cursor.close()
    conn.close()

    request.session["success"] = "Cập nhật phần mềm thành công!"

    return RedirectResponse(
        url=f"/admin/config/{config_id}",
        status_code=303,
    )


# ====================================Phan mem========================


def get_programs(per_page, offset, keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT *
            FROM PHAN_MEM
            WHERE 
                TenPhanMem ILIKE %s
                OR NhaPhatHanh ILIKE %s
            ORDER BY MaPhanMem DESC
            LIMIT %s OFFSET %s
        """,
        (
            f"%{keyword}%",
            f"%{keyword}%",
            per_page,
            offset,
        ),
    )

    programs = cursor.fetchall()

    cursor.close()
    conn.close()

    return programs


def get_sum_programs(keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT COUNT(MaPhanMem)
            FROM PHAN_MEM
            WHERE 
                TenPhanMem ILIKE %s
                OR NhaPhatHanh ILIKE %s
        """,
        (
            f"%{keyword}%",
            f"%{keyword}%",
        ),
    )

    program = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return program


@router.get("/admin/program")
def show_admin_program(
    request: Request,
    page: int = 1,
    keyword: str = "",
):
    if not has_permission(request, "quan_ly_phan_mem"):
        return RedirectResponse(url="/login", status_code=303)

    user = get_user_by_id(request.session.get("accountId"))
    avt = request.session.get("avt")

    per_page = 10  # moi bang hien 10 dong
    offset = (page - 1) * per_page
    programs = get_programs(per_page, offset, keyword)
    amount = get_sum_programs(keyword)
    success = request.session.pop("success", None)

    return templates.TemplateResponse(
        request=request,
        name="admin/program.html",
        context={
            "programs": programs,
            "page": page,
            "user": user,
            "avt": avt,
            "amount": amount,
            "per_page": per_page,
            "keyword": keyword,
            # "rooms": rooms,
            "success": success,
        },
    )


@router.post("/admin/program")
def add_program(
    request: Request,
    program_name: str = Form(""),
    program_version: str = Form(""),
    program_publisher: str = Form(""),
    program_img: str = Form(""),
    success: int = 1,
):
    if not has_permission(request, "quan_ly_phan_mem"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            INSERT INTO PHAN_MEM
            (TenPhanMem, PhienBan, NhaPhatHanh, AnhPhanMem)
            VALUES (%s, %s, %s, %s)
            RETURNING MaPhanMem
        """,
        (
            program_name,
            program_version,
            program_publisher,
            program_img,
        ),
    )

    conn.commit()
    cursor.close()
    conn.close()

    request.session["success"] = "Thêm phần mềm thành công!"

    return RedirectResponse(
        url="program",
        status_code=303,
    )


from fastapi.responses import JSONResponse


@router.get("/admin/program/{program_id}/compatibility")
def get_program_compatibility(
    request: Request,
    program_id: int,
):
    if not has_permission(request, "quan_ly_phan_mem"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT
                c.MaCauHinh,
                c.CPU,
                c.RAM,
                c.OCung,
                c.CardManHinh
            FROM CAU_HINH c
            JOIN CAU_HINH_PHAN_MEM cp
                ON c.MaCauHinh = cp.MaCauHinh
            WHERE cp.MaPhanMem = %s
            ORDER BY c.MaCauHinh
            """,
            (program_id,),
        )

        rows = cursor.fetchall()

        configs = [
            {
                "MaCauHinh": row[0],
                "CPU": row[1],
                "RAM": row[2],
                "OCung": row[3],
                "CardManHinh": row[4],
            }
            for row in rows
        ]

        return JSONResponse(content=configs)

    finally:
        cursor.close()
        conn.close()


@router.post("/admin/program/{program_id}/delete")
def delete_program(
    request: Request,
    program_id: int,
):
    if not has_permission(request, "quan_ly_phan_mem"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            DELETE FROM CAU_HINH_PHAN_MEM
            WHERE MaPhanMem = %s
            """,
            (program_id,),
        )

        cursor.execute(
            """
            DELETE FROM PHAN_MEM
            WHERE MaPhanMem = %s
            """,
            (program_id,),
        )

        if cursor.rowcount == 0:
            conn.rollback()
            request.session["success"] = "Phần mềm không tồn tại."
        else:
            conn.commit()
            request.session["success"] = "Xóa phần mềm thành công!"

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

    return RedirectResponse(
        url="/admin/program",
        status_code=303,
    )


@router.post("/admin/program/{program_id}/edit")
def edit_config(
    request: Request,
    program_id: int,
    program_name: str = Form(""),
    program_version: str = Form(""),
    program_publisher: str = Form(""),
    program_img: str = Form(""),
):
    if not has_permission(request, "quan_ly_phan_mem"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE PHAN_MEM
        SET TenPhanMem = %s,
            PhienBan = %s,
            NhaPhatHanh = %s,
            AnhPhanMem = %s
        WHERE MaPhanMem = %s
        """,
        (
            program_name,
            program_version,
            program_publisher,
            program_img,
            program_id,
        ),
    )

    conn.commit()
    cursor.close()
    conn.close()

    request.session["success"] = "Cập nhật phần mềm thành công!"

    return RedirectResponse(
        url=f"/admin/program",
        status_code=303,
    )


# ====================================Hoc phan========================


def normalize_course_code(code):
    return code.strip().upper()


def course_detail_url(course_id):
    return "/admin/course/" + quote(course_id, safe="")


@router.get("/admin/course")
def show_admin_course(request: Request, page: int = 1, keyword: str = ""):
    if not has_permission(request, "quan_ly_hoc_phan"):
        return RedirectResponse(url="/login", status_code=303)
    page = max(page, 1)
    per_page = 10
    conn = get_connection()
    cursor = conn.cursor()
    try:
        params = (f"%{keyword}%", f"%{keyword}%")
        cursor.execute(
            "SELECT COUNT(*) FROM HOC_PHAN WHERE MaHocPhan ILIKE %s OR TenHocPhan ILIKE %s",
            params,
        )
        amount = cursor.fetchone()[0]
        cursor.execute(
            """
            SELECT MaHocPhan, TenHocPhan 
            FROM HOC_PHAN 
            WHERE MaHocPhan ILIKE %s 
                OR TenHocPhan ILIKE %s 
            ORDER BY ThuTuTao DESC, MaHocPhan   
            LIMIT %s OFFSET %s
            """,
            (*params, per_page, (page - 1) * per_page),
        )
        courses = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()
    return templates.TemplateResponse(
        request=request,
        name="admin/course.html",
        context={
            "courses": courses,
            "page": page,
            "per_page": per_page,
            "amount": amount,
            "keyword": keyword,
            "user": get_user_by_id(request.session.get("accountId")),
            "avt": request.session.get("avt"),
            "success": request.session.pop("success", None),
            "error": request.session.pop("error", None),
        },
    )


@router.post("/admin/course")
def add_course(
    request: Request, course_code: str = Form(""), course_name: str = Form("")
):
    if not has_permission(request, "quan_ly_hoc_phan"):
        return RedirectResponse(url="/login", status_code=303)
    code = normalize_course_code(course_code)
    name = course_name.strip()
    if (
        not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,49}", code)
        or not name
        or len(name) > 100
    ):
        request.session["error"] = (
            "Vui lòng nhập mã học phần hợp lệ (tối đa 50 ký tự: chữ, số, - hoặc _) và tên học phần (tối đa 100 ký tự)."
        )
        return RedirectResponse(url="/admin/course", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT 1 FROM HOC_PHAN WHERE UPPER(BTRIM(MaHocPhan)) = %s", (code,)
        )
        if cursor.fetchone():
            request.session["error"] = f"Mã học phần {code} đã tồn tại. Không thể thêm."
            conn.rollback()
        else:
            cursor.execute(
                "INSERT INTO HOC_PHAN (MaHocPhan, TenHocPhan) VALUES (%s, %s)",
                (code, name),
            )
            conn.commit()
            request.session["success"] = "Thêm học phần thành công!"
    except UniqueViolation:
        conn.rollback()
        request.session["error"] = f"Mã học phần {code} đã tồn tại. Không thể thêm."
    except DatabaseError:
        conn.rollback()
        request.session["error"] = "Không thể thêm học phần. Vui lòng thử lại."
    finally:
        cursor.close()
        conn.close()
    return RedirectResponse(url="/admin/course", status_code=303)


@router.post("/admin/course/{course_id}/delete")
def delete_course(request: Request, course_id: str):
    if not has_permission(request, "quan_ly_hoc_phan"):
        return RedirectResponse(url="/login", status_code=303)
    code = normalize_course_code(course_id)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT 1 FROM HOC_PHAN WHERE MaHocPhan = %s FOR UPDATE", (code,)
        )
        if not cursor.fetchone():
            request.session["error"] = "Học phần không tồn tại."
            conn.rollback()
        else:
            cursor.execute(
                "SELECT 1 FROM LOP_HOC_PHAN WHERE MaHocPhan = %s LIMIT 1", (code,)
            )
            if cursor.fetchone():
                request.session["error"] = (
                    "Học phần hiện đã được đăng ký thực hành, không thể xóa."
                )
                conn.rollback()
            else:
                cursor.execute(
                    "DELETE FROM HOC_PHAN_PHAN_MEM WHERE MaHocPhan = %s", (code,)
                )
                cursor.execute("DELETE FROM HOC_PHAN WHERE MaHocPhan = %s", (code,))
                conn.commit()
                request.session["success"] = "Xóa học phần thành công!"
    except ForeignKeyViolation:
        conn.rollback()
        request.session["error"] = (
            "Học phần hiện đã được đăng ký thực hành, không thể xóa."
        )
    except DatabaseError:
        conn.rollback()
        request.session["error"] = "Không thể xóa học phần. Vui lòng thử lại."
    finally:
        cursor.close()
        conn.close()
    return RedirectResponse(url="/admin/course", status_code=303)


@router.get("/admin/course/{course_id}")
def show_admin_course_detail(
    request: Request, course_id: str, keyword: str = "", page: int = 1
):
    if not has_permission(request, "quan_ly_hoc_phan"):
        return RedirectResponse(url="/login", status_code=303)
    page = max(page, 1)
    per_page = 5
    code = normalize_course_code(course_id)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT MaHocPhan, TenHocPhan FROM HOC_PHAN WHERE MaHocPhan = %s", (code,)
        )
        course = cursor.fetchone()
        if not course:
            raise HTTPException(status_code=404, detail="Không tìm thấy học phần.")

        cursor.execute(
            "SELECT MaPhanMem FROM HOC_PHAN_PHAN_MEM WHERE MaHocPhan = %s", (code,)
        )
        selected_program_ids = [row[0] for row in cursor.fetchall()]
        cursor.execute("SELECT * FROM PHAN_MEM ORDER BY MaPhanMem DESC")
        programs = cursor.fetchall()
        cursor.execute(
            """
            SELECT pm.* 
            FROM HOC_PHAN_PHAN_MEM hp 
            JOIN PHAN_MEM pm ON pm.MaPhanMem = hp.MaPhanMem 
            WHERE 
                hp.MaHocPhan = %s 
                AND (pm.TenPhanMem ILIKE %s 
                    OR pm.NhaPhatHanh ILIKE %s) 
            ORDER BY pm.MaPhanMem DESC""",
            (code, f"%{keyword}%", f"%{keyword}%"),
        )
        matching = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()
    return templates.TemplateResponse(
        request=request,
        name="admin/course-detail.html",
        context={
            "course": course,
            "programs": programs,
            "selected_program_ids": selected_program_ids,
            "course_programs": matching[(page - 1) * per_page : page * per_page],
            "amount": len(matching),
            "per_page": per_page,
            "page": page,
            "keyword": keyword,
            "user": get_user_by_id(request.session.get("accountId")),
            "avt": request.session.get("avt"),
            "success": request.session.pop("success", None),
            "error": request.session.pop("error", None),
        },
    )


@router.post("/admin/course/{course_id}")
def update_course(request: Request, course_id: str, course_name: str = Form("")):
    if not has_permission(request, "quan_ly_hoc_phan"):
        return RedirectResponse(url="/login", status_code=303)
    code = normalize_course_code(course_id)
    name = course_name.strip()
    if not name or len(name) > 100:
        request.session["error"] = "Vui lòng nhập tên học phần (tối đa 100 ký tự)."
        return RedirectResponse(url=course_detail_url(code), status_code=303)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE HOC_PHAN SET TenHocPhan = %s WHERE MaHocPhan = %s", (name, code)
        )
        if cursor.rowcount:
            conn.commit()
            request.session["success"] = "Cập nhật học phần thành công!"
        else:
            conn.rollback()
            request.session["error"] = "Học phần không tồn tại."
    except DatabaseError:
        conn.rollback()
        request.session["error"] = "Không thể cập nhật học phần. Vui lòng thử lại."
    finally:
        cursor.close()
        conn.close()
    return RedirectResponse(url=course_detail_url(code), status_code=303)


@router.get("/admin/course/{course_id}/program/search")
def search_course_programs(request: Request, course_id: str, keyword: str = ""):
    if not has_permission(request, "quan_ly_hoc_phan"):
        raise HTTPException(
            status_code=403, detail="Bạn không có quyền quản lý học phần."
        )
    conn = get_connection()
    cursor = conn.cursor()
    try:
        term = f"%{keyword.strip()}%"
        cursor.execute(
            "SELECT MaPhanMem FROM PHAN_MEM WHERE TenPhanMem ILIKE %s "
            "OR PhienBan ILIKE %s OR NhaPhatHanh ILIKE %s "
            "OR ('PM' || MaPhanMem::text) ILIKE %s ORDER BY MaPhanMem DESC",
            (term, term, term, term),
        )
        return {"programIds": [row[0] for row in cursor.fetchall()]}
    finally:
        cursor.close()
        conn.close()


@router.post("/admin/course/{course_id}/program/save")
def save_course_program(
    request: Request, course_id: str, program_ids: List[int] = Form([])
):
    if not has_permission(request, "quan_ly_hoc_phan"):
        return RedirectResponse(url="/login", status_code=303)
    code = normalize_course_code(course_id)
    ids = sorted(set(program_ids))
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT 1 FROM HOC_PHAN WHERE MaHocPhan = %s FOR UPDATE", (code,)
        )
        if not cursor.fetchone():
            conn.rollback()
            request.session["error"] = "Học phần không tồn tại."
        else:
            if ids:
                cursor.execute(
                    "SELECT MaPhanMem FROM PHAN_MEM WHERE MaPhanMem = ANY(%s)", (ids,)
                )
                if {row[0] for row in cursor.fetchall()} != set(ids):
                    conn.rollback()
                    request.session["error"] = (
                        "Có phần mềm không còn tồn tại. Vui lòng tải lại trang."
                    )
                    return RedirectResponse(
                        url=course_detail_url(code), status_code=303
                    )
            cursor.execute(
                "DELETE FROM HOC_PHAN_PHAN_MEM WHERE MaHocPhan = %s", (code,)
            )
            for program_id in ids:
                cursor.execute(
                    "INSERT INTO HOC_PHAN_PHAN_MEM (MaHocPhan, MaPhanMem) VALUES (%s, %s)",
                    (code, program_id),
                )
            conn.commit()
            request.session["success"] = "Cập nhật phần mềm thành công!"
    except DatabaseError:
        conn.rollback()
        request.session["error"] = "Không thể cập nhật phần mềm. Vui lòng thử lại."
    finally:
        cursor.close()
        conn.close()
    return RedirectResponse(url=course_detail_url(code), status_code=303)


# ====================================Phong thuc hanh========================


def get_rooms(per_page, offset, keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT
                p.MaPhong,
                p.TenPhong,
                COUNT(mt.MaMayTinh) AS TongSoMay,
                p.TinhTrangPhong,
                nd.TenNguoiDung
            FROM PHONG p
            LEFT JOIN MAY_TINH mt
                ON mt.MaPhong = p.MaPhong
            LEFT JOIN NGUOI_DUNG nd
                ON nd.MaNguoiDung = p.MaNguoiQuanLy
                AND nd.MaVaiTro = 0
            GROUP BY
                p.MaPhong,
                p.TenPhong,
                p.TinhTrangPhong,
                nd.TenNguoiDung
            HAVING
                p.TenPhong ILIKE %s
                OR COUNT(mt.MaMayTinh)::TEXT ILIKE %s
            ORDER BY p.MaPhong
            LIMIT %s OFFSET %s;
        """,
        (
            f"%{keyword}%",
            f"%{keyword}%",
            per_page,
            offset,
        ),
    )

    rooms = cursor.fetchall()

    cursor.close()
    conn.close()

    return rooms


def get_sum_rooms(keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT COUNT(*)
            FROM (
                SELECT p.MaPhong
                FROM PHONG p
                LEFT JOIN MAY_TINH mt
                    ON mt.MaPhong = p.MaPhong
                GROUP BY p.MaPhong
                HAVING
                    p.TenPhong ILIKE %s
                    OR COUNT(mt.MaMayTinh)::TEXT ILIKE %s
            ) AS matched_rooms;
        """,
        (
            f"%{keyword}%",
            f"%{keyword}%",
        ),
    )

    room = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return room


def get_staffs_room():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT *
            FROM NGUOI_DUNG
            WHERE MaVaiTro = 0
        """,
    )

    staffs = cursor.fetchall()

    cursor.close()
    conn.close()

    return staffs


def get_configs_room():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT *
            FROM CAU_HINH
        """,
    )

    configs = cursor.fetchall()

    cursor.close()
    conn.close()

    return configs


@router.get("/admin/room")
def show_admin_room(
    request: Request,
    page: int = 1,
    keyword: str = "",
):
    if not has_permission(request, "quan_ly_phong"):
        return RedirectResponse(url="/login", status_code=303)

    user = get_user_by_id(request.session.get("accountId"))
    avt = request.session.get("avt")
    staffs = get_staffs_room()
    configs = get_configs_room()

    per_page = 10  # moi bang hien 10 dong
    offset = (page - 1) * per_page
    rooms = get_rooms(per_page, offset, keyword)
    amount = get_sum_rooms(keyword)
    success = request.session.pop("success", None)
    error = request.session.pop("error", None)

    return templates.TemplateResponse(
        request=request,
        name="admin/room.html",
        context={
            "rooms": rooms,
            "staffs": staffs,
            "configs": configs,
            "page": page,
            "user": user,
            "avt": avt,
            "amount": amount,
            "per_page": per_page,
            "keyword": keyword,
            "success": success,
            "error": error,
        },
    )


@router.post("/admin/room")
def add_room(
    request: Request,
    room_name: str = Form(""),
    config_id: str = Form(""),
    staff_id: str = Form(""),
    machine_count: int = Form(...),
):
    if not (
        has_permission(request, "quan_ly_phong")
        and has_permission(request, "quan_ly_may_tinh")
    ):
        return RedirectResponse(url="/login", status_code=303)

    room_name = room_name.strip()
    try:
        if not re.fullmatch(r"[0-9]+", room_name):
            raise ValueError
        room_id = int(room_name)
        selected_config_id = int(config_id)
        selected_staff_id = int(staff_id)
        if not 1 <= room_id <= 2147483647 or min(selected_config_id, selected_staff_id) <= 0:
            raise ValueError
    except (TypeError, ValueError):
        request.session["error"] = "Vui lòng nhập mã phòng là số nguyên dương và chọn đầy đủ cấu hình, cán bộ quản lý."
        return RedirectResponse(url="/admin/room", status_code=303)
    if not 1 <= machine_count <= 60:
        request.session["error"] = "Số lượng máy tính phải từ 1 đến 60!"
        return RedirectResponse(url="/admin/room", status_code=303)

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1 FROM PHONG WHERE MaPhong = %s", (room_id,))
        if cursor.fetchone():
            conn.rollback()
            request.session["error"] = f"Mã phòng {room_id} đã tồn tại. Không thể thêm."
            return RedirectResponse(url="/admin/room", status_code=303)
        cursor.execute(
            """
                INSERT INTO PHONG (MaPhong, TenPhong, MaNguoiQuanLy, MaCauHinh)
                VALUES (%s, %s, %s, %s)
                RETURNING MaPhong
            """,
            (room_id, room_name, selected_staff_id, selected_config_id),
        )
        created_room_id = cursor.fetchone()[0]
        for machine in range(1, machine_count + 1):
            cursor.execute(
                "INSERT INTO MAY_TINH (MaMayTinh, MaPhong, TinhTrangMay) VALUES (%s, %s, %s)",
                (f"P{room_name}M{machine}", created_room_id, 1),
            )
        conn.commit()
        request.session["success"] = "Thêm phòng thành công!"
    except UniqueViolation as exc:
        conn.rollback()
        if exc.diag.constraint_name == "phong_pkey":
            request.session["error"] = f"Mã phòng {room_id} đã tồn tại. Không thể thêm."
        else:
            request.session["error"] = "Mã phòng hoặc mã máy tính đã tồn tại. Không thể thêm."
    except ForeignKeyViolation:
        conn.rollback()
        request.session["error"] = "Cấu hình hoặc cán bộ được chọn không còn tồn tại. Vui lòng tải lại trang."
    except DatabaseError:
        conn.rollback()
        request.session["error"] = "Không thể thêm phòng. Vui lòng thử lại."
    finally:
        cursor.close()
        conn.close()
    return RedirectResponse(url="/admin/room", status_code=303)


@router.post("/admin/room/{room_id}/delete")
def delete_room(
    request: Request,
    room_id: int,
):
    if not has_permission(request, "quan_ly_phong"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            "SELECT MaPhong FROM PHONG WHERE MaPhong = %s FOR UPDATE", (room_id,)
        )
        if cursor.fetchone() is None:
            conn.rollback()
            request.session["error"] = "Phòng không tồn tại hoặc đã được xóa."
            return RedirectResponse(url="/admin/room", status_code=303)

        cursor.execute(
            """
                SELECT COUNT(DISTINCT bc.MaBaoCao)
                FROM BAO_CAO_TINH_TRANG bc
                LEFT JOIN TINH_TRANG_MAY_TINH ttm
                    ON ttm.MaBaoCao = bc.MaBaoCao
                LEFT JOIN MAY_TINH mt
                    ON mt.MaMayTinh = ttm.MaMayTinh
                WHERE bc.MaPhong = %s OR mt.MaPhong = %s
            """,
            (room_id, room_id),
        )
        report_count = cursor.fetchone()[0]
        cursor.execute(
            "SELECT COUNT(*) FROM LICH_THUC_HANH WHERE MaPhong = %s",
            (room_id,),
        )
        schedule_count = cursor.fetchone()[0]
        dependencies = []
        if report_count:
            dependencies.append(f"{report_count} báo cáo tình trạng")
        if schedule_count:
            dependencies.append(f"{schedule_count} buổi thực hành đã xếp")
        if dependencies:
            conn.rollback()
            request.session["error"] = (
                f"Không thể xóa phòng {room_id} vì còn "
                + " và ".join(dependencies)
                + ". Vui lòng xử lý dữ liệu liên quan trước khi xóa."
            )
            return RedirectResponse(url="/admin/room", status_code=303)

        cursor.execute(
            """
            DELETE FROM MAY_TINH
            WHERE MaPhong = %s
            """,
            (room_id,),
        )

        cursor.execute(
            """
            DELETE FROM PHONG
            WHERE MaPhong = %s
            """,
            (room_id,),
        )

        if cursor.rowcount == 0:
            conn.rollback()
            request.session["error"] = "Phòng không tồn tại."
        else:
            conn.commit()
            request.session["success"] = "Xóa phòng thành công!"

    except ForeignKeyViolation:
        conn.rollback()
        request.session["error"] = (
            "Không thể xóa phòng vì phòng hoặc máy tính trong phòng "
            "đang được dữ liệu khác sử dụng."
        )
    except Exception:
        conn.rollback()
        raise

    finally:
        cursor.close()
        conn.close()

    return RedirectResponse(
        url="/admin/room",
        status_code=303,
    )


# ==================chi tiet phong thuc hanh =========================


def get_room(roomId):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT
                p.MaPhong,
                p.TenPhong,
                ch.CPU AS CPU,
                ch.MaCauHinh,
                p.TinhTrangPhong,
                nd.TenNguoiDung,
                nd.MaNguoiDung
            FROM PHONG p
            LEFT JOIN CAU_HINH ch
                ON ch.MaCauHinh = p.MaCauHinh
            LEFT JOIN NGUOI_DUNG nd
                ON nd.MaNguoiDung = p.MaNguoiQuanLy
            WHERE MaPhong = %s
        """,
        (roomId,),
    )

    room = cursor.fetchone()

    cursor.close()
    conn.close()

    return room


def get_computer(room_id, keyword, per_page, offset):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM MAY_TINH
        WHERE MaPhong = %s
          AND (
              MaMayTinh::TEXT ILIKE %s
              OR TinhTrangMay::TEXT ILIKE %s
          )
        ORDER BY MaMayTinh
        LIMIT %s OFFSET %s
        """,
        (
            room_id,
            f"%{keyword}%",
            f"%{keyword}%",
            per_page,
            offset,
        ),
    )

    computers = cursor.fetchall()

    cursor.close()
    conn.close()

    return computers


def get_sum_computer(room_id, keyword):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT COUNT(*)
            FROM MAY_TINH
            WHERE MaPhong = %s
            AND (
                MaMayTinh::TEXT ILIKE %s
                OR TinhTrangMay::TEXT ILIKE %s
            )
        """,
        (
            room_id,
            f"%{keyword}%",
            f"%{keyword}%",
        ),
    )

    amount = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return amount


@router.get("/admin/room/{room_id}")
def show_admin_room_detail(
    request: Request,
    room_id: int,
    keyword: str = "",
    page: int = 1,
):
    if not has_permission(request, "quan_ly_phong"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    user = get_user_by_id(request.session.get("accountId"))
    avt = request.session.get("avt")

    success = request.session.pop("success", None)
    error = request.session.pop("error", None)

    per_page = 10  # moi bang hien 5 dong
    offset = (page - 1) * per_page

    room = get_room(room_id)
    configs = get_configs_room()
    amount = get_sum_computer(
        room_id,
        keyword,
    )
    computers = get_computer(room_id, keyword, per_page, offset)
    cursor.close()
    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/room-detail.html",
        context={
            "room": room,
            "configs": configs,
            "computers": computers,
            "user": user,
            "avt": avt,
            "success": success,
            "page": page,
            "amount": amount,
            "per_page": per_page,
            "keyword": keyword,
            "success": success,
            "error": error,
        },
    )


@router.post("/admin/room/{room_id}")
def update_room(
    request: Request,
    room_id: int,
    room_name: str = Form(""),
    config_id: Optional[int] = Form(None),
    room_status: int = Form(...),
    room_manager_name: int = Form(...),
):
    if not has_permission(request, "quan_ly_phong"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE PHONG
        SET TenPhong = %s,
            MaCauHinh = %s,
            TinhTrangPhong = %s,
            TenNguoiQuanLy = %s
        WHERE MaPhong = %s
        """,
        (
            room_name,
            config_id,
            room_status,
            room_manager_name,
            room_id,
        ),
    )

    conn.commit()
    cursor.close()
    conn.close()

    request.session["success"] = "Cập nhật phòng thành công!"

    return RedirectResponse(
        url=f"/admin/room/{room_id}",
        status_code=303,
    )


@router.get("/admin/room/{room_id}/computer/{computer_id}/delete")
def delete_computer_room(
    request: Request,
    room_id: int,
    computer_id: str,
):
    if not has_permission(request, "quan_ly_may_tinh"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            DELETE FROM MAY_TINH
            WHERE MaMayTinh = %s
            AND MaPhong = %s
        """,
        (
            computer_id,
            room_id,
        ),
    )

    conn.commit()
    cursor.close()
    conn.close()

    request.session["success"] = "Đã xóa máy tính ra khỏi phòng!"

    return RedirectResponse(
        url=f"/admin/room/{room_id}",
        status_code=303,
    )


@router.post("/admin/room/{room_id}/computer/add")
def add_computer_room(
    request: Request,
    room_id: int,
    machine_count: int = Form(...),
):
    if not has_permission(request, "quan_ly_may_tinh"):
        return RedirectResponse(url="/login", status_code=303)

    if machine_count < 1 or machine_count > 59:
        request.session["error"] = "Số lượng máy phải nhỏ hơn hoặc bằng 60!"
        return RedirectResponse(
            url=f"/admin/room/{room_id}",
            status_code=303,
        )

    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            SELECT TenPhong
            FROM PHONG
            WHERE MaPhong = %s
            FOR UPDATE
            """,
            (room_id,),
        )

        room = cursor.fetchone()
        prefix = f"P{room[0]}M"

        cursor.execute(
            """
            SELECT MaMayTinh
            FROM MAY_TINH
            WHERE MaPhong = %s
            """,
            (room_id,),
        )

        computers = cursor.fetchall()

        max_number = 0
        for computer in computers:
            computer_id = str(computer[0])
            match = re.fullmatch(
                re.escape(prefix) + r"(\d+)",
                computer_id,
            )
            if match:
                number = int(match.group(1))
                max_number = max(max_number, number)

        for number in range(
            max_number + 1,
            max_number + machine_count + 1,
        ):
            new_computer_id = f"{prefix}{number}"

            cursor.execute(
                """
                INSERT INTO MAY_TINH
                    (MaMayTinh, MaPhong, TinhTrangMay)
                VALUES (%s, %s, %s)
                """,
                (new_computer_id, room_id, 0),
            )

        conn.commit()
        request.session["success"] = "Thêm máy tính thành công!"

    except Exception:
        conn.rollback()
        raise

    finally:
        cursor.close()
        conn.close()

    return RedirectResponse(
        url=f"/admin/room/{room_id}",
        status_code=303,
    )


# @router.post("/admin/room/{room_id}/computer/{computer_id}/update")
# def update_computer_status(
#     request: Request,
#     room_id: int,
#     computer_id: str,
#     computer_status: int = Form(...),
# ):
#     if not has_permission(request, "quan_ly_may_tinh"):
#         return RedirectResponse(url="/login", status_code=303)

#     if computer_status not in (0, 1, 2, 3):
#         request.session["error"] = "Tình trạng máy tính không hợp lệ!"
#         return RedirectResponse(
#             url=f"/admin/room/{room_id}",
#             status_code=303,
#         )

#     conn = get_connection()
#     cursor = conn.cursor()

#     try:
#         cursor.execute(
#             """
#             UPDATE MAY_TINH
#             SET TinhTrangMay = %s
#             WHERE MaMayTinh = %s
#               AND MaPhong = %s
#             """,
#             (computer_status, computer_id, room_id),
#         )

#         if cursor.rowcount == 0:
#             conn.rollback()
#             request.session["error"] = "Không tìm thấy máy tính!"
#         else:
#             conn.commit()
#             request.session["success"] = "Cập nhật tình trạng máy tính thành công!"

#     except Exception:
#         conn.rollback()
#         raise

#     finally:
#         cursor.close()
#         conn.close()

#     return RedirectResponse(
#         url=f"/admin/room/{room_id}",
#         status_code=303,
#     )


# ====================================Tai khoan========================


def get_accounts(per_page, offset, keyword, role, status):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT 
                tk.MaTaiKhoan
                ,tk.TenDangNhap
                ,vt.TenVaiTro
                ,tk.TrangThai
                ,nd.TenNguoiDung
                ,nd.NgaySinh
                ,nd.GioiTinh
                ,nd.SoDienThoai
                ,nd.Email
                ,EXISTS (
                    SELECT 1 FROM THIET_LAP_TAI_KHOAN tl
                    WHERE tl.MaTaiKhoan = tk.MaTaiKhoan AND tl.DaSuDung = FALSE
                ) AS CoTheGuiLaiMail
            FROM TAI_KHOAN_DANG_NHAP tk
            LEFT JOIN NGUOI_DUNG nd ON nd.MaTaiKhoan = tk.MaTaiKhoan
            LEFT JOIN VAI_TRO vt ON vt.MaVaiTro = nd.MaVaiTro
            WHERE
            (
                %s = ''
                OR nd.TenNguoiDung ILIKE %s
                OR tk.TenDangNhap ILIKE %s
            )
            AND (%s IS NULL OR vt.MaVaiTro = %s)
            AND (%s IS NULL OR tk.TrangThai = %s)
            LIMIT %s OFFSET %s
        """,
        (
            keyword,
            f"%{keyword}%",
            f"%{keyword}%",
            role,
            role,
            status,
            status,
            per_page,
            offset,
        ),
    )

    accounts = cursor.fetchall()

    cursor.close()
    conn.close()

    return accounts


def get_sum_accounts(keyword, role, status):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
            SELECT COUNT(DISTINCT tk.MaTaiKhoan)
            FROM TAI_KHOAN_DANG_NHAP tk
            LEFT JOIN NGUOI_DUNG nd ON nd.MaTaiKhoan = tk.MaTaiKhoan
            WHERE 
            (
                %s = ''
                OR nd.TenNguoiDung ILIKE %s
                OR tk.TenDangNhap ILIKE %s
            )
            AND (%s IS NULL OR nd.MaVaiTro = %s)
            AND (%s IS NULL OR tk.TrangThai = %s)
        """,
        (
            keyword,
            f"%{keyword}%",
            f"%{keyword}%",
            role,
            role,
            status,
            status,
        ),
    )

    account = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return account


@router.get("/admin/account")
def show_admin_account(
    request: Request,
    page: int = 1,
    keyword: str = "",
    role: str = "",
    status: str = "",
):
    if not has_permission(request, "xem_tai_khoan"):
        return RedirectResponse(url="/login", status_code=303)

    user = get_user_by_id(request.session.get("accountId"))
    avt = request.session.get("avt")

    per_page = 10  # moi bang hien 10 dong
    offset = (page - 1) * per_page
    role = role if role != "" else None
    status = status if status != "" else None
    accounts = get_accounts(per_page, offset, keyword, role, status)
    amount = get_sum_accounts(keyword, role, status)

    success = request.session.pop("success", None)
    error = request.session.pop("error", None)
    pending_account_id = request.session.pop("pending_account_id", None)
    account_created = request.session.pop("account_created", False)

    return templates.TemplateResponse(
        request=request,
        name="admin/account.html",
        context={
            "accounts": accounts,
            "page": page,
            "user": user,
            "avt": avt,
            "amount": amount,
            "per_page": per_page,
            "keyword": keyword,
            "success": success,
            "status": status,
            "success": success,
            "error": error,
            "pending_account_id": pending_account_id,
            "account_created": account_created,
            "can_send_account_email": has_permission(request, "gui_email_thiet_lap_tai_khoan"),
        },
    )


def generate_username(email):
    username = email.split("@")[0].lower()
    return username + "ctu"


password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def generate_setup_token():
    return secrets.token_urlsafe(32)


def hash_setup_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@router.post("/admin/account")
def add_account(
    request: Request,
    account_email: str = Form(""),
    account_name: str = Form(""),
    account_birth: str = Form(""),
    account_gender: str = Form(""),
    account_tel: str = Form(""),
    account_role: str = Form(""),
):
    if not has_permission(request, "cap_tai_khoan"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()

    account_email = account_email.strip()
    account_name = account_name.strip()
    account_tel = account_tel.strip()
    birth_date = date.fromisoformat(account_birth)

    try:
        while True:
            account_username = generate_username(account_email)
            cursor.execute(
                """
                SELECT 1
                FROM TAI_KHOAN_DANG_NHAP
                WHERE TenDangNhap = %s
                """,
                (account_username,),
            )
            if cursor.fetchone() is None:
                break

        cursor.execute(
            """
            INSERT INTO TAI_KHOAN_DANG_NHAP
                (TenDangNhap, MatKhau, AnhDaiDien, TrangThai)
            VALUES (%s, %s, %s, %s)
            RETURNING MaTaiKhoan
            """,
            (
                account_username,
                hash_password(secrets.token_urlsafe(16)),
                "https://cdn2.fptshop.com.vn/small/avatar_trang_1_cd729c335b.jpg",
                1,
            ),
        )
        account_id_new = cursor.fetchone()[0]
        request.session["pending_account_id"] = account_id_new
        cursor.execute(
            """
            INSERT INTO NGUOI_DUNG
                (TenNguoiDung, GioiTinh, NgaySinh,
                    SoDienThoai, Email, MaTaiKhoan, MaVaiTro)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                account_name,
                int(account_gender),
                birth_date,
                account_tel,
                account_email,
                account_id_new,
                int(account_role),
            ),
        )

        conn.commit()
        request.session["success"] = "Cấp tài khoản thành công!"
        request.session["pending_account_id"] = account_id_new
        request.session["account_created"] = True
        return RedirectResponse(url="/admin/account", status_code=303)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@router.post("/admin/account/send-email/{account_id}")
async def send_account_setup_email(
    request: Request,
    account_id: int,
):
    return await deliver_account_setup_email(request, account_id, resend_only=False)


@router.post("/admin/account/resend-email/{account_id}")
async def resend_account_setup_email(request: Request, account_id: int):
    return await deliver_account_setup_email(request, account_id, resend_only=True)


async def deliver_account_setup_email(request: Request, account_id: int, *, resend_only: bool):
    if not has_permission(request, "gui_email_thiet_lap_tai_khoan"):
        return JSONResponse(
            status_code=403,
            content={"success": False, "message": "Bạn không có quyền gửi email thiết lập tài khoản."},
        )
    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                tk.MaTaiKhoan,
                tk.TenDangNhap,
                vt.TenVaiTro,
                tk.TrangThai,
                nd.Email AS Email
            FROM TAI_KHOAN_DANG_NHAP tk
            LEFT JOIN NGUOI_DUNG nd 
                ON nd.MaTaiKhoan = tk.MaTaiKhoan
            LEFT JOIN VAI_TRO vt
                ON vt.MaVaiTro = nd.MaVaiTro
            WHERE tk.MaTaiKhoan = %s
            """,
            (account_id,),
        )
        account = cursor.fetchone()

        if account is None:
            return JSONResponse(
                {
                    "success": False,
                    "message": "Không tìm thấy tài khoản.",
                },
                status_code=404,
            )

        account_id_db, username, role, status, email = account
        email = (email or "").strip()
        if not email:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "Tài khoản chưa có địa chỉ email."},
            )

        if status != 1:
            return JSONResponse(
                {
                    "success": False,
                    "message": "Tài khoản đang bị khóa.",
                },
                status_code=400,
            )

        cursor.execute(
            "SELECT DaSuDung FROM THIET_LAP_TAI_KHOAN WHERE MaTaiKhoan = %s FOR UPDATE",
            (account_id_db,),
        )
        setup = cursor.fetchone()
        if (resend_only and setup is None) or (setup is not None and setup[0] is not False):
            conn.rollback()
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "canResend": False,
                    "message": "Chỉ được gửi lại email khi liên kết thiết lập tài khoản chưa được sử dụng (DaSuDung = FALSE).",
                },
            )

        # Gửi lại tạo liên kết mới, kể cả khi liên kết chưa dùng đã hết hạn.
        setup_token = generate_setup_token()
        token_hash = hash_setup_token(setup_token)
        expires_at = datetime.now() + timedelta(hours=24)

        cursor.execute(
            """
            INSERT INTO THIET_LAP_TAI_KHOAN
                (MaTaiKhoan, TokenHash, HetHan, DaSuDung)
            VALUES (%s, %s, %s, FALSE)
            ON CONFLICT (MaTaiKhoan)
            DO UPDATE SET
                TokenHash = EXCLUDED.TokenHash,
                HetHan = EXCLUDED.HetHan,
                DaSuDung = FALSE
            WHERE THIET_LAP_TAI_KHOAN.DaSuDung = FALSE
            RETURNING MaTaiKhoan
            """,
            (
                account_id_db,
                token_hash,
                expires_at,
            ),
        )
        if cursor.fetchone() is None:
            conn.rollback()
            return JSONResponse(
                status_code=409,
                content={"success": False, "canResend": False, "message": "Liên kết đã được sử dụng, không thể gửi lại email."},
            )
        # Tạo liên kết thiết lập mật khẩu
        base_url = os.getenv(
            "APP_BASE_URL",
            "http://127.0.0.1:8000",
        ).rstrip("/")

        setup_link = f"{base_url}/account/setup?token={setup_token}"

        await send_account_email(
            to_email=email,
            username=username,
            setup_link=setup_link,
        )
        conn.commit()

        return JSONResponse(
            {
                "success": True,
                "message": f"Đã gửi email đến {email}.",
            }
        )

    except Exception as exc:
        if conn:
            conn.rollback()

        # Ghi lỗi chi tiết ở terminal để tiện sửa lỗi
        import logging

        logging.exception("Lỗi gửi email thiết lập tài khoản")

        if isinstance(exc, SMTPAuthenticationError):
            message = "Máy chủ email từ chối đăng nhập. Vui lòng kiểm tra tài khoản và mật khẩu SMTP."
        elif isinstance(exc, SMTPRecipientsRefused):
            message = "Máy chủ email từ chối địa chỉ người nhận. Vui lòng kiểm tra email của tài khoản."
        elif isinstance(exc, (SMTPConnectError, TimeoutError, OSError)):
            message = "Không kết nối được máy chủ email. Vui lòng kiểm tra SMTP_HOST, SMTP_PORT và kết nối mạng."
        else:
            message = "Không gửi được email. Vui lòng kiểm tra cấu hình SMTP và nhật ký máy chủ."

        return JSONResponse(
            {
                "success": False,
                "message": message,
            },
            status_code=500,
        )

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@router.get("/account/setup")
def show_setup_password(request: Request, token: str = ""):
    token = token.strip()
    error = None
    if not token:
        error = "Liên kết thiết lập mật khẩu không hợp lệ."
    else:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT HetHan, DaSuDung FROM THIET_LAP_TAI_KHOAN WHERE TokenHash = %s",
                (hash_setup_token(token),),
            )
            setup = cursor.fetchone()
            if setup is None:
                error = "Liên kết không hợp lệ hoặc đã được thay thế. Vui lòng yêu cầu quản trị viên gửi lại email."
            elif setup[1] is not False:
                error = "Liên kết này đã được sử dụng để thiết lập mật khẩu. Vui lòng đăng nhập vào tài khoản."
            elif setup[0] <= datetime.now(setup[0].tzinfo):
                error = "Liên kết đã hết hạn. Vui lòng yêu cầu quản trị viên gửi lại email."
        finally:
            cursor.close()
            conn.close()
    return templates.TemplateResponse(
        request=request,
        name="admin/setup_password.html",
        context={"token": "" if error else token, "error": error},
        status_code=400 if error else 200,
        headers={"Cache-Control": "no-store"},
    )


@router.post("/account/setup")
def setup_password(
    request: Request,
    token: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
):
    if not token.strip():
        return templates.TemplateResponse(
            request=request,
            name="admin/setup_password.html",
            context={
                "token": "",
                "error": "Liên kết thiết lập mật khẩu không hợp lệ.",
            },
            status_code=400,
        )

    token_hash = hash_setup_token(token)
    conn = None
    try:
        conn = get_connection()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT MaTaiKhoan, HetHan, DaSuDung
                FROM THIET_LAP_TAI_KHOAN
                WHERE TokenHash = %s
                FOR UPDATE
                """,
                (token_hash,),
            )
            setup = cur.fetchone()

            if not setup:
                conn.rollback()
                return templates.TemplateResponse(
                    request=request,
                    name="admin/setup_password.html",
                    context={
                        "token": "",
                        "error": "Liên kết không hợp lệ hoặc đã bị thay thế.",
                    },
                    status_code=400,
                )

            if setup["dasudung"]:
                conn.rollback()
                return templates.TemplateResponse(
                    request=request,
                    name="admin/setup_password.html",
                    context={
                        "token": "",
                        "error": "Liên kết này đã được sử dụng.",
                    },
                    status_code=400,
                )

            if (
                setup["hethan"] <= datetime.now(setup["hethan"].tzinfo)
                if setup["hethan"].tzinfo
                else setup["hethan"] <= datetime.now()
            ):
                conn.rollback()
                return templates.TemplateResponse(
                    request=request,
                    name="admin/setup_password.html",
                    context={
                        "token": "",
                        "error": "Liên kết đã hết hạn. Vui lòng yêu cầu gửi email mới.",
                    },
                    status_code=400,
                )
            account_id = setup["mataikhoan"]

            if password != confirm_password:
                conn.rollback()
                return templates.TemplateResponse(
                    request=request,
                    name="admin/setup_password.html",
                    context={
                        "token": token,
                        "error": "Mật khẩu xác nhận không khớp.",
                    },
                    status_code=400,
                )
        
            if (
                len(password) < 8
                or not re.search(r"[A-Z]", password)
                or not re.search(r"[a-z]", password)
                or not re.search(r"[0-9]", password)
                or not re.search(r"[^A-Za-z0-9]", password)
            ):
                conn.rollback()
                return templates.TemplateResponse(
                    request=request,
                    name="admin/setup_password.html",
                    context={
                        "token": token,
                        "error": "Mật khẩu cần có ít nhất 8 ký tự, gồm chữ hoa, chữ thường, chữ số và ký tự đặc biệt.",
                    },
                    status_code=400,
                )
        
            password_hashed = hash_password(password)
            cur.execute(
                """
                UPDATE TAI_KHOAN_DANG_NHAP
                SET MatKhau = %s
                WHERE MaTaiKhoan = %s
                """,
                (password_hashed, account_id),
            )

            if cur.rowcount != 1:
                conn.rollback()
                return templates.TemplateResponse(
                    request=request,
                    name="admin/setup_password.html",
                    context={
                        "token": "",
                        "error": "Không tìm thấy tài khoản cần cập nhật.",
                    },
                    status_code=400,
                )

            cur.execute(
                """
                UPDATE THIET_LAP_TAI_KHOAN
                SET DaSuDung = TRUE
                WHERE MaTaiKhoan = %s
                """,
                (account_id,),
            )

        conn.commit()
        request.session["success"] = (
            "Thiết lập mật khẩu thành công. Vui lòng đăng nhập."
        )
        return RedirectResponse(
            url="/login",
            status_code=303,
        )

    except Exception:
        if conn:
            conn.rollback()

        return templates.TemplateResponse(
            request=request,
            name="admin/setup_password.html",
            context={
                "token": token,
                "error": "Đã xảy ra lỗi khi thiết lập mật khẩu. Vui lòng thử lại.",
            },
            status_code=500,
        )

    finally:
        if conn:
            conn.close()


@router.post("/admin/account/{role}/{account_id}/delete")
def delete_account(request: Request, account_id: int, role: int):
    if not has_permission(request, "xoa_tai_khoan"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT MaTaiKhoan
            FROM TAI_KHOAN_DANG_NHAP
            WHERE MaTaiKhoan = %s
            """,
            (account_id,),
        )

        if cursor.fetchone() is None:
            conn.rollback()
            request.session["error"] = "Tài khoản không tồn tại."
            return RedirectResponse(url="/admin/account", status_code=303)

        if role == 1:
            cursor.execute(
                """
                DELETE FROM NGUOI_DUNG
                WHERE MaTaiKhoan = %s
                """,
                (account_id,),
            )
        elif role == 0:

            cursor.execute(
                """
                SELECT MaNguoiDung
                FROM NGUOI_DUNG
                WHERE MaTaiKhoan = %s
                """,
                (account_id,),
            )
            staff_id_del = cursor.fetchone()
            if staff_id_del:
                cursor.execute(
                    """
                    UPDATE PHONG
                    SET MaNguoiDung = NULL
                    WHERE MaNguoiDung = %s
                    """,
                    (staff_id_del[0],),
                )
            cursor.execute(
                """
                DELETE FROM NGUOI_DUNG
                WHERE MaTaiKhoan = %s
                """,
                (account_id,),
            )

        cursor.execute(
            """
            DELETE FROM TAI_KHOAN_DANG_NHAP
            WHERE MaTaiKhoan = %s
            """,
            (account_id,),
        )

        if cursor.rowcount == 0:
            conn.rollback()
            request.session["error"] = "Tài khoản không tồn tại."
        else:
            conn.commit()
            request.session["success"] = "Xóa tài khoản thành công!"

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return RedirectResponse(
        url="/admin/account",
        status_code=303,
    )


@router.get("/admin/account/{account_id}/detail")
def account_detail(request: Request, account_id: int):
    if not has_permission(request, "xem_tai_khoan"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    tk.MaTaiKhoan,
                    tk.TenDangNhap,
                    vt.TenVaiTro,
                    tk.TrangThai,
                    nd.TenNguoiDung,
                    nd.GioiTinh,
                    nd.NgaySinh,
                    nd.SoDienThoai,
                    nd.Email,
                    hv.TenHocVi,
                    hh.TenHocHam,
                    vt.MaVaiTro
                FROM TAI_KHOAN_DANG_NHAP tk
                LEFT JOIN NGUOI_DUNG nd ON nd.MaTaiKhoan = tk.MaTaiKhoan
                LEFT JOIN VAI_TRO vt ON vt.MaVaiTro = nd.MaVaiTro
                LEFT JOIN HOC_VI hv ON hv.MaHocVi = nd.MaHocVi
                LEFT JOIN HOC_HAM hh ON hh.MaHocHam = nd.MaHocHam
                WHERE tk.MaTaiKhoan = %s
                """,
                (account_id,),
            )
            row = cursor.fetchone()

        if not row:
            return JSONResponse(
                {"error": "Không tìm thấy tài khoản."},
                status_code=404,
            )
        return {
            "id": row[0],
            "username": row[1],
            "role": str(row[2]),
            "status": int(row[3]),
            "name": row[4],
            "gender": row[5],
            "birth": row[6].isoformat() if row[6] else "",
            "tel": row[7],
            "email": row[8],
            "degree": row[9],
            "title": row[10],
            "role_id": int(row[11]),
        }
    finally:
        conn.close()


@router.post("/admin/account/{account_id}/status")
def update_account_status(
    request: Request,
    account_id: int,
    status: int = Form(...),
):
    if not has_permission(request, "cap_nhat_trang_thai_tai_khoan"):
        return RedirectResponse(url="/login", status_code=303)

    if status not in (0, 1):
        request.session["error"] = "Trạng thái không hợp lệ."
        return RedirectResponse(url="/admin/account", status_code=303)

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE TAI_KHOAN_DANG_NHAP
                SET TrangThai = %s
                WHERE MaTaiKhoan = %s
                """,
                (status, account_id),
            )

            if cursor.rowcount == 0:
                conn.rollback()
                request.session["error"] = "Tài khoản không tồn tại."
            else:
                conn.commit()
                request.session["success"] = (
                    "Mở khóa tài khoản thành công."
                    if status == 1
                    else "Khóa tài khoản thành công."
                )
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return RedirectResponse(url="/admin/account", status_code=303)


# ====================================Duyet yeu cau========================


def get_required(
    per_page,
    offset,
    created_date_from,
    created_date_to,
    status,
    account_id=None,
):
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    status_val = int(status) if status is not None and str(status).isdigit() else None
    date_from_val = (
        created_date_from.strip()
        if created_date_from and created_date_from.strip()
        else None
    )
    date_to_val = (
        created_date_to.strip()
        if created_date_to and created_date_to.strip()
        else date_from_val
    )

    cursor.execute(
        """
            WITH filtered_schedule AS (
                SELECT
                    lth.MaLichThucHanh,
                    lth.MaLopHocPhan,
                    lth.LoaiYeuCau,
                    lth.MaBuoi,
                    lth.MaTrangThai,
                    lth.NgayYeuCau,
                    lth.NgayThucHanh,
                    lth.MaThu,
                    lth.MaTuanHoc,
                    lth.GhiChu,
                    th.NgayBatDau AS NgayTuanBatDau,
                    lhp.MaHocPhan,
                    lhp.MaHocKy,
                    lhp.MaGiangVien,
                    lhp.SiSo,
                    hp.TenHocPhan,
                    nd.TenNguoiDung AS TenGiangVien,
                    hk.TenHocKy,
                    b.TenBuoi,
                    tt.TenTrangThai,
                    th.TenTuanHoc,
                    n.TenNhom
                FROM LICH_THUC_HANH lth
                JOIN LOP_HOC_PHAN lhp
                    ON lhp.MaLopHocPhan = lth.MaLopHocPhan
                JOIN HOC_PHAN hp ON hp.MaHocPhan = lhp.MaHocPhan
                JOIN NGUOI_DUNG nd ON nd.MaNguoiDung = lhp.MaGiangVien
                JOIN HOC_KY hk ON hk.MaHocKy = lhp.MaHocKy
                JOIN BUOI b ON b.MaBuoi = lth.MaBuoi
                JOIN TRANG_THAI tt ON tt.MaTrangThai = lth.MaTrangThai
                JOIN NHOM n ON n.MaNhom = lhp.MaNhom
                LEFT JOIN TUAN_HOC th ON th.MaTuanHoc = lth.MaTuanHoc
                WHERE hp.TenHocPhan ILIKE %s
                    AND (%s IS NULL OR %s = '' OR lth.NgayYeuCau::date >= %s::date)
                    AND (%s IS NULL OR %s = '' OR lth.NgayYeuCau::date <= %s::date)
                    AND (%s IS NULL OR lth.MaTrangThai = %s)
            ),
            grouped_requests AS (
                SELECT
                    MIN(MaLichThucHanh) AS MaYeuCau,
                    MaLopHocPhan,
                    MaHocPhan,
                    MaHocKy,
                    TenHocKy,
                    SiSo,
                    TenNhom,
                    TenHocPhan,
                    TenGiangVien,
                    LoaiYeuCau,
                    MaBuoi,
                    TenBuoi,
                    MaTrangThai,
                    TenTrangThai,
                    NgayYeuCau,
                    GhiChu,
                    CASE
                        WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh
                        ELSE NULL
                    END AS NgayThucHanh,
                    STRING_AGG(
                        DISTINCT MaThu::text,
                        ', ' ORDER BY MaThu::text
                    ) FILTER (WHERE MaThu IS NOT NULL) AS DanhSachThu,
                    MIN(TenTuanHoc) AS TuanBatDau,
                    MAX(TenTuanHoc) AS TuanKetThuc,
                    (ARRAY_AGG(MaTuanHoc ORDER BY NgayTuanBatDau))[1]
                        AS MaTuanBatDau,
                    (ARRAY_AGG(MaTuanHoc ORDER BY NgayTuanBatDau DESC))[1]
                        AS MaTuanKetThuc
                FROM filtered_schedule
                GROUP BY
                    MaLopHocPhan,
                    MaHocPhan,
                    MaHocKy,
                    TenHocKy,
                    SiSo,
                    TenNhom,
                    TenHocPhan,
                    TenGiangVien,
                    LoaiYeuCau,
                    MaBuoi,
                    TenBuoi,
                    MaTrangThai,
                    TenTrangThai,
                    NgayYeuCau,
                    GhiChu,
                    CASE
                        WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh
                        ELSE NULL
                    END
            )
            SELECT
                gr.MaYeuCau AS "MaYeuCau",
                gr.MaLopHocPhan AS "MaLopHocPhan",
                gr.MaHocPhan AS "MaHocPhan",
                gr.TenHocPhan AS "TenHocPhan",
                gr.TenNhom AS "NhomHocPhan",
                gr.SiSo AS "SoLuongMay",
                (
                    SELECT STRING_AGG(pm.TenPhanMem, ', ' ORDER BY pm.TenPhanMem)
                    FROM HOC_PHAN_PHAN_MEM hppm
                    JOIN PHAN_MEM pm ON pm.MaPhanMem = hppm.MaPhanMem
                    WHERE hppm.MaHocPhan = gr.MaHocPhan
                ) AS "TenPhanMem",
                COALESCE(
                    (
                        SELECT ARRAY_AGG(hppm.MaPhanMem ORDER BY hppm.MaPhanMem)
                        FROM HOC_PHAN_PHAN_MEM hppm
                        WHERE hppm.MaHocPhan = gr.MaHocPhan
                    ),
                    ARRAY[]::integer[]
                ) AS "MaPhanMem",
                gr.LoaiYeuCau AS "LoaiYeuCau",
                gr.MaBuoi AS "BuoiThucHanh",
                gr.TenBuoi AS "TenBuoi",
                gr.MaTrangThai AS "TrangThai",
                gr.TenTrangThai AS "TenTrangThai",
                gr.GhiChu AS "GhiChu",
                TO_CHAR(gr.NgayThucHanh, 'DD/MM/YYYY') AS "NgayThucHanh",
                gr.DanhSachThu AS "DanhSachThu",
                gr.TuanBatDau AS "TuanBatDau",
                gr.TuanKetThuc AS "TuanKetThuc",
                gr.MaTuanBatDau AS "MaTuanBatDau",
                gr.MaTuanKetThuc AS "MaTuanKetThuc",
                gr.TenHocKy AS "TenHocKy",
                TO_CHAR(gr.NgayYeuCau, 'DD/MM/YYYY') AS "NgayYeuCau",
                gr.TenGiangVien AS "TenGiangVien",
                EXISTS (
                    SELECT 1
                    FROM THONG_BAO tb
                    JOIN LICH_THUC_HANH notice_lth
                      ON notice_lth.MaLichThucHanh = tb.MaDoiTuong
                    WHERE tb.MaTaiKhoan = %s
                      AND tb.LoaiThongBao = %s
                      AND notice_lth.MaLopHocPhan = gr.MaLopHocPhan
                      AND notice_lth.LoaiYeuCau = gr.LoaiYeuCau
                      AND notice_lth.MaBuoi = gr.MaBuoi
                      AND notice_lth.NgayYeuCau = gr.NgayYeuCau
                      AND notice_lth.GhiChu IS NOT DISTINCT FROM gr.GhiChu
                      AND (CASE WHEN notice_lth.LoaiYeuCau = 'khac'
                                THEN notice_lth.NgayThucHanh END)
                          IS NOT DISTINCT FROM gr.NgayThucHanh
                      AND tb.DaXem = FALSE
                ) AS "ChuaXem",
                request_counts.total AS "TongSoBuoi",
                request_counts.scheduled AS "SoBuoiDaXep"
            FROM grouped_requests gr
            CROSS JOIN LATERAL (
                SELECT COUNT(*) AS total,
                       COUNT(*) FILTER (
                           WHERE slots.MaTrangThai = 2 AND slots.MaPhong IS NOT NULL
                       ) AS scheduled
                FROM LICH_THUC_HANH slots
                WHERE slots.MaLopHocPhan = gr.MaLopHocPhan
                  AND slots.LoaiYeuCau = gr.LoaiYeuCau
                  AND slots.MaBuoi = gr.MaBuoi
                  AND slots.NgayYeuCau = gr.NgayYeuCau
                  AND slots.GhiChu IS NOT DISTINCT FROM gr.GhiChu
                  AND (CASE WHEN slots.LoaiYeuCau = 'khac'
                            THEN slots.NgayThucHanh END)
                      IS NOT DISTINCT FROM gr.NgayThucHanh
            ) request_counts
            ORDER BY gr.NgayYeuCau DESC, gr.MaYeuCau DESC
            LIMIT %s OFFSET %s
        """,
        (
            "%",
            date_from_val,
            date_from_val,
            date_from_val,
            date_to_val,
            date_to_val,
            date_to_val,
            status_val,
            status_val,
            account_id,
            NOTIFICATION_TYPE_SCHEDULE_REQUEST,
            per_page,
            offset,
        ),
    )

    required = cursor.fetchall()

    cursor.close()
    conn.close()

    return required


def get_sum_required(created_date_from, created_date_to, status):
    conn = get_connection()
    cursor = conn.cursor()

    status_val = int(status) if status is not None and str(status).isdigit() else None
    date_from_val = (
        created_date_from.strip()
        if created_date_from and created_date_from.strip()
        else None
    )
    date_to_val = (
        created_date_to.strip()
        if created_date_to and created_date_to.strip()
        else date_from_val
    )

    cursor.execute(
        """
            SELECT COUNT(*)
            FROM (
                SELECT
                    lhp.MaLopHocPhan,
                    lth.LoaiYeuCau,
                    lth.MaBuoi,
                    lth.MaTrangThai,
                    lth.NgayYeuCau,
                    lth.GhiChu,
                    CASE
                        WHEN lth.LoaiYeuCau = 'khac' THEN lth.NgayThucHanh
                        ELSE NULL
                    END AS NgayThucHanh
                FROM LICH_THUC_HANH lth
                JOIN LOP_HOC_PHAN lhp ON lhp.MaLopHocPhan = lth.MaLopHocPhan
                WHERE (%s IS NULL OR %s = '' OR lth.NgayYeuCau::date >= %s::date)
                    AND (%s IS NULL OR %s = '' OR lth.NgayYeuCau::date <= %s::date)
                    AND (%s IS NULL OR lth.MaTrangThai = %s)
                GROUP BY
                    lhp.MaLopHocPhan,
                    lth.LoaiYeuCau,
                    lth.MaBuoi,
                    lth.MaTrangThai,
                    lth.NgayYeuCau,
                    lth.GhiChu,
                    CASE
                        WHEN lth.LoaiYeuCau = 'khac' THEN lth.NgayThucHanh
                        ELSE NULL
                    END
            ) grouped_requests
        """,
        (
            date_from_val,
            date_from_val,
            date_from_val,
            date_to_val,
            date_to_val,
            date_to_val,
            status_val,
            status_val,
        ),
    )
    amount = cursor.fetchone()[0]
    cursor.close()
    conn.close()
    return amount


def get_semester_current():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
            SELECT MaHocKy, TenHocKy, NamHoc
            FROM HOC_KY
            WHERE CURRENT_DATE BETWEEN NgayBatDau AND NgayKetThuc
            LIMIT 1
        """,
    )
    semester = cursor.fetchone()
    cursor.close()
    conn.close()
    return semester


@router.get("/admin/accept")
def show_accept(
    request: Request,
    page: int = 1,
    created_date_from: str = "",
    created_date_to: str = "",
    status: Optional[str] = Query(None),
):
    if not has_permission(request, "xem_yeu_cau_xep_lich"):
        return RedirectResponse(url="/login", status_code=303)

    account_id = request.session.get("accountId")
    user = get_user_by_id(account_id)
    avt = request.session.get("avt")

    per_page = 10
    offset = (page - 1) * per_page

    status_int = int(status) if (status is not None and status != "") else None
    amount = get_sum_required(created_date_from, created_date_to, status_int)
    required = get_required(
        per_page,
        offset,
        created_date_from,
        created_date_to,
        status_int,
        account_id,
    )
    semester = get_semester_current()

    success = request.session.pop("success", None)

    return templates.TemplateResponse(
        request=request,
        name="admin/accept.html",
        context={
            "user": user,
            "avt": avt,
            "required": required,
            "per_page": per_page,
            "page": page,
            "amount": amount,
            "created_date_from": created_date_from,
            "created_date_to": created_date_to,
            "status": status,
            "semester": semester,
            "success": success,
        },
    )


@router.post("/admin/accept/{required_id}/read")
def mark_required_as_read(request: Request, required_id: int):
    if not (
        has_permission(request, "xem_yeu_cau_xep_lich")
        and has_permission(request, "xem_thong_bao_ca_nhan_quan_tri")
    ):
        return RedirectResponse(url="/login", status_code=303)

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
                WITH target AS (
                    SELECT MaLopHocPhan, LoaiYeuCau, MaBuoi, NgayYeuCau, GhiChu,
                           CASE WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh END AS NgayThucHanh
                    FROM LICH_THUC_HANH WHERE MaLichThucHanh = %s
                )
                UPDATE THONG_BAO tb SET DaXem = TRUE
                FROM LICH_THUC_HANH lth, target t
                WHERE tb.MaTaiKhoan = %s
                  AND tb.LoaiThongBao = %s AND tb.DaXem = FALSE
                  AND tb.MaDoiTuong = lth.MaLichThucHanh
                  AND lth.MaLopHocPhan = t.MaLopHocPhan
                  AND lth.LoaiYeuCau = t.LoaiYeuCau
                  AND lth.MaBuoi = t.MaBuoi
                  AND lth.NgayYeuCau = t.NgayYeuCau
                  AND lth.GhiChu IS NOT DISTINCT FROM t.GhiChu
                  AND (CASE WHEN lth.LoaiYeuCau = 'khac' THEN lth.NgayThucHanh END)
                      IS NOT DISTINCT FROM t.NgayThucHanh
            """,
            (required_id, request.session.get("accountId"), NOTIFICATION_TYPE_SCHEDULE_REQUEST),
        )
        conn.commit()
        unread = get_unread_notification_types(request.session.get("accountId"))
        return {"success": True, "hasUnreadRequests": NOTIFICATION_TYPE_SCHEDULE_REQUEST in unread}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@router.post("/admin/accept/{required_id}/accept")
def accept_required(
    required_id: int,
    request: Request,
):
    if not has_permission(request, "duyet_yeu_cau_xep_lich"):
        return RedirectResponse(url="/login", status_code=303)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            WITH target AS (
                SELECT
                    MaLopHocPhan,
                    LoaiYeuCau,
                    MaBuoi,
                    NgayYeuCau,
                    GhiChu,
                    CASE WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh END
                        AS NgayThucHanh
                FROM LICH_THUC_HANH
                WHERE MaLichThucHanh = %s AND MaTrangThai = 0
                FOR UPDATE
            )
            UPDATE LICH_THUC_HANH lth
            SET MaTrangThai = 1
            FROM target t
            WHERE lth.MaTrangThai = 0
              AND lth.MaLopHocPhan = t.MaLopHocPhan
              AND lth.LoaiYeuCau = t.LoaiYeuCau
              AND lth.MaBuoi = t.MaBuoi
              AND lth.NgayYeuCau = t.NgayYeuCau
              AND lth.GhiChu IS NOT DISTINCT FROM t.GhiChu
              AND (CASE WHEN lth.LoaiYeuCau = 'khac'
                        THEN lth.NgayThucHanh END)
                  IS NOT DISTINCT FROM t.NgayThucHanh
            RETURNING lth.MaLichThucHanh
            """,
            (required_id,),
        )
        updated = cursor.fetchall()
        if not updated:
            conn.rollback()
            return JSONResponse(
                status_code=409,
                content={"success": False, "message": "Yêu cầu không còn chờ duyệt."},
            )
        conn.commit()
        return {"success": True, "message": "Đã thêm vào danh sách chờ xếp lịch."}
    except Exception:
        conn.rollback()
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": "Có lỗi khi cập nhật trạng thái."},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/admin/accept/{required_id}/refuse")
def refuse_required(
    required_id: int,
    request: Request,
    reason: str = Body(..., embed=True),
):
    if not has_permission(request, "duyet_yeu_cau_xep_lich"):
        return RedirectResponse(url="/login", status_code=303)
    reason = reason.strip()
    if not reason:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Vui lòng nhập lý do từ chối."},
        )
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            WITH target AS (
                SELECT
                    MaLopHocPhan,
                    LoaiYeuCau,
                    MaBuoi,
                    NgayYeuCau,
                    GhiChu,
                    CASE WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh END
                        AS NgayThucHanh
                FROM LICH_THUC_HANH
                WHERE MaLichThucHanh = %s
                  AND MaTrangThai IN (0, 1)
                  AND MaPhong IS NULL
                FOR UPDATE
            )
            UPDATE LICH_THUC_HANH lth
            SET MaTrangThai = 3,
                LyDo = %s
            FROM target t
            WHERE lth.MaTrangThai IN (0, 1)
              AND lth.MaPhong IS NULL
              AND lth.MaLopHocPhan = t.MaLopHocPhan
              AND lth.LoaiYeuCau = t.LoaiYeuCau
              AND lth.MaBuoi = t.MaBuoi
              AND lth.NgayYeuCau = t.NgayYeuCau
              AND lth.GhiChu IS NOT DISTINCT FROM t.GhiChu
              AND (CASE WHEN lth.LoaiYeuCau = 'khac'
                        THEN lth.NgayThucHanh END)
                  IS NOT DISTINCT FROM t.NgayThucHanh
            RETURNING lth.MaLichThucHanh
            """,
            (
                required_id,
                reason,
            ),
        )
        updated = cursor.fetchall()
        if not updated:
            conn.rollback()
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "message": "Chỉ có thể từ chối yêu cầu đang chờ duyệt hoặc chờ xếp lịch và chưa được xếp phòng.",
                },
            )
        conn.commit()
        return {"success": True, "message": "Đã từ chối yêu cầu xếp lịch."}
    except Exception:
        conn.rollback()
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": "Có lỗi khi cập nhật trạng thái."},
        )
    finally:
        cursor.close()
        conn.close()


# ================================XEP LICH THUC HANH =================


def get_calendar_semesters():
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT hk.MaHocKy, hk.TenHocKy, hk.NamHoc,
                   th.MaTuanHoc, th.TenTuanHoc, th.NgayBatDau, th.NgayKetThuc
            FROM HOC_KY hk
            LEFT JOIN TUAN_HOC th ON th.MaHocKy = hk.MaHocKy
            ORDER BY hk.NgayBatDau, th.NgayBatDau
        """)
        semesters = {}
        for semester_id, name, year, week_id, week_name, start, end in cursor.fetchall():
            semester = semesters.setdefault(semester_id, {
                "id": semester_id, "name": name, "year": year, "weeks": [],
            })
            if week_id is not None:
                semester["weeks"].append({
                    "id": week_id, "name": week_name,
                    "start": start.isoformat(), "end": end.isoformat(),
                })
        return list(semesters.values())
    finally:
        conn.close()


def get_all_year():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
            SELECT DISTINCT NamHoc
            FROM HOC_KY
            ORDER BY NamHoc DESC
        """,
    )
    years = cursor.fetchone()
    cursor.close()
    conn.close()
    return years


def get_all_room():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            p.MaPhong,
            p.TenPhong,
            p.TinhTrangPhong,
            COUNT(DISTINCT mt.MaMayTinh) FILTER (WHERE mt.TinhTrangMay = 1) AS TongSoMay,
            p.MaCauHinh,
            COALESCE(
                ARRAY_AGG(DISTINCT cpm.MaPhanMem)
                FILTER (WHERE cpm.MaPhanMem IS NOT NULL),
                ARRAY[]::integer[]
            ) AS DanhSachPhanMem
        FROM PHONG p
        LEFT JOIN MAY_TINH mt
            ON p.MaPhong = mt.MaPhong
        LEFT JOIN CAU_HINH_PHAN_MEM cpm
            ON p.MaCauHinh = cpm.MaCauHinh
        GROUP BY
            p.MaPhong,
            p.TenPhong,
            p.TinhTrangPhong,
            p.MaCauHinh
        ORDER BY p.TenPhong;
    """)

    rooms = cursor.fetchall()
    cursor.close()
    conn.close()

    return rooms


def check_room_suitable(room, required):
    if room[2] != 1:
        return False

    if room[4] is None:
        return False

    if room[3] < required["SoLuongMay"]:
        return False

    if required["MaPhanMem"] not in room[5]:
        return False

    return True


def get_weeks_by_semester(semester_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT MaTuanHoc, TenTuanHoc, NgayBatDau, NgayKetThuc
        FROM TUAN_HOC
        WHERE MaHocKy = %s
        ORDER BY NgayBatDau ASC
        """,
        (semester_id,),
    )

    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    weeks = []
    for row in rows:
        weeks.append(
            {
                "id": row[0],
                "name": row[1],
                "start": row[2].strftime("%Y-%m-%d"),
                "end": row[3].strftime("%Y-%m-%d"),
            }
        )

    return weeks


def get_required_for_waiting():
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    # filtered_schedule: lấy yc chờ và ghép nó với các trường trong lớp học phần
    # grouped_requests: gom các dòng trong cùng 1 yc lại
    cursor.execute("""
        WITH filtered_schedule AS (
            SELECT
                lth.MaLichThucHanh,
                lth.MaLopHocPhan,
                lth.LoaiYeuCau,
                lth.MaBuoi,
                lth.MaTrangThai,
                lth.NgayYeuCau,
                lth.NgayThucHanh,
                lth.MaThu,
                lth.MaTuanHoc,
                lth.GhiChu,
                th.NgayBatDau AS NgayTuanBatDau,
                lhp.MaHocPhan,
                lhp.MaHocKy,
                lhp.MaGiangVien,
                lhp.SiSo,
                hp.TenHocPhan,
                CONCAT_WS(' ',
                    CASE WHEN nd.MaHocHam <> 0 THEN NULLIF(RTRIM(BTRIM(hh.TenVietTat), '.'), '') || '.' END,
                    CASE WHEN nd.MaHocVi <> 0 THEN NULLIF(RTRIM(BTRIM(hv.TenVietTat), '.'), '') || '.' END,
                    nd.TenNguoiDung) AS TenGiangVien,
                hk.TenHocKy,
                b.TenBuoi,
                tt.TenTrangThai,
                th.TenTuanHoc,
                n.TenNhom
            FROM LICH_THUC_HANH lth
            JOIN LOP_HOC_PHAN lhp
                ON lhp.MaLopHocPhan = lth.MaLopHocPhan
            JOIN HOC_PHAN hp ON hp.MaHocPhan = lhp.MaHocPhan
            JOIN NGUOI_DUNG nd ON nd.MaNguoiDung = lhp.MaGiangVien
                LEFT JOIN HOC_HAM hh ON hh.MaHocHam = nd.MaHocHam
                LEFT JOIN HOC_VI hv ON hv.MaHocVi = nd.MaHocVi
            JOIN HOC_KY hk ON hk.MaHocKy = lhp.MaHocKy
            JOIN BUOI b ON b.MaBuoi = lth.MaBuoi
            JOIN TRANG_THAI tt ON tt.MaTrangThai = lth.MaTrangThai
            JOIN NHOM n ON n.MaNhom = lhp.MaNhom
            LEFT JOIN TUAN_HOC th ON th.MaTuanHoc = lth.MaTuanHoc
            WHERE lth.MaTrangThai = 1
              AND lth.MaPhong IS NULL
        ),
        grouped_requests AS (
            SELECT
                MIN(MaLichThucHanh) AS MaYeuCau,
                MaLopHocPhan,
                MaHocPhan,
                MaHocKy,
                TenHocKy,
                SiSo,
                TenNhom,
                TenHocPhan,
                TenGiangVien,
                LoaiYeuCau,
                MaBuoi,
                TenBuoi,
                MaTrangThai,
                TenTrangThai,
                NgayYeuCau,
                GhiChu,
                CASE
                    WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh
                    ELSE NULL
                END AS NgayThucHanh,
                STRING_AGG(
                    DISTINCT MaThu::text,
                    ', ' ORDER BY MaThu::text
                ) FILTER (WHERE MaThu IS NOT NULL) AS DanhSachThu,
                MIN(TenTuanHoc) AS TuanBatDau,
                MAX(TenTuanHoc) AS TuanKetThuc,
                (ARRAY_AGG(MaTuanHoc ORDER BY NgayTuanBatDau))[1]
                    AS MaTuanBatDau,
                (ARRAY_AGG(MaTuanHoc ORDER BY NgayTuanBatDau DESC))[1]
                    AS MaTuanKetThuc
            FROM filtered_schedule
            GROUP BY
                MaLopHocPhan,
                MaHocPhan,
                MaHocKy,
                TenHocKy,
                SiSo,
                TenNhom,
                TenHocPhan,
                TenGiangVien,
                LoaiYeuCau,
                MaBuoi,
                TenBuoi,
                MaTrangThai,
                TenTrangThai,
                NgayYeuCau,
                GhiChu,
                CASE
                    WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh
                    ELSE NULL
                END
        )
        SELECT
            gr.MaYeuCau AS "MaYeuCau",
            gr.MaHocPhan AS "MaHocPhan",
            gr.TenHocPhan AS "TenHocPhan",
            CONCAT(display_class.MaHocPhan, LPAD(display_class.MaNhom::text, GREATEST(2, LENGTH(display_class.MaNhom::text)), '0')) AS "MaLopHienThi",
            gr.TenNhom AS "NhomHocPhan",
            gr.SiSo AS "SoLuongMay",
            (
                SELECT STRING_AGG(pm.TenPhanMem, ', ' ORDER BY pm.TenPhanMem)
                FROM HOC_PHAN_PHAN_MEM hppm
                JOIN PHAN_MEM pm ON pm.MaPhanMem = hppm.MaPhanMem
                WHERE hppm.MaHocPhan = gr.MaHocPhan
            ) AS "TenPhanMem",
            COALESCE(
                (
                    SELECT ARRAY_AGG(hppm.MaPhanMem ORDER BY hppm.MaPhanMem)
                    FROM HOC_PHAN_PHAN_MEM hppm
                    WHERE hppm.MaHocPhan = gr.MaHocPhan
                ),
                ARRAY[]::integer[]
            ) AS "MaPhanMem",
            gr.LoaiYeuCau AS "LoaiYeuCau",
            gr.MaBuoi AS "BuoiThucHanh",
            gr.TenBuoi AS "TenBuoi",
            gr.MaTrangThai AS "TrangThai",
            gr.TenTrangThai AS "TenTrangThai",
            gr.GhiChu AS "GhiChu",
            TO_CHAR(gr.NgayThucHanh, 'YYYY-MM-DD') AS "NgayThucHanh",
            gr.DanhSachThu AS "DanhSachThu",
            gr.TuanBatDau AS "TuanBatDau",
            gr.TuanKetThuc AS "TuanKetThuc",
            gr.MaTuanBatDau AS "MaTuanBatDau",
            gr.MaTuanKetThuc AS "MaTuanKetThuc",
            gr.TenHocKy AS "TenHocKy",
            TO_CHAR(gr.NgayYeuCau, 'DD/MM/YYYY') AS "NgayYeuCau",
            gr.TenGiangVien AS "TenGiangVien"
        FROM grouped_requests gr
        JOIN LOP_HOC_PHAN display_class ON display_class.MaLopHocPhan = gr.MaLopHocPhan
        ORDER BY gr.NgayYeuCau DESC, gr.MaYeuCau DESC
    """)

    result = cursor.fetchall()
    cursor.close()
    conn.close()

    return result


def get_scheduled_requests():
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    cursor.execute("""
        WITH filtered_schedule AS (
            SELECT
                lth.MaLichThucHanh,
                lth.MaLopHocPhan,
                lth.LoaiYeuCau,
                lth.MaBuoi,
                lth.MaTrangThai,
                lth.NgayYeuCau,
                lth.NgayThucHanh,
                lth.MaThu,
                lth.MaTuanHoc,
                lth.MaPhong,
                lth.GhiChu,
                lhp.MaHocPhan,
                lhp.MaHocKy,
                lhp.MaGiangVien,
                lhp.SiSo,
                hp.TenHocPhan,
                CONCAT_WS(' ',
                    CASE WHEN nd.MaHocHam <> 0 THEN NULLIF(RTRIM(BTRIM(hh.TenVietTat), '.'), '') || '.' END,
                    CASE WHEN nd.MaHocVi <> 0 THEN NULLIF(RTRIM(BTRIM(hv.TenVietTat), '.'), '') || '.' END,
                    nd.TenNguoiDung) AS TenGiangVien,
                hk.TenHocKy,
                b.TenBuoi,
                tt.TenTrangThai,
                th.TenTuanHoc,
                th.NgayBatDau AS NgayTuanBatDau,
                n.TenNhom
            FROM LICH_THUC_HANH lth
            JOIN LOP_HOC_PHAN lhp
                ON lhp.MaLopHocPhan = lth.MaLopHocPhan
            JOIN HOC_PHAN hp ON hp.MaHocPhan = lhp.MaHocPhan
            JOIN NGUOI_DUNG nd ON nd.MaNguoiDung = lhp.MaGiangVien
                LEFT JOIN HOC_HAM hh ON hh.MaHocHam = nd.MaHocHam
                LEFT JOIN HOC_VI hv ON hv.MaHocVi = nd.MaHocVi
            JOIN HOC_KY hk ON hk.MaHocKy = lhp.MaHocKy
            JOIN BUOI b ON b.MaBuoi = lth.MaBuoi
            JOIN TRANG_THAI tt ON tt.MaTrangThai = lth.MaTrangThai
            JOIN NHOM n ON n.MaNhom = lhp.MaNhom
            LEFT JOIN TUAN_HOC th ON th.MaTuanHoc = lth.MaTuanHoc
            WHERE lth.MaTrangThai = 2
              AND lth.MaPhong IS NOT NULL
        ),
        request_bounds AS (
            SELECT
                MaLopHocPhan,
                LoaiYeuCau,
                MaBuoi,
                NgayYeuCau,
                GhiChu,
                CASE
                    WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh
                    ELSE NULL
                END AS NgayThucHanh,
                MIN(TenTuanHoc) AS TuanBatDau,
                MAX(TenTuanHoc) AS TuanKetThuc,
                (ARRAY_AGG(MaTuanHoc ORDER BY NgayTuanBatDau))[1]
                    AS MaTuanBatDau,
                (ARRAY_AGG(MaTuanHoc ORDER BY NgayTuanBatDau DESC))[1]
                    AS MaTuanKetThuc
            FROM filtered_schedule
            GROUP BY
                MaLopHocPhan,
                LoaiYeuCau,
                MaBuoi,
                NgayYeuCau,
                GhiChu,
                CASE
                    WHEN LoaiYeuCau = 'khac' THEN NgayThucHanh
                    ELSE NULL
                END
        )
        SELECT
            fs.MaLichThucHanh AS "MaYeuCau",
            fs.MaLopHocPhan AS "MaLopHocPhan",
            fs.MaHocPhan AS "MaHocPhan",
            fs.MaHocKy AS "MaHocKy",
            fs.MaGiangVien AS "MaGiangVien",
            fs.MaPhong AS "MaPhong",
            fs.MaTuanHoc AS "MaTuanHoc",
            fs.TenNhom AS "NhomHocPhan",
            fs.SiSo AS "SoLuongMay",
            fs.TenHocPhan AS "TenHocPhan",
            CONCAT(display_class.MaHocPhan, LPAD(display_class.MaNhom::text, GREATEST(2, LENGTH(display_class.MaNhom::text)), '0')) AS "MaLopHienThi",
            (
                SELECT STRING_AGG(pm.TenPhanMem, ', ' ORDER BY pm.TenPhanMem)
                FROM HOC_PHAN_PHAN_MEM hppm
                JOIN PHAN_MEM pm ON pm.MaPhanMem = hppm.MaPhanMem
                WHERE hppm.MaHocPhan = fs.MaHocPhan
            ) AS "TenPhanMem",
            COALESCE(
                (
                    SELECT ARRAY_AGG(hppm.MaPhanMem ORDER BY hppm.MaPhanMem)
                    FROM HOC_PHAN_PHAN_MEM hppm
                    WHERE hppm.MaHocPhan = fs.MaHocPhan
                ),
                ARRAY[]::integer[]
            ) AS "MaPhanMem",
            fs.LoaiYeuCau AS "LoaiYeuCau",
            fs.MaBuoi AS "BuoiThucHanh",
            fs.TenBuoi AS "TenBuoi",
            fs.MaTrangThai AS "TrangThai",
            fs.TenTrangThai AS "TenTrangThai",
            fs.GhiChu AS "GhiChu",
            TO_CHAR(fs.NgayThucHanh, 'YYYY-MM-DD') AS "NgayThucHanh",
            fs.MaThu AS "Thu",
            fs.TenTuanHoc AS "TenTuanHoc",
            rb.TuanBatDau AS "TuanBatDau",
            rb.TuanKetThuc AS "TuanKetThuc",
            rb.MaTuanBatDau AS "MaTuanBatDau",
            rb.MaTuanKetThuc AS "MaTuanKetThuc",
            TO_CHAR(fs.NgayYeuCau, 'DD/MM/YYYY') AS "NgayYeuCau",
            fs.TenGiangVien AS "TenGiangVien"
        FROM filtered_schedule fs
        JOIN LOP_HOC_PHAN display_class ON display_class.MaLopHocPhan = fs.MaLopHocPhan
        JOIN request_bounds rb
          ON rb.MaLopHocPhan = fs.MaLopHocPhan
         AND rb.LoaiYeuCau = fs.LoaiYeuCau
         AND rb.MaBuoi = fs.MaBuoi
         AND rb.NgayYeuCau = fs.NgayYeuCau
         AND rb.GhiChu IS NOT DISTINCT FROM fs.GhiChu
         AND rb.NgayThucHanh IS NOT DISTINCT FROM
             CASE WHEN fs.LoaiYeuCau = 'khac' THEN fs.NgayThucHanh END
        ORDER BY fs.NgayYeuCau DESC, fs.MaLichThucHanh DESC
    """)

    result = cursor.fetchall()
    cursor.close()
    conn.close()

    return result


def get_calendar_request_occurrences():
    """Keep every week/day in a request, including its already scheduled rows."""
    conn = get_connection()
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT lth.MaLichThucHanh AS "id", lth.MaLopHocPhan AS "classId",
                   lth.LoaiYeuCau AS "type", lth.MaBuoi AS "session",
                   lth.NgayYeuCau AS "created", lth.GhiChu AS "note",
                   lth.NgayThucHanh AS "date", lth.MaThu AS "weekday",
                   lth.MaTuanHoc AS "weekId", lth.MaPhong AS "roomId",
                   th.TenTuanHoc AS "weekName", th.NgayBatDau AS "weekStart",
                   lhp.MaHocKy AS "semesterId",
                   hk.TenHocKy AS "semesterName", hk.NamHoc AS "schoolYear"
            FROM LICH_THUC_HANH lth
            JOIN LOP_HOC_PHAN lhp ON lhp.MaLopHocPhan = lth.MaLopHocPhan
            JOIN HOC_KY hk ON hk.MaHocKy = lhp.MaHocKy
            LEFT JOIN TUAN_HOC th ON th.MaTuanHoc = lth.MaTuanHoc
            WHERE lth.MaTrangThai IN (1, 2)
            ORDER BY th.NgayBatDau, lth.MaThu, lth.MaLichThucHanh
        """)
        rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()
    groups = {}
    for row in rows:
        key = (
            row["classId"],
            row["type"],
            row["session"],
            row["created"],
            row["note"],
            row["date"] if row["type"] == "khac" else None,
        )
        group = groups.setdefault(key, {
            "id": row["id"], "occurrences": [],
            "semesterId": row["semesterId"],
            "semesterLabel": f"{row['semesterName']} {row['schoolYear']}",
        })
        group["id"] = min(group["id"], row["id"])
        day = (
            row["weekday"] - 2
            if row["weekday"] is not None
            else (row["date"].weekday() if row["date"] else None)
        )
        group["occurrences"].append(
            {
                "requiredId": row["id"],
                "weekId": row["weekId"],
                "day": day,
                "roomId": row["roomId"],
                "weekName": row["weekName"],
            }
        )
    return list(groups.values())


@router.get("/admin/calendar")
def show_calendar(
    request: Request,
    page: int = 1,
    created_date_from: str = "",
    created_date_to: str = "",
    status: Optional[str] = Query(None),
    report_id: Optional[int] = None,
):
    if not has_permission(request, "xep_lich_thuc_hanh"):
        return RedirectResponse(url="/login", status_code=303)

    account_id = request.session.get("accountId")
    user = get_user_by_id(account_id)
    avt = request.session.get("avt")

    per_page = 10
    offset = (page - 1) * per_page

    status_int = int(status) if (status is not None and status != "") else None
    amount = get_sum_required(created_date_from, created_date_to, status_int)
    required = get_required(
        per_page, offset, created_date_from, created_date_to, status_int
    )
    semester_current = get_semester_current()
    calendar_semesters = get_calendar_semesters()
    selected_semester = next(
        (item for item in calendar_semesters
         if semester_current and item["id"] == semester_current[0]),
        calendar_semesters[0] if calendar_semesters else None,
    )
    all_year = list(dict.fromkeys(item["year"] for item in calendar_semesters))
    all_room = get_all_room()
    all_scheduled = get_scheduled_requests()
    all_required_waiting = get_required_for_waiting()
    calendar_requests = get_calendar_request_occurrences()

    weeks = []
    if selected_semester:
        weeks = list(selected_semester["weeks"])

    report_impact = None
    if report_id is not None:
        if not has_permission(request, "quan_ly_phong"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem báo cáo.")
        report_impact = get_report_schedule_impact(report_id)
        # Include future affected weeks even if they belong to a later semester.
        all_weeks = {week["id"]: week for week in weeks}
        all_weeks.update({week["id"]: week for week in report_impact["weeks"]})
        weeks = sorted(all_weeks.values(), key=lambda week: week["start"])

    success = request.session.pop("success", None)

    return templates.TemplateResponse(
        request=request,
        name="admin/calendar.html",
        context={
            "user": user,
            "avt": avt,
            "required": required,
            "per_page": per_page,
            "page": page,
            "amount": amount,
            "created_date_from": created_date_from,
            "created_date_to": created_date_to,
            "status": status,
            "semester_current": semester_current,
            "selected_semester": selected_semester,
            "calendar_semesters": calendar_semesters,
            "all_year": all_year,
            "all_room": all_room,
            "weeks": weeks,
            "all_scheduled": all_scheduled,
            "all_required_waiting": all_required_waiting,
            "calendar_requests": calendar_requests,
            "report_impact": report_impact,
            "success": success,
        },
    )


# ============= LUU LICH DA XEP ==================
# Xử lý xóa trước:
# - Xóa mọi tuần → xóa hết thứ đó.
# - Xóa một tuần → nếu có lịch lặp thì bung thành từng ngày → bỏ ngày cần xóa → ghi lại ngày còn giữ.

# Xử lý thêm/đổi lịch sau:
# - Xếp mọi tuần → thay lịch của thứ đó bằng lịch lặp mới.
# - Xếp một ngày → giữ các ngày cũ, thêm hoặc đổi phòng đúng ngày được chọn.

# Cập nhật trạng thái → còn lịch có phòng thì 2, hết thì 1.


@router.post("/admin/calendar/save")
def save_calendar_schedule(request: Request, payload: dict = Body(...)):
    if not has_permission(request, "xep_lich_thuc_hanh"):
        return RedirectResponse(url="/login", status_code=303)

    schedules = payload.get("schedules")
    removed_days = payload.get("removedDays", [])
    removed_day_weeks = payload.get("removedDayWeeks", [])
    if not all(
        isinstance(value, list)  # kiem tra du lieu
        for value in (schedules, removed_days, removed_day_weeks)
    ):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Dữ liệu lịch không hợp lệ."},
        )

    try:
        # gom lich can xep
        placements = []
        for item in schedules:
            if not isinstance(item, dict):
                raise ValueError
            required_id = int(item["requiredId"])
            room_id = int(item["roomId"])
            day = int(item["day"])
            week_id = int(item["weekId"])
            existing_schedule = item.get("existingSchedule", False)
            current_week_only = item.get("currentWeekOnly", False)
            if (
                min(required_id, room_id, week_id) <= 0
                or not 0 <= day <= 6
                or not isinstance(existing_schedule, bool)
                or not isinstance(current_week_only, bool)
            ):
                raise ValueError
            placements.append(
                {
                    "required_id": required_id,
                    "room_id": room_id,
                    "day": day,
                    "week_id": week_id,
                    "current_week_only": current_week_only,
                    "existing_schedule": existing_schedule,
                }
            )

        # gom thu can xoa o all tuan
        removals = []
        for key in removed_days:
            required_id, day = (int(value) for value in str(key).split(":"))
            if required_id <= 0 or not 0 <= day <= 6:
                raise ValueError
            removals.append((required_id, day, None))

        # gom thu can xoa o cac tuan cu the
        for key in removed_day_weeks:
            required_id, day, week_id = (int(value) for value in str(key).split(":"))
            if required_id <= 0 or not 0 <= day <= 6 or week_id <= 0:
                raise ValueError
            removals.append((required_id, day, week_id))

    except (KeyError, TypeError, ValueError):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Dữ liệu lịch không hợp lệ."},
        )

    conn = get_connection()
    cursor = conn.cursor()
    touched_ids = set()
    previous_recipients = {}

    def remember_recipients(schedule_ids):
        for schedule_id, account_ids in get_schedule_notification_accounts(
            cursor,
            schedule_ids,
        ).items():
            previous_recipients.setdefault(schedule_id, set()).update(account_ids)

    def reject(message, status_code=400):
        conn.rollback()
        return JSONResponse(
            status_code=status_code,
            content={"success": False, "message": message},
        )

    try:
        # gỡ lịch cần xóa hoặc cần di chuyển trước, rồi mới thêm hoặc đổi lịch
        for required_id, day, week_id in removals:
            cursor.execute(
                """
                    SELECT
                        MaLopHocPhan,
                        LoaiYeuCau,
                        MaBuoi,
                        NgayYeuCau,
                        NgayThucHanh,
                        GhiChu,
                        MaTrangThai,
                        MaPhong
                    FROM LICH_THUC_HANH
                    WHERE MaLichThucHanh = %s
                    FOR UPDATE
                """,
                (required_id,),
            )
            target = cursor.fetchone()
            if not target or target[6] not in (1, 2):
                continue

            class_id, request_type, lesson_id, request_date, practice_date, note = (
                target[:6]
            )
            # tìm lịch cần xóa trước
            schedule_ids_query = """
                SELECT MaLichThucHanh, MaTuanHoc
                FROM LICH_THUC_HANH
                WHERE MaLopHocPhan = %s
                  AND LoaiYeuCau = %s
                  AND MaBuoi = %s
                  AND NgayYeuCau = %s
                  AND GhiChu IS NOT DISTINCT FROM %s
                  AND MaThu = %s
                  AND MaTrangThai = 2
                  AND MaPhong IS NOT NULL
                  AND (CASE WHEN LoaiYeuCau = 'khac'
                            THEN NgayThucHanh END)
                      IS NOT DISTINCT FROM
                      (CASE WHEN %s = 'khac' THEN %s::date END)
            """
            parameters = [
                class_id,
                request_type,
                lesson_id,
                request_date,
                note,
                day + 2,
                request_type,
                practice_date,
            ]
            if week_id is not None:
                schedule_ids_query += " AND MaTuanHoc = %s"
                parameters.append(week_id)
            cursor.execute(schedule_ids_query, tuple(parameters))
            schedule_ids = [row[0] for row in cursor.fetchall()]
            if not schedule_ids:
                continue

            # xóa nó ra khỏi lịch đã xếp, đưa về chờ xếp, mp null
            remember_recipients(schedule_ids)
            cursor.execute(
                """
                    UPDATE LICH_THUC_HANH
                    SET MaPhong = NULL,
                        MaTrangThai = 1
                    WHERE MaLichThucHanh = ANY(%s)
                      AND MaTrangThai = 2
                      AND MaPhong IS NOT NULL
                    RETURNING MaLichThucHanh
                """,
                (schedule_ids,),
            )
            touched_ids.update(row[0] for row in cursor.fetchall())

        # lấy tt lịch cần xếp
        for item in placements:
            required_id = item["required_id"]
            weekday = item["day"] + 2
            cursor.execute(
                """
                    SELECT
                        lth.MaLopHocPhan,
                        lth.LoaiYeuCau,
                        lth.MaBuoi,
                        lth.NgayYeuCau,
                        lth.NgayThucHanh,
                        lth.GhiChu,
                        lth.MaTrangThai,
                        lth.MaThu,
                        lth.MaTuanHoc,
                        lhp.MaHocPhan,
                        lhp.MaHocKy,
                        lhp.SiSo,
                        lth.MaPhong
                    FROM LICH_THUC_HANH lth
                    JOIN LOP_HOC_PHAN lhp
                      ON lhp.MaLopHocPhan = lth.MaLopHocPhan
                    WHERE lth.MaLichThucHanh = %s
                    FOR UPDATE OF lth
                """,
                (required_id,),
            )
            required = cursor.fetchone()
            if not required:
                return reject(f"Không tìm thấy yêu cầu {required_id}.")

            (
                class_id,
                request_type,
                lesson_id,
                request_date,
                practice_date,
                note,
                status,
                original_weekday,
                original_week_id,
                course_id,
                semester_id,
                class_size,
                original_room_id,
            ) = required
            if item["existing_schedule"]:
                if status not in (1, 2):
                    return reject("Lịch này không còn ở trạng thái có thể chỉnh sửa.")
                if original_week_id != item["week_id"]:
                    return reject("Lịch đã xếp chỉ có thể di chuyển trong cùng tuần.")
            elif status != 1 or original_room_id is not None:
                return reject(f"Yêu cầu {required_id} không còn chờ xếp lịch.")

            cursor.execute(
                """
                    SELECT NgayBatDau, NgayKetThuc
                    FROM TUAN_HOC
                    WHERE MaTuanHoc = %s AND MaHocKy = %s
                """,
                (item["week_id"], semester_id),
            )
            target_week = cursor.fetchone()
            if not target_week:
                return reject("Tuần được chọn không thuộc học kỳ của yêu cầu.")

            target_date = target_week[0] + timedelta(days=item["day"])
            if target_date > target_week[1] or (
                request_type == "khac" and target_date != practice_date
            ):
                return reject("Ngày được chọn không hợp lệ với yêu cầu.")

            if item["existing_schedule"]:
                schedule_ids = [required_id]
            else:
                cursor.execute(
                    """
                        SELECT MaLichThucHanh, MaTuanHoc
                        FROM LICH_THUC_HANH
                        WHERE MaLopHocPhan = %s
                          AND LoaiYeuCau = %s
                          AND MaBuoi = %s
                          AND NgayYeuCau = %s
                          AND GhiChu IS NOT DISTINCT FROM %s
                          AND MaThu = %s
                          AND MaTrangThai = 1
                          AND MaPhong IS NULL
                          AND (CASE WHEN LoaiYeuCau = 'khac'
                                    THEN NgayThucHanh END)
                              IS NOT DISTINCT FROM
                              (CASE WHEN %s = 'khac' THEN %s::date END)
                          AND (%s = FALSE OR MaTuanHoc = %s)
                    """,
                    (
                        class_id,
                        request_type,
                        lesson_id,
                        request_date,
                        note,
                        weekday,
                        request_type,
                        practice_date,
                        item["current_week_only"],
                        item["week_id"],
                    ),
                )
                schedule_rows = cursor.fetchall()
                schedule_ids = [
                    row[0] for row in schedule_rows
                ]  # Danh sách mã lịch sẽ cập nhật
                schedule_week_ids = {
                    row[1] for row in schedule_rows
                }  # Tập hợp mã tuần tương ứng
                if item["week_id"] not in schedule_week_ids:
                    return reject("Thứ này không còn trong yêu cầu cần xếp lịch.")
            if item["existing_schedule"]:
                schedule_week_ids = {item["week_id"]}

            # Kiểm tra điều kiện phòng
            cursor.execute(
                """
                    SELECT
                        p.TinhTrangPhong,
                        p.MaCauHinh,
                        COUNT(DISTINCT mt.MaMayTinh) FILTER (WHERE mt.TinhTrangMay = 1),
                        COALESCE(
                            ARRAY_AGG(DISTINCT cpm.MaPhanMem)
                                FILTER (WHERE cpm.MaPhanMem IS NOT NULL),
                            ARRAY[]::integer[]
                        )
                    FROM PHONG p
                    LEFT JOIN MAY_TINH mt ON mt.MaPhong = p.MaPhong
                    LEFT JOIN CAU_HINH_PHAN_MEM cpm
                      ON cpm.MaCauHinh = p.MaCauHinh
                    WHERE p.MaPhong = %s
                    GROUP BY p.TinhTrangPhong, p.MaCauHinh
                """,
                (item["room_id"],),
            )
            room = cursor.fetchone()
            if not room or room[0] != 1 or room[1] is None:
                return reject("Phòng được chọn không khả dụng.")
            if class_size is not None and room[2] < class_size:
                return reject("Phòng không đủ số máy đang hoạt động cho sĩ số lớp học phần.")

            cursor.execute(
                """
                    SELECT COALESCE(
                        ARRAY_AGG(MaPhanMem ORDER BY MaPhanMem),
                        ARRAY[]::integer[]
                    )
                    FROM HOC_PHAN_PHAN_MEM
                    WHERE MaHocPhan = %s
                """,
                (course_id,),
            )
            required_software = set(cursor.fetchone()[0])
            if not required_software.issubset(set(room[3])):
                return reject("Phòng không cài đủ phần mềm của học phần.")

            cursor.execute(
                """
                    SELECT 1
                    FROM LICH_THUC_HANH
                    WHERE MaPhong = %s
                      AND MaTuanHoc = ANY(%s)
                      AND MaThu = %s
                      AND MaBuoi = %s
                      AND MaTrangThai = 2
                      AND NOT (MaLichThucHanh = ANY(%s))
                    LIMIT 1
                """,
                (
                    item["room_id"],
                    list(schedule_week_ids),
                    weekday,
                    lesson_id,
                    schedule_ids,
                ),
            )
            if cursor.fetchone():
                return reject(
                    "Phòng đã có lịch thực hành khác vào buổi này.",
                    status_code=409,
                )

            remember_recipients(schedule_ids)
            cursor.execute(
                """
                    UPDATE LICH_THUC_HANH
                    SET MaPhong = %s,
                        MaThu = %s,
                        MaTrangThai = 2
                    WHERE MaLichThucHanh = ANY(%s)
                      AND MaTrangThai IN (1, 2)
                    RETURNING MaLichThucHanh
                """,
                (item["room_id"], weekday, schedule_ids),
            )
            touched_ids.update(row[0] for row in cursor.fetchall())

        # gửi thông báo
        if touched_ids:
            notify_schedule_recipients(
                cursor,
                touched_ids,
                previous_recipients,
            )
        conn.commit()
        return {"success": True}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


# =========== PHAN CONG CAN BO THEO PHONG ========


@router.get("/admin/staff")
def show_staff_assignments(request: Request):
    if not has_permission(request, "xem_phan_cong_can_bo"):
        return RedirectResponse(url="/login", status_code=303)

    conn = get_connection()
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT MaNguoiDung AS "MaNguoiDung", TenNguoiDung AS "TenNguoiDung"
            FROM NGUOI_DUNG
            WHERE MaVaiTro = 0
            ORDER BY TenNguoiDung, MaNguoiDung
        """)
        staffs = cursor.fetchall()
        cursor.execute("""
            SELECT p.MaPhong AS "MaPhong", p.TenPhong AS "TenPhong",
                   nd.MaNguoiDung AS "MaNguoiQuanLy",
                   COUNT(mt.MaMayTinh) AS "SoLuongMay"
            FROM PHONG p
            LEFT JOIN NGUOI_DUNG nd
              ON nd.MaNguoiDung = p.MaNguoiQuanLy AND nd.MaVaiTro = 0
            LEFT JOIN MAY_TINH mt ON mt.MaPhong = p.MaPhong
            GROUP BY p.MaPhong, p.TenPhong, nd.MaNguoiDung
            ORDER BY p.TenPhong, p.MaPhong
        """)
        rooms = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/staff.html",
        context={
            "user": get_user_by_id(request.session.get("accountId")),
            "avt": request.session.get("avt"),
            "staffs": staffs,
            "rooms": rooms,
            "can_assign": has_permission(request, "phan_cong_can_bo"),
        },
    )


@router.post("/admin/staff/assign")
def assign_staff_to_rooms(request: Request, payload: dict = Body(...)):
    if not has_permission(request, "phan_cong_can_bo"):
        return JSONResponse(
            status_code=403,
            content={
                "success": False,
                "message": "Bạn không có quyền thực hiện thao tác này.",
            },
        )

    try:
        assignments = payload["assignments"]
        if not isinstance(assignments, list):
            raise ValueError
        room_ids = set()
        staff_ids = set()
        for item in assignments:
            if not isinstance(item, dict):
                raise ValueError
            room_id = item["roomId"]
            staff_id = item["staffId"]
            if type(room_id) is not int or room_id <= 0 or room_id in room_ids:
                raise ValueError
            if staff_id is not None and (type(staff_id) is not int or staff_id <= 0):
                raise ValueError
            room_ids.add(room_id)
            if staff_id is not None:
                staff_ids.add(staff_id)
    except (KeyError, TypeError, ValueError):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Thông tin phân công không hợp lệ."},
        )

    if not assignments:
        return {"success": True}

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT MaPhong FROM PHONG WHERE MaPhong = ANY(%s) ORDER BY MaPhong FOR UPDATE",
            (sorted(room_ids),),
        )
        if {row[0] for row in cursor.fetchall()} != room_ids:
            conn.rollback()
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": "Có phòng không còn tồn tại. Vui lòng tải lại trang.",
                },
            )
        if staff_ids:
            cursor.execute(
                "SELECT MaNguoiDung FROM NGUOI_DUNG "
                "WHERE MaNguoiDung = ANY(%s) AND MaVaiTro = 0 FOR SHARE",
                (sorted(staff_ids),),
            )
            if {row[0] for row in cursor.fetchall()} != staff_ids:
                conn.rollback()
                return JSONResponse(
                    status_code=400,
                    content={
                        "success": False,
                        "message": "Người được phân công phải có vai trò cán bộ.",
                    },
                )
        for item in assignments:
            cursor.execute(
                "UPDATE PHONG SET MaNguoiQuanLy = %s WHERE MaPhong = %s",
                (item["staffId"], item["roomId"]),
            )
        conn.commit()
        return {"success": True}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


# ====================================Bao cao tinh trang========================


@router.get("/admin/report")
def show_admin_reports(
    request: Request,
    created_date: Optional[date] = Query(default=None),
):
    if not has_permission(request, "quan_ly_phong"):
        return RedirectResponse(url="/login", status_code=303)

    selected_date = created_date
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT
                    bc.MaBaoCao,
                    p.MaPhong,
                    p.TenPhong,
                    nd.TenNguoiDung,
                    (SELECT STRING_AGG(ttm.MaMayTinh, ', ' ORDER BY ttm.MaMayTinh)
                     FROM TINH_TRANG_MAY_TINH ttm WHERE ttm.MaBaoCao = bc.MaBaoCao) AS DanhSachMay,
                    bc.TinhTrangCuThe,
                    NULL AS TinhTrangHienTai,
                    COALESCE(tb.DaXem, TRUE) AS DaXem,
                    bc.NgayGui
                FROM Bao_cao_tinh_trang bc
                JOIN PHONG p ON p.MaPhong = bc.MaPhong
                JOIN NGUOI_DUNG nd ON nd.MaNguoiDung = bc.MaNguoiDung
                LEFT JOIN THONG_BAO tb
                    ON tb.MaDoiTuong = bc.MaBaoCao
                   AND tb.MaTaiKhoan = %s
                   AND tb.LoaiThongBao = 'BAO_CAO_TINH_TRANG'
                WHERE (%s::date IS NULL OR bc.NgayGui = %s::date)
                ORDER BY bc.MaBaoCao DESC
            """,
            (request.session.get("accountId"), selected_date, selected_date),
        )
        reports = cursor.fetchall()
        reports = [list(report) for report in reports]
        for report in reports:
            header = re.match(r"^\[Máy tính ([^\r\n]*)\]\r?\n", report[5] or "")
            if header:
                if not report[4]:
                    report[4] = header.group(1)
                report[5] = report[5][header.end() :]
        cursor.close()
    finally:
        conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/report.html",
        context={
            "user": get_user_by_id(request.session.get("accountId")),
            "avt": request.session.get("avt"),
            "reports": reports,
            "created_date": selected_date,
            "report_impact_enabled": True,
            "success": request.session.pop("success", None),
        },
    )


@router.get("/admin/report/{report_id}/impact")
def show_report_schedule_impact(request: Request, report_id: int):
    if not has_permission(request, "quan_ly_phong"):
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem báo cáo.")
    impact = get_report_schedule_impact(report_id)
    if not has_permission(request, "xep_lich_thuc_hanh"):
        impact["calendarUrl"] = None
    return JSONResponse(content=impact, headers={"Cache-Control": "no-store"})


@router.post("/admin/report/{report_id}/read")
def mark_report_as_read(request: Request, report_id: int):
    if not (
        has_permission(request, "quan_ly_phong")
        and has_permission(request, "xem_thong_bao_ca_nhan_quan_tri")
    ):
        return RedirectResponse(url="/login", status_code=303)

    account_id = request.session.get("accountId")
    mark_notifications_read(
        account_id,
        NOTIFICATION_TYPE_STATUS_REPORT,
        report_id,
    )
    return {"success": True}


# ============ HO SO CA NHAN ===============


def get_admin_account_id(request):
    if request.session.get("role") != 2 or not has_permission(
        request, "xem_trang_chu_quan_tri"
    ):
        return None
    return request.session.get("accountId")


def get_admin_profile(account_id):
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cursor.execute(
            """
                SELECT nd.MaNguoiDung AS "MaNguoiDung"
                    , nd.TenNguoiDung AS "TenNguoiDung"
                    , nd.SoDienThoai AS "SoDienThoai"
                    , nd.Email AS "Email"
                    , nd.GioiTinh AS "GioiTinh"
                    , nd.NgaySinh AS "NgaySinh"
                    , tk.AnhDaiDien AS "AnhDaiDien"
                FROM NGUOI_DUNG nd
                JOIN TAI_KHOAN_DANG_NHAP tk ON tk.MaTaiKhoan = nd.MaTaiKhoan
                WHERE nd.MaTaiKhoan = %s
                    AND nd.MaVaiTro = 2
            """,
            (account_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def admin_user_notice(request, scope, message, success=False, values=None, field=None):
    request.session["admin_user_notice"] = {
        "scope": scope,
        "message": message,
        "success": success,
        "values": values,
        "field": field,
    }
    anchor = "profile-information" if scope == "profile" else "password-section"
    return RedirectResponse(url=f"/admin/profile#{anchor}", status_code=303)


def get_admin_form_values(profile):
    return {
        "name": profile["TenNguoiDung"] or "",
        "phone": profile["SoDienThoai"] or "",
        "email": profile["Email"] or "",
        "gender": profile["GioiTinh"],
        "birthday": profile["NgaySinh"].isoformat() if profile["NgaySinh"] else "",
    }


# kiem tra yc gui form co token hop le k
def check_admin_user_csrf(request, token):
    expected = request.session.get("admin_user_csrf", "")
    if not expected or not hmac.compare_digest(expected.encode(), token.encode()):
        raise HTTPException(
            status_code=403,
            detail="Phiên biểu mẫu không hợp lệ. Vui lòng tải lại trang.",
        )


@router.get("/admin/profile")
def show_user_admin(request: Request):
    account_id = get_admin_account_id(request)
    profile = get_admin_profile(account_id) if account_id else None
    if not profile:
        return RedirectResponse(url="/login", status_code=303)

    notice = request.session.pop("admin_user_notice", None)
    values = get_admin_form_values(profile)
    # Nếu báo lỗi thì trường đang nhập đúng vẫn giữ nguyên.
    if notice and not notice.get("success") and notice.get("values"):
        for key in ("name", "phone", "gender", "birthday"):
            if key in notice["values"]:
                values[key] = notice["values"][key]

    csrf_token = request.session.setdefault(
        "admin_user_csrf", secrets.token_urlsafe(32)
    )

    return templates.TemplateResponse(
        request=request,
        name="admin/profile.html",
        context={
            "profile": profile,
            "values": values,
            "notice": notice,
            "csrf_token": csrf_token,
            "today": date.today().isoformat(),
            "avt": profile["AnhDaiDien"],
            "success": notice["message"] if notice and notice["success"] else "",
            "error": notice["message"] if notice and not notice["success"] else "",
        },
    )


# ============ CAP NHAT THONG TIN CA NHAN ===============


@router.post("/admin/profile/information")
def update_admin_information(
    request: Request,
    name: str = Form(""),
    phone: str = Form(""),
    gender: str = Form(""),
    birthday: str = Form(""),
    csrf_token: str = Form(""),
):
    account_id = get_admin_account_id(request)
    if not account_id:
        return RedirectResponse(url="/login", status_code=303)
    check_admin_user_csrf(request, csrf_token)

    profile = get_admin_profile(account_id)
    if not profile:
        return RedirectResponse(url="/login", status_code=303)
    values = {
        "name": name.strip(),
        "phone": phone.strip(),
        "gender": gender.strip(),
        "birthday": birthday.strip(),
    }
    if any(value is None or value == "" for value in values.values()):
        return admin_user_notice(
            request,
            "profile",
            "Vui lòng điền đầy đủ thông tin, không được bỏ trống.",
            values=values,
            field=next(
                key for key, value in values.items() if value is None or value == ""
            ),
        )
    name, phone = values["name"], values["phone"]
    gender = str(values["gender"]) if values["gender"] is not None else ""
    birthday = values["birthday"]
    if len(name) > 100:
        return admin_user_notice(
            request,
            "profile",
            "Vui lòng nhập họ tên hợp lệ.",
            values=values,
            field="name",
        )
    if (
        not re.fullmatch(r"[0-9+().\s-]{8,20}", phone)
        or not 8 <= len(re.sub(r"\D", "", phone)) <= 15
    ):
        return admin_user_notice(
            request,
            "profile",
            "Vui lòng nhập số điện thoại hợp lệ.",
            values=values,
            field="phone",
        )
    if gender not in ("", "0", "1"):
        return admin_user_notice(
            request,
            "profile",
            "Giới tính không hợp lệ.",
            values=values,
            field="gender",
        )
    try:
        birth_date = date.fromisoformat(birthday) if birthday else None
        if birth_date and birth_date > date.today():
            raise ValueError
    except ValueError:
        return admin_user_notice(
            request,
            "profile",
            "Ngày sinh không hợp lệ.",
            values=values,
            field="birthday",
        )

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
                UPDATE NGUOI_DUNG
                SET TenNguoiDung=%s
                    ,SoDienThoai=%s
                    ,GioiTinh=%s
                    ,NgaySinh=%s
                WHERE MaTaiKhoan=%s AND MaVaiTro=2
            """,
            (
                name,
                phone,
                int(gender) if gender else None,
                birth_date,
                account_id,
            ),
        )
        if cursor.rowcount != 1:
            raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ cán bộ.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    return admin_user_notice(
        request, "profile", "Đã lưu thông tin cá nhân.", success=True
    )


# ============ DOI MAT KHAU ===============


@router.post("/admin/profile/password")
def change_admin_password(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    confirm_password: str = Form(""),
    csrf_token: str = Form(""),
):
    account_id = get_admin_account_id(request)
    if not account_id:
        return RedirectResponse(url="/login", status_code=303)
    check_admin_user_csrf(request, csrf_token)
    if not all((current_password, new_password, confirm_password)):
        return admin_user_notice(
            request,
            "password",
            "Vui lòng điền đầy đủ thông tin, không được bỏ trống.",
            field=next(
                key
                for key, value in (
                    ("current_password", current_password),
                    ("new_password", new_password),
                    ("confirm_password", confirm_password),
                )
                if not value
            ),
        )
    if new_password != confirm_password:
        return admin_user_notice(
            request,
            "password",
            "Mật khẩu xác nhận không khớp.",
            field="confirm_password",
        )
    if not valid_new_password(new_password):
        return admin_user_notice(
            request,
            "password",
            "Mật khẩu mới cần 8–128 ký tự, có chữ hoa, chữ thường, số và ký tự đặc biệt.",
            field="new_password",
        )

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
                SELECT tk.MatKhau
                FROM TAI_KHOAN_DANG_NHAP tk
                JOIN NGUOI_DUNG nd ON nd.MaTaiKhoan=tk.MaTaiKhoan
                WHERE tk.MaTaiKhoan=%s AND nd.MaVaiTro=2
                FOR UPDATE OF tk
            """,
            (account_id,),
        )
        account = cursor.fetchone()
        if not account or not verify_password(current_password, account[0]):
            return admin_user_notice(
                request,
                "password",
                "Mật khẩu hiện tại không chính xác.",
                field="current_password",
            )
        if new_password == current_password:
            return admin_user_notice(
                request,
                "password",
                "Mật khẩu mới phải khác mật khẩu hiện tại.",
                field="new_password",
            )

        cursor.execute(
            "UPDATE TAI_KHOAN_DANG_NHAP SET MatKhau=%s WHERE MaTaiKhoan=%s",
            (password_hash.hash(new_password), account_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    return admin_user_notice(
        request, "password", "Đã đổi mật khẩu thành công.", success=True
    )

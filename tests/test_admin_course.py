import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from psycopg2.errors import UniqueViolation, ForeignKeyViolation
from routers.admin import (
    add_config, add_course, delete_course, save_course_program,
    show_admin_course_detail, show_admin_course, get_config, get_programs,
)


class CourseManagementTests(unittest.TestCase):
    def setUp(self):
        self.request = SimpleNamespace(session={"accountId": 1})
        self.conn = MagicMock()
        self.cursor = self.conn.cursor.return_value
        for name, value in [("has_permission", True), ("get_connection", self.conn)]:
            patcher = patch("routers.admin." + name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_new_course_normalizes_code_and_name(self):
        self.cursor.fetchone.return_value = None
        result = add_course(self.request, " ct255 ", "  Tin học  ")
        self.assertEqual(result.headers["location"], "/admin/course")
        self.assertEqual(self.cursor.execute.call_args.args[1], ("CT255", "Tin học"))
        self.conn.commit.assert_called_once()
        self.assertIn("success", self.request.session)

    def test_duplicate_course_does_not_insert(self):
        self.cursor.fetchone.return_value = (1,)
        add_course(self.request, "ct255", "Tin học")
        self.assertEqual(self.cursor.execute.call_count, 1)
        self.conn.commit.assert_not_called()
        self.assertIn("đã tồn tại", self.request.session["error"])

    def test_duplicate_from_concurrent_insert_is_a_popup_error(self):
        self.cursor.fetchone.return_value = None
        self.cursor.execute.side_effect = [None, UniqueViolation()]
        add_course(self.request, "ct255", "Tin học")
        self.conn.rollback.assert_called_once()
        self.assertIn("đã tồn tại", self.request.session["error"])

    def test_registered_course_cannot_be_deleted(self):
        self.cursor.fetchone.side_effect = [(1,), (1,)]
        delete_course(self.request, "CT255")
        self.assertFalse(any("DELETE" in call.args[0] for call in self.cursor.execute.call_args_list))
        self.conn.commit.assert_not_called()
        self.assertIn("đăng ký thực hành", self.request.session["error"])

    def test_unregistered_course_deletes_software_links_and_course(self):
        self.cursor.fetchone.side_effect = [(1,), None]
        delete_course(self.request, "CT255")
        deletes = [call.args[0] for call in self.cursor.execute.call_args_list if "DELETE" in call.args[0]]
        self.assertEqual(len(deletes), 2)
        self.assertIn("HOC_PHAN_PHAN_MEM", deletes[0])
        self.conn.commit.assert_called_once()

    def test_fk_violation_during_delete_rolls_back_software_changes(self):
        self.cursor.fetchone.side_effect = [(1,), None]
        self.cursor.execute.side_effect = [None, None, None, ForeignKeyViolation()]
        delete_course(self.request, "CT255")
        self.conn.rollback.assert_called_once()
        self.assertIn("đăng ký thực hành", self.request.session["error"])

    def test_software_update_deduplicates_ids(self):
        self.cursor.fetchone.return_value = (1,)
        self.cursor.fetchall.return_value = [(2,), (9,)]
        save_course_program(self.request, "CT255", [9, 2, 9])
        inserts = [call.args[1] for call in self.cursor.execute.call_args_list if "INSERT" in call.args[0]]
        self.assertEqual(inserts, [("CT255", 2), ("CT255", 9)])
        self.conn.commit.assert_called_once()

    def test_empty_software_selection_is_allowed(self):
        self.cursor.fetchone.return_value = (1,)
        save_course_program(self.request, "CT255", [])
        self.assertIn("DELETE", self.cursor.execute.call_args.args[0])
        self.conn.commit.assert_called_once()

    def test_invalid_software_keeps_previous_selection(self):
        self.cursor.fetchone.return_value = (1,)
        self.cursor.fetchall.return_value = [(2,)]
        save_course_program(self.request, "CT255", [2, 9])
        self.assertFalse(any("DELETE" in call.args[0] for call in self.cursor.execute.call_args_list))
        self.conn.commit.assert_not_called()

    def test_detail_keeps_selections_outside_search_and_page(self):
        self.cursor.fetchone.return_value = ("CT255", "Tin học")
        self.cursor.fetchall.side_effect = [[(1,), (7,)], [(1, "A"), (7, "B")], [(7, "B")]]
        with patch("routers.admin.get_user_by_id", return_value=(1, "Admin")), patch("routers.admin.templates.TemplateResponse") as render:
            show_admin_course_detail(self.request, "CT255", keyword="B", page=2)
        context = render.call_args.kwargs["context"]
        self.assertEqual(context["selected_program_ids"], [1, 7])
        self.assertEqual(len(context["programs"]), 2)
        self.assertEqual(context["course_programs"], [])

    def test_newest_order_is_explicit_for_all_three_lists(self):
        get_config(10, 0, "")
        self.assertIn("ORDER BY MaCauHinh DESC", self.cursor.execute.call_args.args[0])
        get_programs(10, 0, "")
        self.assertIn("ORDER BY MaPhanMem DESC", self.cursor.execute.call_args.args[0])
        self.cursor.fetchone.return_value = (0,)
        with patch("routers.admin.get_user_by_id", return_value=(1, "Admin")), patch("routers.admin.templates.TemplateResponse"):
            show_admin_course(self.request)
        self.assertIn("ORDER BY ThuTuTao DESC", self.cursor.execute.call_args.args[0])

    def test_missing_config_fields_are_rejected_on_server(self):
        result = add_config(self.request, "", "8GB", "SSD", "GPU")
        self.assertEqual(result.status_code, 303)
        self.cursor.execute.assert_not_called()
        self.assertIn("error", self.request.session)

    def test_configuration_success_and_database_failure(self):
        add_config(self.request, "CPU", "8GB", "SSD", "GPU")
        self.assertIn("success", self.request.session)
        self.cursor.execute.side_effect = UniqueViolation()
        self.request.session.clear()
        add_config(self.request, "CPU", "8GB", "SSD", "GPU")
        self.assertIn("error", self.request.session)
        self.conn.rollback.assert_called_once()

    def test_permission_is_required(self):
        with patch("routers.admin.has_permission", return_value=False):
            result = add_course(self.request, "ct255", "Tin học")
        self.assertEqual(result.headers["location"], "/login")
        self.cursor.execute.assert_not_called()

const weeks = JSON.parse(document.getElementById("weeks-data").textContent);
const scheduledRequests = JSON.parse(
  document.getElementById("scheduled-data").textContent,
);
const reportImpact = JSON.parse(document.getElementById("report-impact-data")?.textContent || "null");
const affectedSchedules = new Map((reportImpact?.schedules || []).map(item => [String(item.scheduleId), item]));

function isReportAffectedSchedule(schedule, weekId, day) {
  const affected = affectedSchedules.get(String(schedule.requiredId));
  return Boolean(affected && affected.date > reportImpact.today &&
    Number(affected.roomId) === Number(schedule.roomId) &&
    Number(affected.weekId) === Number(weekId) &&
    Number(affected.day) === Number(day) &&
    Number(affected.session) === Number(schedule.session));
}

let temporarySchedules = [];
let isEditing = false;


const calendarRequests = JSON.parse(
  document.getElementById("calendar-requests-data").textContent,
);
const requestByRow = new Map();
const waitingItems = new Map();
let selectedSemesterId = document.getElementById("accept-page").dataset.selectedSemester;
calendarRequests.forEach((request) =>
  request.occurrences.forEach((slot) => {
    requestByRow.set(String(slot.requiredId), request);
  }),
);
document.querySelectorAll(".required-item").forEach((item) => {
  const request = requestByRow.get(item.dataset.requiredId);
  if (request) waitingItems.set(String(request.id), item);
});
function isSelectedSemesterRequest(item) {
  const request = requestByRow.get(String(item.dataset.requiredId));
  return Boolean(selectedSemesterId && request &&
    String(request.semesterId) === selectedSemesterId);
}
function updateRequestSemesterState(item) {
  const request = requestByRow.get(String(item.dataset.requiredId));
  const locked = !isSelectedSemesterRequest(item);
  item.classList.toggle("other-semester", locked);
  item.dataset.semesterLabel = request?.semesterLabel || "Không thuộc học kỳ đang chọn";
  item.setAttribute("aria-disabled", String(locked));
  item.draggable = isEditing && !locked;
}
function sameRequest(firstId, secondId) {
  const first = requestByRow.get(String(firstId));
  const second = requestByRow.get(String(secondId));
  return first && second
    ? first.id === second.id
    : String(firstId) === String(secondId);
}
function isScheduleRemoved(requiredId, day, weekId) {
  for (const key of removedScheduleDays) {
    const [id, removedDay] = key.split(":");
    if (sameRequest(id, requiredId) && Number(removedDay) === Number(day))
      return true;
  }
  for (const key of removedScheduleDayWeeks) {
    const [id, removedDay, removedWeek] = key.split(":");
    if (
      sameRequest(id, requiredId) &&
      Number(removedDay) === Number(day) &&
      Number(removedWeek) === Number(weekId)
    )
      return true;
  }
  return false;
}
function getPendingOccurrences(requiredId) {
  const request = requestByRow.get(String(requiredId));
  if (!request) return [];
  const assigned = new Set(
    getAllSchedules().map((schedule) => String(schedule.requiredId)),
  );
  return request.occurrences.filter(
    (slot) => !assigned.has(String(slot.requiredId)),
  );
}
function syncWaitingList() {
  const list = document.querySelector(".required-list");
  waitingItems.forEach((item, id) => {
    const request = calendarRequests.find(
      (request) => String(request.id) === id,
    );
    if (!request) return;
    // Restored cards act as requests, not as moves of a single database row.
    item.dataset.source = "";
    item.dataset.date = item.dataset.requestDate || "";
    item.dataset.days = [
      ...new Set(request.occurrences.map((slot) => slot.day + 2)),
    ].join(", ");
    item.dataset.weekStart = request.occurrences[0].weekId;
    item.dataset.weekEnd =
      request.occurrences[request.occurrences.length - 1].weekId;
    const timeLabel = item.querySelector(".required-item-time");
    if (timeLabel) {
      const sessionLabel =
        { 1: "Sáng", 2: "Chiều", 3: "Tối" }[item.dataset.session] || "";
      const dayLabels = [
        ...new Set(request.occurrences.map((slot) => slot.day)),
      ]
        .sort((a, b) => a - b)
        .map((day) => (day === 6 ? "Chủ nhật" : "Thứ " + (day + 2)));
      timeLabel.textContent =
        sessionLabel +
        " | " +
        (item.dataset.date ||
          dayLabels.join(", ") +
            " | Tuần " +
            request.occurrences[0].weekName +
            " - Tuần " +
            request.occurrences[request.occurrences.length - 1].weekName);
    }
    updateRequestSemesterState(item);
    if (getPendingOccurrences(item.dataset.requiredId).length) {
      if (item.parentElement !== list) list.appendChild(item);
    } else item.remove();
  });
}

let removedScheduleDays = new Set(); // lưu các thứ trong 1 yêu cầu
function getScheduleDayKey(requiredId, day) {
  return `${String(requiredId)}:${Number(day)}`;
}

let removedScheduleDayWeeks = new Set(); //lưu cho trường hợp xóa 1 yêu cầu dài hạn nhưng chỉ xóa của 1 tuần
function getScheduleDayWeekKey(requiredId, day, weekId) {
  return `${getScheduleDayKey(requiredId, day)}:${Number(weekId)}`;
}

const today = new Date();

function getMonday(date) {
  const monday = new Date(date);
  const day = monday.getDay();

  monday.setDate(monday.getDate() - (day === 0 ? 6 : day - 1));
  monday.setHours(0, 0, 0, 0);

  return monday;
}

let currentMonday = getMonday(today);

function formatDate(date) {
  const day = String(date.getDate()).padStart(2, "0");
  const month = String(date.getMonth() + 1).padStart(2, "0");

  return `${day}/${month}`;
}

function parseDate(dateString) {
  const [year, month, day] = dateString.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function toDateString(date) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}

// ================= LẤY DANH SÁCH LỊCH =================

function getAllSchedules() {
  const databaseSchedules = scheduledRequests.map((item) => ({
    source: "database",
    requiredId: String(item.MaYeuCau),
    roomId: Number(item.MaPhong),
    session: Number(item.BuoiThucHanh),
    date: item.NgayThucHanh || "",
    days: item.MaTuanHoc
      ? String(item.Thu)
      : item.DanhSachThu || (item.Thu ? String(item.Thu) : ""),
    dates: (item.DanhSachNgay || "").split(",").filter(Boolean),
    weekStart: Number(item.MaTuanBatDau),
    weekEnd: Number(item.MaTuanKetThuc),
    weekId: Number(item.MaTuanHoc) || null,
    currentWeekOnly: Boolean(item.MaTuanHoc),
    existingSchedule: true,
  }));

  const newSchedules = temporarySchedules.map((item) => ({
    source: "temporary",
    requiredId: String(item.requiredId),
    roomId: Number(item.roomId),
    session: Number(item.session),
    date: item.date || "",
    days: item.days || "",
    dates: [],
    weekStart: Number(item.weekStart),
    weekEnd: Number(item.weekEnd),
    weekId: item.currentWeekOnly ? Number(item.weekId) : null,
    day: Number(item.day),
    currentWeekOnly: Boolean(item.currentWeekOnly),
    existingSchedule: Boolean(item.existingSchedule),
  }));

  const overrides = new Set(newSchedules.map((item) => item.requiredId));
  return [
    ...databaseSchedules.filter(
      (item) =>
        !overrides.has(item.requiredId) &&
        !isScheduleRemoved(item.requiredId, Number(item.days) - 2, item.weekId),
    ),
    ...newSchedules,
  ];
}

// ================= VẼ LỊCH =================

let currentIndex = -1;
const savedSession = sessionStorage.getItem("adminCalendarSession");
let currentSession = ["1", "2", "3"].includes(savedSession)
  ? savedSession
  : "1";
function clearCalendarDragHighlights() {
  document.querySelectorAll(".schedule-cell").forEach((cell) => {
    cell.classList.remove("invalid-cell", "drag-over");
    delete cell.dataset.invalid;
  });
}

function renderScheduledRequests() {
  clearCalendarDragHighlights();
  // Xóa lịch đang hiển thị trước khi vẽ lại
  document.querySelectorAll(".schedule-cell").forEach((cell) => {
    cell.innerHTML = "";
    cell.classList.remove("report-impact-cell");
    delete cell.dataset.occupied;
    delete cell.dataset.requiredId;
  });

  if (currentIndex < 0 || !weeks.length) return;

  const currentWeek = weeks[currentIndex];
  const allSchedules = getAllSchedules();

  allSchedules.forEach((schedule) => {
    let occurrences = [];
    const databaseItem =
      schedule.source === "database"
        ? scheduledRequests.find(
            (item) => String(item.MaYeuCau) === schedule.requiredId,
          )
        : null;

    const temporaryItem =
      schedule.source === "temporary"
        ? temporarySchedules.find(
            (item) => String(item.requiredId) === schedule.requiredId,
          )
        : null;

    const item = databaseItem || temporaryItem;

    if (!item) return;

    // co hien thi dung tuan k
    if (schedule.date) {
      if (
        schedule.date < currentWeek.start ||
        schedule.date > currentWeek.end
      ) {
        return;
      }
    } else {
      if (schedule.weekId && schedule.weekId !== Number(currentWeek.id)) {
        return;
      }
      if (schedule.currentWeekOnly && schedule.weekId !== currentWeek.id) {
        return;
      }
      if (
        !schedule.currentWeekOnly &&
        (schedule.weekStart > currentWeek.id ||
          schedule.weekEnd < currentWeek.id)
      ) {
        return;
      }
    }

    if (schedule.date) {
      occurrences.push({
        date: schedule.date,
        day: (parseDate(schedule.date).getDay() + 6) % 7,
      });
    } else if (schedule.source === "temporary") {
      const date = new Date(parseDate(currentWeek.start));
      date.setDate(date.getDate() + schedule.day);
      occurrences.push({
        date: schedule.currentWeekOnly ? toDateString(date) : "",
        day: schedule.day,
      });
    } else if (schedule.weekId) {
      const day = Number(schedule.days) - 2;
      if (day >= 0 && day <= 6) {
        occurrences.push({ date: "", day });
      }
    } else {
      const recurringDays = schedule.days
        .split(",")
        .filter(Boolean)
        .map((day) => Number(day.trim()) - 2);
      recurringDays.forEach((day) => occurrences.push({ date: "", day }));
      schedule.dates.forEach((date) => {
        const scheduledDate = parseDate(date);
        if (date >= currentWeek.start && date <= currentWeek.end) {
          occurrences.push({
            date,
            day: (scheduledDate.getDay() + 6) % 7,
          });
        }
      });
    }

    occurrences = occurrences.filter(
      ({ day, date }) =>
        day >= 0 &&
        day <= 6 &&
        (!date || (date >= currentWeek.start && date <= currentWeek.end)),
    );

    occurrences.forEach(({ day, date }) => {
      if (day < 0 || day > 6) return;

      const cell = document.querySelector(
        `.schedule-cell[data-room="${schedule.roomId}"][data-day="${day}"]`,
      );

      if (!cell) return;

      if (schedule.session !== Number(currentSession)) return;

      const card = document.createElement("div");
      card.className = "scheduled-item";
      card.draggable = isEditing;
      card.dataset.day = String(day);

      const course = item.TenHocPhan || item.course || "";
      const group = item.NhomHocPhan || item.group || "";
      const classCode = item.MaLopHienThi || item.classCode || "";
      const teacher = item.TenGiangVien || item.teacher || "";

      const courseElement = document.createElement("div");
      courseElement.className = "scheduled-item-course";
      courseElement.textContent = course;
      card.appendChild(courseElement);

      if (classCode) {
        const groupElement = document.createElement("div");
        groupElement.className = "scheduled-item-group";
        groupElement.textContent = classCode;
        card.appendChild(groupElement);
      }

      const teacherElement = document.createElement("div");
      teacherElement.className = "scheduled-item-teacher";
      teacherElement.textContent = teacher;
      card.appendChild(teacherElement);

      card.dataset.requiredId = schedule.requiredId;
      card.dataset.source = schedule.existingSchedule
        ? "database"
        : schedule.source;
      card.dataset.weekId = schedule.weekId || "";
      card.dataset.course = course;
      card.dataset.group = group;
      card.dataset.classCode = classCode;
      card.dataset.teacher = teacher;
      card.dataset.session = schedule.session;
      card.dataset.machines = item.SoLuongMay || item.machines || "";
      card.dataset.software = JSON.stringify(
        item.MaPhanMem || item.software || [],
      );
      card.dataset.date = item.NgayThucHanh || item.date || "";
      card.dataset.requestDate = card.dataset.date;
      card.dataset.days = schedule.days;
      card.dataset.weekStart = schedule.weekStart || "";
      card.dataset.weekEnd = schedule.weekEnd || "";
      card.dataset.weekStartName = item.TuanBatDau || item.weekStartName || "";
      card.dataset.weekEndName = item.TuanKetThuc || item.weekEndName || "";

      if (temporaryItem) {
        card.requiredItem = temporaryItem.requiredItem || null;
      }

      if (isReportAffectedSchedule(schedule, currentWeek.id, day)) {
        cell.classList.add("report-impact-cell");
        card.classList.add("report-impact-item");
        const warning = document.createElement("div");
        warning.className = "schedule-impact-warning";
        warning.textContent = "⚠️ Phòng hiện tại không còn phù hợp với yêu cầu.";
        cell.appendChild(warning);
      }
      cell.appendChild(card);
      cell.dataset.occupied = "true";
      cell.dataset.requiredId = schedule.requiredId;
    });
  });
}

// ================= HIỂN THỊ TUẦN =================

const dayElements = document.querySelectorAll(".day-of-week");
const previousWeek = document.getElementById("previousWeek");
const nextWeek = document.getElementById("nextWeek");
const weekName = document.getElementById("weekName");
const weekSpace = document.getElementById("week-space");

function renderCalendarWeek() {
  if (weeks.length === 0 || currentIndex < 0) {
    weekSpace.textContent = "";
    weekName.textContent = "Chưa có dữ liệu tuần học";
    previousWeek.disabled = true;
    nextWeek.disabled = true;

    dayElements.forEach((element) => {
      element.textContent = "";
    });

    return;
  }

  const week = weeks[currentIndex];

  weekName.textContent = `Tuần ${week.name}`;
  weekSpace.textContent = `${formatDate(parseDate(week.start))} - ${formatDate(parseDate(week.end))}`;

  dayElements.forEach((element) => {
    const dayIndex = Number(element.dataset.day);
    const date = parseDate(week.start);

    date.setDate(date.getDate() + dayIndex);

    element.textContent = `(${formatDate(date)})`;
  });

  previousWeek.disabled = currentIndex === 0;
  nextWeek.disabled = currentIndex === weeks.length - 1;
}

// ================= CHUYỂN TUẦN =================

previousWeek.addEventListener("click", () => {
  if (currentIndex > 0) {
    currentIndex--;
    renderCalendarWeek();
    renderScheduledRequests();
  }
});

nextWeek.addEventListener("click", () => {
  if (currentIndex < weeks.length - 1) {
    currentIndex++;
    renderCalendarWeek();
    renderScheduledRequests();
  }
});

function findCurrentWeek() {
  const now = new Date();
  now.setHours(0, 0, 0, 0);

  return weeks.findIndex((week) => {
    const start = parseDate(week.start);
    const end = parseDate(week.end);

    return now >= start && now <= end;
  });
}

function findCurrentWeek() {
  const now = new Date();
  now.setHours(0, 0, 0, 0);

  return weeks.findIndex((week) => {
    const start = parseDate(week.start);
    const end = parseDate(week.end);

    return now >= start && now <= end;
  });
}

currentIndex = findCurrentWeek();

if (currentIndex === -1 && weeks.length > 0) {
  currentIndex = 0;
}

const reportTarget = reportImpact?.schedules?.[0];
if (reportTarget) {
  const targetIndex = weeks.findIndex(week => Number(week.id) === Number(reportTarget.weekId));
  if (targetIndex >= 0) currentIndex = targetIndex;
  currentSession = String(reportTarget.session);
}

// ================= CHỌN BUỔI =================

const sessionBtn = document.querySelectorAll(".session-btn");
const calendarBody = document.getElementById("calendar-body");

function changeSession(session) {
  currentSession = session;
  sessionStorage.setItem("adminCalendarSession", session);

  sessionBtn.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.session === session);
  });

  renderScheduledRequests();
}

sessionBtn.forEach((btn) => {
  btn.addEventListener("click", () => {
    changeSession(btn.dataset.session);
  });
});

changeSession(currentSession);
renderCalendarWeek();

// ================= POPUP =================

const popupError = document.getElementById("popup-error");
const popupMessageError = document.getElementById("popup-error-message");
const popupErrorClose = document.getElementById("popup-error-close");

function showErrorPopup(message) {
  if (popupMessageError && popupError) {
    popupMessageError.textContent = message;
    popupError.classList.add("show");
  } else {
    window.alert(message);
  }
}

popupErrorClose?.addEventListener("click", () => {
  popupError.classList.remove("show");
});

const popupSuccess = document.getElementById("popup-success");
const popupSuccessMessage = document.getElementById("popup-success-message");
const calendarPage = document.getElementById("accept-page");

if (calendarPage?.dataset.success) {
  popupSuccessMessage.textContent = calendarPage.dataset.success;
  popupSuccess.classList.add("show");
  setTimeout(() => {
    window.location.reload();
  }, 300);
}

// ================= KIỂM TRA NGÀY YÊU CẦU =================

function checkRequestDate(item, day, weekId, targetDate) {
  const request = requestByRow.get(String(item.dataset.requiredId));
  if (!request) return false;
  return request.occurrences.some(
    (slot) =>
      Number(slot.weekId) === Number(weekId) &&
      slot.day === Number(day) &&
      (!item.classList.contains("scheduled-item") ||
        String(slot.requiredId) === String(item.dataset.requiredId)),
  );
}

// ================= KIỂM TRA PHÒNG =================

function getRoomUnsuitableReason(room, item) {
  const roomStatus = Number(room.dataset.roomStatus);
  const machineCount = Number(room.dataset.machineCount);
  const configId = room.dataset.configId;

  const softwareList = JSON.parse(room.dataset.software || "[]").map(Number);
  const requiredSoftware = JSON.parse(item.dataset.software || "[]");

  const reasons = [];
  if (roomStatus !== 1) reasons.push(roomStatus === 0 ? "Phòng đang bảo trì." : "Phòng không hoạt động.");
  if (!configId) reasons.push("Phòng chưa được thiết lập cấu hình máy.");

  if (machineCount < Number(item.dataset.machines)) {
    const required = Number(item.dataset.machines);
    reasons.push(`Thiếu ${required - machineCount} máy: phòng có ${machineCount} máy hoạt động, yêu cầu ${required} máy.`);
  }

  const missingSoftware = requiredSoftware.filter(id => !softwareList.includes(Number(id)));
  if (missingSoftware.length) reasons.push(`Thiếu ${missingSoftware.length} phần mềm theo yêu cầu của học phần.`);

  return reasons.join("\n");
}

// ================= KIỂM TRA XUNG ĐỘT =================

let draggedItem = null;

function checkConflictJS(roomId, session, day, weekId, targetDate) {
  const allSchedules = getAllSchedules();

  for (const item of allSchedules) {
    if (
      draggedItem &&
      String(item.requiredId) === String(draggedItem.dataset.requiredId)
    ) {
      continue;
    }

    if (
      Number(item.roomId) !== Number(roomId) ||
      Number(item.session) !== Number(session)
    ) {
      continue;
    }

    if (item.date) {
      if (item.date === targetDate) {
        return true;
      }
      continue;
    }

    if (item.dates?.includes(targetDate)) {
      return true;
    }

    if (item.weekId && Number(item.weekId) !== Number(weekId)) {
      continue;
    }

    if (
      !item.currentWeekOnly &&
      (weekId < item.weekStart || weekId > item.weekEnd)
    ) {
      continue;
    }

    const scheduledDays = item.days
      ? item.days
          .split(",")
          .filter(Boolean)
          .map((d) => Number(d.trim()) - 2)
      : [];

    if (scheduledDays.includes(day) || item.source === "temporary") {
      if (item.source === "temporary") {
        if (Number(item.day) === Number(day)) return true;
      } else {
        return true;
      }
    }
  }

  return false;
}

function validateScheduleDrop(cell, item, sourceCard = null) {
  if (item.classList.contains("required-item") && !isSelectedSemesterRequest(item)) {
    return { valid: false, message: "Yêu cầu không thuộc học kỳ đang chọn." };
  }
  const week = weeks[currentIndex];
  if (!week) {
    return { valid: false, message: "Không xác định được tuần đang xếp lịch." };
  }

  const day = Number(cell.dataset.day);
  const weekId = Number(week.id);
  const targetDate = parseDate(week.start);
  targetDate.setDate(targetDate.getDate() + day);
  const dateString = toDateString(targetDate);
  const isSourceCell = sourceCard?.parentElement === cell;

  if (isSourceCell) {
    return { valid: false, message: "Đây là vị trí hiện tại của lịch." };
  }
  if (String(item.dataset.session) !== String(currentSession)) {
    return {
      valid: false,
      message: "Hãy chọn đúng buổi thực hành của yêu cầu.",
    };
  }
  if (!checkRequestDate(item, day, weekId, dateString)) {
    return { valid: false, message: "Ngày hoặc thứ này không thuộc yêu cầu." };
  }
  const roomReason = getRoomUnsuitableReason(cell.closest("tr"), item);
  if (roomReason) {
    return {
      valid: false,
      message: roomReason,
    };
  }
  if (cell.dataset.occupied === "true") {
    return { valid: false, message: "Trùng lịch: ô này đã có yêu cầu khác trong cùng phòng, ngày và buổi." };
  }
  if (
    !sourceCard &&
    getAssignedDays(item.dataset.requiredId, weekId).has(day)
  ) {
    return {
      valid: false,
      message: "Yêu cầu này đã được xếp vào thứ đó trong tuần hiện tại.",
    };
  }
  if (
    checkConflictJS(
      cell.dataset.room,
      Number(item.dataset.session),
      day,
      weekId,
      dateString,
    )
  ) {
    return { valid: false, message: "Phòng đã có lịch vào buổi này." };
  }

  return { valid: true, message: "" };
}

// ================= LÀM MỜ CÁC Ô LỊCH KHÔNG HỢP LỆ =================

const scheduleCells = document.querySelectorAll(".schedule-cell");
function highlightInvalidCells(item) {
  const week = weeks[currentIndex];

  if (!week) return;

  scheduleCells.forEach((cell) => {
    const { valid } = validateScheduleDrop(cell, item, draggedScheduleCard);
    cell.classList.toggle("invalid-cell", !valid);
    cell.dataset.invalid = valid ? "false" : "true";
  });
}

// ===========KHÔI PHỤC YÊU CẦU =============

function getRequiredDays(item) {
  if (item.dataset.date) {
    return [(parseDate(item.dataset.date).getDay() + 6) % 7];
  }

  return (item.dataset.days || "")
    .split(",")
    .filter(Boolean)
    .map((day) => Number(day.trim()) - 2);
}

function setRequestDragEffect(event, item) {
  event.dataTransfer.effectAllowed = "copyMove";
  event.dataTransfer.setData("text/plain", item.dataset.requiredId);
}

function restoreRequiredItem(card) {
  const item = document.createElement("div");

  item.className = "required-item";
  item.draggable = isEditing;

  item.dataset.requiredId = card.dataset.requiredId;
  item.dataset.source = card.dataset.source || "";
  item.dataset.weekId = card.dataset.weekId || "";
  item.dataset.course = card.dataset.course;
  item.dataset.group = card.dataset.group || "";
  item.dataset.classCode = card.dataset.classCode || "";
  item.dataset.teacher = card.dataset.teacher;
  item.dataset.session = card.dataset.session;
  item.dataset.machines = card.dataset.machines;
  item.dataset.software = card.dataset.software;
  item.dataset.date = card.dataset.requestDate || "";
  item.dataset.requestDate = item.dataset.date;
  item.dataset.days = card.dataset.days || "";
  item.dataset.weekStart = card.dataset.weekStart || "";
  item.dataset.weekEnd = card.dataset.weekEnd || "";
  item.dataset.weekStartName = card.dataset.weekStartName || "";
  item.dataset.weekEndName = card.dataset.weekEndName || "";

  const sessionText =
    {
      1: "Sáng",
      2: "Chiều",
      3: "Tối",
    }[card.dataset.session] || "";

  let scheduleText = "";

  if (card.dataset.date) {
    scheduleText = card.dataset.date;
  } else {
    const dayNames = {
      2: "Thứ 2",
      3: "Thứ 3",
      4: "Thứ 4",
      5: "Thứ 5",
      6: "Thứ 6",
      7: "Thứ 7",
      8: "Chủ nhật",
    };

    const days = (card.dataset.days || "")
      .split(",")
      .map((day) => dayNames[Number(day.trim())])
      .filter(Boolean)
      .join(", ");

    const weekStart = card.dataset.weekStartName || card.dataset.weekStart;
    const weekEnd = card.dataset.weekEndName || card.dataset.weekEnd;

    scheduleText = `${days} | Tuần ${weekStart} - Tuần ${weekEnd}`;
  }

  const courseElement = document.createElement("div");
  courseElement.className = "required-item-course";
  courseElement.textContent = card.dataset.course || "";

  if (card.dataset.classCode) {
    const groupElement = document.createElement("div");
    groupElement.className = "required-item-group";
    groupElement.textContent = card.dataset.classCode;
    item.appendChild(groupElement);
  }

  const teacherElement = document.createElement("div");
  teacherElement.className = "required-item-teacher";
  teacherElement.textContent = card.dataset.teacher || "";

  const timeElement = document.createElement("div");
  timeElement.className = "required-item-time";
  timeElement.textContent = `${sessionText} | ${scheduleText}`;

  item.prepend(courseElement);
  item.append(teacherElement, timeElement);

  // Gắn sự kiện kéo thả cho phần tử được khôi phục
  item.addEventListener("dragstart", (event) => {
    if (!isEditing || !isSelectedSemesterRequest(item)) {
      event.preventDefault();
      return;
    }

    draggedItem = item;

    setRequestDragEffect(event, item);

    item.classList.add("dragging");
    highlightInvalidCells(item);
  });

  item.addEventListener("dragend", resetCalendarDrag);

  updateRequestSemesterState(item);
  return item;
}

// ================= KÉO THẢ ITEM =================

const requiredItems = document.querySelectorAll(".required-item");

requiredItems.forEach((item) => {
  item.addEventListener("dragstart", (event) => {
    if (!isEditing || !isSelectedSemesterRequest(item)) {
      event.preventDefault();
      return;
    }

    draggedItem = item;

    setRequestDragEffect(event, item);

    item.classList.add("dragging");
    highlightInvalidCells(item);
  });

  item.addEventListener("dragend", resetCalendarDrag);
});

// ================= KÉO YÊU CẦU VÀO LỊCH =================

// kiem tra sau khi keo thi con bao nhieu thu trong yc (lay thu da xep lich r)
function getAssignedDays(requiredId, weekId = Number(weeks[currentIndex]?.id)) {
  return new Set(
    getAllSchedules()
      .filter(
        (schedule) =>
          sameRequest(schedule.requiredId, requiredId) &&
          Number(schedule.weekId) === Number(weekId),
      )
      .map((schedule) =>
        schedule.source === "temporary"
          ? Number(schedule.day)
          : Number(schedule.days) - 2,
      ),
  );
}

function completesPlacement(
  item,
  day,
  weekId = Number(weeks[currentIndex]?.id),
  currentWeekOnly = true,
) {
  const pending = getPendingOccurrences(item.dataset.requiredId);
  return (
    pending.length > 0 &&
    pending.every(
      (slot) =>
        slot.day === Number(day) &&
        (!currentWeekOnly || Number(slot.weekId) === Number(weekId)),
    )
  );
}

let pendingSchedulePlacement = null;
const scheduleScopePopup = document.getElementById(
  "popup-confirm-schedule-scope",
);

// thuc hien xep lich
function placeRequestOnCalendar(cell, item, day, weekId, currentWeekOnly) {
  const request = requestByRow.get(String(item.dataset.requiredId));
  if (!request) return;
  const moving = item.classList.contains("scheduled-item");
  const slots = moving
    ? request.occurrences.filter(
        (slot) => String(slot.requiredId) === String(item.dataset.requiredId),
      )
    : getPendingOccurrences(item.dataset.requiredId).filter(
        (slot) =>
          slot.day === Number(day) &&
          (!currentWeekOnly || Number(slot.weekId) === Number(weekId)),
      );
  if (!waitingItems.has(String(request.id))) {
    const restored = restoreRequiredItem(item);
    waitingItems.set(String(request.id), restored);
  }
  for (const slot of slots) {
    temporarySchedules = temporarySchedules.filter(
      (schedule) => String(schedule.requiredId) !== String(slot.requiredId),
    );
    temporarySchedules.push({
      requiredId: String(slot.requiredId),
      roomId: Number(cell.dataset.room),
      day: Number(day),
      session: Number(item.dataset.session),
      weekId: Number(slot.weekId),
      currentWeekOnly: true,
      existingSchedule: true,
      course: item.dataset.course,
      group: item.dataset.group || "",
      classCode: item.dataset.classCode || "",
      teacher: item.dataset.teacher,
      machines: Number(item.dataset.machines),
      software: JSON.parse(item.dataset.software || "[]"),
      date: item.dataset.requestDate || item.dataset.date || "",
      days: item.dataset.days || "",
      weekStart: item.dataset.weekStart,
      weekEnd: item.dataset.weekEnd,
      weekStartName: item.dataset.weekStartName,
      weekEndName: item.dataset.weekEndName,
      requiredItem: waitingItems.get(String(request.id)),
    });
  }
  renderScheduledRequests();
  syncWaitingList();
}

function closeScheduleScopePopup() {
  scheduleScopePopup.classList.remove("show");
  pendingSchedulePlacement = null;
}

function confirmScheduleScope(currentWeekOnly) {
  if (pendingSchedulePlacement) {
    const { cell, item, day, weekId } = pendingSchedulePlacement;
    placeRequestOnCalendar(cell, item, day, weekId, currentWeekOnly);
  }
  closeScheduleScopePopup();
}

document
  .getElementById("schedule-scope-all")
  .addEventListener("click", () => confirmScheduleScope(false));
document
  .getElementById("schedule-scope-current")
  .addEventListener("click", () => confirmScheduleScope(true));
document
  .getElementById("schedule-scope-cancel")
  .addEventListener("click", closeScheduleScopePopup);

// ================= QUÁ TRÌNH KÉO VÀO Ô LỊCH =================

scheduleCells.forEach((cell) => {
  cell.addEventListener("dragover", (event) => {
    if (!isEditing) return;

    event.preventDefault();

    const day = Number(cell.dataset.day);
    const activeItem = draggedItem || draggedScheduleCard;
    const validation = activeItem
      ? validateScheduleDrop(cell, activeItem, draggedScheduleCard)
      : { valid: false };

    if (!validation.valid) {
      event.dataTransfer.dropEffect = "none";
    } else {
      event.dataTransfer.dropEffect =
        draggedScheduleCard || completesPlacement(activeItem, day)
          ? "move"
          : "copy";
    }

    cell.classList.toggle("drag-over", validation.valid);
  });

  cell.addEventListener("dragleave", () => {
    cell.classList.remove("drag-over");
  });

  cell.addEventListener("drop", (event) => {
    event.preventDefault();
    cell.classList.remove("drag-over");

    if (!isEditing) return;

    if (draggedScheduleCard) {
      const sourceCard = draggedScheduleCard;
      const day = Number(cell.dataset.day);
      const week = weeks[currentIndex];
      const weekId = Number(week?.id);
      const validation = validateScheduleDrop(cell, sourceCard, sourceCard);
      if (!validation.valid) {
        return;
      }

      const sourceDay = Number(sourceCard.dataset.day);
      const requiredId = sourceCard.dataset.requiredId;
      if (
        sourceDay !== day &&
        !sourceCard.dataset.date &&
        sourceCard.dataset.days
      ) {
        removedScheduleDayWeeks.add(
          getScheduleDayWeekKey(requiredId, sourceDay, weekId),
        );
      }

      placeRequestOnCalendar(cell, sourceCard, day, weekId, true);
      sourceCard.remove();
      renderScheduledRequests();
      return;
    }

    if (!draggedItem) return;

    const item = draggedItem;
    const validation = validateScheduleDrop(cell, item);
    if (!validation.valid) {
      showErrorPopup(validation.message);
      return;
    }

    const day = Number(cell.dataset.day);
    const weekId = Number(weeks[currentIndex]?.id);
    const startWeek = Number(item.dataset.weekStart);
    const endWeek = Number(item.dataset.weekEnd);
    const isLongTermRequest =
      !item.dataset.date && startWeek > 0 && endWeek > startWeek;

    if (isLongTermRequest) {
      pendingSchedulePlacement = { cell, item, day, weekId };
      scheduleScopePopup.classList.add("show");
    } else {
      placeRequestOnCalendar(cell, item, day, weekId, false);
    }
  });
});

// ================= THUC THI XOA LICH =================

const requiredList = document.querySelector(".required-list");

function executeDeleteSchedule(requiredId, mode, day) {
  const currentWeekId = Number(weeks[currentIndex]?.id);
  const request = requestByRow.get(String(requiredId));
  if (!request) return;
  if (!waitingItems.has(String(request.id))) {
    const card = [...document.querySelectorAll(".scheduled-item")].find(
      (card) =>
        sameRequest(card.dataset.requiredId, requiredId) &&
        Number(card.dataset.day) === Number(day),
    );
    if (card) waitingItems.set(String(request.id), restoreRequiredItem(card));
  }
  temporarySchedules = temporarySchedules.filter(
    (schedule) =>
      !sameRequest(schedule.requiredId, requiredId) ||
      Number(schedule.day) !== Number(day) ||
      (mode === "current_week" && Number(schedule.weekId) !== currentWeekId),
  );
  if (mode === "all") {
    removedScheduleDays.add(getScheduleDayKey(requiredId, day));
  } else {
    removedScheduleDayWeeks.add(
      getScheduleDayWeekKey(requiredId, day, currentWeekId),
    );
  }
  renderScheduledRequests();
  syncWaitingList();
}

// ================= KÉO LỊCH VỀ DANH SÁCH =================

let pendingDeleteRequiredId = null; //ma yc cho xoa
let pendingDeleteDay = null; //thu cho xoa
let draggedScheduleDay = null; //thu cua the dang keo
let draggedScheduleCard = null;

requiredList.addEventListener("dragover", (event) => {
  if (!isEditing) return;

  event.preventDefault();
  event.dataTransfer.dropEffect = "move";
});

requiredList.addEventListener("drop", (event) => {
  event.preventDefault();

  if (!isEditing) return;

  const requiredId = String(event.dataTransfer.getData("text/plain"));
  const scheduledCards = document.querySelectorAll(
    `.scheduled-item[data-required-id="${requiredId}"]`,
  );

  if (scheduledCards.length === 0) return;

  const firstCard = draggedScheduleCard || scheduledCards[0];
  const draggedDay = draggedScheduleDay;

  if (!Number.isInteger(draggedDay)) return;

  // Kiểm tra xem yêu cầu này có kéo dài nhiều tuần không
  const weekStart = Number(firstCard.dataset.weekStart);
  const weekEnd = Number(firstCard.dataset.weekEnd);
  const request = requestByRow.get(requiredId);
  const spansMultipleWeeks = request
    ? new Set(request.occurrences.map((slot) => slot.weekId)).size > 1
    : weekStart && weekEnd && weekStart !== weekEnd;

  pendingDeleteRequiredId = requiredId;
  pendingDeleteDay = draggedDay;

  if (spansMultipleWeeks) {
    popupConfirmDelete.classList.add("show");
  } else {
    executeDeleteSchedule(requiredId, "all", draggedDay);
  }
});

// ===============CAC BTN ==============

const btnDeleteAll = document.getElementById("btn-delete-all");
btnDeleteAll.addEventListener("click", () => {
  if (pendingDeleteRequiredId) {
    executeDeleteSchedule(pendingDeleteRequiredId, "all", pendingDeleteDay);
  }
  closeConfirmPopup();
});

const btnDeleteOne = document.getElementById("btn-delete-one");
btnDeleteOne.addEventListener("click", () => {
  if (pendingDeleteRequiredId) {
    executeDeleteSchedule(
      pendingDeleteRequiredId,
      "current_week",
      pendingDeleteDay,
    );
  }
  closeConfirmPopup();
});

const popupConfirmDelete = document.getElementById("popup-confirm-delete");
function closeConfirmPopup() {
  popupConfirmDelete.classList.remove("show");
  pendingDeleteRequiredId = null;
  pendingDeleteDay = null;
}

const btnDeleteCancel = document.getElementById("btn-delete-cancel");
btnDeleteCancel.addEventListener("click", closeConfirmPopup);

// ================= KÉO THẺ LỊCH =================

document.addEventListener("dragstart", (event) => {
  const card = event.target.closest(".scheduled-item");

  if (!card) return;
  if (!isEditing) {
    event.preventDefault();
    return;
  }

  draggedScheduleDay = Number(card.dataset.day);
  draggedScheduleCard = card;
  draggedItem = card;
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", card.dataset.requiredId);
  highlightInvalidCells(card);
});

function resetCalendarDrag() {
  draggedItem?.classList.remove("dragging");
  clearCalendarDragHighlights();
  draggedItem = null;
  draggedScheduleCard = null;
  draggedScheduleDay = null;
  stopAutoScroll();
}

// Drop cleans up even when rendering removed the original dragged card,
// so its dragend event can no longer bubble from that card to document.
document.addEventListener("drop", resetCalendarDrag);
document.addEventListener("dragend", resetCalendarDrag, true);

// ================= AUTO SCROLL KHI KÉO =================

let autoScrollInterval = null;

document.addEventListener("dragover", function (event) {
  const isDraggingCalendarItem =
    isEditing && (draggedItem || Number.isInteger(draggedScheduleDay));

  if (
    !isDraggingCalendarItem ||
    !document.scrollingElement ||
    document.scrollingElement.scrollHeight <= window.innerHeight
  ) {
    stopAutoScroll();
    return;
  }

  const visibleTop = 0;
  const visibleBottom = window.innerHeight;
  const mouseY = event.clientY;

  const edgeSize = 80; // vung kich hoat ham
  const scrollSpeed = 12; // toc do cuon

  clearInterval(autoScrollInterval);
  autoScrollInterval = null;

  // Kéo gần mép dưới: cuộn xuống
  if (
    mouseY > visibleBottom - edgeSize &&
    mouseY < visibleBottom &&
    event.clientX >= 0 &&
    event.clientX <= window.innerWidth
  ) {
    autoScrollInterval = setInterval(() => {
      window.scrollBy({ top: scrollSpeed, behavior: "instant" });
    }, 16);
  }

  // Kéo gần mép trên: cuộn lên
  else if (
    mouseY < visibleTop + edgeSize &&
    mouseY > visibleTop &&
    event.clientX >= 0 &&
    event.clientX <= window.innerWidth
  ) {
    autoScrollInterval = setInterval(() => {
      window.scrollBy({ top: -scrollSpeed, behavior: "instant" });
    }, 16);
  }
});


function stopAutoScroll() {
  clearInterval(autoScrollInterval);
  autoScrollInterval = null;
}

// ================= CHỈNH SỬA LỊCH =================

const editBtn = document.getElementById("editBtn");
const cancelBtn = document.getElementById("cancelBtn");
const saveBtn = document.getElementById("saveBtn");
const cancelEditPopup = document.getElementById("popup-cancel-edit");
const cancelEditStayBtn = document.getElementById("cancel-edit-stay");
const cancelEditDiscardBtn = document.getElementById("cancel-edit-discard");

function setEditingMode(editing) {
  isEditing = editing;
  requiredList.classList.toggle("is-locked", !editing);
  requiredList.setAttribute("aria-disabled", String(!editing));

  requiredList.querySelectorAll(".required-item").forEach((item) => {
    updateRequestSemesterState(item);
  });
  document.querySelectorAll(".scheduled-item").forEach((item) => {
    item.draggable = editing;
  });

  editBtn.hidden = editing;
  cancelBtn.hidden = !editing;
  saveBtn.hidden = !editing;
}

editBtn.addEventListener("click", () => {
  setEditingMode(true);
});

saveBtn.addEventListener("click", async () => {
  saveBtn.disabled = true;

  try {
    const response = await fetch("/admin/calendar/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        schedules: temporarySchedules.map((schedule) => ({
          requiredId: schedule.requiredId,
          roomId: schedule.roomId,
          day: schedule.day,
          weekId: schedule.weekId,
          currentWeekOnly: Boolean(schedule.currentWeekOnly),
          existingSchedule: Boolean(schedule.existingSchedule),
        })),
        removedDays: Array.from(removedScheduleDays),
        removedDayWeeks: Array.from(removedScheduleDayWeeks),
      }),
    });
    const result = await response.json().catch(() => ({}));

    if (!response.ok || !result.success) {
      showErrorPopup(result.message || "Không thể lưu lịch thực hành.");
      return;
    }

    window.location.reload();
  } catch (error) {
    console.error("Lỗi khi lưu lịch thực hành:", error);
    showErrorPopup("Không thể kết nối để lưu lịch thực hành.");
  } finally {
    saveBtn.disabled = false;
  }
});

cancelBtn.addEventListener("click", () => {
  cancelEditPopup.classList.add("show");
});

cancelEditStayBtn.addEventListener("click", () => {
  cancelEditPopup.classList.remove("show");
});

cancelEditDiscardBtn.addEventListener("click", () => {
  window.location.reload();
});

setEditingMode(false);

waitingItems.forEach((item) => {
  item.dataset.requestDate = item.dataset.date || "";
});
syncWaitingList();

if (reportTarget) {
  window.requestAnimationFrame?.(() => {
    document.querySelector(".schedule-cell.report-impact-cell")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  });
}

// Chuyển kỳ trong trang để giữ các thay đổi lịch chưa lưu.
const calendarSemesters = JSON.parse(document.getElementById("calendar-semesters-data").textContent);
const semesterFilter = document.getElementById("calendar-semester");
const yearFilter = document.getElementById("calendar-year");
document.getElementById("calendar-filters").addEventListener("submit", event => event.preventDefault());

function changeCalendarSemester() {
  const semester = calendarSemesters.find(item => String(item.id) === semesterFilter.value);
  resetCalendarDrag();
  selectedSemesterId = semester ? String(semester.id) : "";
  weeks.splice(0, weeks.length, ...(semester?.weeks || []));
  currentIndex = findCurrentWeek();
  if (currentIndex < 0 && weeks.length) currentIndex = 0;
  renderCalendarWeek();
  renderScheduledRequests();
  syncWaitingList();
}

semesterFilter.addEventListener("change", changeCalendarSemester);
yearFilter.addEventListener("change", () => {
  const previous = calendarSemesters.find(item => String(item.id) === semesterFilter.value);
  const semesters = calendarSemesters.filter(item => item.year === yearFilter.value);
  semesterFilter.replaceChildren(...semesters.map(item => new Option(item.name, String(item.id))));
  const matching = semesters.find(item => item.name === previous?.name);
  if (matching) semesterFilter.value = String(matching.id);
  semesterFilter.disabled = !semesters.length;
  changeCalendarSemester();
});

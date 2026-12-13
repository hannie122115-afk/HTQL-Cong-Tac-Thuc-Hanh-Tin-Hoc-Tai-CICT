const reportModal = document.getElementById("computer-report");
const closeReportButton = document.getElementById("close-report");
const impactSection = document.getElementById("report-impact");
const impactStatus = document.getElementById("report-impact-status");
const impactList = document.getElementById("report-impact-list");
const viewCalendarLink = document.getElementById("report-view-calendar");
let impactVersion = 0;

async function loadReportImpact(reportId) {
  if (!impactSection) return;
  const version = ++impactVersion;
  impactSection.hidden = false;
  impactList.replaceChildren();
  viewCalendarLink.hidden = true;
  viewCalendarLink.removeAttribute("href");
  impactStatus.textContent = "Đang kiểm tra các lịch thực hành sắp tới...";
  try {
    const response = await fetch(`/admin/report/${reportId}/impact`, { cache: "no-store" });
    if (!response.ok) throw new Error("Không kiểm tra được lịch bị ảnh hưởng. Vui lòng mở lại báo cáo để thử lại.");
    const result = await response.json();
    if (version !== impactVersion) return;
    if (!result.requests.length) {
      impactStatus.textContent = "Đã xem xét sửa chữa. Hiện không còn lịch cần điều chỉnh.";
      return;
    }
    impactStatus.textContent = "";
    result.requests.forEach(request => {
      const item = document.createElement("article");
      item.className = "report-impact-request";
      const warning = document.createElement("p");
      warning.className = "report-impact-warning";
      warning.textContent = `⚠️ Phòng hiện tại không còn phù hợp với yêu cầu YC${request.requiredId}.`;
      item.appendChild(warning);
      const details = document.createElement("dl");
      [
        ["Học phần", `${request.courseCode} — ${request.courseName}`],
        ["Nhóm học phần", request.groupName || "Chưa cập nhật"],
      ].forEach(([label, value]) => {
        const term = document.createElement("dt");
        term.textContent = label;
        const description = document.createElement("dd");
        description.textContent = value;
        details.append(term, description);
      });
      item.appendChild(details);
      impactList.appendChild(item);
    });
    const hint = document.createElement("p");
    hint.textContent = "Xem lịch ngay để điều chỉnh phòng phù hợp.";
    impactList.appendChild(hint);
    if (result.calendarUrl) {
      viewCalendarLink.href = result.calendarUrl;
      viewCalendarLink.hidden = false;
    }
  } catch (error) {
    if (version === impactVersion) impactStatus.textContent = error.message;
  }
}

function closeReport() {
  impactVersion++;
  reportModal.classList.remove("show");
  reportModal.setAttribute("aria-hidden", "true");
}

function markReportAsRead(button) {
  if (button.dataset.read === "true") {
    return;
  }

  fetch(`/admin/report/${button.dataset.reportId}/read`, { method: "POST" })
    .then((response) => {
      if (!response.ok) {
        throw new Error(`Could not mark report as read (${response.status}).`);
      }

      button.dataset.read = "true";
      button.closest("tr").classList.remove("is-unread");
      button.closest("tr").classList.add("is-read");
    })
    .catch((error) => {
      console.error("Unable to save report read state:", error);
    });
}

document.querySelectorAll(".report-detail-act").forEach((button) => {
  button.addEventListener("click", () => {
    markReportAsRead(button);

    const computerId = (button.dataset.computerId || "").trim();
    const isComputerReport = computerId !== "";

    document.getElementById("report-type").textContent = isComputerReport
      ? "Tình trạng máy tính"
      : "Tình trạng phòng";
    document.getElementById("report-title").textContent = isComputerReport
      ? "Báo cáo tình trạng máy tính"
      : "Báo cáo tình trạng phòng";
    document.getElementById("report-code").textContent =
      `BC${button.dataset.reportId}`;
    document.getElementById("report-room-id").textContent =
      button.dataset.roomId;
    document.getElementById("report-computer-item").hidden =
      !isComputerReport;
    document.getElementById("report-computer-id").textContent = computerId;
    document.getElementById("report-description").textContent =
      button.dataset.description;
    document.getElementById("report-reporter").textContent =
      button.dataset.reporter;

    reportModal.classList.add("show");
    reportModal.setAttribute("aria-hidden", "false");
    closeReportButton.focus();
    loadReportImpact(button.dataset.reportId);
  });
});

closeReportButton.addEventListener("click", closeReport);

reportModal.addEventListener("click", (event) => {
  if (event.target === reportModal) {
    closeReport();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && reportModal.classList.contains("show")) {
    closeReport();
  }
});

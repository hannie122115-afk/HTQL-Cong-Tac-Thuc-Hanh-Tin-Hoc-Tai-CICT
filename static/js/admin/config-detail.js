// EDIT / CANCEL / SAVE
const editBtn = document.getElementById("config-edit-btn");
const cancelBtn = document.getElementById("config-cancel-btn");
const saveBtn = document.getElementById("config-save-btn");

const configValues = document.querySelectorAll(
  ".config-detail-item-info > .config-value:not(.room-value)",
);

const configInputs = document.querySelectorAll(".config-input");

const roomValue = document.querySelector(".room-value");
const roomBox = document.getElementById("config-room-box");

// EDIT

const configInfoContainer = document.querySelector(
  ".config-detail-info-container",
);

editBtn.addEventListener("click", function () {
  configInfoContainer.classList.add("editing");
  editBtn.style.display = "none";
  cancelBtn.style.display = "inline-flex";
  saveBtn.style.display = "inline-flex";

  configValues.forEach(function (element) {
    element.style.display = "none";
  });

  configInputs.forEach(function (input) {
    input.style.display = "block";
  });

  roomValue.style.display = "none";
  roomBox.style.display = "flex";
});

// ROOM DROPDOWN
const roomConfigTitle = document.getElementById("config-room-title");

if (roomConfigTitle && roomBox) {
  roomConfigTitle.addEventListener("click", function (e) {
    e.stopPropagation();
    roomBox.classList.toggle("show");
  });
}

// CANCEL EDIT
const popupConfirm = document.getElementById("popup-confirm");
const popupCancelNo = document.getElementById("popup-cancel-no");
const popupCancelYes = document.getElementById("popup-cancel-yes");

cancelBtn.addEventListener("click", function () {
  popupConfirm.classList.add("show");
});

popupCancelNo.addEventListener("click", function () {
  popupConfirm.classList.remove("show");
});

popupCancelYes.addEventListener("click", function () {
  popupConfirm.classList.remove("show");
  window.location.reload();
});

// SUCCESS EDIT CONFIG POPUP

const popupSuccess = document.getElementById("popup-success");
const popupSuccessMessage = document.getElementById("popup-success-message");
const configPage = document.getElementById("config-page");
const successMessage = configPage.dataset.success;

if (successMessage) {
  popupSuccessMessage.textContent = successMessage;
  popupSuccess.classList.add("show");
  setTimeout(() => {
    window.location.reload();
  }, 300);
}

// Software selection and search.
const addProgramBtn = document.getElementById("config-detail-add-act");
const programFormContainer = document.getElementById("program-form-container");
const programForm = document.getElementById("program-form");
programForm.addEventListener("click", event => {
  if (event.target.closest("input, label, button, a, select, textarea")) return;
  const row = event.target.closest(".config-program-option");
  const checkbox = row?.querySelector('input[name="program_ids"]');
  if (checkbox && !checkbox.disabled) checkbox.click();
});
const programToolbar = document.getElementById("config-program-toolbar");
const programList = document.getElementById("config-program-list");
const programPagination = document.getElementById("config-program-pagination");
const programSearchForm = document.getElementById("config-program-search-form");
const programSearchButton = document.getElementById("config-program-search-btn");
const programSearchStatus = document.getElementById("config-program-search-status");
let programSearchVersion = 0;
function setProgramEditing(editing) {
  programFormContainer.classList.toggle("show", editing);
  programToolbar.hidden = editing;
  programList.hidden = editing;
  programPagination.hidden = editing;
}
addProgramBtn.addEventListener("click", () => setProgramEditing(true));
document.getElementById("config-program-cancel").addEventListener("click", () => {
  programForm.reset();
  programSearchForm.reset();
  programSearchVersion++;
  programSearchButton.disabled = false;
  programSearchStatus.hidden = true;
  document.querySelectorAll(".config-program-option").forEach(row => { row.hidden = false; });
  setProgramEditing(false);
});
programSearchForm.addEventListener("submit", async event => {
  event.preventDefault();
  const version = ++programSearchVersion;
  const url = new URL(programSearchForm.action, window.location.href);
  url.searchParams.set("keyword", document.getElementById("config-program-search").value.trim());
  programSearchButton.disabled = true;
  programSearchStatus.hidden = false;
  programSearchStatus.textContent = "Đang tìm kiếm phần mềm...";
  try {
    const response = await fetch(url, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("Không thể tìm kiếm phần mềm. Vui lòng thử lại.");
    const result = await response.json();
    if (version !== programSearchVersion) return;
    const matches = new Set(result.programIds.map(String));
    let count = 0;
    document.querySelectorAll(".config-program-option").forEach(row => {
      row.hidden = !matches.has(row.querySelector('input[name="program_ids"]').value);
      if (!row.hidden) count++;
    });
    programSearchStatus.textContent = count ? "Tìm thấy " + count + " phần mềm." : "Không tìm thấy phần mềm phù hợp.";
  } catch (error) {
    if (version === programSearchVersion) programSearchStatus.textContent = error.message || "Không thể tìm kiếm phần mềm.";
  } finally {
    if (version === programSearchVersion) programSearchButton.disabled = false;
  }
});

// CONFIRM DELETE PROGRAM POPUP
const deleteConfirmPopup = document.getElementById("popup-delete-confirm");
const deleteNoBtn = document.getElementById("popup-delete-no");
const deleteYesBtn = document.getElementById("popup-delete-yes");
let deleteUrl = "";
const deleteButtons = document.querySelectorAll(
  ".config-detail-delete-program",
);
deleteButtons.forEach(function (btn) {
  btn.addEventListener("click", function (e) {
    e.preventDefault();
    deleteUrl = this.href;
    deleteConfirmPopup.classList.add("show");
  });
});

deleteNoBtn.addEventListener("click", function () {
  deleteConfirmPopup.classList.remove("show");
});

deleteYesBtn.addEventListener("click", function () {
  window.location.href = deleteUrl;
});

(() => {
  const name = document.getElementById("course-name");
  const nameValue = document.getElementById("course-name-value");
  const editButton = document.getElementById("course-edit-btn");
  const cancelButton = document.getElementById("course-cancel-btn");
  const saveButton = document.getElementById("course-save-btn");
  const errorPopup = document.getElementById("popup-error");
  const showError = message => {
    document.getElementById("popup-error-message").textContent = message;
    errorPopup.classList.add("show");
  };
  function setEditing(editing) {
    name.hidden = !editing;
    nameValue.hidden = editing;
    editButton.hidden = editing;
    cancelButton.hidden = !editing;
    saveButton.hidden = !editing;
  }
  editButton.addEventListener("click", () => { setEditing(true); name.focus(); });
  cancelButton.addEventListener("click", () => { document.getElementById("course-edit-form").reset(); setEditing(false); });
  document.getElementById("course-edit-form").addEventListener("submit", event => {
    if (!name.value.trim()) { event.preventDefault(); showError("Vui lòng nhập tên học phần!"); }
  });
  const picker = document.getElementById("course-program-picker");
  const programForm = document.getElementById("course-program-form");
  programForm.addEventListener("click", event => {
    if (event.target.closest("input, label, button, a, select, textarea")) return;
    const row = event.target.closest(".course-program-option");
    const checkbox = row?.querySelector('input[name="program_ids"]');
    if (checkbox && !checkbox.disabled) checkbox.click();
  });
  const programList = document.getElementById("course-program-list");
  const programPagination = document.getElementById("course-program-pagination");
  const programEditButton = document.getElementById("course-program-edit");
  const programToolbar = document.getElementById("course-program-toolbar");
  const searchForm = document.getElementById("course-program-search-form");
  const searchButton = document.getElementById("course-program-search-btn");
  const searchStatus = document.getElementById("course-program-search-status");
  let searchVersion = 0;
  function setProgramEditing(editing) {
    picker.hidden = !editing;
    picker.classList.toggle("show", editing);
    programList.hidden = editing;
    programPagination.hidden = editing;
    programEditButton.hidden = editing;
    programToolbar.hidden = editing;
  }
  document.getElementById("course-program-edit").addEventListener("click", () => {
    setProgramEditing(true);
  });
  document.getElementById("course-program-cancel").addEventListener("click", () => {
    programForm.reset();
    searchVersion++;
    searchButton.disabled = false;
    searchForm.reset();
    searchStatus.hidden = true;
    document.querySelectorAll(".course-program-option").forEach(row => { row.hidden = false; });
    setProgramEditing(false);
  });
  searchForm.addEventListener("submit", async event => {
    event.preventDefault();
    const version = ++searchVersion;
    const url = new URL(searchForm.action, window.location.href);
    url.searchParams.set("keyword", document.getElementById("course-program-search").value.trim());
    searchButton.disabled = true;
    searchStatus.hidden = false;
    searchStatus.textContent = "Đang tìm kiếm phần mềm...";
    try {
      const response = await fetch(url, { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error("Không thể tìm kiếm phần mềm. Vui lòng thử lại.");
      const result = await response.json();
      if (version !== searchVersion) return;
      const matches = new Set(result.programIds.map(String));
      let count = 0;
      document.querySelectorAll(".course-program-option").forEach(row => {
        row.hidden = !matches.has(row.querySelector('input[name="program_ids"]').value);
        if (!row.hidden) count++;
      });
      searchStatus.textContent = count ? `Tìm thấy ${count} phần mềm.` : "Không tìm thấy phần mềm phù hợp.";
    } catch (error) {
      if (version === searchVersion) searchStatus.textContent = error.message || "Không thể tìm kiếm phần mềm. Vui lòng thử lại.";
    } finally {
      if (version === searchVersion) searchButton.disabled = false;
    }
  });
  document.getElementById("popup-error-close").addEventListener("click", () => errorPopup.classList.remove("show"));
  const page = document.getElementById("course-detail-page");
  if (page.dataset.error) showError(page.dataset.error);
  if (page.dataset.success) {
    const popup = document.getElementById("popup-success");
    popup.classList.add("show");
    setTimeout(() => popup.classList.remove("show"), 2000);
  }
})();

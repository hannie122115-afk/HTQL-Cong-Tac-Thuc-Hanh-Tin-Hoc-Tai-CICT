(() => {
  const addBox = document.getElementById("course-add-container");
  const form = document.getElementById("course-add-form");
  const errorPopup = document.getElementById("popup-error");
  const showError = message => {
    document.getElementById("popup-error-message").textContent = message;
    errorPopup.classList.add("show");
  };
  document.getElementById("course-add-act").addEventListener("click", () => addBox.classList.toggle("show"));
  document.getElementById("cancel-add-course-btn").addEventListener("click", () => addBox.classList.remove("show"));
  document.getElementById("popup-error-close").addEventListener("click", () => errorPopup.classList.remove("show"));
  const code = form.elements.course_code;
  code.addEventListener("blur", () => { code.value = code.value.trim().toUpperCase(); });
  form.addEventListener("submit", event => {
    code.value = code.value.trim().toUpperCase();
    if (!/^[A-Z0-9][A-Z0-9_-]{0,49}$/.test(code.value) || !form.elements.course_name.value.trim()) {
      event.preventDefault();
      showError("Vui lòng nhập đầy đủ mã học phần hợp lệ và tên học phần!");
    }
  });
  const page = document.getElementById("course-page");
  if (page.dataset.error) showError(page.dataset.error);
  if (page.dataset.success) {
    const successPopup = document.getElementById("popup-success");
    successPopup.classList.add("show");
    setTimeout(() => successPopup.classList.remove("show"), 2000);
  }
  const deletePopup = document.getElementById("popup-delete-course");
  const deleteForm = document.getElementById("delete-course-form");
  document.querySelectorAll(".delete-detail-act").forEach(button => button.addEventListener("click", () => {
    deleteForm.action = "/admin/course/" + encodeURIComponent(button.dataset.id) + "/delete";
    deletePopup.classList.add("show");
  }));
  document.getElementById("delete-course-cancel").addEventListener("click", () => deletePopup.classList.remove("show"));
})();

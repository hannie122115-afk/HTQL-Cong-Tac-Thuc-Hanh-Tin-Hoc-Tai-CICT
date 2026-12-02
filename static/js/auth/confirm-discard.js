// Confirm before discarding a form; the original cancel handler runs only on approval.
(() => {
  if (window.discardConfirmationReady) return;
  window.discardConfirmationReady = true;
  let pendingButton = null;
  let replayingButton = null;
  let overlay = null;
  let stayButton;
  let discardButton;

  function close() {
    const button = pendingButton;
    pendingButton = null;
    overlay.classList.remove("show");
    overlay.setAttribute("aria-hidden", "true");
    button?.focus();
  }

  function createDialog() {
    overlay = document.createElement("div");
    overlay.className = "popup-confirm confirmation-popup";
    overlay.id = "confirm-discard-popup";
    overlay.style.zIndex = "2400";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-labelledby", "confirm-discard-title");
    overlay.innerHTML = `
      <div class="popup modal-panel">
        <h3 class="modal-heading" id="confirm-discard-title">Xác nhận hủy</h3>
        <div class="modal-body">
          <div class="popup-icon"><i class="fa-solid fa-circle-question" aria-hidden="true"></i></div>
          <p>Bạn có chắc chắn muốn hủy? Các thay đổi chưa lưu sẽ bị bỏ.</p>
          <div class="popup-actions">
            <button type="button" id="confirm-discard-stay">Tiếp tục chỉnh sửa</button>
            <button type="button" id="confirm-discard-yes">Hủy và không lưu</button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(overlay);
    stayButton = overlay.querySelector("#confirm-discard-stay");
    discardButton = overlay.querySelector("#confirm-discard-yes");
    stayButton.addEventListener("click", close);
    overlay.addEventListener("click", event => {
      if (event.target === overlay) close();
    });
    discardButton.addEventListener("click", () => {
      const button = pendingButton;
      close();
      if (!button) return;
      const selector = button.dataset.discardForm;
      if (selector) document.querySelectorAll(selector).forEach(form => form.reset());
      replayingButton = button;
      try {
        button.click();
      } finally {
        replayingButton = null;
      }
    });
  }

  document.addEventListener("click", event => {
    const button = event.target.closest?.("[data-confirm-discard], button[type='reset'], input[type='reset']");
    if (!button || button === replayingButton || button.disabled) return;
    if (button.type === "reset" && !button.form) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (!overlay) createDialog();
    pendingButton = button;
    overlay.setAttribute("aria-hidden", "false");
    overlay.classList.add("show");
    stayButton.focus();
  }, true);

  document.addEventListener("keydown", event => {
    if (!pendingButton) return;
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopImmediatePropagation();
      close();
    } else if (event.key === "Tab") {
      event.preventDefault();
      (document.activeElement === stayButton ? discardButton : stayButton).focus();
    }
  }, true);
})();

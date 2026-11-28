(() => {
  const trigger = document.getElementById("headerUser");
  const navbar = document.getElementById("navbarContainer");
  const arrow = document.querySelector(".navbar-arrow i");
  if (!trigger || !navbar) return;
  function setOpen(open) {
    navbar.classList.toggle("show", open);
    trigger.setAttribute("aria-expanded", String(open));
    arrow?.classList.toggle("fa-chevron-down", !open);
    arrow?.classList.toggle("fa-chevron-up", open);
  }
  setOpen(false);
  trigger.addEventListener("click", event => {
    event.stopPropagation();
    setOpen(!navbar.classList.contains("show"));
  });
  document.addEventListener("click", event => {
    if (!navbar.contains(event.target) && !trigger.contains(event.target)) setOpen(false);
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && navbar.classList.contains("show")) {
      setOpen(false);
      trigger.focus();
    }
  });
})();

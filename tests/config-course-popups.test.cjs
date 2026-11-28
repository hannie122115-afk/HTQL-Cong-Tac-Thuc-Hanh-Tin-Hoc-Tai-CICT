const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
function element(dataset = {}) {
  const handlers = {};
  const classes = new Set();
  return {
    dataset, value: "", textContent: "", style: {}, hidden: false,
    classList: {add: n => classes.add(n), remove: n => classes.delete(n),
      contains: n => classes.has(n), toggle: n => classes.has(n) ? classes.delete(n) : classes.add(n)},
    addEventListener: (name, fn) => { handlers[name] = fn; },
    emit(name, event = {}) { event.preventDefault ||= function () { this.prevented = true; }; event.stopPropagation ||= function () {}; return handlers[name]?.(event); },
    reset() {}, focus() {},
  };
}
function setup(file, page, dataset) {
  const nodes = new Map();
  const get = id => { if (!nodes.has(id)) nodes.set(id, element()); return nodes.get(id); };
  get(page).dataset = dataset;
  const fields = new Map(["cpu", "ram", "hard_drive", "screen_card"].map(name => [name, element()]));
  const courses = [element({id: "CT255"})];
  get("course-add-form").elements = {course_code: element(), course_name: element()};
  const timers = [];
  const document = {
    getElementById: id => id === "config-room-title" ? null : get(id),
    querySelector: selector => fields.get(selector.match(/name="(.*?)"/)?.[1]) || null,
    querySelectorAll: selector => selector === ".delete-detail-act" ? courses : [],
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../static/js/admin/" + file), "utf8"), {
    document, setTimeout: fn => timers.push(fn), window: {location: {reload() {throw new Error("unexpected reload");}}},
  });
  return {get, fields, courses, timers};
}

test("configuration popup handlers initialize without the removed room dropdown", () => {
  const s = setup("config.js", "config-page", {});
  const event = {preventDefault() {this.prevented = true;}};
  s.get("config-add-form").emit("submit", event);
  assert.equal(event.prevented, true);
  assert.ok(s.get("popup-error").classList.contains("show"));
  s.get("popup-error-close").emit("click");
  assert.ok(!s.get("popup-error").classList.contains("show"));
});

test("configuration success popup stays visible then closes without reloading", () => {
  const s = setup("config.js", "config-page", {success: "OK"});
  assert.ok(s.get("popup-success").classList.contains("show"));
  s.timers[0]();
  assert.ok(!s.get("popup-success").classList.contains("show"));
});

test("configuration server errors appear in the shared error popup", () => {
  const s = setup("config.js", "config-page", {error: "Lỗi máy chủ"});
  assert.equal(s.get("popup-error-message").textContent, "Lỗi máy chủ");
  assert.ok(s.get("popup-error").classList.contains("show"));
});

test("course form uppercases code and blocks invalid input", () => {
  const s = setup("course.js", "course-page", {});
  const form = s.get("course-add-form");
  form.elements.course_code.value = " ct255 ";
  form.elements.course_name.value = "Tin học";
  const valid = {preventDefault() {this.prevented = true;}};
  form.emit("submit", valid);
  assert.equal(form.elements.course_code.value, "CT255");
  assert.ok(!valid.prevented);
  form.elements.course_code.value = "";
  const invalid = {preventDefault() {this.prevented = true;}};
  form.emit("submit", invalid);
  assert.equal(invalid.prevented, true);
  assert.ok(s.get("popup-error").classList.contains("show"));
});

test("duplicate and registered-course errors are displayed and course delete uses correct URL", () => {
  const s = setup("course.js", "course-page", {error: "Học phần hiện đã được đăng ký thực hành, không thể xóa."});
  assert.ok(s.get("popup-error").classList.contains("show"));
  s.courses[0].emit("click");
  assert.equal(s.get("delete-course-form").action, "/admin/course/CT255/delete");
});

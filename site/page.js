"use strict";
const $ = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));
const topics = all("#topics details");
const area = $("#area");
const state = $("#state");
const search = $(".search input");
const menu = $(".menu");
const mobile = matchMedia("(max-width: 740px)");

function setMenu(open) {
  menu.hidden = !mobile.matches;
  menu.setAttribute("aria-expanded", String(open));
  menu.setAttribute("aria-label", open ? "收起导航" : "展开导航");
  menu.textContent = open ? "×" : "☰";
  $("nav").hidden = mobile.matches && !open;
}

menu.addEventListener("click", () => setMenu($("nav").hidden));
mobile.addEventListener("change", () => setMenu(false));
$("header").classList.add("enhanced");
setMenu(false);
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && mobile.matches && !$("nav").hidden) {
    setMenu(false);
    menu.focus();
  }
});

const sections = all("nav a");
function updateNav() {
  const current = sections.filter(a => {
    const section = $(a.hash);
    return (!section.matches("details") || section.open) &&
           section.getBoundingClientRect().top <= 125;
  }).pop();
  const atBottom = scrollY + innerHeight >= document.documentElement.scrollHeight - 3;
  for (const a of sections) {
    if (a === (atBottom && $("#activity").open ? sections.at(-1) : current)) a.setAttribute("aria-current", "location");
    else a.removeAttribute("aria-current");
  }
}
window.addEventListener("scroll", updateNav, {passive: true});
updateNav();

const fields = new Map(topics.map(t => [t, t.textContent.toLowerCase()]));
const directory = $("#directory");
const tools = $(".tools");
const focusLinks = $("#focus .refs");
const focusIds = new Set(all("#focus a").map(a => a.hash.slice(1)));

function filter() {
  const words = search.value.trim().toLowerCase().split(/\s+/);
  let count = 0;
  for (const t of topics) {
    const inArea = area.value === "focus" ? focusIds.has(t.id) : !area.value || area.value === t.dataset.group;
    t.hidden = !inArea ||
               (state.value && state.value !== t.dataset.state) ||
               !words.every(word => /^[a-f]\d+$/.test(word) ? t.id.toLowerCase() === word : fields.get(t).includes(word));
    if (!t.hidden) count++;
  }
  $("#focus").hidden = area.value !== "focus";
  for (const intro of all(".overview")) intro.hidden = intro.dataset.area !== area.value;
  for (const card of all(".group")) {
    if (card.dataset.area === area.value && directory.open) card.setAttribute("aria-current", "true");
    else card.removeAttribute("aria-current");
  }
  $("#matches").textContent = count + " / " + topics.length + " 个问题";
  $("#empty").hidden = count > 0;
}

function reset(group = "") {
  search.value = state.value = "";
  area.value = group;
  filter();
}

// Direct links, related questions and browser history must reveal all parents.
function route() {
  setMenu(false);
  const id = location.hash.slice(1);
  let target = document.getElementById(id);
  if (!target) return;
  if (/^area-[A-F]$/.test(id)) {
    directory.open = true;
    reset(id.at(-1));
    target = tools;
  } else if (id === "directory" || id === "focus") {
    reset(id === "focus" ? id : "");
  } else if (target.hidden && target.dataset.group) {
    reset(target.dataset.group);
  }
  for (let panel = target.closest("details"); panel; panel = panel.parentElement.closest("details")) {
    panel.open = true;
  }
  const control = target === tools ? area :
                  target.matches("details") ? target.querySelector("summary") : target;
  control.focus({preventScroll:true});
  target.scrollIntoView();
  updateNav();
}

// Without JS, the focus links take readers directly to the unfiltered list.
focusLinks.hidden = true;
tools.hidden = false;
filter();
search.addEventListener("input", filter);
state.addEventListener("change", filter);
function setArea() {
  filter();
  const hash = area.value === "focus" ? "#focus" : area.value ? "#area-" + area.value : "#directory";
  history.replaceState(null, "", hash);
}
area.addEventListener("change", setArea);
$("#clear").addEventListener("click", () => {
  search.value = state.value = area.value = "";
  setArea();
  search.focus();
});
directory.addEventListener("toggle", filter);
for (const panel of all(".drawer")) panel.addEventListener("toggle", updateNav);
document.addEventListener("click", event => {
  const link = event.target.closest('a[href^="#"]');
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  setMenu(false);
  if (link.hash === location.hash) {
    event.preventDefault();
    route();
  }
});
window.addEventListener("hashchange", route);
if (location.hash) route();

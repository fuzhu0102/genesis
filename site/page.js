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
  const current = sections.filter(a => $(a.hash).getBoundingClientRect().top <= 125).pop();
  const atBottom = scrollY + innerHeight >= document.documentElement.scrollHeight - 3;
  for (const a of sections) {
    if (a === (atBottom ? sections.at(-1) : current)) a.setAttribute("aria-current", "location");
    else a.removeAttribute("aria-current");
  }
}
window.addEventListener("scroll", updateNav, {passive: true});
updateNav();

const fields = new Map(topics.map(t => [t, t.textContent.toLowerCase()]));
const featured = new Set(["A3","B2","C4","D2","E3","F2"]);
const more = $("#more");
let expanded = false;
function filter() {
  const words = search.value.trim().toLowerCase().split(/\s+/);
  const browse = !area.value && !state.value && !search.value.trim();
  more.hidden = !browse;
  more.textContent = expanded ? "收起，只看精选问题" : "展开全部 " + topics.length + " 个问题";
  more.setAttribute("aria-expanded", String(expanded));
  let count = 0;
  for (const t of topics) {
    t.hidden = (browse && !expanded && !featured.has(t.id)) ||
               (area.value && area.value !== t.dataset.group) ||
               (state.value && state.value !== t.dataset.state) ||
               !words.every(word => /^[a-f]\d+$/.test(word) ? t.id.toLowerCase() === word : fields.get(t).includes(word));
    if (!t.hidden) count++;
  }
  for (const a of all(".graph a")) {
    a.classList.toggle("active", a.hash === "#area-" + area.value);
  }
  $("#matches").textContent = (browse && !expanded ? "精选问题 · " : "显示 ") + count + " / " + topics.length + " 个问题";
  $("#empty").hidden = count > 0;
}

function reset(group = "") {
  search.value = state.value = "";
  area.value = group;
  filter();
}

function route() {
  setMenu(false);
  const id = location.hash.slice(1);
  if (/^area-[A-F]$/.test(id)) {
    reset(id.at(-1));
    $(".tools").scrollIntoView();
    area.focus({preventScroll:true});
    return;
  }
  const target = document.getElementById(id);
  if (!target) return;
  if (target.matches("details")) {
    if (target.hidden) reset(target.dataset.group);
    target.open = true;
    target.querySelector("summary").focus({preventScroll:true});
  }
  target.scrollIntoView();
}

more.addEventListener("click", () => {
  expanded = !expanded;
  filter();
  if (!expanded) $(".tools").scrollIntoView();
});
$(".tools").hidden = false;
filter();
search.addEventListener("input", filter);
for (const select of [area, state]) select.addEventListener("change", filter);
$("#clear").addEventListener("click", () => {
  expanded = false;
  reset();
  history.replaceState(null, "", "#connections");
  search.focus();
});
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
const choices = all(".choices button");
const voices = all(".voices article");
function changeView(index) {
  choices.forEach((button, i) => {
    button.setAttribute("aria-pressed", String(i === index));
    voices[i].hidden = i !== index;
  });
  $(".scene").style.backgroundPosition = ["78% 90%", "68% 60%", "100% 60%"][index];
}
choices.forEach((button, i) => button.addEventListener("click", () => changeView(i)));
$(".choices").hidden = false;
$(".scene").style.backgroundImage = 'url("' + $(".land").getAttribute("src") + '")';
changeView(0);
if (location.hash) route();

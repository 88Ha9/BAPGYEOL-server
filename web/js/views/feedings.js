// 급식 기록 화면
import { esc, todayKey, fromKey, addDays, fmtTime, g, WEEK, weekday, TRIGGER, REJECT } from "../util.js";
import { app, state, $, topbar, pageHead, fmtDayHead, num, onError, openSheet, skel } from "../ui.js";

// ---------- 급식 기록 ----------
function stripHtml(sel) {
  const today = todayKey();
  // 고른 날이 들어가는 7일. 오늘을 넘지 않는다
  let end = addDays(sel, 3);
  if (end > today) end = today;
  const days = Array.from({ length: 7 }, (_, i) => addDays(end, i - 6));
  return `<div class="strip">${days.map((k) => `<button data-day="${k}" class="${k === sel ? "on" : ""} ${k === today ? "today" : ""}">
    <span>${weekday(k)}</span><b>${Number(k.slice(8))}</b></button>`).join("")}</div>`;
}

function mealItem(f) {
  let ic = "ok", icon = Icon.check, res = "정상";
  const how = [TRIGGER[f.trigger] || f.trigger];
  const gave = f.dispensed_g !== null && f.dispensed_g !== undefined;
  if (f.result === "rejected") { ic = "muted"; icon = Icon.ban; res = "거절됨"; how.push(REJECT[f.reject_reason] || f.reject_reason); }
  else if (f.result === "failed") { ic = "bad"; icon = Icon.alert; res = "배출 실패"; how.push("사료가 나오지 않았어요"); }
  else if (f.result === "in_progress") { ic = "busy"; icon = Icon.loader; res = "진행 중"; how.push(gave ? "지금 먹고 있어요" : "사료를 주고 있어요"); }
  const detail = f.result === "done" || f.result === "in_progress";
  const none = '<b class="none">측정 안 됨</b>';
  const time = (v) => (v ? fmtTime(v) : f.result === "done" ? "측정 안 됨" : "–");
  const left = f.left_g === null || f.left_g === undefined ? (f.result === "done" ? "측정 안 됨" : "–") : g(f.left_g);
  const amts = detail && gave ? `<span class="amt given"><span>준 양</span><b class="num">${g(f.dispensed_g)}</b></span>
    <span class="amt"><span>먹은 양</span>${f.eaten_g !== null ? `<b class="num">${g(f.eaten_g)}</b>` : f.result === "done" ? none : '<b class="num">–</b>'}</span>` : "";
  const inner = `<span class="${ic} meal-ic">${icon}</span><span class="txt"><span class="when"><b class="num">${fmtTime(f.requested_at)}</b><span class="${ic}">${res}</span></span>
    <span class="how">${esc(how.join(" · "))}</span></span>${amts}`;
  if (!detail) return `<li><div class="meal">${inner}</div></li>`;
  return `<li><button type="button" class="meal" aria-expanded="false">${inner}<span class="chev">${Icon.down}</span></button>
    <dl class="meal-more" hidden><div><dt>식사 시작</dt><dd>${time(f.eat_started_at)}</dd></div>
      <div><dt>식사 끝</dt><dd>${time(f.eat_ended_at)}</dd></div><div><dt>회수한 양</dt><dd>${left}</dd></div></dl></li>`;
}

function feedingsView() {
  const sel = state.feedDate || todayKey();
  state.feedDate = sel;
  app.innerHTML = `
    ${topbar(`<button type="button" class="icon-btn" id="cal" aria-label="날짜 선택">${Icon.calendar}</button>`)}
    ${pageHead("급식 기록")}
    <div class="only-phone">${stripHtml(sel)}</div>
    <div class="rec-grid">
      <section class="day"><h2 class="h2">${fmtDayHead(sel)}</h2>
        <div id="feed-body">${skel("100%", 64)}${skel("100%", 64, 20)}</div></section>
      <div class="rec-side"><div class="only-pc" id="cal-inline"></div><div id="feed-sum"></div></div>
    </div>`;
  app.querySelectorAll("[data-day]").forEach((b) => (b.onclick = () => { state.feedDate = b.dataset.day; feedingsView(); }));
  $("#cal").onclick = () => openCalendar(sel);
  // PC: 달력을 항상 보여 준다
  calendar($("#cal-inline"), sel, (k) => { state.feedDate = k; feedingsView(); });
  loadFeedings(sel);
}

async function loadFeedings(day) {
  try {
    const [sm, fd] = await Promise.all([Api.summary(day), Api.feedings(day)]);
    const body = $("#feed-body"), sum = $("#feed-sum");
    if (!body || state.feedDate !== day) return;
    if (!fd.items.length) {
      sum.innerHTML = "";
      body.innerHTML = '<div class="empty"><b class="h3">이 날은 급식 기록이 없어요</b><p class="note">다른 날짜를 골라 보세요.</p></div>';
      return;
    }
    const anyEaten = fd.items.some((f) => f.eaten_g !== null);
    sum.innerHTML = `<dl class="day-sum"><div><dt>식사</dt>${num(`${sm.meal_count}번`)}</div>
      <div><dt>먹은 양</dt>${num(anyEaten ? g(sm.total_eaten_g) : "–")}</div>
      <div><dt>준 양</dt>${num(g(sm.total_dispensed_g))}</div></dl>`;
    body.innerHTML = `<ul class="meals">${fd.items.map(mealItem).join("")}</ul>`;
    body.querySelectorAll("button.meal").forEach((m) => (m.onclick = () => {
      const dl = m.nextElementSibling;
      dl.hidden = !dl.hidden;
      m.setAttribute("aria-expanded", String(!dl.hidden));
      m.querySelector(".chev").innerHTML = dl.hidden ? Icon.down : Icon.up;
    }));
  } catch (e) { onError(e); }
}

// 달력 그리기. 미래 날짜와 다음 달은 고를 수 없다
function calendar(el, sel, onPick) {
  let month = sel.slice(0, 7); // YYYY-MM
  const today = todayKey();
  const draw = () => {
    const [y, m] = month.split("-").map(Number);
    const startW = fromKey(`${month}-01`).getUTCDay();
    const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const cells = [];
    for (let i = 0; i < startW; i++) cells.push("<span></span>");
    for (let d = 1; d <= last; d++) {
      const k = `${month}-${String(d).padStart(2, "0")}`;
      cells.push(`<button data-k="${k}" class="${k === sel ? "on" : ""} ${k === today ? "today" : ""}" ${k > today ? "disabled" : ""}>${d}</button>`);
    }
    const nextMonth = addDays(`${month}-28`, 7).slice(0, 7);
    el.innerHTML = `<div class="cal-head"><b class="h3">${y}년 ${m}월</b><div><button type="button" data-m="-1" aria-label="이전 달">${Icon.left}</button>
      <button type="button" data-m="1" aria-label="다음 달" ${nextMonth > today.slice(0, 7) ? "disabled" : ""}>${Icon.right}</button></div></div>
      <div class="cal">${WEEK.map((w) => `<span class="w">${w}</span>`).join("")}${cells.join("")}</div>`;
  };
  el.onclick = (ev) => {
    const mb = ev.target.closest("[data-m]");
    if (mb && !mb.disabled) {
      month = mb.dataset.m === "1" ? addDays(`${month}-28`, 7).slice(0, 7) : addDays(`${month}-01`, -1).slice(0, 7);
      draw();
      return;
    }
    const db = ev.target.closest("[data-k]");
    if (db && !db.disabled) onPick(db.dataset.k);
  };
  draw();
}

function openCalendar(sel) {
  openSheet("날짜 선택", '<div data-cal></div>', (body, close) => {
    calendar(body.querySelector("[data-cal]"), sel, (k) => { state.feedDate = k; close(); feedingsView(); });
  });
}

export { feedingsView };

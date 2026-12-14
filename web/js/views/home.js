// 홈 화면과 알림
import { POLL_MS, KEY, esc, store, dayKey, todayKey, addDays, fmtTime, fmtMD, minsAgo, fmtAgo, g } from "../util.js";
import { app, sheetRoot, state, $, pet, topbar, num, onError, openSheet, skel } from "../ui.js";

// ---------- 홈 ----------
function statusRow(s) {
  let ic = "ok", icon = Icon.check, title = "급식기는 대기 중이에요", sub = "";
  if (!s.online) {
    ic = "warn"; icon = Icon.wifioff; title = "급식기 전원과 와이파이를 확인해 주세요";
  } else if (s.state === "error") {
    ic = "bad";
    if (s.error_code === "BOWL_POSITION_ERROR") { icon = Icon.soup; title = "그릇 위치를 확인해 주세요"; }
    else if (s.error_code === "CAMERA_ERROR") { icon = Icon.cameraoff; title = "카메라 오류"; }
    else { icon = Icon.xcircle; title = "사료가 나오지 않았어요"; sub = "사료가 나오지 않아 급식을 멈췄어요. 사료통을 확인해 주세요."; }
  } else if (s.state && s.state !== "idle") {
    ic = "busy spin"; icon = Icon.loader;
    title = { dispensing: "사료를 주고 있어요", eating: `${pet("가 ")}지금 먹고 있어요`, retrieving: "남은 사료를 거두고 있어요" }[s.state] || "동작 중이에요";
  }
  const when = s.last_seen_at ? (minsAgo(s.last_seen_at) < 1 ? "방금 확인" : `${fmtAgo(minsAgo(s.last_seen_at))} 확인`) : "";
  return `<div class="status"><span class="${ic}">${icon}</span>
    <div><b class="h3">${title}</b>${sub ? `<p class="note">${sub}</p>` : ""}</div><span class="small">${when}</span></div>`;
}

// 원 하나에 하루 최대(바탕) > 준 양 > 먹은 양을 겹쳐 그린다.
// 급식기 연결이 끊기면 오늘 값은 "–", "확인할 수 없어요"로 비운다
function overview(sm, online) {
  const R = 176.7, C = 2 * Math.PI * R;
  const arc = (cls, v) => {
    const ratio = online && sm.daily_max_g ? Math.min(1, v / sm.daily_max_g) : 0;
    return ratio > 0 ? `<circle class="${cls}" cx="190" cy="190" r="${R}" stroke-dasharray="${C * ratio} ${C}"/>` : "";
  };
  const v = (x) => (online ? x : "–");
  return `<div class="overview">
    <div class="ring"><svg viewBox="0 0 380 380" aria-hidden="true"><circle class="max" cx="190" cy="190" r="${R}"/>
      ${arc("given", sm.total_dispensed_g)}${arc("eaten", sm.total_eaten_g)}</svg>
      <div class="ring-in"><span>오늘 먹은 양</span>
        ${online ? `<b>${Number(sm.total_eaten_g).toLocaleString()}<small>g</small></b>` : '<b>–</b><span class="warn">확인할 수 없어요</span>'}</div></div>
    <dl class="legend">
      <div><dt><i style="background:var(--tint-mid)"></i>준 양</dt>${num(v(g(sm.total_dispensed_g)))}</div>
      <div><dt><i style="background:var(--tint-soft)"></i>하루 최대</dt>${num(v(g(sm.daily_max_g)))}</div>
      <div><dt>식사</dt>${num(v(`${sm.meal_count}번`))}</div>
    </dl></div>`;
}

function lastMeal(items) {
  const f = items.find((x) => x.result === "done" && x.dispensed_g !== null);
  return `<section class="side-sec"><div class="between"><h2 class="h3">${pet("의 ")}마지막 식사</h2>${f ? '<span class="small">오늘</span>' : ""}</div>
    ${f ? `<dl class="rows"><div><dt>다 먹은 시각</dt>${num(fmtTime(f.eat_ended_at))}</div>
      <div><dt>먹은 양</dt>${f.eaten_g === null ? '<dd class="none">측정 안 됨</dd>' : num(g(f.eaten_g))}</div></dl>`
      : '<p class="note" style="margin-top:8px">오늘은 아직 식사 기록이 없어요.</p>'}</section>`;
}

// 홈에는 요약만 두고, 제목을 누르면 기기 환경 화면으로 간다
function storageRow(st) {
  const title = `<h2 class="h2"><a href="#/storage">기기 환경${Icon.right}</a></h2>`;
  if (!st) return `<section class="storage"><div class="storage-title">${title}<p class="note">아직 측정값이 없어요.</p></div></section>`;
  const m = minsAgo(st.measured_at);
  const hot = st.warning === "HIGH_TEMP", wet = st.warning === "HIGH_HUMIDITY";
  const flag = hot || wet ? `<span class="flag">${Icon.alert}${hot ? "온도 높음" : "습도 높음"}</span>` : "";
  return `<section class="storage"><div class="storage-title"><div>${title}${flag}</div>
      <p class="note">${m > 5 ? `${fmtAgo(m)} 값` : `${Math.max(m, 1)}분 전 측정`}</p></div>
    <dl><dt>온도</dt>${num(`${st.temperature_c}°C`, hot ? "warn" : "")}</dl>
    <dl><dt>습도</dt>${num(`${Math.round(st.humidity_pct)}%`, wet ? "warn" : "")}</dl>
    <dl><dt>남은 사료</dt>${num(g(st.remaining_g))}</dl></section>`;
}

// 알림 시각: 오늘이면 시각, 아니면 어제·날짜
function fmtWhen(iso) {
  const k = dayKey(new Date(iso)), today = todayKey();
  return k === today ? fmtTime(iso) : k === addDays(today, -1) ? "어제" : fmtMD(k);
}

// 안 읽은 알림은 점과 굵은 글씨로 표시한다
const notiLi = (n, when) => `<li class="${n.is_read ? "" : "unread"}"><button type="button" class="noti" data-id="${n.id}" data-read="${n.is_read}">
  <span class="noti-top ${n.is_read ? "" : "unread"}"><span class="t ${n.type === "DISPENSE_FAILED" ? "bad" : ""}">${esc(n.title)}</span><span class="small">${when}</span></span>
  <span class="m">${esc(n.message)}</span></button></li>`;

// 대시보드 최근 알림 3개
function recentNoti(items) {
  return `<section class="side-sec recent"><div class="between"><h2 class="h3">최근 알림</h2>
    ${items.length ? '<button type="button" class="text-btn" id="all-noti">모두 보기</button>' : ""}</div>
    ${items.length ? `<ul id="recent-noti">${items.slice(0, 3).map((n) => notiLi(n, fmtWhen(n.created_at))).join("")}</ul>`
      : '<p class="note" style="margin-top:8px">새 알림이 없어요. 식사를 마치면 알려드려요.</p>'}</section>`;
}

// 알림 읽음 처리. 실패해도 화면은 그대로 두고, 로그인 만료·연결 끊김만 처리한다
async function markRead(id) {
  try { await Api.readNotification(id); } catch (e) { onError(e); return false; }
  const n = state.notis.find((x) => String(x.id) === String(id));
  if (n) n.is_read = true;
  return true;
}

const homeSkeleton = () => `<div class="home-grid"><div class="home-main">${skel("45%", 22, 20)}
  <div class="overview"><div class="skel ring" style="border-radius:50%"></div><div class="legend">${skel("100%", 28)}${skel("100%", 28, 28)}${skel("100%", 28, 28)}</div></div></div>
  <div class="home-side only-pc">${skel("40%", 22)}${skel("100%", 28, 24)}${skel("100%", 28, 24)}${skel("40%", 22, 60)}${skel("100%", 44, 24)}${skel("100%", 44, 24)}</div></div>`;

function homeView() {
  const name = store.get(KEY.name);
  const bell = `<button type="button" class="icon-btn" data-bell aria-label="알림">${Icon.bell}<span class="badge" hidden></span></button>`;
  app.innerHTML = `
    ${topbar(bell)}
    <div class="home-head"><div><p class="note hello">안녕하세요, ${esc(name || "보호자")}님</p>
      <h1 class="title">오늘의 밥결<span class="demo-tag" data-demo hidden>시연 모드</span></h1></div><div class="tools only-pc">${bell}</div></div>
    <div id="home-body">${homeSkeleton()}</div>`;
  app.querySelectorAll("[data-bell]").forEach((b) => (b.onclick = openNotifications));
  // 다른 기기에서 바꾼 이름도 맞춘다
  // 시연용 계정이면 "시연 모드"를 보여 준다 (서버 users.demo_mode, 2026-12-07)
  Api.account().then((x) => {
    store.set(KEY.pet, x.pet_name); store.set(KEY.name, x.name);
    app.querySelectorAll("[data-demo]").forEach((t) => (t.hidden = !x.demo));
  }).catch(() => {});
  refreshHome();
  state.timer = setInterval(refreshHome, POLL_MS);
}

async function refreshHome() {
  try {
    const today = todayKey();
    const [s, settings, sm, st, nt, fd] = await Promise.all([
      Api.status(), Api.getSettings(), Api.summary(today), Api.storage(), Api.notifications(), Api.feedings(today),
    ]);
    const body = $("#home-body");
    if (!body) return;
    state.notis = nt.items;
    const unread = nt.items.filter((n) => !n.is_read);
    app.querySelectorAll(".badge").forEach((b) => {
      b.textContent = unread.length;
      b.hidden = !unread.length || !s.online; // 연결이 끊기면 배지를 숨긴다
    });
    body.classList.toggle("offline", !s.online);
    const main = settings ? overview(sm, s.online)
      : `<div class="overview"><div class="ring"><svg viewBox="0 0 380 380" aria-hidden="true"><circle class="max" cx="190" cy="190" r="176.7"/></svg>
        <div class="ring-in"><span>오늘 먹은 양</span><b>–</b></div></div><div class="setup"><h2 class="h2">아직 설정이 되지 않았어요</h2>
        <p class="note">설정을 저장해야 급식을 시작할 수 있어요.</p><a class="btn" href="#/settings">설정하기</a></div></div>`;
    const html = `<div class="home-grid"><div class="home-main">${statusRow(s)}${main}</div>
      <div class="home-side">${lastMeal(fd.items)}${recentNoti(nt.items)}</div></div>${storageRow(st)}`;
    if (sheetRoot.querySelector("[data-noti]")) fillNotiSheet(sheetRoot.querySelector("[data-noti]"));
    if (body._html === html) return; // 바뀐 것이 없으면 다시 그리지 않는다
    body._html = html;
    body.innerHTML = html;
    const all = $("#all-noti");
    if (all) all.onclick = openNotifications;
    const recent = $("#recent-noti");
    if (recent) recent.onclick = async (ev) => {
      const li = ev.target.closest("[data-id]");
      if (!li) return;
      if (li.dataset.read === "true") { openNotifications(); return; }
      if (await markRead(li.dataset.id)) refreshHome();
    };
  } catch (e) { onError(e); }
}

function fillNotiSheet(el) {
  const items = state.notis;
  if (!items.length) {
    el.innerHTML = '<b class="h3">새 알림이 없어요</b><p class="note">식사를 마치면 여기에 알려드려요.</p>';
    return;
  }
  const today = todayKey(), yest = addDays(today, -1);
  const groups = [];
  for (const n of items) {
    const k = dayKey(new Date(n.created_at));
    const label = k === today ? "오늘" : k === yest ? "어제" : fmtMD(k);
    if (!groups.length || groups[groups.length - 1].label !== label) groups.push({ label, items: [] });
    groups[groups.length - 1].items.push(n);
  }
  el.innerHTML = groups.map((gr) => `<div class="noti-group"><p class="small">${gr.label}</p><ul>${gr.items.map((n) =>
    notiLi(n, fmtTime(n.created_at))).join("")}</ul></div>`).join("");
}

function openNotifications() {
  openSheet("알림", '<div data-noti></div>', (body) => {
    const el = body.querySelector("[data-noti]");
    fillNotiSheet(el);
    el.onclick = async (ev) => {
      const li = ev.target.closest("[data-id]");
      if (!li || li.dataset.read === "true") return;
      if (!(await markRead(li.dataset.id))) return;
      fillNotiSheet(el);
      refreshHome();
    };
  }, "pop");
}

export { homeView };

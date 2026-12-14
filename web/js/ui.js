// 모든 화면이 함께 쓰는 것: 화면 자리, 상태, 알림창, 에러, 입력 칸
import { POLL_MS, KEY, esc, store, fmtMD, weekday, FIELD_OF } from "./util.js";

// 주소에 맞는 화면을 그리는 함수. app.js가 채운다
const router = { route: () => {} };

const app = document.getElementById("app");
const tabbar = document.getElementById("tabbar");
const sidebar = document.getElementById("sidebar");
const sheetRoot = document.getElementById("sheet-root");
const toastRoot = document.getElementById("toast-root");

const state = { timer: null, flash: "", expired: false, notis: [], feedDate: null };

const $ = (s, r = app) => r.querySelector(s);

function stopPoll() { clearInterval(state.timer); state.timer = null; }

// 반려견 이름. 받침이 있으면 "이"를 붙인다 (콩 → 콩이). 이름을 모르면 빈 글자. 서버 common/korean.py와 같다
function pet(suffix) {
  const n = store.get(KEY.pet);
  if (!n) return "";
  const c = n.charCodeAt(n.length - 1);
  return esc(c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 ? `${n}이` : n) + suffix;
}

// 로고는 밝은 화면·어두운 화면용 두 장을 두고 CSS가 하나만 보여 준다
const BRAND = '<div class="brand"><img class="logo-light" src="/img/logo.png" alt=""><img class="logo-dark" src="/img/logo-dark.png" alt="">밥결</div>';
const topbar = (extra = "") => `<div class="topbar only-phone">${BRAND}<div class="tools">${extra}</div></div>`;
const pageHead = (title) => `<div class="page-head"><h1 class="title">${title}</h1></div>`;
const fmtDayHead = (k) => `${fmtMD(k)} ${weekday(k)}요일`;
const num = (text, cls = "") => `<dd class="num ${cls}">${text}</dd>`;

// ---------- 공통 에러 ----------
// 서버(Pi)에 닿지 않으면 5초마다 다시 시도하고, 닿으면 보던 화면으로 돌아간다
function showServerOff() {
  stopPoll();
  sheetRoot.innerHTML = "";
  tabbar.hidden = sidebar.hidden = true;
  document.body.classList.remove("authed");
  app.innerHTML = `${BRAND}<div class="off"><span class="off-ic">${Icon.power}</span>
    <h1>급식기가 꺼져 있어요</h1>
    <p>켜지면 자동으로 다시 연결해요.</p>
    <button type="button" id="retry">지금 다시 연결하기</button></div>`;
  $("#retry").onclick = router.route;
  state.timer = setInterval(async () => { if (await Api.ping() && $(".off")) router.route(); }, POLL_MS);
}

function onError(e) {
  if (e.code === "OFFLINE") { showServerOff(); return true; }
  if (e.status === 401 && Api.token()) { // 로그인 만료
    Api.setToken(null);
    state.expired = true;
    location.hash = "#/login";
    return true;
  }
  return false;
}

function errHtml(msg) { return msg ? `${Icon.xcircle}${esc(msg)}` : ""; }

function showFormError(form, e) {
  const f = FIELD_OF[e.code];
  const el = f && form.querySelector(`.err[data-for="${f}"]`);
  if (el && !el.closest("[hidden]")) el.innerHTML = errHtml(e.message);
  else form.querySelector(".err[data-for=form]").innerHTML = errHtml(e.message);
  for (const x of e.fields || []) {
    const p = form.querySelector(`.err[data-for="${x.field}"]`);
    if (p) p.innerHTML = errHtml(x.reason);
  }
}
const clearErrors = (form) => form.querySelectorAll(".err").forEach((p) => (p.innerHTML = ""));

function toast(kind, text, ms = 3000) {
  const icon = kind === "bad" ? Icon.xcircle : kind === "busy" ? Icon.loader : Icon.check;
  toastRoot.innerHTML = `<div class="toast ${kind === "busy" ? "spin" : ""}">${icon}<span>${esc(text)}</span></div>`;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (toastRoot.innerHTML = ""), ms);
}

// kind "pop": PC에서는 종 버튼 아래 팝오버로 뜬다 (바깥을 누르면 닫힘). 폰에서는 시트
function openSheet(title, bodyHtml, onReady, kind = "") {
  sheetRoot.innerHTML = `<div class="scrim ${kind}"><div class="sheet" role="dialog" aria-label="${esc(title)}">
    <div class="sheet-head"><h2>${esc(title)}</h2><button class="icon-btn" aria-label="닫기">${Icon.x}</button></div>
    <div class="sheet-body">${bodyHtml}</div></div></div>`;
  const scrim = $(".scrim", sheetRoot);
  const close = () => (sheetRoot.innerHTML = "");
  $(".icon-btn", sheetRoot).onclick = close;
  scrim.onclick = (ev) => { if (ev.target === scrim) close(); };
  if (onReady) onReady($(".sheet-body", sheetRoot), close);
  return close;
}

// ---------- 가입·로그인 ----------
// 기기 코드는 직접 입력한다(QR 자동 입력은 MVP 이후). 가입이 끝나면 바로 로그인하고 급식 설정으로 간다
const SIGNUP_ERR = { // Figma 문구
  EMAIL_EXISTS: "이미 가입한 이메일이에요", DEVICE_CODE_INVALID: "기기 코드를 다시 확인해 주세요",
  DEVICE_ALREADY_LINKED: "이미 다른 계정에 연결된 급식기예요", PASSWORD_INCORRECT: "현재 비밀번호가 맞지 않아요",
};

const field = (name, label, attrs) => `<label class="field"><span>${label}</span><input name="${name}" ${attrs}><p class="err" data-for="${name}"></p></label>`;
// 비밀번호 칸. 눈 버튼으로 입력한 글자를 볼 수 있다. rules면 조건을 채울 때마다 표시한다 (서버 new_password와 같은 규칙)
const PW_RULES = [["8자 이상", /.{8,}/], ["영어", /[A-Za-z]/], ["숫자", /[0-9]/], ["특수문자", /[!-/:-@[-`{-~]/]];
const pwOk = (v) => PW_RULES.every(([, re]) => re.test(v));
const PW_MSG = "아래 조건을 모두 채워 주세요";
// id는 한 화면에 같은 이름의 칸이 둘 이상일 때(계정 정보의 이메일·비밀번호 폼) 라벨이 엉키지 않게 따로 줄 수 있다
const pwField = (name, label, auto, rules = false, id = name) => `<div class="field"><label for="f-${id}">${label}</label>
  <div class="pw"><input id="f-${id}" name="${name}" type="password" autocomplete="${auto}" ${rules ? `data-rules aria-describedby="r-${id}"` : ""}>
    <button type="button" data-eye aria-label="비밀번호 보기" aria-pressed="false">${Icon.eye}</button></div>
  <p class="err" data-for="${name}"></p>
  ${rules ? `<ul class="pw-rules" id="r-${id}">${PW_RULES.map(([t]) => `<li>${Icon.tick}${t}</li>`).join("")}</ul>` : ""}</div>`;
const drawRules = (input) => input.closest(".field").querySelectorAll(".pw-rules li").forEach((li, i) => li.classList.toggle("on", PW_RULES[i][1].test(input.value)));
app.addEventListener("input", (ev) => { if (ev.target.matches("[data-rules]")) drawRules(ev.target); });
app.addEventListener("reset", (ev) => setTimeout(() => ev.target.querySelectorAll("[data-rules]").forEach(drawRules)));
app.addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-eye]");
  if (!b) return;
  const input = b.previousElementSibling, show = input.type === "password";
  input.type = show ? "text" : "password";
  b.innerHTML = show ? Icon.eyeoff : Icon.eye;
  b.setAttribute("aria-pressed", String(show));
});

const niceError = (e) => (SIGNUP_ERR[e.code] ? { code: e.code, message: SIGNUP_ERR[e.code], fields: e.fields } : e);

// 불러오는 동안 보이는 빈 칸
const skel = (w, h, mt = 0) => `<div class="skel" style="width:${w};height:${h}px;margin-top:${mt}px"></div>`;

export { router, app, tabbar, sidebar, sheetRoot, state, $, stopPoll, pet, BRAND, topbar, pageHead, fmtDayHead, num, onError, errHtml, showFormError, clearErrors, toast, openSheet, field, pwOk, PW_MSG, pwField, niceError, skel };

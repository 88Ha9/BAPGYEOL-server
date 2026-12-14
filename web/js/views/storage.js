// 기기 환경 화면
import { POLL_MS, esc, minsAgo, fmtAgo, g } from "../util.js";
import { app, sheetRoot, state, $, topbar, pageHead, onError, openSheet, skel } from "../ui.js";

// ---------- 기기 환경 (사료통 온도·습도·남은 사료) ----------
const LIMIT = { temp: 30, hum: 65 }; // 02-features: 이 값부터 주의

function envBar(value, limit, max) {
  const pct = (x) => `${Math.min(100, Math.max(0, (x / max) * 100))}%`;
  return `<span class="env-bar ${value >= limit ? "hot" : ""}" aria-hidden="true"><i style="width:${pct(value)}"></i><u style="left:${pct(limit)}"></u></span>`;
}

function storageHtml(st, settings) {
  if (!st) return `<div class="set-summary"><strong>아직 측정값이<br>없어요</strong><p class="note">급식기가 1분마다 재서 알려줘요.</p></div>`;
  const m = minsAgo(st.measured_at);
  const hot = st.temperature_c >= LIMIT.temp, wet = st.humidity_pct >= LIMIT.hum, none = st.remaining_g <= 0;
  const [title, tip] = none ? ["사료통이<br>비어 있어요", "사료를 채워 주세요."]
    : hot && wet ? ["온도와 습도가<br>모두 높아요", "서늘하고 건조한 곳으로<br>급식기를 옮겨 주세요."]
    : hot ? ["사료통 온도가<br>높아요", "햇빛이 닿지 않는 서늘한 곳으로<br>급식기를 옮겨 주세요."]
    : wet ? ["사료통 습도가<br>높아요", "사료통 뚜껑이 잘 닫혔는지<br>확인해 주세요."]
    : ["사료를 보관하기<br>좋은 상태예요", ""];
  const days = settings ? Math.floor(st.remaining_g / settings.daily_max_g) : null;
  const left = days === null ? "사료통에 남은 무게" : days < 1 ? "하루치보다 적게 남았어요" : `하루 최대 ${g(settings.daily_max_g)}씩 주면 약\u00a0${days}일치`;
  const row = (t, d, v, cls, bar = "") => `<div class="env-row ${bar ? "" : "wide"}"><div class="env-txt"><b>${t}</b><span class="note">${d}</span></div>${bar}<span class="num env-val ${cls}">${v}</span></div>`;
  return `<div class="set-summary"><p class="note">${m > 5 ? `${fmtAgo(m)} 값이에요` : `${Math.max(m, 1)}분 전 측정`}</p>
      <strong class="${none || hot || wet ? "warn" : ""}">${title}</strong>${tip ? `<p class="note">${tip}</p>` : ""}</div>
    <div class="set-controls">
      ${row("남은 사료", left, g(st.remaining_g), none ? "warn" : "")}
      ${row("온도", `${LIMIT.temp}°C부터 주의`, `${st.temperature_c}°C`, hot ? "warn" : "", envBar(st.temperature_c, LIMIT.temp, 50))}
      ${row("습도", `${LIMIT.hum}%부터 주의`, `${Math.round(st.humidity_pct)}%`, wet ? "warn" : "", envBar(st.humidity_pct, LIMIT.hum, 100))}
    </div>`;
}

// ---------- 기기 추가정보 팝업 (읽기만 한다. GET /device-details) ----------
const MOTOR = { idle: "대기", dispensing: "배출 중", retrieving: "회수 중", error: "오류" };
const POWER = { init: "시작하는 중", usb_only: "USB 전원만 연결", pd: "USB-PD 전원", battery: "배터리", low_batt: "배터리 부족", fault: "전원 이상" };
const FAULT = { "12v_uv": "12V 전압이 낮음", "12v_ov": "12V 전압이 높음", watchdog: "워치독 재시작" };
const NA = "–";
const none = (v) => v === null || v === undefined;
const word = (map, v) => (none(v) ? NA : esc(Object.hasOwn(map, v) ? map[v] : v)); // 펌웨어가 값을 늘려도 그대로 보여준다
const yesNo = (v, yes, no) => (none(v) ? NA : v ? yes : no);
const volt = (mv) => (none(mv) ? NA : `${(mv / 1000).toFixed(2)}V`);

function detailsHtml(d) {
  if (!d) return `<div class="empty"><p class="note">아직 받은 정보가 없어요.<br>급식기가 보내 주면 여기에 나와요.</p></div>`;
  const row = (t, v, cls = "") => `<div class="dt-row"><span class="note">${t}</span><b class="${cls}">${v}</b></div>`;
  const group = (title, rows, missing) => `<section class="dt-group"><h3>${title}</h3>${rows || `<p class="note">${missing}</p>`}</section>`;
  const { stm32, motor, power } = d;
  const off = stm32.connected ? "정보가 없어요" : "STM32와 연결이 끊겨 알 수 없어요";
  const m = minsAgo(d.measured_at);
  return `${group("STM32", row("통신", stm32.connected ? "연결됨" : "끊김", stm32.connected ? "ok" : "bad")
      + row("펌웨어", none(stm32.fw) ? NA : esc(stm32.fw)))}
    ${group("모터", motor && row("상태", word(MOTOR, motor.state), motor.state === "error" ? "bad" : "")
      + row("그릇", yesNo(motor.bowl_home, "제자리에 있음", "제자리가 아님"))
      + row("아래 모터", yesNo(motor.lower_motor_enabled, "켜져 있음", "꺼져 있음")), off)}
    ${group("전원", power && row("상태", word(POWER, power.state), power.state === "fault" ? "bad" : "")
      + (none(power.fault) ? "" : row("이상", word(FAULT, power.fault), "bad"))
      + row("12V 출력", yesNo(power.out_12v, "켜짐", "꺼짐"))
      + row("12V 전압", volt(power.v12_mv)) + row("5V 전압", volt(power.v5_mv)), off)}
    <p class="note dt-foot">${m < 1 ? "방금" : fmtAgo(m)} 보고한 값이에요</p>`;
}

// 팝업이 열려 있는 동안 1초마다 읽는다 (시연에서 값이 바로 바뀌는 것을 보여 주려고). 느린 응답이 겹치지 않게 한 번에 하나만 부른다
const DETAILS_MS = 1000;
let detailsBusy = false;

async function fillDetails(el) {
  if (detailsBusy) return;
  detailsBusy = true;
  try {
    const d = await Api.deviceDetails();
    if (el.isConnected) el.innerHTML = detailsHtml(d);
  } catch (e) {
    if (!onError(e) && el.isConnected && !el.querySelector(".dt-group")) {
      el.innerHTML = `<p class="note">정보를 불러오지 못했어요. 잠시 뒤 다시 열어 주세요.</p>`;
    }
  } finally {
    detailsBusy = false;
  }
}

function openDetails() {
  openSheet("기기 추가정보", `<div data-details>${skel("100%", 200, 8)}</div>`, (body) => {
    const el = body.querySelector("[data-details]");
    fillDetails(el);
    const timer = setInterval(() => (el.isConnected ? fillDetails(el) : clearInterval(timer)), DETAILS_MS); // 닫으면 멈춘다
  }, "dialog");
}

function storageView() {
  app.innerHTML = `${topbar()}${pageHead("기기 환경")}<div id="env-body" class="set-grid">${skel("100%", 120, 40)}${skel("100%", 240, 40)}</div>
    <div class="set-grid"><span></span><div><button type="button" class="more-btn" id="more-info" aria-haspopup="dialog">추가정보</button></div></div>`;
  $("#more-info").onclick = openDetails;
  const load = async () => {
    try {
      const [st, settings] = await Promise.all([Api.storage(), Api.getSettings()]);
      const body = $("#env-body");
      if (body) body.innerHTML = storageHtml(st, settings);
    } catch (e) { onError(e); }
  };
  load();
  state.timer = setInterval(load, POLL_MS);
}

export { storageView };

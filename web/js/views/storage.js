// 기기 환경 화면
import { POLL_MS, minsAgo, fmtAgo, g } from "../util.js";
import { app, state, $, topbar, pageHead, onError, skel } from "../ui.js";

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

function storageView() {
  app.innerHTML = `${topbar()}${pageHead("기기 환경")}<div id="env-body" class="set-grid">${skel("100%", 120, 40)}${skel("100%", 240, 40)}</div>`;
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

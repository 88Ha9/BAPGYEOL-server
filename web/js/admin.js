// /admin: 시연 모드에서 모터를 직접 제어한다. 보호자 웹 어디에도 링크가 없다.
// 보호자 웹과 같은 로그인(localStorage 토큰)을 쓰고, 시연용 계정이 아니면 서버가 명령을 거절한다.
(() => {
  const $ = (s) => document.querySelector(s);
  const DIR = { in: "안쪽으로", out: "앞으로", stop: "멈춤" };
  const ACTIONS = { retrieve: "회수", stop: "전체 멈춤" };
  const STATUS = { pending: "대기", sent: "보냄", done: "실행함", failed: "실패", expired: "시간 지남", canceled: "취소" };
  const CODE = { // 급식기·STM32가 돌려주는 실패 이유
    DISABLED: "이 기기에서 쓰지 않음 (SG90이 없거나 보류)", BUSY: "다른 동작 중", NO_STM32: "STM32와 연결 안 됨", NO_ANSWER: "STM32가 답하지 않음",
    NOT_DEMO: "시연 모드가 아님", BAD_VALUE: "값이 맞지 않음", BAD_COMMAND: "펌웨어가 모르는 명령", TANK_NOT_SET: "사료통 무게를 모름",
    NOT_STABLE: "무게가 안정되지 않음", SENSOR_ERROR: "센서 오류",
  };
  const NA = "–";
  const none = (v) => v === null || v === undefined;
  let demo = false, online = false;

  function el(tag, props = {}, ...kids) {
    const e = Object.assign(document.createElement(tag), props);
    kids.forEach((k) => e.append(k));
    return e;
  }

  function notice(text) {
    const n = $("#notice");
    n.textContent = text || "";
    n.hidden = !text;
  }

  async function send(body) {
    try {
      await Api.adminSend(body);
      notice("");
      refresh();
    } catch (e) {
      notice(e.code === "DEMO_ONLY" ? "시연 모드 계정이 아니라서 보낼 수 없어요." : e.fields && e.fields.length
        ? `값이 맞지 않아요: ${e.fields.map((f) => `${f.field} ${f.reason}`).join(", ")}` : e.message);
    }
  }

  // ---- 화면 ----
  function chips() {
    $("#chips").replaceChildren(
      el("span", { className: `chip ${demo ? "ok" : "bad"}`, textContent: demo ? "시연 모드" : "시연 모드 아님" }),
      el("span", { className: `chip ${online ? "ok" : "bad"}`, textContent: online ? "급식기 연결됨" : "급식기 연결 안 됨" }));
    document.querySelectorAll("#stop, .adm .btn.go").forEach((b) => (b.disabled = !demo));
  }

  function sensors(st, details) {
    const cell = (t, v) => el("div", { className: "cell" }, el("span", { textContent: t }), el("b", { textContent: v }));
    const stm = details && details.stm32, motor = details && details.motor, power = details && details.power;
    const volt = (mv) => (none(mv) ? NA : `${(mv / 1000).toFixed(2)}V`);
    $("#sensors").replaceChildren(
      cell("사료통 남은 양", st && !none(st.remaining_g) ? `${st.remaining_g}g` : NA),
      cell("온도", st ? `${st.temperature_c}°C` : NA),
      cell("습도", st ? `${st.humidity_pct}%` : NA),
      cell("STM32", stm ? (stm.connected ? "연결됨" : "끊김") : NA),
      cell("모터 상태", motor && motor.state ? motor.state : NA),
      cell("12V", power ? volt(power.v12_mv) : NA),
      cell("5V", power ? volt(power.v5_mv) : NA));
  }

  function describe(c) {
    const a = c.args || {};
    if (c.action === "dispense") return `배출 ${a.g}g`;
    if (c.action === "tray") return `하단 모터 ${DIR[a.dir] || a.dir}`;
    return ACTIONS[c.action] || c.action;
  }

  function log(commands) {
    $("#log").replaceChildren(...commands.map((c) => {
      const why = c.result_code ? ` (${CODE[c.result_code] || c.result_code})` : "";
      return el("tr", {}, el("td", { textContent: new Date(c.created_at).toLocaleTimeString("ko-KR", { timeZone: "Asia/Seoul" }) }),
        el("td", { textContent: describe(c) }),
        el("td", { className: `st-${c.status}`, textContent: (STATUS[c.status] || c.status) + why }));
    }));
  }

  // 각각 따로 읽어서, 하나가 안 와도 나머지는 보여 준다
  const soft = (p) => p.catch((e) => { if (e.status === 401) throw e; return null; });

  async function refresh() {
    try {
      const [cmds, st, details, status] = await Promise.all([
        Api.adminCommands(), soft(Api.storage()), soft(Api.deviceDetails()), soft(Api.status())]);
      demo = cmds.demo;
      online = !!(status && status.online);
      chips();
      sensors(st, details);
      log(cmds.commands);
      if (!demo) notice("이 계정은 시연 모드가 아니에요. 서버에서 `manage.py demo 이메일 on`으로 켜세요.");
      else if (!online) notice("급식기가 서버에 연결되어 있지 않아요. 명령은 10초 안에 가져가지 않으면 버려집니다.");
      else notice("");
    } catch (e) {
      demo = false;
      chips();
      notice(e.status === 401 || e.code === "UNAUTHORIZED" ? "로그인이 필요해요. 보호자 웹(/)에서 시연용 계정으로 로그인한 뒤 이 주소로 다시 들어오세요."
        : e.code === "FORBIDDEN" ? "이 계정에는 연결된 급식기가 없어요." : "서버에 연결할 수 없어요.");
    }
  }

  $("#stop").onclick = () => send({ action: "stop" });
  document.querySelectorAll("[data-act]").forEach((b) => (b.onclick = () => {
    const act = b.dataset.act;
    send(act === "dispense" ? { action: "dispense", g: Number($("#g").value) }
      : act === "tray" ? { action: "tray", dir: b.dataset.dir } : { action: act });
  }));
  chips();
  refresh();
  setInterval(refresh, 2000);
})();

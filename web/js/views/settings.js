// 급식 설정 화면
import { KST } from "../util.js";
import { app, $, pet, topbar, pageHead, onError, errHtml, toast, skel } from "../ui.js";

// ---------- 급식 설정 ----------
const FIELDS = [
  { k: "daily_max_g", t: "하루 최대 급여량", d: "하루에 줄 수 있는 총량", u: "g", step: 10 },
  { k: "per_meal_g", t: "1회 급여량", d: "한 번에 주는 양", u: "g", step: 10 },
  { k: "min_interval_min", t: "최소 급여 간격", d: "급식과 급식 사이에 기다리는 시간", u: "분", step: 10 },
];

function intervalText(min) {
  const h = Math.floor(min / 60), m = min % 60;
  return h && m ? `${h}시간 ${m}분` : h ? `${h}시간` : `${m}분`;
}

async function settingsView() {
  app.innerHTML = `${topbar()}${pageHead("급식 설정")}
    <div id="set-body">${skel("100%", 200, 20)}</div>`;
  let saved;
  try { saved = await Api.getSettings(); } catch (e) { onError(e); return; }
  const body = $("#set-body");
  if (!body) return;
  const vals = saved ? { ...saved } : { daily_max_g: null, per_meal_g: null, min_interval_min: null };
  const defaults = { daily_max_g: 300, per_meal_g: 100, min_interval_min: 180 }; // 02-features 기본값

  const savedAt = saved ? `마지막 저장 ${new Date(saved.updated_at).toLocaleString("ko-KR", { ...KST, month: "long", day: "numeric", hour: "numeric", minute: "2-digit" })}` : "";
  const UNSET = "<strong>설정이 되지<br>않았어요</strong><p class='note'>설정을 저장해야<br>급식을 시작할 수 있어요.</p>";
  // 폰: 한 줄로 쌓고, PC: 왼쪽 설명 / 오른쪽 입력·저장
  body.innerHTML = `
    <div class="set-grid">
      <div class="set-summary" id="explain">${saved ? "" : UNSET}</div>
      <div class="set-controls">${FIELDS.map((f) => `
        <div class="set-row" data-k="${f.k}"><div><b>${f.t}</b><span class="note">${f.d}</span>
          <p class="err" data-for="${f.k}"></p></div>
          <div class="stepper"><button type="button" data-d="-1" aria-label="${f.t} 줄이기">${Icon.minus}</button>
          <label class="val"><input inputmode="numeric" maxlength="5" value="${vals[f.k] ?? ""}" placeholder="–" aria-label="${f.t}"><span>${f.u}</span></label>
          <button type="button" data-d="1" aria-label="${f.t} 늘리기">${Icon.plus}</button></div></div>`).join("")}
        <div class="save-row"><button type="button" class="btn" id="save" disabled>저장하기</button>
          <p class="note">${savedAt}</p></div>
      </div>
    </div>`;

  const read = (k) => { const v = body.querySelector(`[data-k="${k}"] input`).value.trim(); return v === "" ? null : Number(v); };
  const check = () => {
    const cur = Object.fromEntries(FIELDS.map((f) => [f.k, read(f.k)]));
    body.querySelectorAll(".err").forEach((p) => (p.innerHTML = ""));
    body.querySelectorAll(".stepper").forEach((s) => s.classList.remove("bad"));
    let ok = true;
    for (const f of FIELDS) {
      const v = cur[f.k];
      if (v !== null && (!Number.isInteger(v) || v <= 0)) {
        body.querySelector(`.err[data-for=${f.k}]`).innerHTML = errHtml("1 이상의 숫자를 넣어 주세요.");
        body.querySelector(`[data-k="${f.k}"] .stepper`).classList.add("bad");
        ok = false;
      }
    }
    if (ok && cur.per_meal_g && cur.daily_max_g && cur.per_meal_g > cur.daily_max_g) {
      body.querySelector(".err[data-for=per_meal_g]").innerHTML = errHtml("1회 급여량은 하루 최대보다 클 수 없어요.");
      body.querySelector('[data-k="per_meal_g"] .stepper').classList.add("bad");
      ok = false;
    }
    const full = FIELDS.every((f) => cur[f.k] !== null);
    const changed = !saved || FIELDS.some((f) => cur[f.k] !== saved[f.k]);
    $("#save", body).disabled = !(ok && full && changed);
    body.querySelectorAll(".stepper input").forEach((i) => (i.style.width = `${Math.max(1, i.value.length)}ch`));
    const ex = $("#explain", body);
    // 값이 맞을 때만 문장으로 풀어 쓴다. 저장 전에는 "설정이 되지 않았어요"를 그대로 둔다
    if (ok && full) {
      ex.innerHTML = `<p class="note">${pet("에게 ")}이렇게 급식해요</p><strong>한 번에 ${cur.per_meal_g}g씩<br>${intervalText(cur.min_interval_min)} 이상 간격으로<br>하루 ${Math.floor(cur.daily_max_g / cur.per_meal_g)}번까지</strong>`;
    } else if (!saved) ex.innerHTML = UNSET;
    return cur;
  };

  body.querySelectorAll(".set-row").forEach((row) => {
    const f = FIELDS.find((x) => x.k === row.dataset.k);
    const input = row.querySelector("input");
    input.oninput = check;
    row.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => {
      const cur = input.value.trim() === "" ? null : Number(input.value);
      const base = cur === null || Number.isNaN(cur) ? defaults[f.k] : cur + Number(b.dataset.d) * f.step;
      input.value = Math.max(f.step, base);
      check();
    }));
  });

  $("#save", body).onclick = async () => {
    const cur = check();
    const btn = $("#save", body);
    btn.disabled = true;
    try {
      await Api.putSettings(cur);
      toast("busy", "급식기에 반영 중이에요. 10초 정도 걸려요", 4000);
      setTimeout(() => { if (location.hash === "#/settings") settingsView(); }, 1200);
    } catch (e) {
      if (onError(e)) return;
      if (e.fields && e.fields.length) for (const x of e.fields) {
        const p = body.querySelector(`.err[data-for="${x.field}"]`);
        if (p) p.innerHTML = errHtml(x.reason);
      }
      toast("bad", "저장하지 못했어요. 다시 시도해 주세요");
      btn.disabled = false;
    }
  };
  check();
}

export { settingsView };

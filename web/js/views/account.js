// 계정 정보 화면
import { KEY, esc, store, dayKey, fmtMD } from "../util.js";
import { app, $, topbar, pageHead, onError, errHtml, showFormError, clearErrors, toast, field, pwOk, PW_MSG, pwField, niceError, skel } from "../ui.js";

// ---------- 계정 정보 ----------
async function accountView() {
  app.innerHTML = `${topbar()}${pageHead("계정 정보")}<div id="acc-body">${skel("100%", 120, 40)}${skel("100%", 120, 40)}</div>`;
  let a, s;
  try { [a, s] = await Promise.all([Api.account(), Api.status().catch(() => null)]); } catch (e) {
    if (!onError(e) && $("#acc-body")) $("#acc-body").innerHTML = `<p class="note" style="margin-top:24px">계정 정보를 불러오지 못했어요. 잠시 뒤 다시 열어 주세요.</p>`;
    return;
  }
  const body = $("#acc-body");
  if (!body) return;
  store.set(KEY.name, a.name);
  store.set(KEY.pet, a.pet_name);
  store.set(KEY.email, a.email);
  const linked = a.device && a.device.linked_at ? fmtMD(dayKey(new Date(a.device.linked_at))) : "–";
  const row = (t, v, btn = "") => `<div class="acc-row"><span class="note">${t}</span><b>${v}</b>${btn}</div>`;
  const open = (id, text) => `<button type="button" class="text-btn" data-open="${id}" aria-expanded="false">${text}</button>`;
  const actions = (text) => `<p class="err form-err" data-for="form" role="alert"></p>
    <div class="acc-actions"><button type="submit" class="btn">${text}</button><button type="button" class="btn plain" data-cancel>취소</button></div>`;
  body.innerHTML = `
    <section class="acc set-grid"><h2 class="h2">내 정보</h2><div>${row("보호자", esc(a.name), open("name", "바꾸기"))}
      <form id="name" class="acc-form" novalidate hidden>
        ${field("name", "보호자 이름", 'autocomplete="name" maxlength="50"')}
        ${actions("저장하기")}</form>
      ${row("이메일", esc(a.email), open("email", "바꾸기"))}
      <form id="email" class="acc-form" novalidate hidden>
        ${field("email", "새 이메일", 'type="email" autocomplete="email" placeholder="name@example.com"')}
        ${pwField("current_password", "현재 비밀번호", "current-password", false, "email-current_password")}
        ${actions("이메일 바꾸기")}</form>
      ${row("비밀번호", "••••••••", open("pw", "바꾸기"))}
      <form id="pw" class="acc-form" novalidate hidden>
        <input type="text" name="username" autocomplete="username" value="${esc(a.email)}" hidden>
        ${pwField("current_password", "현재 비밀번호", "current-password")}
        ${pwField("new_password", "새 비밀번호", "new-password", true)}
        ${pwField("again", "새 비밀번호 확인", "new-password")}
        ${actions("비밀번호 바꾸기")}</form></div></section>
    <section class="acc set-grid"><h2 class="h2">반려견</h2><div>
      ${row("이름", a.pet_name ? esc(a.pet_name) : "아직 없어요", open("pet", a.pet_name ? "바꾸기" : "입력하기"))}
      <form id="pet" class="acc-form" novalidate hidden>
        <p class="note">알림에 이 이름을 써요. 예: 초코가 오전 8:12에 98g 잘 먹었어요.</p>
        ${field("pet_name", "반려견 이름", 'autocomplete="off" maxlength="20" placeholder="예: 초코"')}
        ${actions("저장하기")}</form></div></section>
    <section class="acc set-grid"><h2 class="h2">연결된 급식기</h2><div>
      ${a.device ? row("기기 코드", esc(a.device.device_code), open("dev", "바꾸기")) + row("연결한 날", linked)
        + (s ? row("상태", s.online ? "켜져 있어요" : "연결할 수 없어요") : "")
        : '<p class="note">연결된 급식기가 없어요.</p>'}
      <form id="dev" class="acc-form" novalidate hidden>
        <p class="note">급식 기록과 급식 설정이 새 급식기로 옮겨져요.<br>지금 급식기는 연결이 끊겨요.</p>
        ${field("device_code", "새 기기 코드", 'placeholder="급식기의 기기 코드" autocapitalize="characters" autocomplete="off"')}
        ${actions("급식기 바꾸기")}</form></div></section>
    <section class="acc last"><button type="button" class="logout" id="logout">${Icon.logout}로그아웃</button></section>`;

  const toggle = (id, show) => {
    const form = $(`#${id}`, body), btn = $(`[data-open="${id}"]`, body);
    form.hidden = !show;
    btn.hidden = show;
    btn.setAttribute("aria-expanded", String(show));
    if (show) $("input:not([hidden])", form).focus();
    else { form.reset(); clearErrors(form); }
  };
  body.querySelectorAll("[data-open]").forEach((b) => (b.onclick = () => toggle(b.dataset.open, true)));
  body.querySelectorAll("[data-cancel]").forEach((b) => (b.onclick = () => toggle(b.closest("form").id, false)));

  // check: 보내기 전 검사 [칸, 문구]. send: API 호출
  const submit = (id, check, send) => {
    const form = $(`#${id}`, body);
    form.onsubmit = async (ev) => {
      ev.preventDefault();
      clearErrors(form);
      const v = Object.fromEntries(new FormData(form).entries());
      const bad = check(v);
      if (bad) { form.querySelector(`.err[data-for=${bad[0]}]`).innerHTML = errHtml(bad[1]); return; }
      const btn = $("button[type=submit]", form);
      btn.disabled = true;
      try { await send(v); } catch (e) { if (!onError(e)) showFormError(form, niceError(e)); } finally { btn.disabled = false; }
    };
  };
  submit("pw", (v) => !v.current_password ? ["current_password", "현재 비밀번호를 입력해 주세요"]
    : !pwOk(v.new_password) ? ["new_password", PW_MSG]
    : v.new_password !== v.again ? ["again", "새 비밀번호와 같지 않아요"] : null,
  async (v) => {
    await Api.changePassword({ current_password: v.current_password, new_password: v.new_password });
    toggle("pw", false);
    toast("ok", "비밀번호를 바꿨어요");
  });
  // 왼쪽 메뉴의 이름·이메일 표시를 새 값으로 고친다 (메뉴는 화면을 옮길 때만 다시 그려진다)
  const refreshMe = () => Api.account().then((a) => {
    store.set(KEY.name, a.name);
    store.set(KEY.email, a.email);
    const me = document.querySelector(".me");
    if (me) { me.querySelector("b").textContent = `${a.name}님`; me.querySelector("span").textContent = a.email; }
  }).catch(() => {});
  submit("name", (v) => (v.name.trim() ? null : ["name", "보호자 이름을 입력해 주세요"]),
  async (v) => {
    await Api.changeName({ name: v.name });
    toast("ok", "보호자 이름을 저장했어요");
    await refreshMe();
    if (location.hash === "#/account") accountView();
  });
  submit("email", (v) => (!v.email.trim() ? ["email", "이메일을 입력해 주세요"]
    : !v.current_password ? ["current_password", "현재 비밀번호를 입력해 주세요"] : null),
  async (v) => {
    await Api.changeEmail({ email: v.email, current_password: v.current_password });
    toast("ok", "이메일을 바꿨어요");
    await refreshMe();
    if (location.hash === "#/account") accountView();
  });
  submit("pet", (v) => (v.pet_name.trim() ? null : ["pet_name", "반려견 이름을 입력해 주세요"]),
  async (v) => {
    await Api.changePet({ pet_name: v.pet_name });
    toast("ok", "반려견 이름을 저장했어요");
    if (location.hash === "#/account") accountView();
  });
  submit("dev", (v) => (v.device_code.trim() ? null : ["device_code", "기기 코드를 입력해 주세요"]),
  async (v) => {
    await Api.changeDevice({ device_code: v.device_code });
    toast("ok", "급식기를 바꿨어요");
    if (location.hash === "#/account") accountView();
  });
  $("#logout", body).onclick = () => {
    Api.setToken(null);
    store.set(KEY.name, null);
    store.set(KEY.pet, null);
    store.set(KEY.email, null);
    location.hash = "#/login";
  };
}

export { accountView };

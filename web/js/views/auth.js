// 가입·로그인 화면
import { KEY, esc, store } from "../util.js";
import { app, state, $, BRAND, onError, errHtml, showFormError, clearErrors, toast, field, pwOk, PW_MSG, pwField, niceError } from "../ui.js";

async function login(email, password) {
  const data = await Api.login({ email, password });
  Api.setToken(data.token);
  store.set(KEY.name, data.user.name);
  store.set(KEY.pet, data.user.pet_name);
  store.set(KEY.email, email);
}

function authView(mode) {
  const isLogin = mode === "login";
  const notice = isLogin && state.expired ? `<p class="notice">${Icon.lock}다시 로그인해 주세요</p>`
    : state.flash ? `<p class="notice">${Icon.check}${esc(state.flash)}</p>` : "";
  app.innerHTML = `
    <section class="auth">
      <div class="auth-panel">${BRAND}
        <div class="auth-copy">
          <h1>${isLogin ? "오늘 밥은<br>얼마나 먹었을까요?" : "밥 먹는 시간,<br>밥결이 함께 챙겨요"}</h1>
          <p>${isLogin ? "로그인하고 급식 기록을 확인하세요." : "급식기의 기기 코드를 직접 입력하면<br>내 급식기와 연결돼요."}</p>
        </div>
      </div>
      <form class="auth-form" novalidate>
        <h2>${isLogin ? "로그인" : "가입하기"}</h2>
        ${notice}
        ${field("email", "이메일", 'type="email" autocomplete="email" placeholder="name@example.com"')}
        ${pwField("password", "비밀번호", isLogin ? "current-password" : "new-password", !isLogin)}
        ${isLogin ? "" : field("name", "보호자 이름", 'autocomplete="name" maxlength="50" placeholder="보호자 이름"')
          + field("pet_name", "반려견 이름", 'autocomplete="off" maxlength="20" placeholder="예: 초코"')
          + field("device_code", "기기 코드", 'placeholder="급식기의 기기 코드" autocapitalize="characters" autocomplete="off"')}
        <p class="err form-err" data-for="form" role="alert"></p>
        <button class="btn" type="submit">${isLogin ? "로그인" : "가입하기"}</button>
        <p class="auth-switch">${isLogin ? '계정이 없나요? <a class="link" href="#/signup">가입하기</a>'
          : '이미 계정이 있나요? <a class="link" href="#/login">로그인</a>'}</p>
      </form>
    </section>`;
  state.flash = "";

  const form = $("form");
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    const body = Object.fromEntries(new FormData(form).entries());
    if (!isLogin && !pwOk(body.password || "")) {
      $(".err[data-for=password]", form).innerHTML = errHtml(PW_MSG);
      $("[name=password]", form).focus();
      return;
    }
    const btn = $("button[type=submit]", form);
    btn.disabled = true;
    try {
      if (!isLogin) {
        await Api.signup(body);
        state.expired = false;
        // 가입은 됐는데 로그인만 실패하면 로그인 화면에서 다시 하게 한다
        try { await login(body.email, body.password); } catch {
          state.flash = "가입이 끝났어요. 로그인해 주세요";
          location.hash = "#/login";
          return;
        }
        location.hash = "#/settings";
        toast("ok", "가입했어요. 급식 설정부터 해 주세요.", 4000);
        return;
      }
      await login(body.email, body.password);
      state.expired = false;
      // 설정 전이면 급식 설정부터
      let s = null;
      try { s = await Api.getSettings(); } catch {}
      location.hash = s ? "#/home" : "#/settings";
    } catch (e) {
      if (!onError(e)) showFormError(form, niceError(e));
    } finally {
      btn.disabled = false;
    }
  };
}

export { authView };

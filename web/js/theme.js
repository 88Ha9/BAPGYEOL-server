// 밝은 화면·어두운 화면. 고르기 전에는 기기 설정을 따르고, 고른 값은 이 브라우저에 기억한다.
// 화면이 번쩍이지 않게 head에서 먼저 실행한다.
const Theme = (() => {
  const KEY = "bapgyeol_theme";
  const device = window.matchMedia("(prefers-color-scheme: dark)");
  const saved = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
  const current = () => document.documentElement.dataset.theme;

  function apply() {
    const picked = saved();
    const t = picked === "dark" || picked === "light" ? picked : device.matches ? "dark" : "light";
    set(t);
  }
  function set(t) {
    document.documentElement.dataset.theme = t;
    document.querySelector('meta[name="theme-color"]').content = t === "dark" ? "#11151C" : "#FCFAF7";
    mark();
  }
  // 전환 버튼(index.html의 #theme-btn)이 지금 다크인지 읽어 주게 한다
  function mark() {
    document.getElementById("theme-btn")?.setAttribute("aria-pressed", String(current() === "dark"));
  }
  function toggle() {
    const t = current() === "dark" ? "light" : "dark";
    try { localStorage.setItem(KEY, t); } catch {}
    set(t);
  }

  apply();
  device.addEventListener("change", apply);
  document.addEventListener("DOMContentLoaded", mark);
  document.addEventListener("click", (ev) => { if (ev.target.closest("#theme-btn")) toggle(); });
  return { current, toggle };
})();

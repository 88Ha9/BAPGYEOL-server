// 밥결 보호자 웹. Figma "헤이즐넛버전" 페이지의 "밥결 · MVP 화면 (헤이즐넛)" + 06-screens 명세.
// 1024px 이상이면 PC 배치(사이드바), 아니면 폰 배치(탭 바). 화면 코드는 같고 CSS로 나눈다.
// 주소: #/login, #/signup, #/home, #/feedings, #/settings, #/storage, #/account
import { KEY, esc, store } from "./util.js";
import { router, tabbar, sidebar, sheetRoot, state, stopPoll, BRAND } from "./ui.js";
import { authView } from "./views/auth.js";
import { homeView } from "./views/home.js";
import { feedingsView } from "./views/feedings.js";
import { settingsView } from "./views/settings.js";
import { storageView } from "./views/storage.js";
import { accountView } from "./views/account.js";

// ---------- 탭바(폰)·사이드바(PC)·주소 ----------
const TABS = [["home", "house", "홈", "홈"], ["feedings", "history", "기록", "급식 기록"], ["settings", "sliders", "설정", "급식 설정"],
  ["storage", "thermo", "환경", "기기 환경"], ["account", "user", "계정", "계정 정보"]];
tabbar.innerHTML = TABS.map(([k, ic, t]) => `<a href="#/${k}" data-tab="${k}">${Icon[ic]}${t}</a>`).join("");

function drawSidebar() {
  const name = store.get(KEY.name) || "보호자";
  sidebar.innerHTML = `${BRAND}
    <nav>${TABS.map(([k, ic, , t]) => `<a href="#/${k}" data-tab="${k}">${Icon[ic]}${t}</a>`).join("")}</nav>
    <div class="me"><b>${esc(name)}님</b><span>${esc(store.get(KEY.email) || "")}</span></div>`;
}

const ROUTES = { login: () => authView("login"), signup: () => authView("signup"), home: homeView, feedings: feedingsView, settings: settingsView,
  storage: storageView, account: accountView };
const PUBLIC = ["login", "signup"];

function route() {
  stopPoll();
  sheetRoot.innerHTML = "";
  let name = location.hash.replace(/^#\/?/, "");
  const loggedIn = !!Api.token();
  if (!ROUTES[name]) name = loggedIn ? "home" : "login";
  if (!loggedIn && !PUBLIC.includes(name)) name = "login";
  if (loggedIn && PUBLIC.includes(name)) name = "home";
  if (location.hash !== `#/${name}`) { location.replace(`#/${name}`); return; }
  if (name !== "feedings") state.feedDate = null;
  tabbar.hidden = sidebar.hidden = !loggedIn;
  document.body.classList.toggle("authed", loggedIn);
  if (loggedIn) drawSidebar();
  [tabbar, sidebar].forEach((nav) => nav.querySelectorAll("a").forEach((a) => a.classList.toggle("on", a.dataset.tab === name)));
  window.scrollTo(0, 0);
  ROUTES[name]();
}

router.route = route;
window.addEventListener("hashchange", route);
route();

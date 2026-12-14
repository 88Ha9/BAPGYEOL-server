// 화면과 상관없는 값과 도우미 (날짜, 글자 다듬기)

const POLL_MS = 5000;
const KEY = { name: "bapgyeol_name", email: "bapgyeol_email", pet: "bapgyeol_pet" };

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch {} },
};
const KST = { timeZone: "Asia/Seoul" };
const dayKey = (d) => d.toLocaleDateString("sv-SE", KST); // YYYY-MM-DD (한국 날짜)
const todayKey = () => dayKey(new Date());
const fromKey = (k) => new Date(`${k}T12:00:00+09:00`);
const addDays = (k, n) => dayKey(new Date(fromKey(k).getTime() + n * 86400000));
const fmtTime = (iso) => iso ? new Date(iso).toLocaleTimeString("ko-KR", { ...KST, hour: "numeric", minute: "2-digit" }) : "–";
const fmtMD = (k) => fromKey(k).toLocaleDateString("ko-KR", { ...KST, month: "long", day: "numeric" });
const minsAgo = (iso) => Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
// 지난 시간: 60분부터 시간, 24시간부터 일로 쓴다
const fmtAgo = (m) => (m < 60 ? `${m}분 전` : m < 1440 ? `${Math.floor(m / 60)}시간 전` : `${Math.floor(m / 1440)}일 전`);
const g = (v) => (v === null || v === undefined ? "–" : `${Number(v).toLocaleString()}g`);
const WEEK = ["일", "월", "화", "수", "목", "금", "토"];
const weekday = (k) => WEEK[fromKey(k).getUTCDay()];

const TRIGGER = { sit: "앉기", schedule: "예약" };
const REJECT = { // 06-screens 4-3
  TOO_SOON: "간격이 안 지남", DAILY_LIMIT: "하루 최대에 도달", EATING: "식사 중",
  NO_FOOD: "사료 없음", DEVICE_ERROR: "기기 오류", NOT_CONFIGURED: "설정 전",
};
const FIELD_OF = { EMAIL_EXISTS: "email", PASSWORD_INCORRECT: "current_password", DEVICE_CODE_INVALID: "device_code", DEVICE_ALREADY_LINKED: "device_code" };

export { POLL_MS, KEY, esc, store, KST, dayKey, todayKey, fromKey, addDays, fmtTime, fmtMD, minsAgo, fmtAgo, g, WEEK, weekday, TRIGGER, REJECT, FIELD_OF };

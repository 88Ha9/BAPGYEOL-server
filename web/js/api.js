// 서버 API 부르기 (03-api-spec). 토큰은 브라우저(localStorage)에 둔다.
const Api = (() => {
  const BASE = "/api/v1";
  const TOKEN_KEY = "bapgyeol_token";

  class ApiError extends Error {
    constructor(status, code, message, fields) {
      super(message);
      this.status = status;
      this.code = code;
      this.fields = fields || [];
    }
  }

  function token() {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  }
  function setToken(t) {
    try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY); } catch {}
  }

  // 성공이면 data, 실패면 ApiError, 서버에 닿지 못하면 code "OFFLINE"
  async function request(method, path, body) {
    const headers = { "Content-Type": "application/json" };
    const t = token();
    if (t) headers.Authorization = `Bearer ${t}`;
    let res;
    try {
      res = await fetch(BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
    } catch {
      throw new ApiError(0, "OFFLINE", "연결할 수 없어요");
    }
    let json = null;
    try { json = await res.json(); } catch {}
    if (json && json.success) return json.data;
    const e = (json && json.error) || {};
    throw new ApiError(res.status, e.code || "SERVER_ERROR", e.message || "서버 오류가 발생했습니다.", e.fields);
  }

  // 서버가 켜졌는지만 본다. 어떤 응답이든 오면 true
  async function ping() {
    try { await fetch(BASE + "/status", { cache: "no-store" }); return true; } catch { return false; }
  }

  return {
    ApiError, token, setToken, ping,
    signup: (b) => request("POST", "/auth/signup", b),
    login: (b) => request("POST", "/auth/login", b),
    getSettings: () => request("GET", "/settings"),
    putSettings: (b) => request("PUT", "/settings", b),
    status: () => request("GET", "/status"),
    summary: (date) => request("GET", `/feedings/summary${date ? `?date=${date}` : ""}`),
    feedings: (date) => request("GET", `/feedings?from=${date}&to=${date}`),
    notifications: () => request("GET", "/notifications"),
    readNotification: (id) => request("POST", `/notifications/${id}/read`),
    storage: () => request("GET", "/storage"),
    deviceDetails: () => request("GET", "/device-details"),
    // /admin 페이지만 쓴다 (시연 모드 모터 제어)
    adminCommands: () => request("GET", "/admin/commands"),
    adminSend: (b) => request("POST", "/admin/commands", b),
    account: () => request("GET", "/account"),
    changePassword: (b) => request("PUT", "/account/password", b),
    changePet: (b) => request("PUT", "/account/pet", b),
    changeName: (b) => request("PUT", "/account/name", b),
    changeEmail: (b) => request("PUT", "/account/email", b),
    changeDevice: (b) => request("PUT", "/account/device", b),
  };
})();

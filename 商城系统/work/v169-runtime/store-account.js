"use strict";

(() => {
  const key = "shopfaq:customer-session:v1";
  const markerKey = "shopfaq:customer-session-marker:v1";
  const consultationKey = "shopfaq:order-consultations:v1";
  const header = document.querySelector("[data-store-account]");
  const login = header.querySelector("[data-account-login]");
  const operator = header.querySelector(".account-operator");
  const access = document.getElementById("account-access");
  const accountName = customer => ({CUST001:"顾客一", CUST002:"顾客二"}[customer] || customer);
  let channel;
  let optionsRequest;

  function marker() {
    try { return localStorage.getItem(markerKey) || ""; } catch { return ""; }
  }

  function storedSession() {
    try {
      const stored = JSON.parse(sessionStorage.getItem(key));
      if (stored?.credential && stored.customer && stored.marker === marker()) return stored;
      if (stored) sessionStorage.removeItem(key);
    } catch {}
    return null;
  }

  let session = storedSession();
  function current() {
    return session?.marker === marker() ? session : null;
  }

  const menu = document.createElement("details");
  menu.className = "account-menu";
  const summary = document.createElement("summary");
  summary.className = "login";
  const actions = document.createElement("div");
  actions.className = "account-menu-actions";
  const profile = document.createElement("a");
  profile.href = "/after-sales";
  profile.textContent = "我的订单与售后";
  const change = document.createElement("button");
  change.type = "button";
  change.textContent = "切换顾客";
  const logout = document.createElement("button");
  logout.type = "button";
  logout.textContent = "退出顾客账号";
  actions.append(profile, change, logout);
  menu.append(summary, actions);
  login.after(menu);

  function render() {
    login.hidden = Boolean(session);
    menu.hidden = !session;
    if (session) summary.textContent = accountName(session.customer);
    else menu.open = false;
  }

  function update(next, reason) {
    if (session?.credential === next?.credential && session?.marker === next?.marker) return;
    session = next;
    try {
      sessionStorage.removeItem(consultationKey);
      sessionStorage.removeItem("shopfaq:storefront-consultations:v1");
      if (next) sessionStorage.setItem(key, JSON.stringify(next));
      else sessionStorage.removeItem(key);
    } catch {}
    render();
    window.dispatchEvent(new CustomEvent("shopfaq:customer-session", {detail: {reason}}));
  }

  function setMarker() {
    const next = crypto.randomUUID();
    try { localStorage.setItem(markerKey, next); } catch { return ""; }
    return next;
  }

  function request(path, credential, body) {
    return fetch(`/api/commerce/session${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: {...(credential ? {Authorization:`Bearer ${credential}`} : {}),
        ...(body === undefined ? {} : {"Content-Type":"application/json"})},
      body: body === undefined ? undefined : JSON.stringify(body),
      cache:"no-store", credentials:"omit", redirect:"error", keepalive:path === "/revoke",
      signal:AbortSignal.timeout(15000),
    });
  }

  function forget(credential, reason = "expired") {
    if (current()?.credential !== credential) return;
    setMarker();
    update(null, reason);
    channel?.postMessage({type:"changed", marker:marker(), reason});
  }

  function signIn(credential, customer, demo, expectedMarker) {
    if (marker() !== expectedMarker) return false;
    const next = {credential, customer, demo, marker:setMarker()};
    update(next, "login");
    channel?.postMessage({type:"changed", marker:next.marker, reason:"login"});
    return true;
  }

  function signOut(reason = "logout") {
    const credential = current()?.credential;
    if (!credential) return;
    forget(credential, reason);
    void request("/revoke", credential, {}).catch(() => {});
  }

  function verify(snapshot) {
    if (!snapshot) return Promise.resolve();
    return request("", snapshot.credential).then(async response => {
      if (snapshot.marker !== marker()) return;
      if (response.status === 401 || response.status === 403) {
        forget(snapshot.credential);
        return;
      }
      if (!response.ok) return;
      const {customer_id:customer} = await response.json();
      if (customer === snapshot.customer && snapshot.marker === marker()) update(snapshot, "resume");
    }).catch(() => {});
  }

  function sync(reason = "resume") {
    if (session && !current()) update(null, reason);
    if (current()) return verify(current());
    channel?.postMessage({type:"request", marker:marker()});
  }

  function openChannel() {
    if (!window.BroadcastChannel || channel) return;
    channel = new BroadcastChannel(key);
    channel.onmessage = ({data}) => {
      if (data?.marker !== marker()) return;
      if (data.type === "request" && current()) {
        channel.postMessage({type:"offer", marker:marker(), session:current()});
      } else if (data.type === "offer" && !current() && data.session?.marker === marker()) {
        void verify(data.session);
      } else if (data.type === "changed") {
        void sync(data.reason);
      }
    };
  }

  function loadOptions() {
    optionsRequest ||= fetch("/api/store/demo-accounts", {cache:"no-store"}).then(async response => {
      if (!response.ok) throw new Error("Accounts unavailable");
      const options = await response.json();
      if (!Array.isArray(options.accounts)) throw new Error("Invalid account response");
      operator.hidden = !options.operator_enabled;
      return options;
    }).catch(error => { optionsRequest = undefined; throw error; });
    return optionsRequest;
  }

  change.onclick = () => {
    signOut("switch");
    if (!access) location.assign("/after-sales#account-access");
  };
  logout.onclick = () => { signOut(); login.focus(); };
  menu.addEventListener("keydown", event => {
    if (event.key === "Escape") { menu.open = false; summary.focus(); }
  });
  document.addEventListener("click", event => { if (!menu.contains(event.target)) menu.open = false; });
  window.addEventListener("storage", event => { if (event.key === markerKey) void sync(); });
  window.addEventListener("pagehide", () => { channel?.close(); channel = undefined; });
  window.addEventListener("pageshow", event => {
    if (event.persisted) { openChannel(); void sync(); }
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) void sync(); });

  window.ShopFAQAccount = {accountName, current, forget, loadOptions, marker, request, signIn, signOut};
  render();
  openChannel();
  if (!access) void loadOptions().catch(() => {});
  if (!access || !current()) void sync();
})();

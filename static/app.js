"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  let state = null, pending = false, polling = false, stopped = false, preview = null, shownToken = null;
  const buttons = ["read-button", "install-button", "uninstall-button", "logs-button", "exit-button", "cancel-preview"];

  async function request(path, body) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    try {
      const options = {headers: {"X-Token": token}, signal: controller.signal, cache: "no-store"};
      if (body !== undefined) {
        options.method = "POST";
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
      }
      const response = await fetch(path, options);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "本机工具没有完成请求。");
      return data;
    } catch (error) {
      if (error.name === "AbortError") throw new Error("本机工具暂未响应。若相机操作仍在进行，请保持连接，等待状态更新。");
      throw error;
    } finally { clearTimeout(timeout); }
  }

  function notice(id, message) {
    $(id).textContent = message || "";
    $(id).hidden = !message;
  }

  function text(id, value, fallback = "—") { $(id).textContent = value === undefined || value === null || value === "" ? fallback : String(value); }

  function canExecute() {
    const phrase = preview && preview.confirm_phrase;
    return preview && $("preview-ack").checked && (!phrase || $("preview-phrase").value === phrase) && !pending && !(state && state.busy) && !stopped;
  }

  function updateButtons() {
    const busy = pending || Boolean(state && state.busy) || stopped || !token;
    buttons.forEach(id => { $(id).disabled = busy; });
    const camera = state && state.camera;
    const compatible = camera && camera.compatible === true;
    $("install-button").disabled = busy || !compatible || (state.acceptance && !camera.can_install);
    $("uninstall-button").disabled = busy || !compatible || (state.acceptance && !camera.can_uninstall) || !camera.installation || ["stock", "none", "not-installed", "factory"].includes(camera.installation);
    $("execute-button").disabled = !canExecute();
    $("preview-ack").disabled = busy;
    $("preview-phrase").disabled = busy;
    $("status-dot").classList.toggle("busy", !stopped && (pending || Boolean(state && state.busy)));
    const demo = Boolean(state && state.demo);
    $("read-button").textContent = demo ? (state && state.camera ? "重新演示检查" : "演示连接检查") : (state && state.camera ? "重新检查" : "连接并检查");
    $("install-button").textContent = demo ? "演示安装 / 修复" : "安装 CC / RVP";
    $("uninstall-button").textContent = demo ? "演示卸载" : "卸载";
  }

  function showPreview(value) {
    if (!value || !value.token || shownToken === value.token) return;
    preview = value; shownToken = value.token;
    text("preview-title", value.title || "核对本次操作");
    const demo = Boolean(state && state.demo);
    text("preview-description", demo ? "以下仅模拟操作流程，不连接或修改真实相机。" : "下面是将对相机进行的更改。");
    text("preview-ack-label", demo ? "我了解这只是界面演示，不代表真实安装或卸载已经通过验证。" : "我已核对本次操作，理解上述影响，并会保持相机连接和供电直到完成。");
    $("preview-changes").replaceChildren();
    for (const change of value.changes || []) {
      const li = document.createElement("li"); li.textContent = String(change); $("preview-changes").append(li);
    }
    $("preview-warnings").replaceChildren();
    const warnings = value.warnings || [];
    $("preview-warnings").hidden = warnings.length === 0;
    for (const warning of warnings) {
      const p = document.createElement("p"); p.textContent = String(warning); $("preview-warnings").append(p);
    }
    $("preview-ack").checked = false;
    $("preview-phrase").value = "";
    $("phrase-field").hidden = !value.confirm_phrase;
    text("phrase-label", value.confirm_phrase, "");
    notice("preview-error", "");
    $("execute-button").textContent = demo ? "确认并演示" : (value.operation === "uninstall" ? "确认卸载" : "确认并安装");
    updateButtons();
    if (!$("preview-dialog").open) $("preview-dialog").showModal();
    $("cancel-preview").focus();
  }

  function timeLabel(value) {
    if (!value) return "";
    const numeric = typeof value === "number" ? (value < 1e12 ? value * 1000 : value) : value;
    const date = new Date(numeric);
    return Number.isNaN(date.valueOf()) ? String(value) : date.toLocaleTimeString("zh-CN", {hour12:false});
  }

  function render(value) {
    state = value;
    text("development-title", value.acceptance ? "抢先预览 · 卸载与重装尚未完成实机验收" : "演示 / 检查模式 · 不开放安装与卸载");
    text("development-description", value.acceptance
      ? "一台参考机的安装、槽位切换与拔电池重建已通过。新版一键卸载及随后重装仍未完成实机验收，不是稳定版。会修改机内启动文件；请完整保留本机备份，不支持旧 Recipe Lab 或研究版覆盖安装。"
      : "当前模式不开放真实安装与卸载；演示模式不访问相机。一台参考机的安装与断电重建已通过，但新版一键卸载及随后重装仍未完成实机验收。请勿把界面演示当作实机验证。");
    $("demo-badge").hidden = !value.demo;
    notice("error", value.error);
    notice("result", value.result && value.result.message);
    $("result").classList.toggle("error", Boolean(value.result && value.result.ok === false));
    $("result").classList.toggle("success", !(value.result && value.result.ok === false));
    text("status-message", value.message || "准备就绪。点击“连接并检查”读取相机。");
    const camera = value.camera;
    $("camera-empty").hidden = Boolean(camera);
    $("camera-info").hidden = !camera;
    text("connection-label", camera ? (camera.compatible === true ? "已读取" : "不支持写入") : "尚未读取");
    if (camera) {
      const identity = camera.identity || {};
      text("camera-model", identity.model);
      text("camera-firmware", identity.firmware);
      text("camera-region", identity.region);
      text("camera-installation", camera.state_label || camera.installation);
      notice("camera-reason", camera.reason);
      $("camera-slots").replaceChildren();
      for (const slot of camera.slots || []) {
        const label = document.createElement("span");
        label.textContent = "槽 " + slot.slot + " · " + slot.name;
        $("camera-slots").append(label);
      }
    }
    const events = (value.events || []).slice(-30);
    $("events").replaceChildren();
    if (events.length === 0) {
      const li = document.createElement("li"); li.className = "empty-event";
      li.textContent = "尚无操作。相机仅在你点击操作后访问。"; $("events").append(li);
    } else {
      for (const event of events) {
        const li = document.createElement("li"), time = document.createElement("time"), message = document.createElement("span");
        time.textContent = timeLabel(event.at); message.textContent = String(event.message || "");
        li.append(time, message); $("events").append(li);
      }
    }
    if (value.preview && !value.busy) showPreview(value.preview);
    if (!value.preview && preview && !pending) {
      preview = null;
      if ($("preview-dialog").open) $("preview-dialog").close();
    }
    updateButtons();
  }

  async function refresh() {
    if (polling || stopped || !token) return;
    polling = true;
    try { render(await request("/api/state")); }
    catch (error) { if (!stopped) notice("error", error.message || "无法连接本机工具。请从程序重新打开页面。"); }
    finally { polling = false; }
  }

  async function act(action, payload = {}) {
    if (pending || (state && state.busy) || stopped) return;
    if (action === "preview") shownToken = null;
    pending = true; notice("error", ""); updateButtons();
    try {
      const response = await request("/api/action", {action, payload});
      if (action === "shutdown") {
        stopped = true;
        text("status-message", "工具已退出，可以关闭此页面。");
        notice("result", "本机工具已退出。");
        if ($("preview-dialog").open) $("preview-dialog").close();
      } else {
        if (action === "preview" && response && response.token) showPreview(response);
        await refresh();
      }
    } catch (error) {
      notice($("preview-dialog").open ? "preview-error" : "error", error.message || "操作未完成，请查看本机记录。");
      if (action === "preview") {
        text("action-error-title", payload.operation === "uninstall" ? "暂时无法卸载" : "暂时无法安装");
        text("action-error-message", error.message || "无法完成操作预检，请查看本机记录。");
        if (!$("action-error-dialog").open) $("action-error-dialog").showModal();
        $("dismiss-action-error").focus();
      }
    } finally { pending = false; updateButtons(); }
  }

  $("read-button").addEventListener("click", () => act("read"));
  $("install-button").addEventListener("click", () => act("preview", {operation:"install"}));
  $("uninstall-button").addEventListener("click", () => act("preview", {operation:"uninstall"}));
  $("logs-button").addEventListener("click", () => act("open_logs"));
  $("exit-button").addEventListener("click", () => act("shutdown"));
  $("cancel-preview").addEventListener("click", () => $("preview-dialog").close());
  $("dismiss-action-error").addEventListener("click", () => $("action-error-dialog").close());
  $("preview-dialog").addEventListener("cancel", event => { if (pending || (state && state.busy)) event.preventDefault(); });
  $("preview-ack").addEventListener("change", updateButtons);
  $("preview-phrase").addEventListener("input", updateButtons);
  $("preview-form").addEventListener("submit", event => {
    event.preventDefault();
    if (!canExecute()) return;
    const payload = {token:preview.token, ack:true, phrase:$("preview-phrase").value};
    $("preview-dialog").close(); act("execute", payload);
  });

  if (!token) {
    notice("error", "请双击 Native Looks 程序，并使用它自动打开的页面。此页面缺少本机访问凭据。");
    text("status-message", "未连接本机工具。");
  } else { refresh(); setInterval(refresh, 1000); }
  updateButtons();
})();

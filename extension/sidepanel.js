const SERVER = "http://127.0.0.1:8765";
const $ = selector => document.querySelector(selector);
let scanResult = null;
let plan = null;
let availableJobs = [];

function toast(text, error = false) {
  const element = $("#toast");
  element.textContent = text;
  element.className = `toast show${error ? " error" : ""}`;
  window.setTimeout(() => element.className = "toast", 2500);
}

function connection(title, detail, type) {
  $("#connection-title").textContent = title;
  $("#connection-detail").textContent = detail;
  $("#connection-dot").className = `dot ${type}`;
  const badge = $("#ai-badge");
  badge.className = `ai-badge ${type}`;
  badge.textContent = type === "good" ? "AI READY" : type === "bad" ? "OFFLINE" : "BASIC MODE";
}

async function api(path, options = {}) {
  const response = await fetch(`${SERVER}${path}`, { ...options, headers: {"Content-Type": "application/json", ...(options.headers || {})} });
  const payload = await response.json().catch(() => ({error: `HTTP ${response.status}`}));
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

async function activeTab() {
  const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
  if (!tab?.id) throw new Error("没有可用的当前页面");
  return tab;
}

async function sendToPage(message) {
  const tab = await activeTab();
  try {
    return await chrome.tabs.sendMessage(tab.id, message);
  } catch (_) {
    await chrome.scripting.executeScript({target: {tabId: tab.id}, files: ["content.js"]});
    return chrome.tabs.sendMessage(tab.id, message);
  }
}

async function checkHealth() {
  try {
    const [health, jobsResult] = await Promise.all([api("/api/health"), api("/api/jobs")]);
    availableJobs = jobsResult.jobs || [];
    await renderJobPicker();
    if (!health.profile_ready) connection("等待在线简历", "点击右上角设置，先导入并核对简历", "warn");
    else if (health.llm_enabled) connection("AI 代填已就绪", `${health.model} · 在线简历已连接`, "good");
    else connection("基础代填已就绪", "在线简历已连接 · 可配置 DeepSeek 增强语义识别", "warn");
  } catch (_) {
    connection("简投 App 未连接", "请先启动桌面 App", "bad");
  }
}

async function renderCurrentPage() {
  try {
    const tab = await activeTab();
    const url = new URL(tab.url || "");
    $("#current-page-title").textContent = tab.title || "当前公司网申页";
    $("#current-page-host").textContent = [url.hostname, "AI 将读取页面字段，不会点击提交"].filter(Boolean).join(" · ");
  } catch (_) {
    $("#current-page-title").textContent = "打开公司的在线简历页面";
    $("#current-page-host").textContent = "切换到需要填写的网页，再点击下方按钮。";
  }
}

async function renderJobPicker() {
  const select = $("#target-job");
  const stored = await chrome.storage.local.get("resumeAssistantJobId");
  let selected = stored.resumeAssistantJobId || "";
  try {
    const tab = await activeTab();
    const urlMatch = availableJobs.find(job => job.url && tab.url && (job.url === tab.url || tab.url.startsWith(job.url)));
    if (urlMatch) selected = urlMatch.id;
  } catch (_) {}
  select.innerHTML = '<option value="">使用通用在线简历</option>' + availableJobs.map(job => `<option value="${escapeHtml(job.id)}">${escapeHtml([job.company, job.title].filter(Boolean).join(" · "))}</option>`).join("");
  if (availableJobs.some(job => job.id === selected)) select.value = selected;
}

function autoRows(textarea) {
  textarea.style.height = "auto";
  textarea.style.height = `${Math.min(180, Math.max(39, textarea.scrollHeight))}px`;
}

function updateCount() {
  const checked = [...document.querySelectorAll(".item-check:checked")].length;
  $("#selected-count").textContent = checked;
  $("#apply").disabled = checked === 0;
  const all = [...document.querySelectorAll(".item-check")];
  $("#toggle-all").textContent = all.length && checked === all.length ? "全部取消" : "全部选择";
}

function renderPlan(result) {
  plan = result;
  $("#empty").classList.add("hidden");
  $("#plan-section").classList.remove("hidden");
  $("#plan-mode").textContent = result.mode === "llm"
    ? "DeepSeek AI 已完成网页字段语义匹配"
    : "本地规则已完成基础字段匹配";
  const job = result.job || {};
  const jobCard = $("#job-card");
  if (job.title || job.company || job.keywords?.length) {
    jobCard.classList.remove("hidden");
    const heading = [job.company, job.title].filter(Boolean).join(" · ") || "当前岗位";
    jobCard.innerHTML = `<strong>${escapeHtml(heading)}</strong><small>${escapeHtml((job.keywords || []).slice(0, 8).join(" · "))}</small>`;
  } else jobCard.classList.add("hidden");

  $("#warnings").innerHTML = (result.warnings || []).map(value => `<div class="warning">${escapeHtml(value)}</div>`).join("");
  const list = $("#plan-list");
  list.innerHTML = "";
  for (const [index, item] of (result.items || []).entries()) {
    const wrapper = document.createElement("article");
    wrapper.className = `plan-item${item.requires_review ? " review" : ""}`;
    wrapper.dataset.index = index;
    const source = item.source === "optimized" ? "AI 建议" : item.source === "manual" ? "需确认" : "事实档案";
    wrapper.innerHTML = `
      <div class="item-top">
        <input class="item-check" type="checkbox" checked>
        <div class="item-name">${escapeHtml(item.label || "未命名字段")}</div>
        <span class="tag ${item.source === "optimized" ? "optimized" : ""} ${item.requires_review ? "review" : ""}">${source}</span>
      </div>
      <textarea class="item-value" rows="1">${escapeHtml(item.value)}</textarea>
      <div class="item-meta"><span>${escapeHtml(item.reason || "")}</span><span class="confidence">${Math.round((item.confidence || 0) * 100)}%</span></div>`;
    list.appendChild(wrapper);
    const textarea = wrapper.querySelector("textarea");
    autoRows(textarea);
    textarea.addEventListener("input", () => autoRows(textarea));
    wrapper.querySelector(".item-check").addEventListener("change", updateCount);
  }
  updateCount();
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char]));
}

$("#settings").addEventListener("click", () => chrome.tabs.create({url: SERVER}));

$("#scan").addEventListener("click", async () => {
  const button = $("#scan");
  button.disabled = true;
  button.textContent = "AI 正在读取网页字段……";
  try {
    scanResult = await sendToPage({type: "RESUME_ASSISTANT_SCAN"});
    if (!scanResult?.ok) throw new Error("页面扫描失败");
    const fillable = scanResult.fields.filter(field => field.type !== "file").length;
    const files = scanResult.fields.length - fillable;
    $("#scan-summary").classList.remove("hidden");
    $("#scan-summary").textContent = `发现 ${fillable} 个可分析字段${files ? `，${files} 个文件字段需手动选择` : ""}`;
    button.textContent = "AI 正在匹配在线简历……";
    const result = await api("/api/plan", {
      method: "POST",
      body: JSON.stringify({fields: scanResult.fields, page: scanResult.page, optimize: false, job_id: $("#target-job").value}),
    });
    renderPlan(result);
    toast(result.items.length ? `AI 已生成 ${result.items.length} 项网页代填建议` : "没有找到可安全填写的字段");
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "✦ 重新让 AI 识别网页";
    checkHealth();
  }
});

$("#toggle-all").addEventListener("click", () => {
  const boxes = [...document.querySelectorAll(".item-check")];
  const allChecked = boxes.length && boxes.every(box => box.checked);
  boxes.forEach(box => box.checked = !allChecked);
  updateCount();
});

$("#apply").addEventListener("click", async () => {
  const selected = [];
  for (const itemElement of document.querySelectorAll(".plan-item")) {
    if (!itemElement.querySelector(".item-check").checked) continue;
    const item = {...plan.items[Number(itemElement.dataset.index)]};
    item.value = itemElement.querySelector(".item-value").value;
    selected.push(item);
  }
  const button = $("#apply");
  button.disabled = true;
  button.textContent = "正在填写……";
  try {
    const result = await sendToPage({type: "RESUME_ASSISTANT_FILL", items: selected});
    const success = result.results.filter(value => value.ok).length;
    const failed = result.results.length - success;
    $("#scan-summary").classList.remove("hidden");
    $("#scan-summary").textContent = `已实际写入当前公司网站 ${success} 项${failed ? `，${failed} 项需手动处理` : ""}。请检查页面后自行提交。`;
    toast(`已写入网页 ${success} 项${failed ? `，${failed} 项失败` : ""}`, failed > 0);
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.textContent = "确认并填写到网页";
    updateCount();
  }
});

$("#target-job").addEventListener("change", event => {
  chrome.storage.local.set({resumeAssistantJobId: event.target.value});
});

renderCurrentPage();
checkHealth();

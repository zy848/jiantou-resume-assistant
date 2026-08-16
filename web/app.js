const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const LOCAL_WEB = ["http:", "https:"].includes(window.location.protocol) && ["127.0.0.1", "localhost"].includes(window.location.hostname);
const API_BASE = LOCAL_WEB ? "" : "http://127.0.0.1:8765";

const state = {health:null, profile:null, dashboard:null, jobs:[], selectedJob:null, improvementProposal:null, view:"dashboard"};
const viewMeta = {
  dashboard:["WORKSPACE","投递总览"], jobs:["JOB WORKBENCH","岗位工作台"], resume:["RESUME VAULT","我的简历"],
  applications:["APPLICATIONS","投递中心"], settings:["SETTINGS","设置"],
};
const statusMeta = {
  draft:["待完善","draft"], ready:["待填写","ready"], submitted:["已投递","submitted"],
  interview:["面试","interview"], offer:["Offer","offer"], rejected:["未通过","rejected"], withdrawn:["已撤回","withdrawn"],
};
const jobSourceMeta = {boss:"BOSS直聘", liepin:"猎聘", zhaopin:"智联招聘", other:"其他", manual:"其他"};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char]));
}

function safeExternalUrl(value) {
  try {
    const url = new URL(String(value || "").trim());
    return ["http:", "https:"].includes(url.protocol) ? url.href : "";
  } catch (_) { return ""; }
}

function toast(text, error=false) {
  const element = $("#toast");
  element.textContent = text;
  element.className = `toast show${error ? " error" : ""}`;
  window.setTimeout(() => element.className = "toast", 2400);
}

function formMessage(selector, text, type="") {
  const element = $(selector);
  element.textContent = text;
  element.className = `form-message ${type}`;
}

async function api(path, options={}) {
  const response = await fetch(`${API_BASE}${path}`, {...options, headers:{"Content-Type":"application/json", ...(options.headers || {})}});
  const payload = await response.json().catch(() => ({error:`HTTP ${response.status}`}));
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

function showView(name) {
  if (!viewMeta[name]) return;
  state.view = name;
  $$(".view").forEach(value => value.classList.toggle("active", value.id === `view-${name}`));
  $$(".nav-item").forEach(value => value.classList.toggle("active", value.dataset.view === name));
  $("#page-eyebrow").textContent = viewMeta[name][0];
  $("#page-title").textContent = viewMeta[name][1];
  if (name === "applications") renderApplications();
  if (name === "jobs") renderJobs();
}

function initials(value) {
  const text = String(value || "?").trim();
  return text.slice(0, 2).toUpperCase();
}

function dateText(value) {
  if (!value) return "";
  try { return new Intl.DateTimeFormat("zh-CN", {month:"short",day:"numeric"}).format(new Date(value)); }
  catch (_) { return String(value).slice(0, 10); }
}

function renderHealth() {
  const health = state.health;
  const dot = $("#model-dot");
  if (!health) {
    dot.className = "bad"; $("#model-name").textContent = "核心服务未连接"; $("#model-detail").textContent = "请重新启动 App";
    return;
  }
  const invalid = health.llm_status === "invalid";
  const ready = health.llm_status === "ready";
  dot.className = invalid ? "bad" : health.llm_enabled ? "good" : "warn";
  $("#model-name").textContent = invalid ? "DeepSeek Key 无效" : ready ? "DeepSeek 已验证" : health.llm_enabled ? "DeepSeek Key 已配置" : "本地模式";
  $("#model-detail").textContent = invalid ? "请前往设置更换 Key" : health.llm_enabled ? health.model : "未配置 API Key";
  $("#settings-model-title").textContent = invalid ? "API Key 无效或已失效" : ready ? "DeepSeek 已验证" : health.llm_enabled ? "DeepSeek Key 待验证" : "本地基础模式";
  $("#settings-model-copy").textContent = invalid
    ? "点击分析时 DeepSeek 拒绝了当前 Key。请在下方输入新 Key，验证通过后才会写入系统钥匙串。"
    : health.llm_enabled
      ? `${ready ? "已验证并配置" : "已配置"} ${health.model}。可使用 AI 完善在线简历、岗位分析和网页语义匹配。`
      : "未配置 DeepSeek API Key；简历和岗位数据不会离开电脑。";
  for (const button of [$("#improve-profile"), $("#improve-profile-banner")].filter(Boolean)) {
    button.disabled = !health.profile_ready;
    button.title = !health.profile_ready ? "请先导入一份简历" : !health.llm_enabled ? "需要先配置 DeepSeek API Key" : "生成可审阅的 AI 完善建议";
  }
}

const recordSpecs = {
  education: [
    ["school","学校"],["degree","学历 / 学位"],["major","专业"],["gpa","绩点"],["rank","排名"],["location","地点"],["start_date","入学时间"],["end_date","毕业时间"],
    ["research_results","研究成果（每行一项）","lines","wide"],["coursework","核心课程（每行一项）","lines","wide"],["honors","奖学金 / 荣誉（每行一项）","lines","wide"],["description","其他教育信息","textarea","wide"],
  ],
  internships: [["company","公司 / 机构"],["title","实习岗位"],["location","地点"],["start_date","开始时间"],["end_date","结束时间"],["highlights","工作内容与成果（每行一项）","lines","wide"]],
  experience: [["company","公司 / 机构"],["title","岗位"],["location","地点"],["start_date","开始时间"],["end_date","结束时间"],["highlights","职责与成果（每行一项）","lines","wide"]],
  projects: [["name","项目名称"],["role","项目角色"],["start_date","开始时间"],["end_date","结束时间"],["url","项目链接"],["description","项目概述","textarea","wide"],["highlights","工作与成果（每行一项）","lines","wide"]],
  competitions: [["name","比赛 / 竞赛名称"],["role","角色"],["level","级别"],["award","奖项 / 名次"],["organizer","主办方"],["date","时间"],["highlights","经历说明（每行一项）","lines","wide"]],
  other_sections: [["title","栏目名称"],["content","原始内容","textarea","wide"]],
};

const recordLabels = {education:"教育",internships:"实习",experience:"工作",projects:"项目",competitions:"比赛",other_sections:"栏目"};

function recordField(field, value) {
  const [key,label,type,layout] = field, text = Array.isArray(value) ? value.join("\n") : (value ?? "");
  const control = type === "textarea" || type === "lines"
    ? `<textarea data-field="${key}" rows="${type === "lines" ? 4 : 3}">${escapeHtml(text)}</textarea>`
    : `<input data-field="${key}" value="${escapeHtml(text)}">`;
  return `<label class="${layout === "wide" ? "form-wide" : ""}"><span>${label}</span>${control}</label>`;
}

function renderRecords(name, items) {
  const container = $(`#${name}-editor`), spec = recordSpecs[name];
  if (!container || !spec) return;
  container.innerHTML = (items || []).length ? items.map((item,index) => `<article class="record-card" data-record="${name}" data-index="${index}"><header><strong>${recordLabels[name]} ${String(index + 1).padStart(2,"0")}</strong><button type="button" class="record-remove" data-remove-record="${name}" data-record-index="${index}" aria-label="删除">×</button></header><div class="record-grid">${spec.map(field => recordField(field,item?.[field[0]])).join("")}</div></article>`).join("") : `<div class="record-empty">尚未识别到${recordLabels[name]}信息。可手动添加，或重新上传信息更完整的简历。</div>`;
}

function renderProfile() {
  if (!state.profile) return;
  const value = state.profile, basics = value.basics || {}, target = value.target || {}, form = $("#profile-form");
  const values = {
    full_name:basics.full_name, preferred_name:basics.preferred_name, email:basics.email, phone:basics.phone, wechat:basics.wechat,
    location:basics.location, role:target.role, linkedin:basics.linkedin, github:basics.github, portfolio:basics.portfolio || basics.website,
    summary:value.summary, self_evaluation:value.self_evaluation, skills:(value.skills || []).join("，"),
  };
  for (const [name, fieldValue] of Object.entries(values)) {
    const field = form.elements.namedItem(name); if (field) field.value = fieldValue || "";
  }
  for (const name of Object.keys(recordSpecs)) renderRecords(name, value[name] || []);
  $("#source-text").value = value.source_text || "";
  $("#profile-json").value = JSON.stringify(value, null, 2);
  const ready = Boolean(basics.full_name || value.source_text);
  $("#profile-badge").className = `badge ${ready ? "good" : "neutral"}`;
  $("#profile-badge").textContent = ready ? "可用于网页代填" : "等待导入";
}

function collectRecords(name) {
  const spec = recordSpecs[name] || [], container = $(`#${name}-editor`);
  return [...(container?.querySelectorAll(".record-card") || [])].map(card => {
    const item = {};
    for (const [key,_label,type] of spec) {
      const value = card.querySelector(`[data-field="${key}"]`)?.value?.trim() || "";
      item[key] = type === "lines" ? value.split(/\n+/).map(part => part.replace(/^[-•·]\s*/,"").trim()).filter(Boolean) : value;
    }
    if (["internships","experience"].includes(name)) item.current = false;
    return item;
  });
}

function mergeProfileForm() {
  const profile = state.profile, form = $("#profile-form"), get = name => form.elements.namedItem(name)?.value.trim() || "";
  profile.basics = {...profile.basics, full_name:get("full_name"), preferred_name:get("preferred_name"), email:get("email"), phone:get("phone"), wechat:get("wechat"), location:get("location"), linkedin:get("linkedin"), github:get("github"), portfolio:get("portfolio")};
  profile.target = {...profile.target, role:get("role")};
  profile.summary = get("summary"); profile.self_evaluation = get("self_evaluation");
  profile.skills = get("skills").split(/[,，、;；\n]/).map(value => value.trim()).filter(Boolean);
  for (const name of Object.keys(recordSpecs)) profile[name] = collectRecords(name);
  $("#profile-json").value = JSON.stringify(profile, null, 2);
  return profile;
}

function renderDashboard() {
  const data = state.dashboard || {counts:{},recent_jobs:[]}, counts = data.counts || {};
  $("#metric-total").textContent = counts.total || 0;
  $("#metric-active").textContent = counts.active || 0;
  $("#metric-interview").textContent = counts.interview || 0;
  $("#metric-offer").textContent = counts.offer || 0;
  const ready = state.health?.profile_ready;
  const hero = $("#hero-action");
  if (!ready) {
    $("#hero-title").textContent = "建立你的简历母版";
    $("#hero-copy").textContent = "导入现有简历，由 AI 整理为一份经过确认、可以反复使用的完整档案。";
    hero.textContent = "建立简历母版 →"; hero.dataset.viewTarget = "resume"; delete hero.dataset.openJob; delete hero.dataset.autofill;
  } else {
    $("#hero-title").textContent = "把重复填写，交给 AI";
    $("#hero-copy").textContent = counts.total
      ? `简历母版已就绪，${counts.total} 个目标岗位正在工作台中。简投会识别网页字段，确认后完成填写。`
      : "简历母版已就绪。进入任意公司网申页面，即可识别字段并生成可核对的填写预览。";
    hero.textContent = "启动智能代填 →"; delete hero.dataset.viewTarget; delete hero.dataset.openJob; hero.dataset.autofill = "";
  }
  const container = $("#recent-jobs"), jobs = data.recent_jobs || [];
  container.innerHTML = jobs.length ? jobs.map(job => {
    const [label, style] = statusMeta[job.application_status] || statusMeta.draft;
    return `<article class="recent-row" data-job-id="${escapeHtml(job.id)}"><div><span class="company-logo">${escapeHtml(initials(job.company))}</span><strong>${escapeHtml(job.title)}</strong><small>${escapeHtml(job.company || "未填写公司")}</small></div><span class="status-chip ${style}">${label}</span></article>`;
  }).join("") : '<div class="empty-inline">还没有目标岗位。添加岗位后，它们会出现在这里。</div>';
}

function renderJobs(query="") {
  const normalizedQuery = query.trim().toLowerCase();
  const jobs = state.jobs.filter(job => `${job.company} ${job.title}`.toLowerCase().includes(normalizedQuery));
  $("#job-list").innerHTML = jobs.length ? jobs.map(job => {
    const [label] = statusMeta[job.application_status] || statusMeta.draft;
    return `<article class="job-card ${state.selectedJob?.id === job.id ? "active" : ""}" data-job-id="${escapeHtml(job.id)}"><div class="job-card-top"><strong>${escapeHtml(job.title)}</strong></div><div class="company">${escapeHtml(job.company || "未填写公司")} · ${escapeHtml(jobSourceMeta[job.source] || "其他")}</div><footer><span>${label}</span><span>${dateText(job.updated_at)}</span></footer></article>`;
  }).join("") : '<div class="empty-inline">没有匹配的岗位。</div>';
}

function renderJobDetail() {
  const job = state.selectedJob, container = $("#job-detail");
  if (!job) { container.innerHTML = '<div class="empty-state"><span>◎</span><h3>选择一个岗位</h3><p>查看岗位原文，以及简历中能够被证明的对应信息。</p></div>'; return; }
  const analysis = job.analysis || {}, hasAnalysis = Object.keys(analysis).length > 0;
  const matched = Array.isArray(analysis.matched_evidence) ? analysis.matched_evidence : [];
  const jobUrl = safeExternalUrl(job.url);
  const options = Object.entries(statusMeta).map(([value,[label]]) => `<option value="${value}" ${job.application_status === value ? "selected" : ""}>${label}</option>`).join("");
  const analysisHtml = hasAnalysis ? `<section class="evidence-panel"><div class="evidence-heading"><span class="micro">VERIFIED MATCHES</span><h3>符合岗位描述的已有简历信息</h3><p>只展示能在你的在线简历中找到原文证据的内容，不推测、不补造。</p></div>${matched.length ? matched.map(value => `<article class="evidence-row"><div class="evidence-requirement"><span>岗位要求</span><strong>${escapeHtml(value.requirement)}</strong></div><div class="evidence-arrow">→</div><div class="evidence-fact"><span>${escapeHtml(value.source || "在线简历")}</span><p>${escapeHtml(value.evidence)}</p></div></article>`).join("") : '<div class="evidence-empty">当前简历中暂未找到可被明确证明的匹配项。重新分析后仍为空时，系统不会用猜测补齐。</div>'}</section>` : `<section class="evidence-panel"><div class="evidence-heading"><span class="micro">VERIFIED MATCHES</span><h3>找出简历中符合岗位描述的内容</h3><p>AI 只会引用你已有的真实简历信息。</p></div><div class="evidence-empty">点击“分析岗位”，生成可核对的岗位要求与简历事实对应项。</div></section>`;
  const originalHtml = `<section class="detail-section job-original"><div class="original-heading"><div><span class="micro">ORIGINAL DESCRIPTION</span><h4>岗位原文</h4></div>${jobUrl ? `<a id="open-job-url" class="text-button job-source-link" href="${escapeHtml(jobUrl)}" rel="noopener noreferrer">查看来源 ↗</a>` : ""}</div><div class="jd-preview">${escapeHtml(job.description || "未保存岗位原文")}</div></section>`;
  container.innerHTML = `<header class="detail-header"><div><span class="micro">${escapeHtml([job.company || "TARGET JOB", jobSourceMeta[job.source] || "其他"].join(" · "))}</span><h2>${escapeHtml(job.title)}</h2><div class="detail-meta">${escapeHtml(job.location || "地点待定")}</div></div><div class="detail-actions"><button id="delete-job" class="button danger small" title="删除这个目标岗位">删除岗位</button>${jobUrl ? `<a id="open-job-url-top" class="button ghost small job-link" href="${escapeHtml(jobUrl)}" rel="noopener noreferrer">打开岗位页面 ↗</a>` : ""}<select id="application-status" class="status-select">${options}</select><button id="analyze-job" class="button primary small">${hasAnalysis ? "重新分析" : "分析岗位"}</button></div></header>${analysisHtml}${originalHtml}`;
  $("#analyze-job").addEventListener("click", analyzeSelectedJob);
  $("#delete-job").addEventListener("click", deleteSelectedJob);
  $("#application-status").addEventListener("change", event => saveApplicationStatus(event.target.value));
  if (!LOCAL_WEB) {
    [$("#open-job-url"), $("#open-job-url-top")].filter(Boolean).forEach(link => link.addEventListener("click", event => {
      event.preventDefault();
      openJobUrl(jobUrl);
    }));
  }
}

function renderApplications() {
  const columns = [["draft","待完善"],["ready","待填写"],["submitted","已投递"],["interview","面试"],["offer","Offer"],["rejected","未通过"]];
  $("#kanban").innerHTML = columns.map(([status,label]) => {
    const jobs = state.jobs.filter(job => (job.application_status || "draft") === status);
    return `<section class="kanban-column ${status}"><header class="kanban-heading"><strong>${label}</strong><span>${jobs.length}</span></header>${jobs.map(job => `<article class="kanban-card" data-job-id="${escapeHtml(job.id)}"><strong>${escapeHtml(job.title)}</strong><small>${escapeHtml(job.company || "未填写公司")}</small><footer><span>${dateText(job.updated_at)}</span></footer></article>`).join("")}</section>`;
  }).join("");
}

async function refreshData(selectId=null) {
  const [health, profile, dashboard, jobs] = await Promise.all([api("/api/health"), api("/api/profile"), api("/api/dashboard"), api("/api/jobs")]);
  state.health = health; state.profile = profile.profile; state.dashboard = dashboard; state.jobs = jobs.jobs;
  if (selectId) state.selectedJob = (await api(`/api/jobs?id=${encodeURIComponent(selectId)}`)).job;
  else if (state.selectedJob) {
    const exists = state.jobs.some(job => job.id === state.selectedJob.id);
    state.selectedJob = exists ? (await api(`/api/jobs?id=${encodeURIComponent(state.selectedJob.id)}`)).job : null;
  }
  renderHealth(); renderProfile(); renderDashboard(); renderJobs($("#job-search")?.value || ""); renderJobDetail(); renderApplications();
}

async function selectJob(jobId) {
  try {
    state.selectedJob = (await api(`/api/jobs?id=${encodeURIComponent(jobId)}`)).job;
    showView("jobs"); renderJobs($("#job-search").value); renderJobDetail();
  } catch (error) { toast(error.message, true); }
}

async function analyzeSelectedJob() {
  if (!state.selectedJob) return;
  if (!state.health?.profile_ready) { toast("请先导入并确认 AI 在线简历", true); showView("resume"); return; }
  const button = $("#analyze-job");
  button.disabled = true;
  button.classList.add("loading");
  button.setAttribute("aria-busy", "true");
  button.textContent = state.health.llm_enabled ? "DeepSeek 分析中…" : "本地分析中…";
  toast(state.health.llm_enabled ? "DeepSeek 正在核对岗位要求与简历原文" : "正在本地核对岗位要求与简历原文");
  try {
    const result = await api("/api/jobs/analyze", {method:"POST", body:JSON.stringify({job_id:state.selectedJob.id})});
    state.selectedJob = result.job; await refreshData(result.job.id);
    toast(result.warning || `分析完成 · ${result.mode === "deepseek" ? "DeepSeek" : "本地模式"}`);
  } catch (error) {
    toast(`分析失败：${error.message}`, true);
  } finally {
    const current = $("#analyze-job");
    if (current) {
      current.disabled = false;
      current.classList.remove("loading");
      current.removeAttribute("aria-busy");
      current.textContent = state.selectedJob?.analysis && Object.keys(state.selectedJob.analysis).length ? "重新分析" : "分析岗位";
    }
  }
}

async function saveApplicationStatus(status) {
  try {
    const result = await api("/api/applications/save", {method:"POST", body:JSON.stringify({job_id:state.selectedJob.id,status,notes:state.selectedJob.application_notes || ""})});
    state.selectedJob = result.job; await refreshData(result.job.id); toast("投递状态已更新");
  } catch (error) { toast(error.message, true); }
}

async function deleteSelectedJob() {
  const job = state.selectedJob;
  if (!job) return;
  const label = [job.company, job.title].filter(Boolean).join(" · ");
  const button = $("#delete-job");
  if (button.dataset.confirmDelete !== job.id) {
    button.dataset.confirmDelete = job.id;
    button.textContent = "再次点击确认";
    button.classList.add("confirming");
    toast("再次点击删除按钮即可确认");
    window.setTimeout(() => {
      const current = $("#delete-job");
      if (current?.dataset.confirmDelete === job.id) {
        delete current.dataset.confirmDelete;
        current.textContent = "删除岗位";
        current.classList.remove("confirming");
      }
    }, 4500);
    return;
  }
  button.disabled = true; button.textContent = "删除中……";
  try {
    await api("/api/jobs/delete", {method:"POST", body:JSON.stringify({job_id:job.id})});
    state.selectedJob = null;
    await refreshData();
    toast(`已删除目标岗位：${label}`);
  } catch (error) {
    toast(error.message, true);
    button.disabled = false;
    button.textContent = "删除岗位";
    button.classList.remove("confirming");
  }
}

async function openJobUrl(url) {
  if (!url) { toast("这个岗位没有有效链接", true); return; }
  try {
    await api("/api/open-url", {method:"POST", body:JSON.stringify({url})});
    toast("已在系统浏览器打开岗位页面");
  } catch (error) { toast(error.message, true); }
}

async function importResumeText(text) {
  const button = $("#import-text"); button.disabled = true; formMessage("#import-message","正在建立事实档案……");
  try {
    const result = await api("/api/profile/import", {method:"POST",body:JSON.stringify({text})});
    state.profile = result.profile; await refreshData();
    formMessage("#import-message", result.warning || "解析完成，请核对在线简历。", result.warning ? "" : "success"); toast("AI 在线简历已建立");
  } catch (error) { formMessage("#import-message",error.message,"error"); }
  finally { button.disabled = false; }
}

async function importResumeFile(file) {
  if (!file) return;
  if (file.size > 10*1024*1024) { formMessage("#import-message","文件不能超过 10 MB","error"); return; }
  formMessage("#import-message",`正在读取 ${file.name}……`);
  try {
    const encoded = await new Promise((resolve,reject) => {const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=reject;reader.readAsDataURL(file);});
    const result = await api("/api/profile/import-file", {method:"POST",body:JSON.stringify({filename:file.name,content:encoded})});
    state.profile=result.profile;await refreshData();formMessage("#import-message",result.warning || "文件解析完成，请核对事实。",result.warning ? "" : "success");toast("简历文件已解析");
  } catch (error) { formMessage("#import-message",error.message,"error"); }
}

async function saveProfile() {
  formMessage("#save-message","正在保存……");
  try { const result=await api("/api/profile",{method:"POST",body:JSON.stringify({profile:mergeProfileForm()})});state.profile=result.profile;await refreshData();formMessage("#save-message","事实档案已保存","success");toast("档案已保存"); }
  catch(error){formMessage("#save-message",error.message,"error");}
}

function closeImproveModal() {
  const modal = $("#improve-modal");
  modal.close ? modal.close() : modal.removeAttribute("open");
}

function renderImprovementProposal(result) {
  state.improvementProposal = result;
  const improvements = result.improvements || [];
  const questions = result.missing_questions || [];
  $("#improve-count").textContent = `${improvements.length} 项 AI 完善建议`;
  $("#improve-list").innerHTML = improvements.length
    ? improvements.map(value => `<li>${escapeHtml(value)}</li>`).join("")
    : "<li>AI 未发现需要改写的内容，当前信息已经比较完整。</li>";
  $("#question-list").innerHTML = questions.length
    ? questions.map(value => `<li>${escapeHtml(value)}</li>`).join("")
    : "<li>没有必须补充的问题。</li>";
  $("#improve-warnings").innerHTML = (result.warnings || []).map(value => `<p class="improve-warning">${escapeHtml(value)}</p>`).join("");
  const modal = $("#improve-modal");
  modal.showModal ? modal.showModal() : modal.setAttribute("open", "");
}

async function improveProfile() {
  if (!state.health?.profile_ready) { toast("请先导入一份现有简历", true); return; }
  if (!state.health?.llm_enabled) { toast("请先在设置中配置 DeepSeek API Key", true); showView("settings"); return; }
  const buttons = [$("#improve-profile"), $("#improve-profile-banner")];
  buttons.forEach(button => { button.disabled = true; button.dataset.previousText = button.textContent; button.textContent = "AI 完善中……"; });
  toast("DeepSeek 正在生成待确认的简历完善建议");
  try {
    const result = await api("/api/profile/improve", {method:"POST", body:JSON.stringify({profile:mergeProfileForm()})});
    renderImprovementProposal(result);
    toast("AI 建议稿已生成，确认后才会保存");
  } catch (error) { toast(error.message, true); }
  finally { buttons.forEach(button => { button.disabled = false; button.textContent = button.dataset.previousText; }); }
}

async function acceptImprovement() {
  if (!state.improvementProposal?.profile) return;
  const button = $("#accept-improvement"); button.disabled = true; button.textContent = "正在保存……";
  try {
    const result = await api("/api/profile", {method:"POST", body:JSON.stringify({profile:state.improvementProposal.profile})});
    state.profile = result.profile;
    state.improvementProposal = null;
    closeImproveModal();
    await refreshData();
    formMessage("#save-message", "AI 完善内容已采纳并保存", "success");
    toast("AI 在线简历已更新");
  } catch (error) { toast(error.message, true); }
  finally { button.disabled = false; button.textContent = "采纳并保存在线简历"; }
}

async function saveDeepSeekKey() {
  const input = $("#deepseek-api-key"), button = $("#save-deepseek-key");
  if (!state.health?.keychain_supported) { toast("当前环境不支持系统钥匙串，请使用 config.env", true); return; }
  button.disabled = true;
  const previousText = button.textContent;
  button.textContent = input.value.trim() ? "正在验证……" : "正在移除……";
  try {
    const result = await api("/api/settings/deepseek", {method:"POST",body:JSON.stringify({api_key:input.value})});
    input.value = "";
    await refreshData();
    toast(result.saved ? "验证通过，DeepSeek Key 已安全保存" : "已移除 Key，切换为本地模式");
  } catch (error) { toast(error.message, true); }
  finally { button.disabled = false; button.textContent = previousText; }
}

function openJobModal() { const modal=$("#job-modal"); $("#job-form").reset(); formMessage("#job-form-message",""); modal.showModal ? modal.showModal() : modal.setAttribute("open",""); }
function closeJobModal() { const modal=$("#job-modal"); modal.close ? modal.close() : modal.removeAttribute("open"); }

async function createJob(event) {
  event.preventDefault(); const form=event.currentTarget, submit=form.querySelector('[type="submit"]'); submit.disabled=true;formMessage("#job-form-message","正在保存岗位……");
  try {
    const payload=Object.fromEntries(new FormData(form).entries());
    const result=await api("/api/jobs/create",{method:"POST",body:JSON.stringify(payload)});closeJobModal();await refreshData(result.job.id);showView("jobs");toast("岗位已加入工作台");
  } catch(error){formMessage("#job-form-message",error.message,"error");}
  finally{submit.disabled=false;}
}

document.addEventListener("click", event => {
  const addRecord=event.target.closest("[data-add-record]");
  if(addRecord){mergeProfileForm();const name=addRecord.dataset.addRecord;state.profile[name]=Array.isArray(state.profile[name])?state.profile[name]:[];state.profile[name].push({});renderRecords(name,state.profile[name]);}
  const removeRecord=event.target.closest("[data-remove-record]");
  if(removeRecord){mergeProfileForm();const name=removeRecord.dataset.removeRecord,index=Number(removeRecord.dataset.recordIndex);state.profile[name]=(state.profile[name]||[]).filter((_item,itemIndex)=>itemIndex!==index);renderRecords(name,state.profile[name]);}
  const nav=event.target.closest("[data-view]"); if(nav) showView(nav.dataset.view);
  const target=event.target.closest("[data-view-target]"); if(target) showView(target.dataset.viewTarget);
  if(event.target.closest("[data-autofill]")) window.open(`${API_BASE || window.location.origin}/demo.html`,"_blank");
  if(event.target.closest("[data-open-job]")) openJobModal();
  if(event.target.closest("[data-close-job]")) closeJobModal();
  if(event.target.closest("[data-close-improve]")) closeImproveModal();
  const job=event.target.closest("[data-job-id]"); if(job) selectJob(job.dataset.jobId);
});

$("#job-search").addEventListener("input",event=>renderJobs(event.target.value));
$("#job-form").addEventListener("submit",createJob);
$("#import-text").addEventListener("click",()=>importResumeText($("#resume-text").value));
$("#resume-file").addEventListener("change",event=>importResumeFile(event.target.files[0]));
$("#save-profile").addEventListener("click",saveProfile);
$("#improve-profile").addEventListener("click",improveProfile);
$("#improve-profile-banner").addEventListener("click",improveProfile);
$("#accept-improvement").addEventListener("click",acceptImprovement);
$("#save-deepseek-key").addEventListener("click",saveDeepSeekKey);
$("#apply-json").addEventListener("click",()=>{try{state.profile=JSON.parse($("#profile-json").value);renderProfile();toast("JSON 已应用，点击保存后生效");}catch(error){formMessage("#save-message",`JSON 格式错误：${error.message}`,"error");}});
const dropZone=$("#drop-zone");
for(const name of ["dragenter","dragover"])dropZone.addEventListener(name,event=>{event.preventDefault();dropZone.classList.add("dragging")});
for(const name of ["dragleave","drop"])dropZone.addEventListener(name,event=>{event.preventDefault();dropZone.classList.remove("dragging")});
dropZone.addEventListener("drop",event=>importResumeFile(event.dataTransfer.files[0]));

$$('[href="/demo.html"]').forEach(link => link.href = `${API_BASE || window.location.origin}/demo.html`);

async function startApp(attempt=0) {
  try { await refreshData(); }
  catch (error) {
    if (attempt < 60) { window.setTimeout(() => startApp(attempt + 1), 250); return; }
    state.health=null;renderHealth();toast(`核心服务连接失败：${error.message}`,true);
  }
}
startApp();

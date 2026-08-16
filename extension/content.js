(() => {
  if (window.__resumeFormAssistantInstalled) return;
  window.__resumeFormAssistantInstalled = true;

  const attribute = "data-resume-assistant-id";
  let sequence = 0;

  const visible = (element) => {
    const style = window.getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    return style.display !== "none" && style.visibility !== "hidden" && Number(style.opacity) !== 0 && rect.width > 0 && rect.height > 0;
  };

  const compact = (value, limit = 300) => String(value || "").replace(/\s+/g, " ").trim().slice(0, limit);

  function labelFor(element) {
    const direct = element.getAttribute("aria-label") || element.getAttribute("data-label") || element.getAttribute("title");
    if (direct) return compact(direct);
    if (element.labels?.length) {
      const text = [...element.labels].map(label => label.innerText || label.textContent).join(" ");
      if (text.trim()) return compact(text);
    }
    const id = element.id;
    if (id) {
      try {
        const explicit = document.querySelector(`label[for="${CSS.escape(id)}"]`);
        if (explicit) return compact(explicit.innerText || explicit.textContent);
      } catch (_) {}
    }
    const labelledBy = element.getAttribute("aria-labelledby");
    if (labelledBy) {
      const text = labelledBy.split(/\s+/).map(value => document.getElementById(value)?.textContent || "").join(" ");
      if (text.trim()) return compact(text);
    }
    const wrapper = element.closest("label");
    if (wrapper) {
      const clone = wrapper.cloneNode(true);
      clone.querySelectorAll("input,select,textarea,button,[contenteditable=true],[role=textbox]").forEach(node => node.remove());
      if (clone.textContent.trim()) return compact(clone.textContent);
    }
    const previous = element.previousElementSibling;
    if (previous && /^(LABEL|SPAN|DIV|P|H[1-6])$/.test(previous.tagName)) {
      const text = compact(previous.innerText || previous.textContent);
      if (text && text.length < 120) return text;
    }
    return compact(element.getAttribute("placeholder") || element.getAttribute("name") || element.id || "未命名字段");
  }

  function contextFor(element) {
    const fieldset = element.closest("fieldset");
    if (fieldset) {
      const legend = fieldset.querySelector("legend");
      if (legend) return compact(legend.innerText || legend.textContent, 180);
    }
    const container = element.closest('[role="group"], .form-group, .field, .form-item, .ant-form-item, [data-automation-id*="formField"], [data-testid*="field"]');
    if (container) return compact(container.innerText || container.textContent, 360);
    const parent = element.parentElement;
    return parent ? compact(parent.innerText || parent.textContent, 220) : "";
  }

  function sectionFor(element) {
    let node = element.parentElement;
    for (let depth = 0; node && depth < 6; depth += 1, node = node.parentElement) {
      const heading = node.querySelector(":scope > h1, :scope > h2, :scope > h3, :scope > h4, :scope > legend, :scope > [role=heading]");
      if (heading && !heading.contains(element)) {
        const text = compact(heading.innerText || heading.textContent, 120);
        if (text) return text;
      }
    }
    let previous = element.closest("div,section,li")?.previousElementSibling;
    while (previous) {
      if (/^H[1-6]$/.test(previous.tagName)) return compact(previous.innerText || previous.textContent, 120);
      previous = previous.previousElementSibling;
    }
    return "";
  }

  function ensureId(elements) {
    const existing = elements[0]?.getAttribute(attribute);
    const id = existing || `rfa-${Date.now().toString(36)}-${++sequence}`;
    elements.forEach(element => element.setAttribute(attribute, id));
    return id;
  }

  function optionLabel(element) {
    return labelFor(element) || compact(element.value);
  }

  function scanFields() {
    const nodes = [...document.querySelectorAll('input, textarea, select, [contenteditable="true"], [role="textbox"]')]
      .filter((element, index, values) => visible(element) && !element.disabled && values.indexOf(element) === index);
    const fields = [];
    const grouped = new Set();
    const repeatCounts = new Map();

    const addField = field => {
      const signature = [field.section, field.label, field.name, field.type].join("|").toLowerCase().replace(/\s+/g, " ");
      field.repeat_index = repeatCounts.get(signature) || 0;
      repeatCounts.set(signature, field.repeat_index + 1);
      fields.push(field);
    };

    for (const element of nodes) {
      const tag = element.tagName.toLowerCase();
      const editable = !(element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement || element instanceof HTMLSelectElement);
      const type = editable ? "contenteditable" : tag === "input" ? (element.type || "text").toLowerCase() : tag;
      if (["hidden", "password", "submit", "button", "reset", "image"].includes(type)) continue;

      if ((type === "radio" || type === "checkbox") && element.name) {
        const groupKey = `${type}:${element.name}`;
        if (grouped.has(groupKey)) continue;
        grouped.add(groupKey);
        const selector = `input[type="${type}"][name="${CSS.escape(element.name)}"]`;
        const members = [...document.querySelectorAll(selector)].filter(item => visible(item) && !item.disabled);
        const fieldId = ensureId(members);
        addField({
          field_id: fieldId,
          label: contextFor(element) || labelFor(element),
          name: element.name,
          id: element.id || "",
          type,
          placeholder: "",
          autocomplete: element.autocomplete || "",
          inputmode: element.inputMode || "",
          aria_description: element.getAttribute("aria-description") || "",
          section: sectionFor(element),
          required: Boolean(element.required || element.getAttribute("aria-required") === "true"),
          current: members.filter(item => item.checked).map(item => item.value).join(", "),
          options: members.map(item => ({value: item.value, text: optionLabel(item)})),
          context: contextFor(element),
        });
        continue;
      }

      const fieldId = ensureId([element]);
      addField({
        field_id: fieldId,
        label: labelFor(element),
        name: element.name || "",
        id: element.id || "",
        type,
        placeholder: element.getAttribute("placeholder") || "",
        autocomplete: element.getAttribute("autocomplete") || "",
        inputmode: element.inputMode || "",
        aria_description: element.getAttribute("aria-description") || "",
        section: sectionFor(element),
        required: Boolean(element.required || element.getAttribute("aria-required") === "true"),
        current: type === "file" ? "" : type === "contenteditable" ? compact(element.innerText || element.textContent, 10000) : String(element.value || ""),
        options: tag === "select" ? [...element.options].map(option => ({value: option.value, text: compact(option.textContent)})) : [],
        context: contextFor(element),
      });
    }
    return fields;
  }

  function pageContext() {
    const main = document.querySelector("main, [role=main], article, #main, .main") || document.body;
    return {
      title: document.title,
      url: location.href,
      text: compact(main.innerText || document.body.innerText, 50000),
    };
  }

  function dispatch(element) {
    element.dispatchEvent(new Event("input", {bubbles: true, composed: true}));
    element.dispatchEvent(new Event("change", {bubbles: true, composed: true}));
    element.dispatchEvent(new Event("blur", {bubbles: true, composed: true}));
  }

  function setNativeValue(element, value) {
    const prototype = element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(prototype, "value")?.set;
    if (setter) setter.call(element, value);
    else element.value = value;
    dispatch(element);
  }

  function setEditableValue(element, value) {
    element.focus();
    element.textContent = String(value ?? "");
    try {
      element.dispatchEvent(new InputEvent("input", {bubbles: true, composed: true, inputType: "insertText", data: String(value ?? "")}));
    } catch (_) {
      element.dispatchEvent(new Event("input", {bubbles: true, composed: true}));
    }
    element.dispatchEvent(new Event("change", {bubbles: true, composed: true}));
    element.dispatchEvent(new Event("blur", {bubbles: true, composed: true}));
  }

  const normalized = value => String(value || "").toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]+/g, "");

  function matchOption(elements, value) {
    const desired = normalized(value);
    return elements.find(element => normalized(element.value) === desired || normalized(optionLabel(element)) === desired)
      || elements.find(element => normalized(optionLabel(element)).includes(desired) || desired.includes(normalized(optionLabel(element))));
  }

  function fillOne(item) {
    const selector = `[${attribute}="${CSS.escape(item.field_id)}"]`;
    const elements = [...document.querySelectorAll(selector)];
    if (!elements.length) return {field_id: item.field_id, ok: false, error: "页面字段已变化，请重新扫描"};
    const element = elements[0];
    const type = element.isContentEditable || (!(element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement || element instanceof HTMLSelectElement) && element.getAttribute("role") === "textbox")
      ? "contenteditable"
      : (element.type || element.tagName).toLowerCase();
    if (type === "file") return {field_id: item.field_id, ok: false, error: "浏览器禁止扩展替你选择本地文件"};

    try {
      if (type === "radio") {
        const target = matchOption(elements, item.value);
        if (!target) throw new Error("找不到匹配的单选项");
        target.click();
        dispatch(target);
      } else if (type === "checkbox") {
        const truthy = ["true", "yes", "1", "是", "同意"].includes(normalized(item.value));
        const target = elements.length > 1 ? (matchOption(elements, item.value) || elements[0]) : elements[0];
        const desired = elements.length > 1 ? true : truthy;
        if (target.checked !== desired) target.click();
        dispatch(target);
      } else if (element instanceof HTMLSelectElement) {
        const desired = normalized(item.value);
        const option = [...element.options].find(value => normalized(value.value) === desired || normalized(value.textContent) === desired)
          || [...element.options].find(value => normalized(value.textContent).includes(desired) || desired.includes(normalized(value.textContent)));
        if (!option) throw new Error("找不到匹配的下拉选项");
        element.value = option.value;
        dispatch(element);
      } else if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) {
        setNativeValue(element, item.value);
      } else if (type === "contenteditable") {
        setEditableValue(element, item.value);
      } else {
        throw new Error("暂不支持这种控件");
      }
      elements.forEach(value => {
        value.style.outline = "2px solid #111";
        value.style.outlineOffset = "2px";
        window.setTimeout(() => { value.style.outline = ""; value.style.outlineOffset = ""; }, 1800);
      });
      return {field_id: item.field_id, ok: true};
    } catch (error) {
      return {field_id: item.field_id, ok: false, error: error.message};
    }
  }

  chrome.runtime.onMessage.addListener((request, _sender, sendResponse) => {
    if (request?.type === "RESUME_ASSISTANT_SCAN") {
      sendResponse({ok: true, fields: scanFields(), page: pageContext()});
      return;
    }
    if (request?.type === "RESUME_ASSISTANT_FILL") {
      const results = (request.items || []).map(fillOne);
      sendResponse({ok: true, results});
    }
  });
})();

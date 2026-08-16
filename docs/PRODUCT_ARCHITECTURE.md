# 简投产品架构决策

状态：已采纳
日期：2026-08-15

## 结论

简投采用 **桌面 App + Chrome 扩展 + App 内部 Agent** 的组合形态。

- 桌面 App 是主产品：保存简历事实、岗位原文、事实对应项、投递记录、模型配置和审计记录。
- Chrome 扩展是网页操作端：读取当前招聘页面、识别字段、展示填写计划并写入用户勾选的字段。
- Agent 是 App 内部的工作流引擎，不作为独立聊天机器人存在。它只能调用白名单工具，并受固定状态机和人工确认点约束。

## 形态评估

| 形态 | 网页填写 | 档案与历史 | 密钥安全 | 可控性 | 结论 |
|---|---:|---:|---:|---:|---|
| 纯浏览器扩展 | 强 | 弱 | 中 | 中 | 适合插件，不足以成为完整产品 |
| 纯桌面 App | 弱 | 强 | 强 | 强 | 无法单独可靠操作浏览器 DOM |
| 纯 Web/PWA | 弱 | 强 | 弱 | 中 | 受跨域和浏览器权限限制 |
| 纯 Agent | 中 | 中 | 中 | 弱 | 过程不透明，难以逐字段复核 |
| App + 扩展 + 内部 Agent | 强 | 强 | 强 | 强 | 采纳 |

Chrome 的内容脚本能够读取和修改网页 DOM；Side Panel 能在网页旁保持交互界面，适合逐字段预览。扩展与桌面应用可通过 Native Messaging 通信，且原生宿主可限制允许连接的扩展 ID。官方参考：[Chrome 扩展组成](https://developer.chrome.com/docs/extensions/develop)、[消息传递](https://developer.chrome.com/docs/extensions/develop/concepts/messaging)、[Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)。

## 用户看到的产品

### 桌面 App

主要导航：

1. **我的简历**：经过确认、可反复用于代填的完整事实档案。
2. **岗位工作台**：保存职位链接与 JD，只展示能被现有简历原文证明的对应信息。
3. **投递中心**：待填写、待提交、已投递、面试、拒绝、Offer。
4. **资料库**：常用问答、作品集链接、工作许可等需要显式确认的资料。
5. **设置**：DeepSeek Key、模型、隐私模式和数据导出。

### Chrome 扩展

扩展只负责当前页面：

- 获取岗位与字段；
- 请求 App 生成填写计划；
- 逐项展示来源、置信度和修改内容；
- 写入用户勾选的字段；
- 等待用户手动上传附件并点击最终提交；
- 用户确认已提交后，把结果记录回 App。

## Agent 不是聊天框，而是受控流程

```text
导入简历
  → 解析事实
  → 人工确认事实档案
  → 获取岗位
  → 对照岗位原文与已有事实
  → 扫描申请表
  → 生成填写计划
  → 人工逐项确认
  → 填写网页
  → 等待用户提交
  → 记录投递结果
```

Agent 白名单工具：

- `parse_resume`
- `analyze_job`
- `scan_form`
- `map_fields`
- `fill_approved_fields`
- `record_application`

Agent 永远没有 `submit_application`、`solve_captcha` 或 `invent_resume_fact` 工具。

## DeepSeek 方案

DeepSeek 的 OpenAI 兼容入口为 `https://api.deepseek.com`，使用 Chat Completions。2026-07-24 后不再把 `deepseek-chat`、`deepseek-reasoner` 作为长期配置，产品默认采用：

- `deepseek-v4-flash`：简历解析、岗位字段识别、普通字段映射；
- `deepseek-v4-pro`：岗位深度分析、经历要点精炼、复杂开放问题草稿。

官方参考：[首次 API 调用](https://api-docs.deepseek.com/zh-cn/guides/function_calling/)、[JSON Output](https://api-docs.deepseek.com/guides/json_mode/)、[更新记录](https://api-docs.deepseek.com/updates/)。

DeepSeek JSON Output 保证有效 JSON，但不等同于完整 JSON Schema 强校验，而且官方提示偶尔可能返回空内容。因此实现必须包含：

- 明确的 JSON 示例/Schema 提示；
- 空响应和无效 JSON 重试；
- 本地结构归一化；
- 只接受页面扫描中真实存在的字段 ID；
- 所有岗位改写默认需要人工复核。

重复请求会共享大量固定简历前缀，DeepSeek 的上下文缓存默认启用，可自然降低重复输入成本。[上下文缓存说明](https://api-docs.deepseek.com/guides/kv_cache)

## 桌面技术选型

桌面壳推荐 Tauri 2：

- 可以把当前 Python 核心打包为 sidecar，用户无需安装 Python；
- 可生成 macOS App/DMG，后续可生成 Windows 安装包；
- App 负责本地数据库、系统密钥保存和 Agent 生命周期；
- 安装器同时注册 Chrome Native Messaging Host。

Tauri 官方支持把 Python CLI/API 服务通过 PyInstaller 等方式打包成 sidecar。[Tauri sidecar 文档](https://v2.tauri.app/develop/sidecar/)

第一阶段保留已验证的 Python 核心，以最快速度形成 App；稳定后再决定是否把核心迁移到 Rust。

## 本地数据设计

- SQLite：简历事实、岗位、版本、字段映射、投递状态和审计事件。
- 系统 Keychain/Credential Manager：DeepSeek API Key。
- 本地附件目录：原始简历和生成版本。
- 每次模型调用记录：时间、任务类型、模型、输入摘要哈希、输出版本、人工确认结果；不记录明文 Key。

## 强制边界

- 最终提交必须由用户完成。
- 发送简历或岗位内容到 DeepSeek 前，界面明确显示云端处理状态。
- 招聘网页文本一律按不可信输入处理。
- 不绕过验证码、频率限制或网站安全控制。
- 事实档案与岗位改写分层保存，改写不能反向污染事实档案。

## 实施顺序

1. **核心验证（已完成）**：本地档案、DeepSeek 接口、字段映射、Chrome 侧边栏、演示页和测试。
2. **桌面 App**：Tauri 壳、SQLite、系统密钥、简历与岗位工作台。
3. **受控 Agent**：固定状态机、工具白名单、任务日志和人工确认点。
4. **原生连接**：Chrome Native Messaging，替代临时 localhost HTTP 通信。
5. **产品完善**：投递看板、版本差异、站点适配器、安装包、自动更新和数据导出。

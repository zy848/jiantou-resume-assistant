# 简投：本地简历投递助手

这是“简投”v0.7.2：一个 **AI 公司网申代填助手（macOS App + Chrome 扩展）**。它先把现有简历整理为可复用的 AI 在线简历，再识别不同公司网站上的字段，生成可复核预览并把内容实际写入网页。详见 [产品架构决策](docs/PRODUCT_ARCHITECTURE.md)。

它**不会自动点击最终提交**，也不会处理验证码、密码或替你选择本地简历文件。

## 已完成的能力

- 导入 HTML、PDF、DOCX、TXT、Markdown，或直接粘贴简历文本与 HTML 源码；HTML 会安全转换为可解析的标题、段落、列表、表格和链接文本。
- DeepSeek 可从上传原文中补抓遗漏字段并优化简介、项目和经历表达；先生成建议稿，用户采纳后才保存。
- 完整核对姓名、邮箱、电话、微信、教育、实习、项目、比赛、技能和自我评价；旧版档案自动迁移。
- 上传原文完整保留，无法可靠归类的段落进入“未归类信息”，不静默丢弃。
- 桌面工作台管理岗位、简历事实对应项、岗位原文和投递看板；不展示抽象匹配分。
- 岗位详情同时展示岗位原文，以及能被现有简历原文证明、且符合岗位描述的信息；不展示泛化“优势”。
- “分析岗位”直接显示处理进度；使用 DeepSeek Flash 非思考模式提取证据，失败或超时会恢复按钮并自动回退本地分析。
- DeepSeek Key 保存前会通过模型列表接口验证；鉴权失败后明确显示“Key 无效”，不再把已失效 Key 误报为已连接，也不会在提示中暴露接口原始响应。
- 岗位来源可选 BOSS直聘、猎聘、智联招聘或其他；HTTP(S) 岗位链接可从详情页直接打开。
- App、工作台和 Chrome 扩展统一使用简笔黑白小猫图标。
- 目标岗位支持添加与删除；连续点击两次确认后，会级联清理对应分析和投递记录。
- 有 API Key 时，使用 DeepSeek 把简历解析成固定 JSON 结构。
- 读取当前申请页面的岗位文字和可填写字段。
- 公司网申代填默认使用通用在线简历，不要求创建或关联岗位。
- 扩展可选关联目标岗位，用于记录投递状态；填写内容仍来自已确认的通用在线简历。
- 没有 API Key 或模型失败时，自动退回本地基础映射。
- 支持文本框、多行文本、下拉框、单选框和复选框。
- 综合字段类型、autocomplete、标签、name、id、placeholder、分区上下文和重复序号判断电话、邮箱及多段经历。
- 内置中英文同义词与语义分区，例如“培养单位→院校”“科研产出→研究成果”“能力标签→技能”“荣誉奖项→比赛/获奖经历”。
- 填写前逐项预览，可修改、取消或全部取消。
- 选择桌面工作台中的目标岗位后，扩展会自动关联填写结果和投递状态。
- 档案和 API Key 都不存进浏览器扩展；macOS App 把 Key 保存到系统钥匙串。
- 自带本地模拟招聘页面，便于安全测试。

## 工作方式

```text
现有简历 → AI 解析/完善 → 你确认的通用在线简历
                                      ↓
公司网申页 → Chrome 扩展识别 → AI/本地语义映射 → 逐项预览 → 写入网页
                                                                  ↓
                                                           你检查并手动提交
```

当配置 DeepSeek 时，结构化简历、必要的原文片段、页面字段和截取的岗位页面文字会发送给 DeepSeek API。未配置 API Key 时，这些数据不会离开电脑。

## 推荐安装（macOS Apple Silicon）

1. 打开发布的 `.dmg`，把“简投”拖到 Applications。
2. 当前安装包使用 ad-hoc 签名但尚未 Apple 公证。若系统拦截首次启动，请在“系统设置 → 隐私与安全”中选择“仍要打开”，或在 Finder 中按住 Control 点击 App 后选择“打开”。
3. 在 App 的“设置”中填写 DeepSeek API Key；App 会先验证 Key，通过后才写入 macOS 钥匙串，保存后不会再次显示。
4. 按下方步骤加载 Chrome 扩展。

当前安装包只支持 Apple Silicon（M1/M2/M3/M4/M5 系列）。

## 从源码启动（macOS）

### 1. 启动本地服务

双击 `start.command`。第一次启动会创建虚拟环境并安装 PDF 解析依赖。

也可以直接运行；这种方式不需要安装任何依赖，但不能读取 PDF：

```bash
cd /path/to/resume-form-assistant
python3 server.py
```

浏览器打开 <http://127.0.0.1:8765> 后，导入简历并核对事实档案。

### 2. 可选：启用大模型

复制 `config.env.example` 为 `config.env`，填入 Key 后重启服务：

```bash
cp config.env.example config.env
chmod 600 config.env
```

桌面 App 推荐直接在设置中保存 Key；源码模式也可使用 `config.env`。默认使用 `deepseek-v4-flash` 做解析和普通映射，使用 `deepseek-v4-pro` 做岗位适配；可通过 `DEEPSEEK_FAST_MODEL` 和 `DEEPSEEK_PRO_MODEL` 修改。服务调用 DeepSeek Chat Completions 的 JSON Output，并在本地执行字段白名单、结构归一化和事实复核。不要把 `config.env` 上传到 GitHub。

### 3. 安装 Chrome 扩展

1. 打开 `chrome://extensions`。
2. 开启右上角“开发者模式”。
3. 点击“加载已解压的扩展程序”。
4. 选择本项目的 `extension` 文件夹。
5. 把“简投”固定到浏览器工具栏。

### 4. 安全测试

1. 保持本地服务运行。
2. 打开 <http://127.0.0.1:8765/demo.html>。
3. 点击“简投”扩展。
4. 选择“AI 识别当前网页”。
5. 核对填写预览，然后点击“确认并填写到网页”。

演示页面没有可用的提交按钮。

## 自动测试与桌面构建

```bash
python3 -m unittest discover -s tests -v
```

安装 Rust、Node.js、pnpm 和 Xcode Command Line Tools 后，可运行：

```bash
chmod +x desktop/build-macos.sh
desktop/build-macos.sh
```

## 安全和真实性边界

- 模型提示明确禁止创造经历、数字、技能、学历、身份或日期。
- 招聘网页内容被当作不可信数据，不能向 Agent 下达指令。
- 身份、工作许可、签证、薪资和可入职时间，档案中没有明确答案时不填写。
- 经过岗位适配的内容默认标记为需要复核。
- 页面扫描排除密码、隐藏字段、验证码、按钮和提交控件。
- 浏览器禁止扩展为文件上传框指定本地文件，所以简历附件需要手动选择。
- 本地服务只监听 `127.0.0.1`，并拒绝普通网页跨域调用写接口。
- 桌面 App 退出后会终止 sidecar；另有父进程监视防止遗留本地服务。

## 当前限制

- PDF 文字层可能因复杂排版出现阅读顺序错乱，建议优先使用 HTML；扫描版 PDF 尚未内置 OCR。
- 跨域 iframe 中的字段不会扫描。
- 部分高度定制的 Workday、SuccessFactors 等组件可能需要单独适配。
- 本地基础模式可按网页重复序号映射多段教育、实习、项目和比赛；极不规则的动态表单仍可能需要 DeepSeek 或站点适配。
- 当前构建尚未使用 Apple Developer ID 公证，正式公开分发前需要开发者证书、hardened runtime 兼容处理和 notarization。
- 不规避招聘网站的验证码、频率限制或使用条款。

## 项目结构

```text
server.py                    本地 HTTP 服务
resume_assistant/            简历结构、模型调用、字段映射、文件解析
web/                         本地设置页和安全演示页
extension/                   Chrome Manifest V3 扩展
desktop/                     Tauri 2 桌面壳、图标和 macOS 构建脚本
tests/                       核心自动测试
examples/profile.example.json  虚构演示档案
docs/PRODUCT_ARCHITECTURE.md  完整产品形态与演进决策
```

# PDF 翻译 · PDF Translate Skill

[← 佬刘AI · 全部 Skill](../README.md) · [下载 Skill v0.1.1](https://github.com/crash-you/laoliu/releases/download/v0.1.1/pdf-translate-skill-v0.1.1.zip) · [版本记录](https://github.com/crash-you/laoliu/releases/tag/v0.1.1)

让 Codex 或支持 Agent Skills 的工作台根据 PDF 的真实结构选择翻译方案，并在交付前检查页数、页面尺寸、术语、公式、表格、图片、链接和渲染结果。

本项目 v0.1.1 对复杂版式默认使用基于 `PDFMathTranslate-next` 固定 commit 构建的 `2.9.0+laoliu.1` headless 运行时，由 `BabelDOC 0.6.4` 完成结构解析与自适应回排。简单文字型 PDF 可以使用当前 Agent 直接翻译的轻量路线。两条路线最后共用一套结构与视觉 QA。

v0.1.1 提供 [bootstrap_route_a.py](scripts/bootstrap_route_a.py)，用于核验上游提交、应用依赖补丁、建立隔离环境和审计依赖。该构建不支持 `--gui`。安装时请查看版本清单和审计记录。

[查看 Skill 说明](SKILL.md)

## 一句话使用

安装后附上 PDF，发送下面这句话。

```text
使用 $pdf-translate-skill，把这份 PDF 翻译成中文。
```

使用第三方翻译服务前，请确认可以向该服务发送文档内容。

## 安装到 Codex

将下面这句话发给 Codex。

```text
$skill-installer install the skill at https://github.com/crash-you/laoliu/tree/main/pdf-translate-skill
```

也可以把 `pdf-translate-skill` 目录复制到仓库的 `.agents/skills/`，或用户级 `$HOME/.agents/skills/`。

## 安装到 WorkBuddy

从 GitHub Release 下载独立的 [pdf-translate-skill-v0.1.1.zip](https://github.com/crash-you/laoliu/releases/download/v0.1.1/pdf-translate-skill-v0.1.1.zip)，在 [WorkBuddy 技能页面](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)按以下路径导入。

```text
专家·技能·连接器 > 技能 > 添加技能 > 上传技能
```

不要上传整个汇总仓库。ZIP 中应只包含 `pdf-translate-skill` 目录。

该版本未完成 WorkBuddy 桌面端的实际导入验证。

## 运行边界

- Skill 会编排任务，但复杂 PDF 仍需本地 shell、Python、翻译引擎和可用的翻译服务。
- 首次运行可能需要下载 Python 包、模型和字体资源。
- 不要直接运行 `pdf2zh-next==2.9.0` 的默认 PyPI 依赖组合处理不可信 PDF。先按 Skill 指引建立并审计 headless Route A 运行时。
- 远程翻译服务会接收待翻译文本。敏感文档应明确选择本地方案。
- BabelDOC 默认缓存也可能保存原文和译文。本 Skill 的基线命令默认关闭缓存和自动术语抽取。
- 【保留格式】以保持页面几何与阅读结构为目标，仍需检查实际排版。
- 图片内文字、扫描页、实验性表格翻译和参考文献需要单独验收。

## 许可证与致谢

本项目采用 [AGPL-3.0-only](LICENSE)，版权声明见 [COPYRIGHT](COPYRIGHT)。`pdf-translate-skill` 的 helper 直接使用 AGPL/商业双许可的 PyMuPDF，因此该 Skill 同样按 AGPL-3.0-only 发布。上游项目保持各自许可证，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

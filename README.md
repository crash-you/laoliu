# laoliu Skills

这是佬刘维护的 AI Skill 汇总仓库。每个 Skill 使用独立目录，保留自己的 `SKILL.md`、脚本、参考资料和版本信息。

## 当前项目

### pdf-translate-skill

让 Codex 或支持 Agent Skills 的工作台根据 PDF 的真实结构选择翻译方案，并在交付前检查页数、页面尺寸、术语、公式、表格、图片、链接和渲染结果。

它不是新的 PDF 排版引擎，也没有把几个上游仓库的源码复制进发行包。复杂版式默认使用基于 `PDFMathTranslate-next` 固定 commit 构建的 `2.9.0+laoliu.1` headless 运行时，由 `BabelDOC 0.6.4` 完成结构解析与自适应回排；简单文字型 PDF 可以使用当前 Agent 直接翻译的轻量路线。两条路线最后共用一套结构与视觉 QA。

上游 PyPI 元数据无法直接解算安全的 BabelDOC 版本。本 Skill 因此提供 `bootstrap_route_a.py`：从官方仓库核验固定 commit，应用公开可审查的依赖补丁，建立隔离环境并默认运行依赖漏洞扫描。这个衍生构建不支持 `--gui`，传递依赖也没有伪装成永久锁定；每次安装都会留下版本清单和审计记录。

[查看 Skill 说明](pdf-translate-skill/SKILL.md)

## 一句话使用

安装后上传 PDF，只需要说：

```text
使用 $pdf-translate-skill，把这份 PDF 翻译成中文。
```

就这一句。路线、引擎、版式保护、术语处理和结果检查都由 Skill 在后台完成。只有涉及把文档文本发送给额外的第三方翻译服务等真实隐私边界时，它才应该追问。

## 安装到 Codex

在 Codex 中调用 `$skill-installer`：

```text
$skill-installer install the skill at https://github.com/crash-you/laoliu/tree/main/pdf-translate-skill
```

也可以把 `pdf-translate-skill` 目录复制到仓库的 `.agents/skills/`，或用户级 `$HOME/.agents/skills/`。

## 安装到 WorkBuddy

从 GitHub Release 下载独立的 `pdf-translate-skill.zip`，然后在 WorkBuddy 中打开：

```text
专家·技能·连接器 > 技能 > 添加技能 > 上传技能
```

不要上传整个汇总仓库。ZIP 中应只包含 `pdf-translate-skill` 目录。

当前 ZIP 已通过结构、解包和 Codex Skill validator 检查；本轮尚未完成 WorkBuddy Desktop 的实际 UI 导入 smoke test，因此不要把“官方支持上传 Skill 包”写成“这个具体 ZIP 已在 WorkBuddy 实装通过”。

## 运行边界

- Skill 会编排任务，但复杂 PDF 仍需本地 shell、Python、翻译引擎和可用的翻译服务。
- 首次运行可能需要下载 Python 包、模型和字体资源。
- 不要直接运行 `pdf2zh-next==2.9.0` 的默认 PyPI 依赖组合处理不可信 PDF；先按 Skill 指引建立并审计 headless Route A 运行时。
- 远程翻译服务会接收待翻译文本。敏感文档应明确选择本地方案。
- BabelDOC 默认缓存也可能保存原文和译文；本 Skill 的基线命令默认关闭缓存和自动术语抽取。
- “保留格式”指尽量保持页面几何与阅读结构，不代表像素级一致。
- 图片内文字、扫描页、实验性表格翻译和参考文献需要单独验收。

## 许可证与致谢

当前仓库采用 [AGPL-3.0-only](LICENSE)，版权声明见 [COPYRIGHT](COPYRIGHT)。`pdf-translate-skill` 的 helper 直接使用 AGPL/商业双许可的 PyMuPDF，因此该 Skill 同样按 AGPL-3.0-only 发布。上游项目保持各自许可证，详见 [THIRD_PARTY_NOTICES.md](pdf-translate-skill/THIRD_PARTY_NOTICES.md)。后续新增 Skill 若使用不同许可证，会在各自目录单独说明。

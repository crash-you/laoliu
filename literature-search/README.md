# Codex Literature Search Skill V1

[← 佬刘AI · 全部 Skill](../README.md)

[下载 Skill 安装包](https://github.com/crash-you/laoliu/raw/refs/heads/main/literature-search/downloads/literature-search.zip) · [查看源码](skills/literature-search/SKILL.md) · [原版项目](https://github.com/crash-you/literature-search/tree/18e1709dd8ced0feaec0a63689e634d9af50f9b4)

输入研究问题，得到可核对来源的论文清单。

工作流程覆盖检索式设计、多源搜索、去重、相关性筛选、元数据核验和开放全文读取。

底层调用 [openags/paper-search-mcp](https://github.com/openags/paper-search-mcp) 的 `paper-search` CLI。

## 1. 安装底层检索工具

用法见 [paper-search-mcp 官方说明](https://github.com/openags/paper-search-mcp)。

使用已安装的 `uv` 运行以下命令。

```bash
uv tool install paper-search-mcp
```

运行以下命令查看可用来源。

```bash
paper-search sources
```

## 2. 安装 Skill

在可以访问 GitHub 的 Codex 中发送这条安装指令。也可以解压上方的单独安装包，用手动方式安装。

```text
$skill-installer install https://github.com/crash-you/laoliu/tree/main/literature-search/skills/literature-search
```

手动安装时，将 [skills/literature-search](skills/literature-search/) 目录复制到个人技能目录。检查路径是否为 `~/.agents/skills/literature-search/SKILL.md`。Windows 用户检查 `%USERPROFILE%\.agents\skills\literature-search\SKILL.md`。

若打算用脚本完成前两步，先进入 `literature-search/` 目录，查看 [Windows 脚本](scripts/install.ps1) 或 [macOS 与 Linux 脚本](scripts/install.sh)。脚本会复制 Skill，并尝试通过 uv 安装检索工具。

## 3. 试一次检索

```text
$literature-search 帮我找近五年研究间隔复习与长期记忆的论文。给我 5 篇，列出检索式、数据源、DOI 和入选理由。缺失的元数据请标明。
```

## 检索边界

本版聚焦论文检索及元数据核验。全文读取受来源开放状态影响。未检索到结果时，可调整关键词和数据库再次核对。检索词可能会发往所选的外部文献服务。

[MIT 许可](LICENSE) · [第三方声明](THIRD_PARTY.md)

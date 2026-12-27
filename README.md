# 佬刘AI · 公众号 Skill 合集

大家好，我是佬刘。这里收录我在公众号分享的 Skill。点项目名看教程，点安装包下载单个 Skill。

| 想做什么 | 项目与示例 | 下载 |
| --- | --- | --- |
| 把一句视频创意写成分镜和 Codex 制作提示词 | [视频提示词导演](video-prompt-director/) · [月球漫步](video-prompt-director/examples/moonwalk.md) | [Skill 安装包](https://github.com/crash-you/laoliu/raw/refs/heads/main/video-prompt-director/downloads/video-prompt-director.zip) · [TXT 对话版](video-prompt-director/downloads/video-prompt-director.txt) |
| 给网站换布局、比较配色，选好后交给 Codex 改 | [网页去 AI 味](web-design-picker/) · [使用示例](web-design-picker/docs/usage.md) | [Skill 安装包](https://github.com/crash-you/laoliu/raw/refs/heads/main/web-design-picker/downloads/web-design-picker-skill.zip) |
| 按研究问题查找论文，核对作者、年份和 DOI | [论文检索](literature-search/) | [Skill 安装包](https://github.com/crash-you/laoliu/raw/refs/heads/main/literature-search/downloads/literature-search.zip) |
| 翻译 PDF，检查排版、公式、表格和链接 | [PDF 翻译](pdf-translate-skill/) | [Skill 安装包 v0.1.1](https://github.com/crash-you/laoliu/releases/download/v0.1.1/pdf-translate-skill-v0.1.1.zip) |

## 从一句话开始

以【视频提示词导演】为例。把下面这段话发给安装了它的 Codex。

```text
$video-prompt-director 我想用第一人称登上月球。低头看到自己留下的第一个脚印，抬头看见地球，伸出大拇指试试能不能把地球挡住。
```

看完分镜，回复【确认】，就能拿到给 Codex 的制作提示词。想试试效果，可以从[完整示例](video-prompt-director/examples/moonwalk.md)里复制一份。没有 Skills 入口的读者，可以把 [TXT 对话版](video-prompt-director/downloads/video-prompt-director.txt) 作为附件发给 ChatGPT。

## 安装到 Codex

在可访问 GitHub 的 Codex 对话里，挑需要的一条发送。安装前可以从各项目页查看源文件。

**视频提示词导演**

```text
$skill-installer install https://github.com/crash-you/laoliu/tree/main/video-prompt-director/skills/video-prompt-director
```

**网页去 AI 味**

```text
$skill-installer install https://github.com/crash-you/laoliu/tree/main/web-design-picker/skills/web-design-picker
```

**论文检索**

```text
$skill-installer install https://github.com/crash-you/laoliu/tree/main/literature-search/skills/literature-search
```

**PDF 翻译**

```text
$skill-installer install https://github.com/crash-you/laoliu/tree/main/pdf-translate-skill
```

手动安装时，解压表格里的单个安装包，把含有 `SKILL.md` 的目录放进项目的 `.agents/skills/` 或个人目录 `~/.agents/skills/`。选一种安装方式即可。详见 [OpenAI 安装与调用说明](https://learn.chatgpt.com/docs/build-skills)。

论文检索需要额外的检索工具。PDF 翻译可能涉及本地依赖和第三方翻译服务，处理敏感文档前请阅读[运行边界](pdf-translate-skill/README.md#运行边界)。

## 安装到 WorkBuddy

[WorkBuddy 的技能入口](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)在【专家·技能·连接器】下。PDF 教程和安装包在 [PDF 翻译说明](pdf-translate-skill/README.md#安装到-workbuddy)。请使用对应项目的单独安装包。

## 项目维护

每个项目有自己的用法、源码和下载入口。新增项目请参考[收录说明](CONTRIBUTING.md)。资料更新以本仓库对应目录为准。[网页设计原仓库](https://github.com/crash-you/web-design-picker) 和 [论文检索原仓库](https://github.com/crash-you/literature-search) 保留原版与历史记录，两边的文件不会自动同步。

遇到问题请在 [Issues](https://github.com/crash-you/laoliu/issues) 写明项目名、操作系统、你发给 AI 的话及实际结果。截图请遮住账号、密钥和私人资料。

## 许可证与致谢

仓库原有内容和 [PDF 翻译](pdf-translate-skill/LICENSE) 沿用 [AGPL-3.0-only](LICENSE)，见 [COPYRIGHT](COPYRIGHT) 及 [第三方声明](pdf-translate-skill/THIRD_PARTY_NOTICES.md)。[视频提示词导演](video-prompt-director/LICENSE)、[网页去 AI 味](web-design-picker/LICENSE) 和 [论文检索](literature-search/LICENSE) 分别使用各自目录中的 MIT 许可。外部依赖与素材遵循各自的许可。

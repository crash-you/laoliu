# 视频提示词导演 · Video Prompt Director

[← 佬刘AI · 全部 Skill](../README.md)

**说出你想看的画面，拿到一份能交给 Codex 制作短片的中文提示词。**

[下载 Skill 安装包](https://github.com/crash-you/laoliu/raw/refs/heads/main/video-prompt-director/downloads/video-prompt-director.zip) · [下载 TXT 对话版](downloads/video-prompt-director.txt) · [看完整登月示例](examples/moonwalk.md)

> 我想用第一人称登上月球。低头看自己踩出来的第一个脚印，抬头看见地球，伸出大拇指试着把它挡住。

拍这段视频有个小问题。脚踩下去的时候，靴子正好挡住了脚印。如果镜头跟着人抬头，观众就错过了这一幕。

这个 Skill 会把这句话拆成能看得见、能检查的动作。

| 时间 | 画面 | 检查什么 |
| --- | --- | --- |
| 0–2 秒 | 右脚踩进月壤 | 左手握着扶手，身体下移时手掌没有滑走 |
| 2–4 秒 | 右脚迈开，视线在原处停半秒 | 观众看清靴底留下的横纹 |
| 4–6 秒 | 抬头，远处山脊和地球入画 | 近处岩石先退出画面 |
| 6–8 秒 | 拇指伸向地球 | 手指遮住一部分蓝白圆面，地球留在原处 |

你决定想看什么。Skill 给出分镜，把建模、材质、运镜、声音和检查方法写进提示词。**成片由接手的 Codex 项目制作。** 这里展示的是制作方案，实际画质和耗时需要在你的设备上试跑。

## 怎么开始

### 用 ChatGPT 聊创意

下载 [TXT 对话版](downloads/video-prompt-director.txt)，将文件作为附件发给[支持文件上传的 ChatGPT 对话](https://help.openai.com/en/articles/8555545-uploading-files-audio-and-videos-to-chatgpt)。用一句话开始。

```text
请按附件里的流程帮我设计一部短片。我想用第一人称登上月球，试试能不能用大拇指挡住地球。
```

如果你的 ChatGPT 提供【Skills】上传入口，可以在【Plugins】→【Skills】→【Add】中选择从电脑上传。按界面提示选择安装包或解压后的技能目录。安装后输入 `@`，选择【视频提示词导演】。入口和可用性见 [OpenAI 帮助中心](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)。

### 在本机 Codex 中使用

能访问 GitHub 时，将这一行发给 Codex 即可安装。

```text
$skill-installer install https://github.com/crash-you/laoliu/tree/main/video-prompt-director/skills/video-prompt-director
```

也可以手动安装。

1. 下载 [Skill 安装包](downloads/video-prompt-director.zip) 并解压。如果你下载了整个仓库，进入 `video-prompt-director` 项目，再打开 [skills](skills)，取出其中的 `video-prompt-director` 文件夹。
2. 将包含 `SKILL.md` 的文件夹连同 `agents` 和 `references` 一起复制到下表中的一个位置。保留原目录结构，避免重复嵌套。
3. 在 Codex CLI 或 IDE 扩展中输入 `$` 选择技能。下面的示例可以直接复制。

| 使用范围 | 安装后应能找到的文件 |
| --- | --- |
| 当前项目 | `.agents/skills/video-prompt-director/SKILL.md` |
| macOS 或 Linux 的个人目录 | `~/.agents/skills/video-prompt-director/SKILL.md` |
| Windows 的个人目录 | `%USERPROFILE%\.agents\skills\video-prompt-director\SKILL.md` |

```text
$video-prompt-director 帮我想。我要一条手机上看的 6 秒短片，最后一秒才让人看懂前面发生了什么。电脑配置一般。
```

只想构思或写提示词时，无需安装 Blender。安装位置和调用方式见 [OpenAI 技能文档](https://learn.chatgpt.com/docs/build-skills)。

## 拿到提示词之后

1. **看方案。** 没想好主题就说【帮我想】，从三个创意中挑一个。给过主题就看分镜，用自己的话提出修改。
2. **拿成稿。** 回复【确认】，得到一段完整提示词。想跳过讨论，在第一条消息中写上主题和【直接给我完整的 Codex 提示词】。
3. **交给 Codex。** 在独立的[本地项目](https://learn.chatgpt.com/docs/environments/modes)中新开对话，粘贴整段成稿。若有参考素材，把执行所需的文件放进项目。执行时无需再次调用本 Skill。
4. **看预览。** 制作指令要求 Codex 在安装软件前征求同意，交三张关键画面供你确认，再用动态预览和试渲耗时帮你决定是否开始正式渲染。

## 换个主题试试

| 想做什么 | 示例里能看到什么 |
| --- | --- |
| [月球漫步](examples/moonwalk.md) | 从一句话到 8 秒分镜和完整执行提示词 |
| [白瓷杯产品展示](examples/cup.md) | 把杯把藏成月牙，第二轮只改构图 |
| [竖屏线条循环](examples/loop.md) | 用二维绘制完成 5 秒静音循环，检查第 119 帧到第 0 帧的衔接 |

## 常见问题

**打开下载链接，看到的是 GitHub 文件页面？**

点击文件页面的[【Download raw file】](https://docs.github.com/en/repositories/working-with-files/using-files/viewing-and-understanding-files)。如果拿到的是整个项目的压缩包，解压后从 `video-prompt-director/downloads` 取安装包或 TXT。

**为什么只拿到一张表？**

这是分镜确认环节。回复【确认】，或者说【前五秒保留，结尾改成空镜，按这个改完给我完整提示词】。

**我有一张参考图，可以用吗？**

可以。说明想保留的部分，如镜头高度、颜色或材质。交给另一个对话执行时，附上有权使用的素材。默认采用程序绘制或三维渲染，成片不使用生成式 AI 图片和视频。

## 开发与反馈

工作流在 [SKILL.md](skills/video-prompt-director/SKILL.md)。[镜头与场景](skills/video-prompt-director/references/shot-design.md) 负责把想法拆成动作，[执行提示词检查表](skills/video-prompt-director/references/handoff.md) 负责制作与验收要求。安装包内无可执行脚本。

修改源文件后，在本项目的 `video-prompt-director/` 目录中使用 Python 3 运行下面两条命令。打包工具只用标准库。第一条更新两个下载文件，第二条核对它们与源码是否一致。

```bash
python3 tools/package.py
python3 tools/package.py --check
```

提交改动前，按[测试用例](examples/checks.md)检查受影响的对话。欢迎通过 Issue 提交脱敏后的输入、实际回复和希望它改进的地方。请移除账号、密钥和私人素材。

## 许可

佬刘AI · v0.1.0 · [MIT License](LICENSE)。外部参考素材、音效及模型按各自许可使用。

# Deployment

## Codex

Official OpenAI guidance says a skill is a directory containing `SKILL.md`, with optional `scripts/`, `references/`, `assets/`, and `agents/openai.yaml`. Codex can discover repository skills under `.agents/skills` and user skills under `$HOME/.agents/skills`. It can also install a skill from another GitHub repository through `$skill-installer`.

Recommended prompt after this repository is published:

```text
$skill-installer install the skill at https://github.com/crash-you/laoliu/tree/main/pdf-translate-skill
```

Manual repository-scoped install:

```text
<repository>/.agents/skills/pdf-translate-skill/SKILL.md
```

Manual user-scoped install:

```text
$HOME/.agents/skills/pdf-translate-skill/SKILL.md
```

Codex detects changes automatically; restart it only if a new or updated skill does not appear. In Codex CLI or the IDE extension, use `/skills` or type `$` to invoke the skill explicitly.

Official source: [Build skills](https://developers.openai.com/codex/skills).

## Tencent WorkBuddy

The project release ZIP contains one top-level skill directory:

```text
pdf-translate-skill/
|-- SKILL.md
|-- agents/
|-- scripts/
`-- references/
```

In WorkBuddy, open `专家·技能·连接器` > `技能` > `添加技能` > `上传技能`, select the ZIP, then confirm it is enabled under `已安装`. The documented UI import does not require a restart. The public Desktop documentation confirms local package upload but does not define the ZIP extension or root layout, so treat this exact archive shape as unverified until the smoke test below succeeds.

These are the current official UI steps. Before describing a particular release ZIP as verified in WorkBuddy, import that exact ZIP in the target desktop version and confirm the installed Skill can start a new Agent session. If UI automation or the application is unavailable, label the bundle as not smoke-tested instead of inferring success from ZIP structure.

Official WorkBuddy documentation does not currently state that an ordinary GitHub repository URL or `.git` URL can be installed directly. Publish and upload the dedicated release ZIP instead of telling users to paste the repository URL.

Do not confuse Desktop local import with WorkBuddy Open Platform publication. The Open Platform documents a separate `skills/{skill-name}/SKILL.md` submission layout and top-level metadata requirements. This v0.1.1 archive targets local Skill installation and has not been claimed as a SkillHub/Open Platform submission package.

The Windows user-level path used by Tencent's official BrowserSkill installer is:

```text
%USERPROFILE%\.workbuddy\skills\pdf-translate-skill\SKILL.md
```

When installed manually, start a new Agent session. Do not use CodeBuddy Code's plugin reload commands for WorkBuddy Desktop.

Sources:

- [WorkBuddy 技能安装与管理](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)
- [WorkBuddy 开放平台 Skill 文档](https://open.workbuddy.cn/docs/skill)
- [Tencent BrowserSkill](https://github.com/Tencent/BrowserSkill)

## Runtime requirements

The skill itself contains instructions and QA helpers. Route A still needs:

- shell access;
- Python 3.10-3.13 for the tested `pdf2zh-next==2.9.0+laoliu.1` headless baseline;
- `uv`/`uvx` or an isolated equivalent environment;
- initial network access for packages, models, and fonts unless assets were warmed up offline;
- an allowed translation provider, plus credentials when that provider requires them.

Route B needs Python and PyMuPDF. Neither host can translate by merely displaying `SKILL.md` if its runtime cannot execute scripts or install the engine. Route A also needs `git` so the bootstrapper can retrieve and verify the pinned upstream source.

For the tested helper environment, create an isolated runtime and install the exact helper versions:

```bash
uv venv "<task-output>/.pdf-translate-runtime" --python 3.12
uv pip install --python "<task-output>/.pdf-translate-runtime" -r "<skill-dir>/requirements.txt"
```

This helper environment is separate from Route A. `PyMuPDF==1.24.14` runs the probe, lightweight route, patching, link, rendering, and QA helpers; Pillow is required only for `render_pages.py --contact-sheet`. Build Route A with `scripts/bootstrap_route_a.py` as documented in [engines.md](engines.md), and do not merge the two environments implicitly.

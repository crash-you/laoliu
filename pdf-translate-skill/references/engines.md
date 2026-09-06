# Engine routes and tested baseline

This reference records the evidence used to choose a translation route. It does not vendor any upstream engine.

## Tested baseline

- Headless derivative `pdf2zh-next==2.9.0+laoliu.1`, built from upstream commit `f8dffcf4c3a33b254391d43514439b975ce8d966`, Python `>=3.10,<3.14`.
- Tested direct security/compatibility pins: `babeldoc==0.6.4`, `pymupdf==1.28.0`, `Pillow==12.3.0`, and `tomlkit==0.13.3`.
- CLI entrypoints include `pdf2zh`, `pdf2zh2`, and `pdf2zh_next`; use `pdf2zh_next` in this skill for clarity.
- The upstream 2.9.0 CLI and this derived build were checked on 2026-09-05. The derived build is intentionally headless and does not support `--gui`.

Use the bootstrapper below for the tested core baseline. It records the resolved dependency set, but it does not lock every transitive package or downloaded model/font asset. A later install can therefore resolve differently. A newer release or a changed dependency set is a deliberate upgrade and requires a fresh dependency audit, `--help` check, representative-page proof, and QA.

Do not run BabelDOC 0.6.2 or earlier on untrusted PDFs: [GHSA-m8gf-v64p-gfmg](https://github.com/funstory-ai/BabelDOC/security/advisories/GHSA-m8gf-v64p-gfmg) documents arbitrary code execution through CMap pickle deserialization and identifies 0.6.3 as patched. This Skill tests 0.6.4. A `pip-audit` result is a dated database snapshot, not a permanent guarantee. Downloaded layout and font assets remain an external reproducibility boundary. For a controlled environment, warm them once, generate an offline asset bundle, record its checksum, and restore that bundle for later runs.

The unmodified PyPI packages cannot express this safe combination: `pdf2zh-next==2.9.0` requires `pymupdf<1.25.3`, while `babeldoc==0.6.4` requires `pymupdf>=1.26.7`. A direct `uvx --from ... --with ...` command is unsatisfiable. The public bootstrap script applies the reviewed compatibility patch to a fixed upstream commit, removes only the GUI dependency set, adds the upstream-undeclared `tomlkit` runtime dependency, and marks the build as a derivative instead of impersonating upstream 2.9.0.

## Route A: PDFMathTranslate-next plus BabelDOC

PDFMathTranslate-next is the supported user-facing CLI and provider adapter. BabelDOC is the document pipeline underneath it, not a second competing formatter.

BabelDOC converts the PDF into a coordinate-aware intermediate representation, protects formulas and rich-text placeholders, translates text, then adapts line breaks, spacing, scaling, bounding boxes, fonts, and output pages. This makes it the default route for papers and complex layouts.

Create the isolated runtime first:

```bash
"<helper-python>" "<skill-dir>/scripts/bootstrap_route_a.py" "<task-output>/route-a-runtime" --python 3.13
```

The command must finish with `dependency_audit: NO_KNOWN_VULNERABILITIES_IN_AUDITABLE_DEPENDENCIES` before an untrusted PDF is opened. The bootstrapper uses `pip-audit==2.10.1`; it resolves `git`, `uv`, and `uvx` to absolute paths outside the invocation/task directories before execution. `pip-audit` skips the local `2.9.0+laoliu.1` derivative because that version is not on PyPI; the bootstrapper permits only that expected skip and records it rather than hiding it. Keep `runtime-manifest.json`, `installed-packages.txt`, and `pip-audit.json` as evidence. `--skip-audit` is an explicit exception, not the default.

Then use the printed entrypoint:

```bash
"<route-a-entrypoint>" --version
"<route-a-entrypoint>" input.pdf --lang-in en --lang-out zh --output output <approved-provider-flag> --ignore-cache --no-auto-extract-glossary
"<route-a-entrypoint>" input.pdf --pages "1,3,10-20" --only-include-translated-page --lang-in en --lang-out zh --output output <approved-provider-flag> --ignore-cache --no-auto-extract-glossary
```

Always replace `<approved-provider-flag>` with exactly one provider flag. Prefer an available local or already-authorized provider. If the only workable route would add a new third-party data path, explain that destination and obtain permission before translating even a representative page. Although one 2.9.0 documentation page says Google is the default, the verified CLI and implementation default to `--siliconflowfree` when no provider is selected. That service sends text through the project maintainer's server to SiliconFlow. Use an explicit flag such as `--siliconflowfree`, `--openai`, `--openaicompatible`, `--ollama`, `--claudecode`, or `--clitranslator` so the data path is visible. Google and Bing are listed as deprecated by the pinned upstream service policy; use them only for explicit compatibility testing. Provider choice affects privacy, cost, rate limits, and translation quality; never choose it only because a key happens to exist.

Useful options:

- `--no-dual` or `--no-mono` controls output variants.
- `--glossaries file.csv` protects or maps domain terms when the selected provider supports glossaries. Verified 2.9.0 Google rejects this option; choose a compatible provider or omit it and tighten terminology QA.
- `--save-auto-extracted-glossary` records automatically extracted terms.
- `--ignore-cache` avoids reading or writing BabelDOC's plaintext translation cache for the run. The default cache is `~/.cache/babeldoc/cache.v1.db` and can contain original and translated text.
- `--no-auto-extract-glossary` prevents an extra automatic term-extraction path; enable it deliberately when the chosen provider and privacy boundary allow it.
- `--translate-table-text` is experimental; test the densest table first.
- `--enhance-compatibility` in the verified 2.9.0 implementation enables `skip-clean` and disables rich-text translation; it does not automatically enable every option named in older documentation.
- `--auto-enable-ocr-workaround` can help scan-heavy white-background documents but is not general OCR.
- `--qps` and `--pool-max-workers` must stay within the chosen provider's published limits.
- `--warmup` downloads and validates required models/assets without translating.
- `--generate-offline-assets` and `--restore-offline-assets` support prepared offline environments.
- `--gui` is unsupported in the tested derivative because the incompatible Gradio dependency set is deliberately excluded. Use the CLI only.

Known boundaries from the upstream projects include author/reference paragraphs merging, unsupported drop caps and line decorations, large pages being skipped, experimental table text, and stronger testing for English-to-Chinese than for every other language pair. Output layout is adaptive, not pixel identical.

### Observed failure signatures

`Google does not support glossary. Please choose a different translator or remove the glossary.` means provider capability does not match the chosen options; it is not a network failure.

`Failed to migrate TOC ... 'int' object is not iterable` was observed with a selected-page output on the verified 2.9.0 baseline. Treat the generated PDF as provisional, compare bookmarks in QA, and disclose or repair the loss instead of accepting exit code 0 alone.

## Route B: lightweight Agent translation

The lightweight route follows the useful idea in `wshuyi/translate-pdf-skill`: extract positioned text, let the current Agent translate it, then write it back without a separate translation API. This repository's implementation is original and block-based.

It deliberately has a narrow contract:

- born-digital text layer;
- plain or white backgrounds;
- short documents;
- simple single-column or sparse layouts;
- no critical equations, dense tables, or text embedded in images.

The route redacts original text blocks and uses `insert_textbox` with progressive font shrinking. It cannot preserve every original font face, bold/italic run, line break, background, or reading order. Any overflow or styling regression is a route-selection failure, not a reason to declare success with warnings.

## Route C: scan-heavy documents

OCR changes the task from text re-typesetting to recognition plus translation plus re-typesetting. Test one or two hard pages before a full run. Raster figure labels remain image content unless a separate image-localization workflow edits them.

## Upstream sources and licenses

- [PDFMathTranslate-next](https://github.com/PDFMathTranslate-next/PDFMathTranslate-next), AGPL-3.0.
- [BabelDOC](https://github.com/funstory-ai/BabelDOC), AGPL-3.0.
- [translate-pdf-preserve-layout-skill](https://github.com/xinyueSun/translate-pdf-preserve-layout-skill), MIT for its original wrapper; its `pdf2zh-next` dependency remains separately AGPL-3.0.
- [translate-pdf-skill](https://github.com/wshuyi/translate-pdf-skill), MIT.
- [pdfmathtranslate-codex-skill](https://github.com/kangyize/pdfmathtranslate-codex-skill) was publicly visible but had no repository license at commit `1953c78932cbc7882224fedd2eba51da9226d531`; use it only as evidence of workflow ideas and do not copy its code.

See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) for snapshot details and attribution.

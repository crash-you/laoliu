# Third-party notices

`pdf-translate-skill` contains original orchestration instructions and helper scripts under AGPL-3.0-only. Copyright for the original project material is recorded in [COPYRIGHT](COPYRIGHT). It does not vendor the five projects below. The design was informed by their public documentation and, where licensing permits, their workflow ideas.

Verified snapshots on 2026-09-05:

| Project | Snapshot | License observed | What informed this skill |
| --- | --- | --- | --- |
| [PDFMathTranslate-next](https://github.com/PDFMathTranslate-next/PDFMathTranslate-next) | `f8dffcf4c3a33b254391d43514439b975ce8d966` | AGPL-3.0 | CLI/provider entrypoint, glossary, cache, page selection, compatibility and OCR options |
| [BabelDOC](https://github.com/funstory-ai/BabelDOC) | `38d3896dcde9b5a940c62cf5563cadea673a64d3` | AGPL-3.0 | coordinate-aware parsing, formula/rich-text placeholders, adaptive re-typesetting and staged progress |
| [translate-pdf-preserve-layout-skill](https://github.com/xinyueSun/translate-pdf-preserve-layout-skill) | `0c01a024945db238ea5e2a73f75716d5e30cef7d` | MIT | preflight, route selection, bibliography boundary, structural checks, annotation checks and visual QA contract |
| [translate-pdf-skill](https://github.com/wshuyi/translate-pdf-skill) | `5836f0de12d9bd173187f01dfd9efaf992fcaae2` | MIT | lightweight positioned-text extraction and current-Agent translation fallback |
| [pdfmathtranslate-codex-skill](https://github.com/kangyize/pdfmathtranslate-codex-skill) | `1953c78932cbc7882224fedd2eba51da9226d531` | No repository license found | isolated runtime, dry-run, secret redaction and representative-page thumbnails; ideas only, no code copied |

Security floor: this Skill's tested headless derivative requires `babeldoc==0.6.4`. Versions through 0.6.2 are affected by [GHSA-m8gf-v64p-gfmg](https://github.com/funstory-ai/BabelDOC/security/advisories/GHSA-m8gf-v64p-gfmg); 0.6.3 is the first patched release. The release ZIP does not vendor upstream source. `scripts/bootstrap_route_a.py` clones the fixed PDFMathTranslate-next commit, applies an inspectable dependency and version patch, labels the result `2.9.0+laoliu.1`, and records the installed dependency set and audit result in the task workspace.

AGPL and MIT obligations remain with the corresponding upstream software. The bootstrapper creates a local modified AGPL build; anyone who uses, conveys, or distributes that build must comply with the applicable licenses and provide corresponding source as required. This repository publishes the complete patch logic and identifies the exact upstream commit, but it is not legal advice.

## Direct helper dependencies

- [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright), available under AGPL or a commercial license. The helper scripts import it directly; it is installed separately and is not vendored in this repository.
- [Pillow](https://python-pillow.github.io/), MIT-CMU; used only to create contact sheets in `render_pages.py`. It is installed separately and is not vendored.

Because the helper layer directly uses PyMuPDF, this Skill directory is distributed under AGPL-3.0-only. Organizations using a commercial PyMuPDF license should evaluate their own distribution and deployment terms.

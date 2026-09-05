# Quality gates

Use structural checks and rendered-page inspection together. The final state is the worse result of the two.

## Structural gate

Run `<skill-dir>/scripts/pdf_qa.py` on the source and translated files.

`FAIL` when any required condition is true:

- output is missing, unreadable, encrypted unexpectedly, or has zero pages;
- a monolingual full-document run changes page count;
- a side-by-side bilingual run changes page count, does not preserve height, or does not produce the expected doubled page width;
- an alternating bilingual run does not produce two same-size output pages per selected source page;
- paired pages change their mode-specific width or height by more than 1%;
- an output page with meaningful source text becomes blank;
- translated blocks extend outside the media box;
- a protected symbol or term is lost or replaced;
- new or materially worsened text-span overlaps appear relative to the paired source pages;
- literal `<sup>`, `<sub>`, or `<style>` markup leaks into visible PDF text;
- links or table-of-contents targets change when the request requires them.

`PASS_WITH_WARNINGS` when the file is deliverable but needs disclosure:

- image or link annotation counts differ;
- bookmarks or table-of-contents entries differ;
- the target-language signal is weak or source-language leakage is high;
- fonts are not embedded or a renderer reports font warnings;
- the run used experimental table translation or an OCR workaround;
- bibliography detection was uncertain or began mid-page;
- raster figures retain source-language labels.

The JSON report contains measurements, not a universal quality score. Language ratios can be distorted by citations, code, formulas, names, and bilingual output.

## Visual gate

Render at least:

- first page;
- one middle page and the final page;
- every equation-heavy page;
- the densest table;
- one complex figure page;
- the page where references begin.

Inspect at readable zoom for:

- clipped or overlapping text;
- text written over non-white backgrounds;
- broken columns or reading order;
- missing formulas, subscripts, superscripts, symbols, or equation numbers;
- table headers or cells moved into the wrong column;
- figure captions separated from their figures;
- black squares, tofu glyphs, missing fonts, or unreadable small text;
- URLs and DOIs broken by translation;
- image labels that remain untranslated when the request required them.

If available, open the PDF in at least two rendering families, such as Chromium plus Acrobat or Poppler. A single successful renderer does not prove compatibility.

## Language and terminology gate

Check the title, abstract, headings, a representative paragraph, every glossary term, and any high-risk table. For academic work, retain standard symbols, model abbreviations, units, author names, DOIs, and URLs unless the user explicitly requests localization.

Do not equate low source-language leakage with semantic accuracy. Read representative translations in context. A polished layout with a wrong term is a failed translation.

## Final classification

- `PASS`: structural checks pass, required pages were visually inspected, terminology samples are correct, and no known defect changes the requested result.
- `PASS_WITH_WARNINGS`: the requested output is usable, but disclosed limitations remain.
- `FAIL`: a required structural, visual, terminology, privacy, or scope condition failed. Preserve diagnostics and return to route selection or configuration.

Never upgrade `PASS_WITH_WARNINGS` to `PASS` just because the PDF opens.

When a small set of exact residual table labels is the only blocking defect, `<skill-dir>/scripts/span_patch.py plan` may create a source-hash and coordinate-bound repair plan. Review every patch before `<skill-dir>/scripts/span_patch.py apply`. Run the complete structural, language, terminology, and visual gates again on the new file. Never patch a term whose context is ambiguous.

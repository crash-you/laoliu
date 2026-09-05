from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import fitz

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "pdf-translate-skill"
SCRIPTS = SKILL_DIR / "scripts"


def run_script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def load_script_module(name: str):
    path = SCRIPTS / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load script module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SkillScriptsTest(unittest.TestCase):
    def make_simple_pdf(self, path: Path) -> None:
        document = fitz.open()
        page = document.new_page(width=595, height=842)
        page.insert_textbox(
            fitz.Rect(72, 72, 520, 160),
            "Hello world.\nThis is a simple PDF translation test.",
            fontsize=14,
            fontname="helv",
        )
        page.insert_link(
            {
                "kind": fitz.LINK_URI,
                "from": fitz.Rect(72, 72, 160, 92),
                "uri": "https://example.com",
            }
        )
        document.save(path)
        document.close()

    def make_text_pdf(self, path: Path, text: str) -> None:
        document = fitz.open()
        page = document.new_page(width=595, height=842)
        if text:
            page.insert_textbox(fitz.Rect(72, 72, 520, 260), text, fontsize=12)
        document.save(path)
        document.close()

    def make_navigation_pdf(
        self, path: Path, uri: str, target_page: int, toc_page: int
    ) -> None:
        document = fitz.open()
        for index in range(3):
            page = document.new_page(width=300, height=400)
            page.insert_text((40, 60), f"Page {index + 1} navigation test")
        first_page = document[0]
        first_page.insert_link(
            {
                "kind": fitz.LINK_URI,
                "from": fitz.Rect(40, 40, 130, 70),
                "uri": uri,
            }
        )
        first_page.insert_link(
            {
                "kind": fitz.LINK_GOTO,
                "from": fitz.Rect(140, 40, 230, 70),
                "page": target_page - 1,
                "to": fitz.Point(0, 0),
            }
        )
        document.set_toc([[1, "Navigation", toc_page]])
        document.save(path)
        document.close()

    def test_probe_lightweight_extract_apply_and_qa(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            source = temp / "source.pdf"
            profile = temp / "profile.json"
            mapping = temp / "map.json"
            output = temp / "translated.pdf"
            qa = temp / "qa.json"
            self.make_simple_pdf(source)

            probe = run_script("pdf_probe.py", str(source), "--json", str(profile))
            self.assertEqual(probe.returncode, 0, probe.stderr)
            profile_data = json.loads(profile.read_text(encoding="utf-8"))
            self.assertEqual(
                profile_data["routing"]["recommended_route"], "lightweight_candidate"
            )

            extract = run_script(
                "lightweight_pdf.py",
                "extract",
                str(source),
                str(mapping),
                "--target-language",
                "zh",
            )
            self.assertEqual(extract.returncode, 0, extract.stderr)
            map_data = json.loads(mapping.read_text(encoding="utf-8"))
            self.assertGreater(len(map_data["items"]), 0)
            for item in map_data["items"]:
                item["translation"] = "你好，世界。这是一个简单的 PDF 翻译测试。"
            mapping.write_text(
                json.dumps(map_data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

            apply_result = run_script(
                "lightweight_pdf.py",
                "apply",
                str(source),
                str(mapping),
                str(output),
            )
            self.assertEqual(apply_result.returncode, 0, apply_result.stderr)
            translated = fitz.open(output)
            self.assertIn("你好", translated[0].get_text("text"))
            translated.close()

            qa_result = run_script(
                "pdf_qa.py",
                str(source),
                str(output),
                "--expected-language",
                "zh",
                "--json",
                str(qa),
            )
            self.assertIn(qa_result.returncode, {0, 1}, qa_result.stderr)
            qa_data = json.loads(qa.read_text(encoding="utf-8"))
            self.assertNotEqual(qa_data["status"], "FAIL")

    def test_glossary_render_and_package(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            source = temp / "source.pdf"
            two_pages = temp / "two-pages.pdf"
            glossary = temp / "glossary.csv"
            renders = temp / "renders"
            archive = temp / "pdf-translate-skill.zip"
            replacements = temp / "replacements.json"
            patch_plan = temp / "span-plan.json"
            patched = temp / "patched.pdf"
            unsafe_source = temp / "unsafe-source.pdf"
            no_links = temp / "no-links.pdf"
            restored = temp / "restored.pdf"
            self.make_simple_pdf(source)
            two_page_document = fitz.open(source)
            second_page = two_page_document.new_page(width=595, height=842)
            second_page.insert_text((72, 72), "Second page")
            two_page_document.save(two_pages)
            two_page_document.close()

            glossary_result = run_script(
                "make_glossary.py",
                str(glossary),
                "--target-language",
                "zh",
                "--keep",
                "Ks",
                "--map",
                "saturated hydraulic conductivity=饱和导水率",
            )
            self.assertEqual(glossary_result.returncode, 0, glossary_result.stderr)
            self.assertIn(
                "saturated hydraulic conductivity", glossary.read_text("utf-8-sig")
            )

            render_result = run_script(
                "render_pages.py",
                str(source),
                str(renders),
                "--pages",
                "1",
                "--contact-sheet",
            )
            self.assertEqual(render_result.returncode, 0, render_result.stderr)
            self.assertTrue((renders / "page-001.png").is_file())
            self.assertTrue((renders / "contact-sheet.png").is_file())

            empty_selection = run_script(
                "render_pages.py",
                str(source),
                str(temp / "empty-renders"),
                "--pages",
                ",",
            )
            self.assertEqual(empty_selection.returncode, 2, empty_selection.stdout)
            manifest_dir = temp / "manifest-renders"
            first_manifest = run_script(
                "render_pages.py",
                str(two_pages),
                str(manifest_dir),
                "--pages",
                "1",
            )
            self.assertEqual(first_manifest.returncode, 0, first_manifest.stderr)
            second_manifest = run_script(
                "render_pages.py",
                str(two_pages),
                str(manifest_dir),
                "--pages",
                "2",
            )
            self.assertEqual(second_manifest.returncode, 2, second_manifest.stdout)

            replacements.write_text(
                json.dumps({"Hello world.": "Hi world."}) + "\n", encoding="utf-8"
            )
            plan_result = run_script(
                "span_patch.py",
                "plan",
                str(source),
                str(replacements),
                str(patch_plan),
                "--target-language",
                "en",
                "--require-all",
            )
            self.assertEqual(plan_result.returncode, 0, plan_result.stderr)
            patch_result = run_script(
                "span_patch.py",
                "apply",
                str(source),
                str(patch_plan),
                str(patched),
            )
            self.assertEqual(patch_result.returncode, 0, patch_result.stderr)
            patched_document = fitz.open(patched)
            self.assertIn("Hi world.", patched_document[0].get_text("text"))
            patched_document.close()

            for language, translated_text in (
                ("ja", "漢字かな"),
                ("ko", "한글漢字"),
            ):
                localized_replacements = temp / f"{language}-replacements.json"
                localized_plan = temp / f"{language}-plan.json"
                localized_output = temp / f"{language}.pdf"
                localized_replacements.write_text(
                    json.dumps({"Hello world.": translated_text}, ensure_ascii=False)
                    + "\n",
                    encoding="utf-8",
                )
                localized_plan_result = run_script(
                    "span_patch.py",
                    "plan",
                    str(source),
                    str(localized_replacements),
                    str(localized_plan),
                    "--target-language",
                    language,
                    "--require-all",
                )
                self.assertEqual(
                    localized_plan_result.returncode,
                    0,
                    localized_plan_result.stderr,
                )
                localized_apply_result = run_script(
                    "span_patch.py",
                    "apply",
                    str(source),
                    str(localized_plan),
                    str(localized_output),
                )
                self.assertEqual(
                    localized_apply_result.returncode,
                    0,
                    localized_apply_result.stderr,
                )
                localized_document = fitz.open(localized_output)
                localized_page_text = localized_document[0].get_text("text")
                localized_document.close()
                self.assertIn(translated_text, localized_page_text)

            source_with_unsafe_link = fitz.open(source)
            source_with_unsafe_link[0].insert_link(
                {
                    "kind": fitz.LINK_URI,
                    "from": fitz.Rect(180, 72, 260, 92),
                    "uri": "javascript:alert(1)",
                }
            )
            source_with_unsafe_link.save(unsafe_source)
            source_with_unsafe_link.close()
            source_without_links = fitz.open(unsafe_source)
            for link in source_without_links[0].get_links():
                source_without_links[0].delete_link(link)
            source_without_links.save(no_links)
            source_without_links.close()
            restore_result = run_script(
                "restore_links.py",
                str(unsafe_source),
                str(no_links),
                str(restored),
                "--confirm-coordinate-match",
            )
            self.assertEqual(restore_result.returncode, 0, restore_result.stderr)
            self.assertIn("skipped_unsafe_links: 1", restore_result.stdout)
            restored_document = fitz.open(restored)
            self.assertEqual(len(restored_document[0].get_links()), 1)
            self.assertEqual(
                restored_document[0].get_links()[0]["uri"], "https://example.com"
            )
            restored_document.close()

            package_result = run_script(
                "package_skill.py", str(SKILL_DIR), str(archive)
            )
            self.assertEqual(package_result.returncode, 0, package_result.stderr)
            with zipfile.ZipFile(archive) as bundle:
                names = set(bundle.namelist())
            self.assertIn("pdf-translate-skill/SKILL.md", names)
            self.assertNotIn("pdf-translate-skill/tests/test_skill_scripts.py", names)

    def test_qa_rejects_identical_blank_and_lost_terms(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            source = temp / "source.pdf"
            reduced = temp / "reduced.pdf"
            blank = temp / "blank.pdf"
            question_marks = temp / "question-marks.pdf"
            self.make_text_pdf(source, " ".join(["Ks"] * 10))
            self.make_text_pdf(reduced, "Ks")
            self.make_text_pdf(blank, "")
            self.make_text_pdf(question_marks, "?????? ???")

            identical = run_script(
                "pdf_qa.py",
                str(source),
                str(source),
                "--expected-language",
                "en",
            )
            self.assertEqual(identical.returncode, 1, identical.stdout)
            self.assertIn("source_and_output_sha256_are_identical", identical.stdout)

            blank_result = run_script(
                "pdf_qa.py",
                str(source),
                str(blank),
                "--expected-language",
                "en",
            )
            self.assertEqual(blank_result.returncode, 1, blank_result.stdout)
            self.assertIn("blank_output_pages", blank_result.stdout)

            reduced_result = run_script(
                "pdf_qa.py",
                str(source),
                str(reduced),
                "--expected-language",
                "en",
                "--protect-term",
                "Ks",
            )
            self.assertEqual(reduced_result.returncode, 1, reduced_result.stdout)
            self.assertIn("protected_term_count_reduced", reduced_result.stdout)

            russian_signal = run_script(
                "pdf_qa.py",
                str(reduced),
                str(question_marks),
                "--expected-language",
                "ru",
            )
            self.assertEqual(russian_signal.returncode, 1, russian_signal.stdout)
            self.assertIn("missing_target_language_signal", russian_signal.stdout)

    def test_probe_rejects_page_covering_image_as_lightweight(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")

        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            image_path = temp / "background.png"
            banner_image_path = temp / "banner.png"
            pdf_path = temp / "hybrid.pdf"
            banner_path = temp / "image-banner.pdf"
            vector_path = temp / "nonwhite-vector.pdf"
            callout_path = temp / "colored-callout.pdf"
            long_path = temp / "long.pdf"
            profile_path = temp / "profile.json"
            banner_profile_path = temp / "banner-profile.json"
            vector_profile_path = temp / "vector-profile.json"
            callout_profile_path = temp / "callout-profile.json"
            long_profile_path = temp / "long-profile.json"
            Image.new("RGB", (300, 400), "white").save(image_path)
            Image.new("RGB", (300, 100), (30, 90, 180)).save(banner_image_path)
            document = fitz.open()
            page = document.new_page(width=300, height=400)
            page.insert_image(page.rect, filename=str(image_path))
            page.insert_textbox(
                fitz.Rect(20, 20, 280, 360),
                "OCR text layer " * 30,
                fontsize=9,
            )
            document.save(pdf_path)
            document.close()

            probe = run_script(
                "pdf_probe.py", str(pdf_path), "--json", str(profile_path)
            )
            self.assertEqual(probe.returncode, 0, probe.stderr)
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            self.assertEqual(
                profile["routing"]["recommended_route"], "scanned_or_hybrid"
            )

            banner_document = fitz.open()
            banner_page = banner_document.new_page(width=300, height=400)
            banner_page.insert_image(
                fitz.Rect(0, 0, 300, 100), filename=str(banner_image_path)
            )
            banner_page.insert_textbox(
                fitz.Rect(20, 20, 280, 85),
                "X" * 100,
                color=(1, 1, 1),
                fontsize=9,
            )
            banner_page.insert_textbox(
                fitz.Rect(20, 120, 280, 360), "Y" * 180, fontsize=9
            )
            banner_document.save(banner_path)
            banner_document.close()
            banner_probe = run_script(
                "pdf_probe.py",
                str(banner_path),
                "--json",
                str(banner_profile_path),
            )
            self.assertEqual(banner_probe.returncode, 0, banner_probe.stderr)
            banner_profile = json.loads(banner_profile_path.read_text(encoding="utf-8"))
            self.assertNotEqual(
                banner_profile["routing"]["recommended_route"],
                "lightweight_candidate",
            )

            vector_document = fitz.open()
            vector_page = vector_document.new_page(width=300, height=400)
            vector_page.draw_rect(vector_page.rect, fill=(0.8, 0.8, 0.8))
            vector_page.insert_textbox(
                fitz.Rect(20, 20, 280, 360),
                "Text on a light gray vector background " * 12,
                color=(0.1, 0.1, 0.1),
                fontsize=9,
            )
            vector_document.save(vector_path)
            vector_document.close()
            vector_probe = run_script(
                "pdf_probe.py",
                str(vector_path),
                "--json",
                str(vector_profile_path),
            )
            self.assertEqual(vector_probe.returncode, 0, vector_probe.stderr)
            vector_profile = json.loads(vector_profile_path.read_text(encoding="utf-8"))
            self.assertNotEqual(
                vector_profile["routing"]["recommended_route"],
                "lightweight_candidate",
            )

            callout_document = fitz.open()
            callout_page = callout_document.new_page(width=300, height=400)
            callout_page.draw_rect(fitz.Rect(20, 20, 280, 100), fill=(0.2, 0.45, 0.8))
            callout_page.insert_textbox(
                fitz.Rect(30, 35, 270, 90),
                "White title in a colored callout",
                color=(1, 1, 1),
                fontsize=12,
            )
            callout_page.insert_textbox(
                fitz.Rect(30, 130, 270, 360),
                "Ordinary body text " * 20,
                fontsize=9,
            )
            callout_document.save(callout_path)
            callout_document.close()
            callout_probe = run_script(
                "pdf_probe.py",
                str(callout_path),
                "--json",
                str(callout_profile_path),
            )
            self.assertEqual(callout_probe.returncode, 0, callout_probe.stderr)
            callout_profile = json.loads(
                callout_profile_path.read_text(encoding="utf-8")
            )
            self.assertNotEqual(
                callout_profile["routing"]["recommended_route"],
                "lightweight_candidate",
            )

            long_document = fitz.open()
            for page_number in range(13):
                long_page = long_document.new_page(width=300, height=400)
                long_page.insert_text((30, 50), f"Plain page {page_number + 1}")
            long_document.save(long_path)
            long_document.close()
            long_probe = run_script(
                "pdf_probe.py",
                str(long_path),
                "--json",
                str(long_profile_path),
            )
            self.assertEqual(long_probe.returncode, 0, long_probe.stderr)
            long_profile = json.loads(long_profile_path.read_text(encoding="utf-8"))
            self.assertNotEqual(
                long_profile["routing"]["recommended_route"],
                "lightweight_candidate",
            )
            self.assertIn(
                "page_count>12",
                long_profile["routing"]["lightweight_disqualifiers"],
            )

    def test_lightweight_non_latin_never_succeeds_as_question_marks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            source = temp / "source.pdf"
            mapping = temp / "map.json"
            output = temp / "ru.pdf"
            self.make_text_pdf(source, "Hello world")
            extract = run_script(
                "lightweight_pdf.py",
                "extract",
                str(source),
                str(mapping),
                "--target-language",
                "ru",
            )
            self.assertEqual(extract.returncode, 0, extract.stderr)
            payload = json.loads(mapping.read_text(encoding="utf-8"))
            for item in payload["items"]:
                item["translation"] = "Привет мир"
            mapping.write_text(
                json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8"
            )

            result = run_script(
                "lightweight_pdf.py",
                "apply",
                str(source),
                str(mapping),
                str(output),
            )
            if result.returncode == 0:
                translated = fitz.open(output)
                text = translated[0].get_text("text")
                translated.close()
                self.assertIn("Привет", text)
                self.assertNotIn("?", text)
            else:
                self.assertIn("--font-file", result.stderr)

            for language, translated_text in (
                ("ja", "漢字かな"),
                ("ko", "한글漢字"),
            ):
                localized_map = temp / f"{language}-map.json"
                localized_output = temp / f"{language}-lightweight.pdf"
                localized_extract = run_script(
                    "lightweight_pdf.py",
                    "extract",
                    str(source),
                    str(localized_map),
                    "--target-language",
                    language,
                )
                self.assertEqual(
                    localized_extract.returncode, 0, localized_extract.stderr
                )
                localized_payload = json.loads(
                    localized_map.read_text(encoding="utf-8")
                )
                for item in localized_payload["items"]:
                    item["translation"] = translated_text
                localized_map.write_text(
                    json.dumps(localized_payload, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                localized_apply = run_script(
                    "lightweight_pdf.py",
                    "apply",
                    str(source),
                    str(localized_map),
                    str(localized_output),
                )
                self.assertEqual(localized_apply.returncode, 0, localized_apply.stderr)
                localized_document = fitz.open(localized_output)
                localized_text = localized_document[0].get_text("text")
                localized_document.close()
                self.assertIn(translated_text, localized_text)

    def test_package_excludes_unapproved_files_and_rejects_secret_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            skill = temp / "sample-skill"
            (skill / "scripts").mkdir(parents=True)
            (skill / "references").mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: sample-skill\ndescription: Test package policy.\n---\n",
                encoding="utf-8",
            )
            (skill / "scripts" / "safe.py").write_text(
                "print('safe')\n", encoding="utf-8"
            )
            (skill / "scripts" / "credentials.json").write_text(
                '{"token":"fake"}\n', encoding="utf-8"
            )
            (skill / "references" / "local-debug.txt").write_text(
                "local only\n", encoding="utf-8"
            )
            archive = temp / "safe.zip"
            result = run_script("package_skill.py", str(skill), str(archive))
            self.assertEqual(result.returncode, 0, result.stderr)
            with zipfile.ZipFile(archive) as bundle:
                names = set(bundle.namelist())
            self.assertIn("sample-skill/scripts/safe.py", names)
            self.assertNotIn("sample-skill/scripts/credentials.json", names)
            self.assertNotIn("sample-skill/references/local-debug.txt", names)

            (skill / "scripts" / "leak.py").write_text(
                "TOKEN = '" + "gh" + "p_ABCDEFGHIJKLMNOPQRST'\n",
                encoding="utf-8",
            )
            (skill / "references" / "local.md").write_text(
                "private fixture: " + "F:" + "\\null2\\desktop\\private.pdf\n",
                encoding="utf-8",
            )
            (skill / "scripts" / "aws.py").write_text(
                "KEY = '" + "AKIA" + "ABCDEFGHIJKLMNOP'\n",
                encoding="utf-8",
            )
            (skill / "requirements.txt").write_text(
                "demo @ https://user:" + "password@example.invalid/package.whl\n",
                encoding="utf-8",
            )
            rejected = run_script(
                "package_skill.py", str(skill), str(temp / "rejected.zip")
            )
            self.assertEqual(rejected.returncode, 2, rejected.stdout)
            self.assertIn("possible secrets", rejected.stderr)

            external = temp / "external.py"
            external.write_text("print('outside')\n", encoding="utf-8")
            symlink = skill / "scripts" / "linked.py"
            try:
                symlink.symlink_to(external)
            except OSError:
                pass
            else:
                symlink_rejected = run_script(
                    "package_skill.py", str(skill), str(temp / "symlink.zip")
                )
                self.assertEqual(symlink_rejected.returncode, 2)
                self.assertIn("symbolic links", symlink_rejected.stderr)

    def test_link_and_toc_targets_are_compared_not_just_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            source = temp / "source.pdf"
            changed = temp / "changed.pdf"
            self.make_navigation_pdf(source, "https://example.com", 2, 2)
            self.make_navigation_pdf(changed, "https://phishing.invalid", 3, 3)
            result = run_script(
                "pdf_qa.py",
                str(source),
                str(changed),
                "--expected-language",
                "en",
                "--require-links",
                "--require-valid-toc",
            )
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("link_targets_changed_on_source_pages", result.stdout)
            self.assertIn("toc_structure_or_targets_changed", result.stdout)

    def test_bilingual_and_partial_page_modes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            source = temp / "source.pdf"
            side_by_side = temp / "side-by-side.pdf"
            alternating = temp / "alternating.pdf"
            multi_source = temp / "multi-source.pdf"
            partial = temp / "partial.pdf"
            self.make_text_pdf(source, "Source text for bilingual mode")

            side_document = fitz.open()
            side_page = side_document.new_page(width=1190, height=842)
            side_page.insert_text((72, 72), "Source text for bilingual mode")
            side_page.insert_text((667, 72), "Translated text for bilingual mode")
            side_document.save(side_by_side)
            side_document.close()
            side_result = run_script(
                "pdf_qa.py",
                str(source),
                str(side_by_side),
                "--expected-language",
                "en",
                "--output-mode",
                "dual-side-by-side",
            )
            self.assertEqual(side_result.returncode, 0, side_result.stdout)
            self.assertNotIn("page_geometry_mismatch", side_result.stdout)

            alternating_document = fitz.open()
            for text in ("Source text", "Translated text"):
                page = alternating_document.new_page(width=595, height=842)
                page.insert_text((72, 72), text)
            alternating_document.save(alternating)
            alternating_document.close()
            alternating_result = run_script(
                "pdf_qa.py",
                str(source),
                str(alternating),
                "--expected-language",
                "en",
                "--output-mode",
                "dual-alternating",
            )
            self.assertEqual(
                alternating_result.returncode, 0, alternating_result.stdout
            )
            self.assertNotIn("page_count_changed", alternating_result.stdout)
            self.assertNotIn("page_geometry_mismatch", alternating_result.stdout)

            multi_document = fitz.open()
            for index in range(3):
                page = multi_document.new_page(width=595, height=842)
                page.insert_text((72, 72), f"Selected source page {index + 1}")
            multi_document.save(multi_source)
            partial_document = fitz.open()
            partial_document.insert_pdf(multi_document, from_page=1, to_page=1)
            partial_document.save(partial)
            partial_document.close()
            multi_document.close()
            partial_result = run_script(
                "pdf_qa.py",
                str(multi_source),
                str(partial),
                "--source-pages",
                "2",
                "--expected-language",
                "en",
            )
            self.assertEqual(partial_result.returncode, 0, partial_result.stdout)
            self.assertNotIn("page_count_changed", partial_result.stdout)

    def test_route_a_bootstrap_patch_is_strict_and_marks_derived_build(self) -> None:
        bootstrap = load_script_module("bootstrap_route_a.py")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            package = source / "pdf2zh_next"
            package.mkdir()
            pyproject = source / "pyproject.toml"
            pyproject.write_text(
                """[project]
name = "pdf2zh-next"
version = "2.9.0"
dependencies = [
    "pymupdf<1.25.3",
    # 5.36 has a bug, webui starts with a white screen
    "gradio<5.36",
    "gradio-pdf>=0.0.21",
    "babeldoc>=0.6.2,<0.7.0",
    "gradio-i18n==0.3.4", # since we have hooked it for language selection
    "pyyaml>=6.0.2",
]
[bumpver]
current_version = "2.9.0"
""",
                encoding="utf-8",
            )
            for name in ("__init__.py", "const.py", "main.py"):
                (package / name).write_text('__version__ = "2.9.0"\n', encoding="utf-8")

            bootstrap.patch_pyproject(pyproject)
            bootstrap.patch_runtime_versions(source)

            patched = pyproject.read_text(encoding="utf-8")
            self.assertIn('version = "2.9.0+laoliu.1"', patched)
            self.assertIn('"pymupdf==1.28.0"', patched)
            self.assertIn('"babeldoc==0.6.4"', patched)
            self.assertIn('"Pillow==12.3.0"', patched)
            self.assertIn('"tomlkit==0.13.3"', patched)
            self.assertNotIn('"gradio', patched)
            self.assertEqual(
                (package / "main.py").read_text(encoding="utf-8"),
                '__version__ = "2.9.0+laoliu.1"\n',
            )
            with (
                mock.patch.object(bootstrap.shutil, "which", return_value=".\\git.EXE"),
                self.assertRaisesRegex(
                    ValueError, "non-absolute executable resolution"
                ),
            ):
                bootstrap._resolve_executable("git", source / "output")


if __name__ == "__main__":
    unittest.main()

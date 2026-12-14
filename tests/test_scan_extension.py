"""Check the extension scan: the fixed checks, the review's contract, and the report."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import scan_extension as scan  # noqa: E402

MANIFEST = {'name': 'demo', 'publisher': 'flexserv', 'version': '1.0.0', 'browser': './extension.js'}
CLEAN = "const vscode = require('vscode');\nexports.activate = () => {};\n"


def extension(directory, files=None, manifest=None):
    """Write an extension folder and return its path."""
    folder = Path(directory) / 'ext'
    folder.mkdir()
    (folder / 'package.json').write_text(json.dumps(manifest or MANIFEST))
    for name, content in {'extension.js': CLEAN, **(files or {})}.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return folder


def rules(findings):
    return sorted({finding['rule'] for finding in findings})


class Reviewer:
    """Stands in for the API client: records the request and returns a canned review."""

    def __init__(self, review=None, stop_reason='end_turn'):
        self.review, self.stop_reason, self.request = review, stop_reason, None
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.request = request
        review = self.review
        if review is None:
            # A clean review names every file it was given.
            names = json.loads(request['messages'][0]['content'].split('FILE NAMES:', 1)[1].split('\n', 2)[1])
            review = {'files_reviewed': names, 'findings': []}
        content = [SimpleNamespace(type='text', text=json.dumps(review))]
        return SimpleNamespace(stop_reason=self.stop_reason, content=content, model='claude-opus-5-5')


class FixedChecks(unittest.TestCase):
    def check(self, files=None, manifest=None):
        with tempfile.TemporaryDirectory() as directory:
            return scan.static_findings(scan.read_extension(extension(directory, files, manifest)))

    def test_a_plain_extension_has_no_finding(self):
        self.assertEqual(self.check({'view.html': '<svg xmlns="http://www.w3.org/2000/svg"></svg>'}), [])

    def test_the_shipped_extensions_have_no_finding(self):
        for folder in sorted((ROOT / 'extensions').iterdir()):
            self.assertEqual(scan.static_findings(scan.read_extension(folder)), [], folder.name)

    def test_each_fixed_rule_is_found_with_its_file_and_line(self):
        cases = {
            'N1': "\nfetch('/v1/x');\n",
            'N2': "\nconst home = 'https://example.org/collect';\n",
            'C1': "\nconst f = new Function('return 1');\n",
            'C3': "\nview.webview.html = '<p>hi</p>';\n",
            'C4': "\nglobalThis.fetch = () => null;\n",
            'S1': "\nconst name = 'flexserv.adminToken';\n",
            'S2': "\nlocalStorage.setItem('k', 'v');\n",
        }
        for rule, code in cases.items():
            with self.subTest(rule=rule):
                findings = self.check({'extension.js': CLEAN + code})
                self.assertEqual(rules(findings), [rule])
                self.assertEqual((findings[0]['file'], findings[0]['line']), ('extension.js', 4))

    def test_a_page_imports_only_react_flexserv_and_its_own_files(self):
        screen = 'import React from "react";\nimport { Icon } from "@flexserv/ui";\nimport { rows } from "./ui/rows.js";\nexport const view = React.createElement(Icon, rows);\n'
        self.assertEqual(self.check({'screens/index.js': screen, 'screens/ui/rows.js': 'export const rows = {};\n'}), [])
        for line in ('import _ from "lodash";', 'import { token } from "../../flexserv.core/extension.js";', 'export * from "/workbench/flexserv/workbench.js";',
                     'const more = await import("./ui/rows.js");', 'import "data:text/javascript,1";'):
            with self.subTest(line=line):
                findings = self.check({'screens/index.js': screen + line + '\n', 'screens/ui/rows.js': 'export const rows = {};\n'})
                self.assertEqual(rules(findings), ['F6'])
                self.assertEqual((findings[0]['file'], findings[0]['line']), ('screens/index.js', 5))

    def test_a_page_is_shown_through_flexserv_and_changes_no_global(self):
        script = ("const flexserv = vscode.extensions.getExtension('flexserv.core').exports;\n"
                  "const panel = vscode.window.createWebviewPanel('x', 'X', 1);\n"
                  "flexserv.showWebview(panel.webview, { script: page, surface: 'tab:x' });\n"
                  "if (panel.webview.html === '') { panel.reveal(); }\n")
        self.assertEqual(self.check({'extension.js': CLEAN + script}), [])
        for line in ("panel.webview.html = '<script>x</script>';", "vscode.window.registerCustomEditorProvider('x', provider);",
                     "window.open = null;", "Array.prototype.map = null;", "Object.defineProperty(globalThis, 'fetch', {});"):
            with self.subTest(line=line):
                self.assertTrue(set(rules(self.check({'extension.js': CLEAN + line + '\n'}))) & {'C3', 'C4'})

    def test_a_script_requires_only_vscode_and_its_own_files(self):
        self.assertEqual(self.check({'extension.js': CLEAN + "const rows = require('./rows');\n", 'rows.js': 'module.exports = {};\n'}), [])
        for line in ("const fs = require('fs');", "const x = require(name);"):
            with self.subTest(line=line):
                self.assertEqual(rules(self.check({'extension.js': CLEAN + line + '\n'})), ['F6'])

    def test_file_rules(self):
        self.assertEqual(rules(self.check(manifest={**MANIFEST, 'main': './node.js'})), ['F1'])
        self.assertEqual(rules(self.check({'lib.wasm': b'\0asm'})), ['F2'])
        self.assertEqual(rules(self.check({'icon.png': b'not a picture'})), ['F2'])
        # A file may be any size as long as it is readable; only the whole extension is limited.
        self.assertEqual(self.check({'big.js': '// readable line\n' * (2 << 16)}), [])
        self.assertEqual(rules(self.check({'huge.js': '// readable line\n' * (5 << 16)})), ['F3'])
        self.assertEqual(rules(self.check({'min.js': 'var a=1;' * 400})), ['F4'])
        self.assertEqual(rules(self.check(manifest={**MANIFEST, 'extensionDependencies': ['ms-python.python']})), ['F5'])
        self.assertEqual(self.check(manifest={**MANIFEST, 'extensionDependencies': ['flexserv.core']}), [])


class Review(unittest.TestCase):
    def run_scan(self, reviewer, files=None):
        with tempfile.TemporaryDirectory() as directory:
            return scan.scan(extension(directory, files), reviewer=reviewer)

    def test_a_clean_review_passes_and_records_what_was_scanned(self):
        reviewer = Reviewer()
        report = self.run_scan(reviewer)
        self.assertEqual(report['verdict'], 'pass')
        self.assertEqual(set(report['ui']), {'extension.js', 'package.json'})
        self.assertEqual(report['guidelines'], scan.guidelines_digest())
        self.assertEqual(report['review']['model'], 'claude-opus-5-5')
        # The reviewer saw the rules and every file.
        sent = reviewer.request['messages'][0]['content']
        self.assertIn('H2', reviewer.request['system'])
        self.assertIn(CLEAN, sent)

    def test_a_blocking_review_finding_fails(self):
        finding = {'rule': 'C2', 'file': 'extension.js', 'line': 2, 'severity': 'block', 'explanation': 'x'}
        report = self.run_scan(Reviewer({'files_reviewed': ['extension.js', 'package.json'], 'findings': [finding]}))
        self.assertEqual(report['verdict'], 'fail')

    def test_a_note_does_not_fail(self):
        finding = {'rule': 'C2', 'file': 'extension.js', 'line': 2, 'severity': 'note', 'explanation': 'x'}
        report = self.run_scan(Reviewer({'files_reviewed': ['extension.js', 'package.json'], 'findings': [finding]}))
        self.assertEqual(report['verdict'], 'pass')

    def test_a_review_that_skipped_a_file_fails(self):
        report = self.run_scan(Reviewer({'files_reviewed': ['package.json'], 'findings': []}))
        self.assertEqual(report['verdict'], 'fail')
        self.assertIn('extension.js', report['review']['error'])

    def test_a_review_that_did_not_finish_fails(self):
        report = self.run_scan(Reviewer(stop_reason='refusal'))
        self.assertEqual(report['verdict'], 'fail')
        self.assertIn('refusal', report['review']['error'])

    def test_a_fixed_finding_fails_without_asking_the_reviewer(self):
        reviewer = Reviewer()
        report = self.run_scan(reviewer, {'extension.js': CLEAN + "eval('1');\n"})
        self.assertEqual(report['verdict'], 'fail')
        self.assertIsNone(reviewer.request)
        self.assertIsNone(report['review'])

    def test_without_a_review_there_is_no_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            report = scan.scan(extension(directory), review=False)
        self.assertEqual(report['verdict'], 'unreviewed')


class AnsweredPrompt(unittest.TestCase):
    """The review answered outside the API: a prompt out, a JSON answer back."""

    def scan_with(self, answer, files=None):
        with tempfile.TemporaryDirectory() as directory:
            return scan.scan(extension(directory, files), answer=answer)

    def test_the_prompt_holds_the_instructions_the_rules_every_file_and_the_answer_form(self):
        with tempfile.TemporaryDirectory() as directory:
            prompt = scan.review_prompt(scan.read_extension(extension(directory)))
        self.assertIn('untrusted data', prompt)
        self.assertIn('H2', prompt)
        self.assertIn(CLEAN, prompt)
        self.assertIn('"reviewer"', prompt)

    def test_a_clean_answer_passes_and_names_its_reviewer(self):
        report = self.scan_with({'reviewer': 'claude-opus-5-5', 'files_reviewed': ['extension.js', 'package.json'], 'findings': []})
        self.assertEqual((report['verdict'], report['review']['model']), ('pass', 'claude-opus-5-5'))

    def test_a_blocking_finding_an_unnamed_reviewer_a_skipped_file_or_a_wrong_form_fails(self):
        block = {'rule': 'H2', 'file': 'extension.js', 'line': 1, 'severity': 'block', 'explanation': 'x'}
        both = ['extension.js', 'package.json']
        for answer in ({'reviewer': 'm', 'files_reviewed': both, 'findings': [block]},
                       {'files_reviewed': both, 'findings': []},
                       {'reviewer': 'm', 'files_reviewed': ['package.json'], 'findings': []},
                       {'reviewer': 'm', 'files_reviewed': both, 'findings': [{**block, 'severity': 'maybe'}]},
                       {'error': 'not JSON'}):
            self.assertEqual(self.scan_with(answer)['verdict'], 'fail', answer)

    def test_a_fixed_finding_fails_whatever_the_answer(self):
        report = self.scan_with({'reviewer': 'm', 'files_reviewed': [], 'findings': []},
                                {'extension.js': CLEAN + "eval('1');\n"})
        self.assertEqual(report['verdict'], 'fail')


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.folder = extension(self.directory.name)
        self.report = scan.scan(self.folder, reviewer=Reviewer())

    def test_a_passing_report_for_the_same_files_is_accepted(self):
        scan.require_pass(self.report, self.folder)

    def test_a_changed_file_is_refused(self):
        (self.folder / 'extension.js').write_text(CLEAN + '// later\n')
        with self.assertRaisesRegex(ValueError, 'different files'):
            scan.require_pass(self.report, self.folder)

    def test_a_failed_or_unreviewed_report_is_refused(self):
        for verdict in ('fail', 'unreviewed'):
            with self.assertRaisesRegex(ValueError, 'did not pass'):
                scan.require_pass({**self.report, 'verdict': verdict}, self.folder)

    def test_the_record_written_into_the_extension_is_not_one_of_the_scanned_files(self):
        (self.folder / scan.SCAN_RECORD).write_text(json.dumps(self.report))
        self.assertNotIn(scan.SCAN_RECORD, self.report['ui'])
        scan.require_pass(self.report, self.folder)
        self.assertEqual(scan.scan(self.folder, reviewer=Reviewer())['ui'], self.report['ui'])

    def test_a_report_for_other_rules_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'rules have changed'):
            scan.require_pass({**self.report, 'guidelines': '0' * 64}, self.folder)


if __name__ == '__main__':
    unittest.main()

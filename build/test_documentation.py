"""Synthetic regressions for guide navigation and version checks, no network."""

import unittest

from CheckDocs import INDEX, RELEASES, STATUS, download_links, navigation, published_checks


class NavigationTests(unittest.TestCase):
    def test_cross_links_and_fenced_examples(self):
        docs = {
            "README.md": f"[index]({INDEX}) [status]({STATUS})",
            "AGENTS.md": f"[index]({INDEX}) [status]({STATUS})",
            "docs/development.md": "[index](engineering.md) [status](status.md)",
            INDEX: "[contributors](../AGENTS.md) [setup](development.md#setup)",
            STATUS: "[manual](./manual/)",
            "docs/manual/README.md": "[back](../status.md)",
            ".github/pull_request_template.md": "Opened by GitHub",
        }
        self.assertEqual(navigation(docs), [])
        docs["docs/unused.md"] = "# Abandoned"
        docs[INDEX] += "\n~~~md\n[unrelated](unused.md)\n~~~"
        docs["AGENTS.md"] = "[status](docs/status.md)"
        self.assertEqual(len(navigation(docs)), 2)
        self.assertIn("unreachable", navigation(docs)[1])


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.editor, self.stage = "v1.2.3", "christmas-rally-r4"
        self.assets = {"Stage.zip": (20, "abc"), "B.zip.001": (10, "def"), "B.zip.002": (15, "ghi")}
        self.page = f'<a href="{RELEASES}tag/{self.stage}">Checksums</a>'
        for name in self.assets:
            self.page += f'<a href="{RELEASES}download/{self.stage}/{name}">Download</a>'
        text = f"[Editor 1.2.3]({RELEASES}tag/{self.editor}) [Stages]({RELEASES}tag/{self.stage})"
        self.docs = dict.fromkeys(("README.md", STATUS, "docs/getting-started.md",
                                   "docs/beta.md", "driver/README.md"), text)

    def errors(self):
        return download_links(self.docs, self.page, self.stage, set(self.assets))[0]

    def test_independent_channels_and_migration_notes(self):
        self.docs["docs/getting-started.md"] += "\nFrom 0.1.2 onward, save manually."
        self.assertEqual(self.errors(), [])
        self.docs["README.md"] += f"\n[Stale checksum]({RELEASES}tag/christmas-rally-r1)"
        self.assertIn("README.md", self.errors()[0])

    def test_incorrect_editor_label(self):
        self.docs["README.md"] = self.docs["README.md"].replace("Editor 1.2.3", "Editor 1.2.2")
        self.assertIn("version", self.errors()[0])

    def test_mismatched_recovery_and_missing_part(self):
        self.page = self.page.replace("B.zip.002", "B.zip.001")
        self.assertIn("B.zip.002", self.errors()[0])
        self.stage = "christmas-rally-r3"
        self.assertTrue(any("recovery tag" in error for error in self.errors()))

    def test_live_check_uses_metadata_only_and_skips_drafts(self):
        editor = "Contour-1.2.3-windows.zip"
        releases = [
            dict(tag_name="v1.2.5", draft=True),
            dict(tag_name="v1.2.4", draft=False, prerelease=True),
            dict(tag_name=self.stage, draft=False, prerelease=True, assets=[
                dict(name=k, size=n, digest="sha256:" + h) for k, (n, h) in self.assets.items()]),
            dict(tag_name=self.editor, draft=False, prerelease=False,
                 assets=[{"name": editor}, {"name": editor + ".sha256"}]),
        ]
        self.assertEqual(published_checks(releases, self.editor, self.stage, self.assets), [])
        releases[1]["prerelease"] = False
        releases[2]["assets"][0]["size"] += 1
        releases[3]["assets"].pop()
        self.assertEqual(len(published_checks(releases, self.editor, self.stage, self.assets)), 3)


if __name__ == "__main__":
    unittest.main()

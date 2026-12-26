"""Small tracked-tree fixtures for the offline Markdown checker."""

from pathlib import Path
import tempfile
import unittest

from doc_links import check_links


class LinkTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.paths = set()

    def add(self, name, text=""):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text, encoding="utf-8")
        self.paths.add(name)

    def check(self, **kwargs):
        return check_links(self.root, self.paths, **kwargs)

    def test_relative_root_folder_image_and_reference(self):
        self.add("docs/README.md", "# About")
        self.add("docs/example (1).md")
        self.add("art/sample.png")
        self.add("docs/sub/Guide.md", """
[folder](../) [parent](../#about) [root](/docs/)
![image](../../art/sample.png?raw=true "title")
[angle](<../example (1).md>)
[ref]: /docs/example%20(1).md
""")
        self.assertEqual(self.check(), [])

    def test_missing_untracked_and_wrong_case_report_source_line(self):
        self.add("guide.md", "# Title\n[link](lost.md) ![image](logo.png)\n[case](guide.MD)\n[id]: fake.py")
        self.add("lost.md")
        self.paths.remove("lost.md")
        errors = self.check()
        self.assertEqual([e.split(": ")[0] for e in errors],
                         ["guide.md:2", "guide.md:2", "guide.md:3", "guide.md:4"])
        self.assertIn("lost.md", errors[0])

    def test_github_headings_suffix_collisions_and_custom_anchors(self):
        self.add("guide.md", """# Pánuco – *Forward* (v2.0)
## _Setup_ [Tips](#setup-tips) `my_key`
## Setup Tips
## Setup Tips-1
## Setup Tips
<a name="book-mark"></a>
Another section
---------------
[1](#p%C3%A1nuco--forward-v20) [2](#setup-tips-my_key)
[3](#setup-tips-2) [4](#book-mark) [5](#another-section)
""")
        self.assertEqual(self.check(), [])
        self.add("README.md", "[missing](guide.md#setup-tips-3)")
        self.assertIn("README.md:1: guide.md#setup-tips-3", self.check()[0])

    def test_code_and_external_links(self):
        self.add("guide.md", """[web](https://example.org/guide#part) [cdn](//example.org)
[mail](mailto:test@example.org) `[literal](nope.md)`
````md
# Invisible
```
[still literal](bad.md)
````
> ~~~
> [quoted](bad.md)
> ~~~
[missing](#invisible)
""")
        errors = self.check()
        self.assertEqual(len(errors), 1)
        self.assertIn("guide.md:11: #invisible", errors[0])

    def test_repository_links_can_be_checked_offline(self):
        url = "https://example.org/project/blob/main/"
        self.add("docs/guide.md", "# Topic")
        self.add("README.md", f"[good]({url}docs/guide.md#topic) [bad]({url}docs/guide.md#old)")
        errors = self.check(online_root=url)
        self.assertEqual(len(errors), 1)
        self.assertIn("guide.md#old", errors[0])

    def test_line_ranges_against_current_contents(self):
        self.add("src/a.py", "one\ntwo")
        self.add("README.md", "[ok](src/a.py#L1-L2) [end](src/a.py#L2)")
        self.assertEqual(self.check(), [])
        self.add("src/a.py", "one\n")
        self.assertEqual(len(self.check()), 2)
        self.add("README.md", "[zero](src/a.py#L0) [reversed](src/a.py#L2-L1) [bad](src/a.py#Lx)")
        self.assertEqual(len(self.check()), 3)

    def test_notice_requires_the_exact_package_mapping_and_real_targets(self):
        self.add("driver/NOTICE.md", """[license](LICENSE) [guide](docs/licensing.md#terms)
[credits](sample-data/showcases/README.md) [survey](sample-data/README.md)
""")
        self.add("LICENSE")
        self.add("docs/licensing.md", "# Terms")
        self.add("app/sample-data/README.md")
        self.add("app/sample-data/showcases/README.md")
        self.assertEqual(self.check(), [])
        self.paths.remove("app/sample-data/README.md")
        self.assertIn("app/sample-data/README.md", self.check()[0])
        self.add("driver/NOTICE.md", "[extra](README.md)")
        self.add("README.md")
        self.assertIn("package mapping", self.check()[0])

    def test_package_sources_can_link_to_other_documents(self):
        self.add("STAGE-NOTICE.md", "[credits](sample-data/README.md#credit)")
        self.add("sample-data/README.md", "# Credit\n[link](missing.md)")
        self.assertEqual(self.check(files_to_check={"STAGE-NOTICE.md"}), [])
        self.assertEqual(len(self.check()), 1)
        self.add("sample-data/README.md", "# Renamed")
        self.assertIn("no matching anchor", self.check(files_to_check={"STAGE-NOTICE.md"})[0])


if __name__ == "__main__":
    unittest.main()

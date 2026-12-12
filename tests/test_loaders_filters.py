import re
import unittest

from tmplpath import BaseLoader, ChoiceLoader, DictLoader


class Filters(unittest.TestCase):
    def test_glob_regex_and_callable_rules(self):
        loader = DictLoader({"admin/a.html": "", "b.txt": "", "c.md": ""})
        self.assertIsNone(loader.add_filter("admin/*"))
        self.assertIsNone(loader.add_filter(re.compile(r"\.txt$")))
        self.assertIsNone(loader.add_filter(lambda name: name.endswith(".md")))
        self.assertEqual(loader.list_templates(), [])
        self.assertIsNone(loader.clear_filters())
        self.assertEqual(loader.list_templates(), ["admin/a.html", "b.txt", "c.md"])

    def test_glob_is_case_sensitive(self):
        loader = DictLoader({"INDEX.HTML": "", "index.html": ""})
        loader.add_filter("index.*")
        self.assertEqual(loader.list_templates(), ["INDEX.HTML"])

    def test_other_rule_types_are_refused(self):
        class Searchable:
            def search(self, name):
                return True

        loader = DictLoader({"a.txt": ""})
        for rule in [42, None, b"*.txt", ["*.txt"], Searchable()]:
            with self.assertRaises(TypeError, msg=repr(rule)):
                loader.add_filter(rule)
        self.assertEqual(loader.list_templates(), ["a.txt"])

    def test_filters_do_not_affect_loading_and_are_per_loader(self):
        one = DictLoader({"secret.txt": "secret"})
        two = DictLoader({"secret.txt": "secret"})
        one.add_filter("*")
        self.assertEqual(one.list_templates(), [])
        self.assertEqual(one.load("secret.txt"), "secret")
        self.assertEqual(two.list_templates(), ["secret.txt"])

    def test_choice_merges_children_then_applies_its_own(self):
        child = DictLoader({"a.txt": "", "b.html": ""})
        child.add_filter("*.txt")
        choice = ChoiceLoader([child, DictLoader({"c.md": ""})])
        choice.add_filter("*.md")
        self.assertEqual(choice.list_templates(), ["b.html"])

    def test_a_subclass_without_base_init_still_works(self):
        class Fixed(BaseLoader):
            def __init__(self):
                pass

            def list_templates(self):
                return ["a.txt"]

        loader = Fixed()
        loader.add_filter("*.html")
        self.assertEqual(loader.list_templates(), ["a.txt"])
        loader.clear_filters()
        self.assertEqual(loader.list_templates(), ["a.txt"])


if __name__ == "__main__":
    unittest.main()

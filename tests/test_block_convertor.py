import unittest
import warnings

from copy import deepcopy
from unittest.mock import patch

from notion2md.exporter.block import StringExporter  # type: ignore


ANNOTATIONS = {
    "bold": False,
    "italic": False,
    "strikethrough": False,
    "underline": False,
    "code": False,
    "color": "default",
}


def rich_text(content):
    return [
        {
            "type": "text",
            "text": {"content": content, "link": None},
            "annotations": ANNOTATIONS,
            "plain_text": content,
            "href": None,
        }
    ]


def block(block_type, content, **extra):
    return {
        "object": "block",
        "id": extra.pop("id", content),
        "has_children": False,
        "type": block_type,
        block_type: {"rich_text": rich_text(content), **extra},
    }


def export(blocks):
    # NotionClient is a process-wide singleton, so patch it where the exporter
    # looks it up instead of patching the underlying notion_client.Client.
    with patch("notion2md.exporter.block.NotionClient") as MockedClient:
        MockedClient.return_value.get_children.return_value = blocks
        return StringExporter(block_id="page").export()


def linked_text(label, url):
    source = block("paragraph", label)
    run = source["paragraph"]["rich_text"][0]
    run["href"] = url
    run["text"]["link"] = {"url": url}
    return source


class TestBlockLinks(unittest.TestCase):
    target_id = "b5348a20-6ec1-4d56-85ae-800e272f6d64"
    fragment = target_id.replace("-", "")

    def test_multiple_links_resolve_to_one_heading_without_mutating_input(
        self,
    ):
        target = block("heading_2", "Same title", id=self.target_id)
        blocks = [
            linked_text(
                "Go", "https://www.notion.so/page?pvs=4#" + self.fragment
            ),
            block("heading_2", "Same title", id="a" * 32),
            target,
            linked_text("Back", "/page#" + self.target_id),
        ]
        original = deepcopy(blocks)
        md = export(blocks)
        self.assertEqual(blocks, original)
        self.assertIn(f"[Go](#notion-{self.fragment})", md)
        self.assertIn(f"[Back](#notion-{self.fragment})", md)
        self.assertEqual(md.count("<a name="), 1)
        self.assertIn(
            f'## <a name="notion-{self.fragment}"></a>Same title', md
        )

    def test_numbered_target_keeps_its_list_marker(self):
        url = "https://notes.notion.site/page#" + self.fragment
        md = export(
            [
                linked_text("Item", url),
                block("numbered_list_item", "First", id=self.target_id),
                block("numbered_list_item", "Second"),
            ]
        )
        self.assertIn(f'1. <a name="notion-{self.fragment}"></a>First', md)
        self.assertIn("1. Second", md)

    def test_external_and_missing_targets_keep_original_links(self):
        for url in [
            "https://notion.so.example.org/page#" + self.fragment,
            "https://other.example/page#" + self.fragment,
            "https://notion.so/page#" + "a" * 32,
            "https://notion.so/page#summary",
            "https://notion.so/page",
            "https://[broken/#" + self.fragment,
            "mailto:notes@example.org#" + self.fragment,
        ]:
            with self.subTest(url=url):
                md = export(
                    [
                        linked_text("Link", url),
                        block("paragraph", "Body", id=self.target_id),
                    ]
                )
                self.assertEqual(md, f"[Link]({url})\n\nBody\n\n")

    def test_code_and_empty_blocks_do_not_get_anchors(self):
        for target in [
            block("code", "x", id=self.target_id, language="python"),
            block("paragraph", "", id=self.target_id, rich_text=[]),
        ]:
            url = "#" + self.fragment
            md = export([linked_text("Link", url), target])
            self.assertIn(f"[Link]({url})", md)
            self.assertNotIn("<a name=", md)

    def test_inline_code_keeps_its_literal_link(self):
        url = "#" + self.fragment
        source = linked_text("Example", url)
        run = source["paragraph"]["rich_text"][0]
        run["annotations"] = dict(ANNOTATIONS, code=True)
        md = export([source, block("paragraph", "Body", id=self.target_id)])
        self.assertEqual(md, f"`[Example]({url})`\n\nBody\n\n")


class TestBlockConvertor(unittest.TestCase):
    def test_paragraph_between_list_items_is_kept(self):
        md = export(
            [
                block("bulleted_list_item", "Item 1"),
                block("paragraph", "Between"),
                block("bulleted_list_item", "Item 2"),
            ]
        )
        self.assertEqual(md, "- Item 1\n\nBetween\n\n- Item 2\n\n")

    def test_callout_without_emoji_icon(self):
        external = {"type": "external", "external": {"url": "https://x/i.png"}}
        md = export(
            [
                block("callout", "No icon", icon=None),
                block("callout", "External icon", icon=external),
                block(
                    "callout", "Emoji", icon={"type": "emoji", "emoji": "💡"}
                ),
            ]
        )
        self.assertEqual(md, "No icon\n\nExternal icon\n\n💡 Emoji\n\n")

    def test_failed_block_keeps_text_and_warns(self):
        # a code block without "language" makes the convertor raise
        broken = block("code", "print(1)")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            md = export(
                [
                    block("bulleted_list_item", "Item 1"),
                    broken,
                    block("bulleted_list_item", "Item 2"),
                ]
            )
        self.assertEqual(
            md,
            "- Item 1\n\n"
            "[//]: # (code could not be converted)\n\n"
            "print(1)\n\n"
            "- Item 2\n\n",
        )
        self.assertTrue(
            any("block_type:code" in str(w.message) for w in caught)
        )


if __name__ == "__main__":
    unittest.main()

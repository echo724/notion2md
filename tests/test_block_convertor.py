import unittest
import warnings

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
        "id": content,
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

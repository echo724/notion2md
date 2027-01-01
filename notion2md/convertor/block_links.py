from urllib.parse import urlsplit
from uuid import UUID


TEXT_BLOCKS = {
    "paragraph",
    "heading_1",
    "heading_2",
    "heading_3",
    "callout",
    "toggle",
    "quote",
    "bulleted_list_item",
    "numbered_list_item",
    "to_do",
}


def _block_id(value):
    if isinstance(value, str) and len(value) in (32, 36):
        try:
            return UUID(value).hex
        except ValueError:
            pass
    return None


def _link_target(run):
    if not isinstance(run, dict) or run.get("type") != "text":
        return None
    annotations = run.get("annotations")
    if not isinstance(annotations, dict) or annotations.get("code"):
        return None
    text = run.get("text")
    if not run.get("href") or not isinstance(text, dict):
        return None
    link = text.get("link")
    url = link.get("url") if isinstance(link, dict) else None
    if not isinstance(url, str) or "#" not in url:
        return None
    try:
        link = urlsplit(url)
    except ValueError:
        return None
    if link.netloc:
        host = link.hostname or ""
        if link.scheme not in ("", "http", "https") or not (
            host in ("notion.so", "notion.site")
            or host.endswith((".notion.so", ".notion.site"))
        ):
            return None
    elif not url.startswith(("#", "/")):
        return None
    return _block_id(link.fragment)


def prepare_block_links(blocks):
    """Resolve references within this export before concurrent conversion."""
    blocks = list(blocks)
    targets = {}
    sources = []
    for index, block in enumerate(blocks):
        kind = block.get("type")
        if kind not in TEXT_BLOCKS:
            continue
        payload = block.get(kind)
        runs = payload.get("rich_text") if isinstance(payload, dict) else None
        if not isinstance(runs, list) or not runs:
            continue
        block_id = _block_id(block.get("id"))
        if block_id:
            targets[block_id] = block["id"]
        sources.append((index, kind, runs))

    anchors = {}
    for index, kind, runs in sources:
        updated = None
        for pos, run in enumerate(runs):
            target = _link_target(run)
            if target not in targets:
                continue
            anchor = "notion-" + target
            anchors[targets[target]] = anchor
            href = "#" + anchor
            if updated is None:
                updated = runs.copy()
            text = run["text"]
            updated[pos] = dict(
                run,
                href=href,
                text=dict(text, link=dict(text["link"], url=href)),
            )
        if updated is not None:
            block = blocks[index]
            blocks[index] = {
                **block,
                kind: dict(block[kind], rich_text=updated),
            }
    return blocks, anchors

from itertools import groupby


# Link
def text_link(item: dict):
    """
    input: item:dict ={"content":str,"link":str}
    """
    return f"[{item['content']}]({item['link']['url']})"


# Annotations
def bold(content: str):
    return f"**{content}**"


def italic(content: str):
    return f"*{content}*"


def strikethrough(content: str):
    return f"~~{content}~~"


def underline(content: str):
    return f"<u>{content}</u>"


def code(content: str):
    return f"`{content}`"


def color(content: str, color):
    return f"<span style='color:{color}'>{content}</span>"


def equation(content: str):
    return f"$ {content} $"


annotation_map = {
    "bold": bold,
    "italic": italic,
    "strikethrough": strikethrough,
    "underline": underline,
    "code": code,
}


# Mentions
def _mention_link(content, url):
    return f"([{content}]({url}])"


def user(information: dict):
    return f"({information['content']})"


def page(information: dict):
    return _mention_link(information["content"], information["url"])


def date(information: dict):
    return f"({information['content']})"


def database(information: dict):
    return _mention_link(information["content"], information["url"])


def mention_information(payload: dict):
    information = dict()
    if payload["href"]:
        information["url"] = payload["href"]
        if payload["plain_text"] != "Untitled":
            information["content"] = payload["plain_text"]
        else:
            information["content"] = payload["href"]
    else:
        information["content"] = payload["plain_text"]

    return information


mention_map = {"user": user, "page": page, "database": database, "date": date}


def _emphasis_annotations(item):
    if item["type"] == "text" and not item["href"]:
        annotations = item["annotations"]
        if not annotations["code"] and (
            annotations["bold"] or annotations["italic"]
        ):
            return annotations
    return None


def richtext_word_converter(richtext: dict) -> str:
    outcome_word = ""
    plain_text = richtext["plain_text"]
    if richtext["type"] == "equation":
        outcome_word = equation(plain_text)
    elif richtext["type"] == "mention":
        mention_type = richtext["mention"]["type"]
        if mention_type in mention_map:
            outcome_word = mention_map[mention_type](
                mention_information(richtext)
            )
    else:
        if richtext["href"]:
            outcome_word = text_link(richtext["text"])
        else:
            outcome_word = plain_text
        annot = richtext["annotations"]
        before = after = ""
        if _emphasis_annotations(richtext):
            # Markdown emphasis cannot open or close against whitespace.
            text = outcome_word.strip()
            if not text:
                return outcome_word
            before, outcome_word, after = outcome_word.partition(text)
        for key, transfer in annotation_map.items():
            if annot[key]:
                outcome_word = transfer(outcome_word)
        if annot["color"] != "default":
            outcome_word = color(outcome_word, annot["color"])
        return before + outcome_word + after
    return outcome_word


def richtext_convertor(richtext_list: list) -> str:
    words = []
    mixed = []
    for annotations, runs in groupby(richtext_list, _emphasis_annotations):
        if annotations is None:
            words.extend(map(richtext_word_converter, runs))
            continue
        # Notion can split one emphasized phrase across several text runs.
        first = next(runs).copy()
        first["plain_text"] += "".join(run["plain_text"] for run in runs)
        word = richtext_word_converter(first)
        if annotations["bold"] and annotations["italic"]:
            mixed.append(len(words))
        words.append(word)

    # Between other emphasized words, a run of four or five asterisks
    # can leave literal stars. Separate the outer italic delimiters.
    for i in mixed:
        if (
            0 < i < len(words) - 1
            and words[i - 1].endswith("*")
            and words[i + 1].startswith("*")
            and words[i].startswith("***")
            and words[i].endswith("***")
        ):
            words[i] = f"_{words[i][1:-1]}_"
    return "".join(words)

from html.parser import HTMLParser
from typing import TypedDict


class FormFacts(TypedDict):
    attrs: dict[str, str | None]
    inputs: list[dict[str, str | None]]


class PageFacts(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title_parts: list[str] = []
        self.heading_parts: list[str] = []
        self.text_parts: list[str] = []
        self.headings: list[dict[str, str]] = []
        self.ids: set[str] = set()
        self.cards: list[dict[str, str]] = []
        self.header_links: list[dict[str, str]] = []
        self.header_nav_attributes: list[dict[str, str | None]] = []
        self.sidebar_links: list[dict[str, str]] = []
        self.toc_links: list[dict[str, str]] = []
        self.content_links: list[dict[str, str]] = []
        self.footer_links: list[dict[str, str]] = []
        self.stylesheets: list[str] = []
        self.icons: list[str] = []
        self.icon_attributes: list[dict[str, str | None]] = []
        self.scripts: list[str] = []
        self.metas: list[dict[str, str | None]] = []
        self.canonicals: list[str] = []
        self.images: list[dict[str, str | None]] = []
        self.videos: list[dict[str, str | None]] = []
        self.sources: list[dict[str, str | None]] = []
        self.forms: list[FormFacts] = []
        self.sections: list[str] = []
        self.paragraph_classes: list[str] = []
        self.footer_text_parts: list[str] = []
        self._in_title = False
        self._in_welcome_heading = False
        self._in_card_heading = False
        self._in_header_nav = False
        self._in_sidebar_nav = False
        self._in_footer = False
        self._in_toc = False
        self._in_home_topics = False
        self._in_sections = False
        self._section_item: list[str] | None = None
        self._heading: dict[str, str] | None = None
        self._anchor: dict[str, str] | None = None
        self._anchor_area = ""
        self._card: dict[str, str] | None = None
        self._form: FormFacts | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        element_id = attributes.get("id")
        if element_id:
            self.ids.add(element_id)

        if tag == "footer":
            self._in_footer = True
        elif tag == "p":
            self.paragraph_classes.append(attributes.get("class") or "")

        if tag == "title":
            self._in_title = True
        elif tag == "section" and attributes.get("aria-label") == "Explore topics":
            self._in_home_topics = True
        elif tag == "nav":
            self._in_header_nav = (
                attributes.get("aria-label") == "Primary navigation"
            )
            self._in_sidebar_nav = (
                attributes.get("aria-label") == "Section navigation"
            )
            if self._in_header_nav:
                self.header_nav_attributes.append(attributes)
        elif tag == "aside" and attributes.get("aria-labelledby") == (
            "table-of-contents-title"
        ):
            self._in_toc = True
        elif tag == "ul" and attributes.get("aria-label") == "Article metadata":
            self._in_sections = True
        elif tag == "li" and self._in_sections:
            self._section_item = []

        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and not self._in_toc:
            self._heading = {
                "tag": tag,
                "id": element_id or "",
                "class": attributes.get("class") or "",
                "text": "",
            }
            self.headings.append(self._heading)
            self._in_welcome_heading = tag == "h1"
            self._in_card_heading = tag == "h2" and self._in_home_topics

        if tag == "a":
            self._anchor = {
                "href": attributes.get("href") or "",
                "class": attributes.get("class") or "",
                "aria-current": attributes.get("aria-current") or "",
                "label": "",
            }
            if self._in_home_topics:
                self._anchor_area = "card"
            elif self._in_header_nav:
                self._anchor_area = "header"
            elif self._in_sidebar_nav:
                self._anchor_area = "sidebar"
            elif self._in_toc:
                self._anchor_area = "toc"
            elif self._in_footer:
                self._anchor_area = "footer"
            else:
                self._anchor_area = "content"

        if tag == "link":
            rel = (attributes.get("rel") or "").split()
            href = attributes.get("href") or ""
            if "stylesheet" in rel:
                self.stylesheets.append(href)
            if "icon" in rel or "shortcut" in rel:
                self.icons.append(href)
                self.icon_attributes.append(attributes)
            if "canonical" in rel:
                self.canonicals.append(href)
        elif tag == "meta":
            self.metas.append(attributes)
        elif tag == "script" and attributes.get("src"):
            self.scripts.append(attributes["src"] or "")
        elif tag == "img":
            self.images.append(attributes)
        elif tag == "video":
            self.videos.append(attributes)
        elif tag == "source":
            self.sources.append(attributes)
        elif tag == "form":
            self._form = {"attrs": attributes, "inputs": []}
            self.forms.append(self._form)
        elif tag == "input" and self._form is not None:
            self._form["inputs"].append(attributes)

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)
        if self._in_title:
            self.title_parts.append(data)
        if self._in_footer:
            self.footer_text_parts.append(data)
        if self._in_welcome_heading:
            self.heading_parts.append(data)
        if self._heading is not None:
            self._heading["text"] += data
        if self._section_item is not None:
            self._section_item.append(data)
        if self._anchor is not None and (
            self._anchor_area != "card" or self._in_card_heading
        ):
            self._anchor["label"] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._heading = None
            self._in_welcome_heading = False
            self._in_card_heading = False
        elif tag == "a" and self._anchor is not None:
            if self._anchor_area == "card":
                self.cards.append(self._anchor)
            elif self._anchor_area == "header":
                self.header_links.append(self._anchor)
            elif self._anchor_area == "sidebar":
                self.sidebar_links.append(self._anchor)
            elif self._anchor_area == "toc":
                self.toc_links.append(self._anchor)
            elif self._anchor_area == "footer":
                self.footer_links.append(self._anchor)
            else:
                self.content_links.append(self._anchor)
            self._anchor = None
            self._anchor_area = ""
        elif tag == "li" and self._section_item is not None:
            self.sections.append("".join(self._section_item).strip())
            self._section_item = None
        elif tag == "nav":
            self._in_header_nav = False
            self._in_sidebar_nav = False
        elif tag == "footer":
            self._in_footer = False
        elif tag == "aside":
            self._in_toc = False
        elif tag == "ul" and self._in_sections:
            self._in_sections = False
        elif tag == "section" and self._in_home_topics:
            self._in_home_topics = False
        elif tag == "form":
            self._form = None

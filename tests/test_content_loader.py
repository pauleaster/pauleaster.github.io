import tomllib

import pytest

from website.content import parse_front_matter


def test_parse_front_matter_separates_toml_metadata_from_markdown_body() -> None:
    metadata, body = parse_front_matter(
        '+++\ntitle = "Example"\nweight = 10\n+++\n\n# Example\n',
        source_name="example.md",
    )

    assert metadata == {"title": "Example", "weight": 10}
    assert body == "\n# Example\n"


def test_parse_front_matter_reports_missing_delimiters_with_source_name() -> None:
    with pytest.raises(ValueError, match=r"example\.md: expected TOML front matter"):
        parse_front_matter("# Example\n", source_name="example.md")

    with pytest.raises(ValueError, match=r"example\.md: TOML front matter is not closed"):
        parse_front_matter('+++\ntitle = "Example"\n', source_name="example.md")


def test_parse_front_matter_surfaces_invalid_toml() -> None:
    with pytest.raises(tomllib.TOMLDecodeError):
        parse_front_matter("+++\ntitle =\n+++\n", source_name="example.md")

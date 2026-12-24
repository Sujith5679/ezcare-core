from ezcare_core.pre_v07.expansion import community_message
from ezcare_core.pre_v07.manual import book_records


def test_community_message_preserves_licensed_provenance_and_holds_personal_narrative():
    host = "https://medicalsciences.stackexchange.com"
    row = {
        "body": '<p>Discuss study design. <a href="https://doi.org/10.1/fixture?tracking=x">Reference</a></p>',
        "content_license": "CC BY-SA 4.0",
        "owner": {"display_name": "Fixture Contributor"},
        "creation_date": 1,
    }
    record = community_message(row, host, 2, "answer", "fixture")
    assert record["source_url"] == f"{host}/a/2"
    assert record["references"] == ["https://doi.org/10.1/fixture"]
    assert record["license"] == "CC BY-SA 4.0"
    assert (
        community_message(
            {**row, "body": "<p>My doctor diagnosed a disease.</p>"}, host, 2, "answer", "fixture"
        )
        is None
    )
    assert community_message({**row, "content_license": None}, host, 2, "answer", "fixture") is None


def test_publisher_chapter_page_reuses_rights_and_excludes_media_body():
    url = "https://human-anatomy-i.pressbooks.tru.ca/chapter/unit-8-homeostasis/"
    catalogue = b'<link rel="license" href="https://creativecommons.org/licenses/by/4.0/">'
    raw = (
        b'<article class="type-chapter"><h1>Fictional fixture</h1>'
        b"<p>Original fictional study notes for a test only.</p></article>"
    )
    rows, held = book_records("tru-ap-i", url, catalogue, raw, "2026-12-24")
    assert held == 0
    assert rows[0]["source_url"] == url
    assert rows[0]["training_split_group"] == "anatomy-openstax-derivatives"
    assert rows[0]["training_execution_authorized"] is False

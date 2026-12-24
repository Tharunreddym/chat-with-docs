import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.deps import COOKIE
from app.services.page_image import find_passage
from tests.conftest import ask, make_docx, make_pdf, upload


def test_reads_every_kind(client):
    files = {
        "a.pdf": make_pdf("Page one about apples.", "Page two about pears."),
        "b.docx": make_docx("A paragraph about plums."),
        "c.md": b"# Title\n\nSomething about cherries.",
        "d.txt": "Käse und Öl".encode("cp1252"),
    }
    for name, content in files.items():
        document = upload(client, name, content)
        assert (document["status"], document["kind"]) == ("ready", name.split(".")[1])
    assert client.get("/api/documents").json()["total"] == 4


def test_word_tables_are_read(client):
    document = upload(client, "prices.docx", make_docx("Prices", table=[["Size", "Price"], ["Large", "42 euros"]]))
    page = client.get(f"/api/documents/{document['id']}/pages/1").json()
    assert "Large | 42 euros" in page["text"]


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("a.exe", b"MZ", 415),
        ("fake.pdf", b"this is no pdf", 415),
        ("old.doc", b"\xd0\xcf\x11\xe0", 415),
        ("photo.txt", b"\x00\x01\x02", 415),
        ("empty.txt", b"", 400),
        ("big.txt", b"a" * (1024 * 1024 + 1), 413),
    ],
)
def test_refuses_files_it_cannot_read(client, settings, name, content, status):
    assert client.post("/api/documents/upload", files={"file": (name, content)}).status_code == status
    assert client.get("/api/documents").json()["total"] == 0
    assert list(settings.files_dir.iterdir()) == []


def test_explains_what_is_wrong_with_a_file(client):
    locked = pymupdf.open()
    locked.new_page()
    protected = locked.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    for name, content, words in [
        ("scan.pdf", make_pdf(""), "It may be a scan"),
        ("locked.pdf", protected, "password"),
        ("broken.pdf", b"%PDF-1.7 nonsense", ""),
        ("broken.docx", b"PK nonsense", "damaged"),
    ]:
        document = upload(client, name, content)
        assert document["status"] == "failed", name
        assert words in document["error"]


def test_same_file_twice_is_one_document(client):
    first = upload(client, "a.txt", b"The same text.")
    assert upload(client, "copy.txt", b"The same text.")["id"] == first["id"]
    assert client.get("/api/documents").json()["total"] == 1


def test_documents_survive_a_restart(settings):
    from main import create_app

    with TestClient(create_app(settings)) as before:
        upload(before, "a.txt", b"The meeting is on Thursday.")
        cookies = dict(before.cookies)
    with TestClient(create_app(settings), cookies=cookies) as after:
        assert "Thursday" in ask(after, "When is the meeting?")["text"]


def test_visitors_cannot_reach_each_others_documents(client, settings):
    document = upload(client, "secret.txt", b"The code of the safe is 4711.")
    stranger = TestClient(client.app)
    assert stranger.get("/api/documents").json()["total"] == 0
    assert stranger.get(f"/api/documents/{document['id']}/pages/1").status_code == 404
    assert stranger.delete(f"/api/documents/{document['id']}").status_code == 404
    answer = ask(stranger, "What is the code of the safe?", document_ids=[document["id"]])
    assert "4711" not in answer["text"]
    assert answer["sources"] == []
    assert stranger.cookies[COOKIE] != client.cookies[COOKIE]


def test_deleting_removes_file_text_and_index(client, settings):
    document = upload(client, "a.txt", b"Zebras have stripes.")
    assert client.delete(f"/api/documents/{document['id']}").status_code == 204
    assert list(settings.files_dir.iterdir()) == []
    assert ask(client, "What do zebras have?")["sources"] == []
    with client.app.state.documents.db.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'zebras'").fetchone()[0] == 0


def test_page_image_marks_the_cited_passage(client):
    text = "Nothing here. " * 3 + "The parcel weighs exactly nineteen kilograms and is blue."
    document = upload(client, "parcel.pdf", make_pdf("First page.", text))
    source = ask(client, "How heavy is the parcel?")["sources"][0]
    assert (source["document_id"], source["page"]) == (document["id"], 2)
    address = f"/api/documents/{document['id']}/pages/2/image"
    marked = client.get(address, params={"chunk": source["chunk_id"]})
    assert marked.headers["content-type"] == "image/png"
    assert marked.content != client.get(address).content


def test_finds_a_passage_in_the_words_of_a_page():
    page = "Some words - the quick brown fox jumps over the lazy dog , and more".split()
    assert find_passage(page, "quick brown\nfox jumps over the") == range(4, 10)
    assert find_passage(page, "ck brown fox jumps over t") == range(5, 9)
    assert find_passage(page, "not on this page at all") is None


def test_uploads_are_limited(settings):
    from main import create_app

    settings.uploads_per_hour = 2
    with TestClient(create_app(settings)) as client:
        codes = [
            client.post("/api/documents/upload", files={"file": ("a.txt", b"%d" % i)}).status_code for i in range(3)
        ]
    assert codes == [202, 202, 429]

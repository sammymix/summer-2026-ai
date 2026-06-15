"""
Tests for modules/document_store.py

Run with:
    pytest tests/test_document_store.py -v
from the week2-streaming/ directory.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.document_store import DocumentStore

# Minimal valid PDF (magic bytes only + filler)
FAKE_PDF = b"%PDF-1.4 fake content for testing"
NOT_PDF  = b"This is definitely not a PDF"


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def store(tmp_path):
    """DocumentStore with an in-memory DB and an isolated tmp upload dir."""
    return DocumentStore(db_path=":memory:", upload_dir=tmp_path / "uploads")


# ---------------------------------------------------------------------------
# save_document
# ---------------------------------------------------------------------------

def test_save_document_returns_incrementing_ids(store):
    id1 = store.save_document("a.pdf", FAKE_PDF)
    id2 = store.save_document("b.pdf", FAKE_PDF)
    assert id1 == 1
    assert id2 == 2


def test_save_document_rejects_non_pdf(store):
    with pytest.raises(ValueError, match="not a valid PDF"):
        store.save_document("bad.pdf", NOT_PDF)


def test_save_document_rejects_empty_bytes(store):
    with pytest.raises(ValueError, match="not a valid PDF"):
        store.save_document("empty.pdf", b"")


def test_save_document_creates_upload_dir(tmp_path):
    # The directory does not exist before the store is created.
    upload_dir = tmp_path / "new" / "nested" / "uploads"
    assert not upload_dir.exists()
    DocumentStore(db_path=":memory:", upload_dir=upload_dir)
    assert upload_dir.exists()


# ---------------------------------------------------------------------------
# get_document
# ---------------------------------------------------------------------------

def test_get_document_returns_correct_metadata(store):
    doc_id = store.save_document("report.pdf", FAKE_PDF)
    doc = store.get_document(doc_id)

    assert doc["id"] == doc_id
    assert doc["filename"] == "report.pdf"
    assert doc["file_size"] == len(FAKE_PDF)
    assert doc["token_estimate"] == int((len(FAKE_PDF) / 1000) * 1.5)
    assert "uploaded_at" in doc
    assert "file_path" in doc


def test_get_document_file_exists_on_disk(store):
    doc_id = store.save_document("report.pdf", FAKE_PDF)
    doc = store.get_document(doc_id)

    file_path = Path(doc["file_path"])
    assert file_path.exists()
    assert file_path.read_bytes() == FAKE_PDF


def test_get_document_filename_uses_id_prefix(store):
    doc_id = store.save_document("report.pdf", FAKE_PDF)
    doc = store.get_document(doc_id)

    assert Path(doc["file_path"]).name == f"doc_{doc_id}_report.pdf"


def test_get_document_raises_for_missing_id(store):
    with pytest.raises(ValueError, match="does not exist"):
        store.get_document(999)


# ---------------------------------------------------------------------------
# list_documents
# ---------------------------------------------------------------------------

def test_list_documents_empty_initially(store):
    assert store.list_documents() == []


def test_list_documents_returns_all(store):
    store.save_document("a.pdf", FAKE_PDF)
    store.save_document("b.pdf", FAKE_PDF)

    docs = store.list_documents()

    assert len(docs) == 2
    assert docs[0]["filename"] == "a.pdf"
    assert docs[1]["filename"] == "b.pdf"


def test_list_documents_ordered_oldest_first(store):
    store.save_document("first.pdf", FAKE_PDF)
    store.save_document("second.pdf", FAKE_PDF)
    store.save_document("third.pdf", FAKE_PDF)

    docs = store.list_documents()
    names = [d["filename"] for d in docs]

    assert names == ["first.pdf", "second.pdf", "third.pdf"]


def test_list_documents_fields(store):
    store.save_document("a.pdf", FAKE_PDF)
    doc = store.list_documents()[0]

    # list_documents omits file_path intentionally
    assert set(doc.keys()) == {"id", "filename", "file_size", "token_estimate", "pages_estimated", "uploaded_at"}


# ---------------------------------------------------------------------------
# delete_document
# ---------------------------------------------------------------------------

def test_delete_document_removes_file_from_disk(store):
    doc_id = store.save_document("todelete.pdf", FAKE_PDF)
    file_path = Path(store.get_document(doc_id)["file_path"])
    assert file_path.exists()

    store.delete_document(doc_id)

    assert not file_path.exists()


def test_delete_document_removes_metadata(store):
    doc_id = store.save_document("todelete.pdf", FAKE_PDF)
    store.delete_document(doc_id)

    with pytest.raises(ValueError, match="does not exist"):
        store.get_document(doc_id)


def test_delete_document_does_not_affect_other_documents(store):
    id1 = store.save_document("keep.pdf", FAKE_PDF)
    id2 = store.save_document("remove.pdf", FAKE_PDF)

    store.delete_document(id2)

    doc = store.get_document(id1)
    assert doc["filename"] == "keep.pdf"
    assert len(store.list_documents()) == 1


def test_delete_document_raises_for_missing_id(store):
    with pytest.raises(ValueError, match="does not exist"):
        store.delete_document(999)


# ---------------------------------------------------------------------------
# token_estimate
# ---------------------------------------------------------------------------

def test_token_estimate_increases_with_file_size(store):
    small_pdf = b"%PDF-1.4 " + b"x" * 500
    large_pdf = b"%PDF-1.4 " + b"x" * 5_000

    id_small = store.save_document("small.pdf", small_pdf)
    id_large = store.save_document("large.pdf", large_pdf)

    assert (
        store.get_document(id_large)["token_estimate"]
        > store.get_document(id_small)["token_estimate"]
    )


def test_token_estimate_formula(store):
    # Build a PDF of exactly 10 000 bytes and verify the formula.
    header = b"%PDF-1.4 "
    pdf = header + b"x" * (10_000 - len(header))
    assert len(pdf) == 10_000

    doc_id = store.save_document("formula.pdf", pdf)
    doc = store.get_document(doc_id)

    assert doc["token_estimate"] == int(10_000 / 1000 * 1.5)   # == 15

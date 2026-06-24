"""
modules/document_store.py — SQLite-backed document metadata store.

Stores uploaded PDF metadata in SQLite and files under data/uploads/.
Database file: data/documents.db (created automatically, CWD-relative to week2-streaming/).
"""

import logging
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "data" / "documents.db"
UPLOAD_DIR = Path(__file__).parent.parent / "data" / "uploads"

_PDF_MAGIC = b"%PDF"
_TOKEN_BYTES_DIVISOR = 1000
_TOKEN_BYTES_FACTOR = 1.5
_TOKENS_PER_PAGE = 500  # rough heuristic: ~500 tokens per PDF page


def _get_connection(db_path=DB_PATH) -> sqlite3.Connection:
    """Return a connection with row_factory set to sqlite3.Row."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db(conn: sqlite3.Connection) -> None:
    """Create tables if they do not exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            filename         TEXT    NOT NULL,
            file_path        TEXT    NOT NULL DEFAULT '',
            file_size        INTEGER NOT NULL,
            token_estimate   INTEGER NOT NULL,
            pages_estimated  INTEGER NOT NULL DEFAULT 0,
            uploaded_at      TEXT    NOT NULL DEFAULT (datetime('now'))
        );
    """)
    conn.commit()


class DocumentStore:
    """Persist uploaded PDF metadata in SQLite and files under data/uploads/."""

    def __init__(
        self,
        db_path=DB_PATH,
        upload_dir: Path = UPLOAD_DIR,
    ) -> None:
        """
        Initialise the store, create the upload directory, and ensure the schema exists.

        Args:
            db_path: Path to the SQLite file. Created (with parent dirs) automatically
                     if absent. Pass ":memory:" for an in-memory DB (tests only).
            upload_dir: Directory where PDF files are saved. Created if absent.
        """
        self._db_path = db_path
        self._upload_dir = Path(upload_dir)
        self._upload_dir.mkdir(parents=True, exist_ok=True)

        # For :memory: DBs, each connect() creates a new blank database, so we
        # must reuse a single connection for the lifetime of the store.
        if db_path == ":memory:":
            self._mem_conn = _get_connection(":memory:")
            _init_db(self._mem_conn)
        else:
            self._mem_conn = None
            with _get_connection(self._db_path) as conn:
                _init_db(conn)

    def _conn(self) -> sqlite3.Connection:
        """Return the appropriate connection for this store."""
        if self._mem_conn is not None:
            return self._mem_conn
        return _get_connection(self._db_path)

    @staticmethod
    def _estimate_tokens(file_size_bytes: int) -> int:
        """Estimate token count from file size using a rough heuristic."""
        return int((file_size_bytes / _TOKEN_BYTES_DIVISOR) * _TOKEN_BYTES_FACTOR)

    @staticmethod
    def _estimate_pages(token_estimate: int) -> int:
        """Estimate page count from token estimate using a rough heuristic."""
        return max(1, round(token_estimate / _TOKENS_PER_PAGE))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def save_document(self, filename: str, file_bytes: bytes) -> int:
        """
        Validate and persist a PDF document.

        The file is saved as ``doc_{id}_{filename}`` inside the upload directory
        to prevent name collisions. The original filename is stored in the DB
        for display purposes.

        Args:
            filename: Original filename (e.g. "report.pdf"). Used for display
                      and as the suffix of the on-disk name.
            file_bytes: Raw file content.

        Returns:
            The integer document_id of the newly stored document.

        Raises:
            ValueError: If file_bytes does not begin with the PDF magic bytes (%PDF).
        """
        if not file_bytes.startswith(_PDF_MAGIC):
            raise ValueError(
                f"'{filename}' is not a valid PDF (missing %PDF header)"
            )

        file_size = len(file_bytes)
        token_estimate = self._estimate_tokens(file_size)
        pages_estimated = self._estimate_pages(token_estimate)

        # Step 1: insert metadata to get the auto-assigned id.
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO documents (filename, file_path, file_size, token_estimate, pages_estimated)
                VALUES (?, '', ?, ?, ?)
                """,
                (filename, file_size, token_estimate, pages_estimated),
            )
            conn.commit()
            doc_id = cur.lastrowid

        # Step 2: write the file using the id in the name.
        safe_name = f"doc_{doc_id}_{Path(filename).name}"
        file_path = self._upload_dir / safe_name
        try:
            file_path.write_bytes(file_bytes)
        except OSError as e:
            with self._conn() as conn:
                conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
                conn.commit()
            raise ValueError(f"Failed to save document file: {e}") from e

        # Step 3: store the resolved absolute path.
        with self._conn() as conn:
            conn.execute(
                "UPDATE documents SET file_path = ? WHERE id = ?",
                (str(file_path), doc_id),
            )
            conn.commit()

        logger.info(
            "save_document() — id=%d filename=%s size=%d bytes tokens~%d",
            doc_id,
            filename,
            file_size,
            token_estimate,
        )
        return doc_id

    def get_document(self, document_id: int) -> dict:
        """
        Return full metadata for a single document.

        Args:
            document_id: ID of the document to retrieve.

        Returns:
            Dict with keys: id, filename, file_path, file_size, token_estimate, uploaded_at.

        Raises:
            ValueError: If document_id does not exist.
        """
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT id, filename, file_path, file_size, token_estimate, pages_estimated, uploaded_at
                FROM documents
                WHERE id = ?
                """,
                (document_id,),
            ).fetchone()

        if row is None:
            raise ValueError(f"document_id {document_id} does not exist")
        return dict(row)

    def list_documents(self) -> list[dict]:
        """
        Return summary metadata for every stored document, oldest first.

        Returns:
            List of dicts with keys: id, filename, file_size, token_estimate, uploaded_at.
        """
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT id, filename, file_size, token_estimate, pages_estimated, uploaded_at
                FROM documents
                ORDER BY id ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_document(self, document_id: int) -> None:
        """
        Delete a document's file from disk and remove its metadata from the database.

        Args:
            document_id: ID of the document to delete.

        Raises:
            ValueError: If document_id does not exist.
        """
        doc = self.get_document(document_id)  # raises ValueError if not found

        file_path = Path(doc["file_path"])
        if file_path.exists():
            file_path.unlink()
            logger.info("delete_document() — removed file %s", file_path)
        else:
            logger.warning(
                "delete_document() — file not on disk: %s (removing metadata anyway)",
                file_path,
            )

        with self._conn() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            conn.commit()

        logger.info("delete_document() — removed metadata for id=%d", document_id)

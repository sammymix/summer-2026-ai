"""
conversation_store.py — SQLite-backed conversation logger.

Stores chatbot sessions and messages for later review.
Database file: data/conversations.db (created automatically).
"""

import sqlite3
from pathlib import Path
from modules.pricing import INPUT_PER_TOKEN, OUTPUT_PER_TOKEN
DB_PATH = Path(__file__).parent.parent / "data" / "conversations.db"

# Pricing constants (USD per token)
_INPUT_COST_PER_TOKEN = INPUT_PER_TOKEN
_OUTPUT_COST_PER_TOKEN = OUTPUT_PER_TOKEN


def _get_connection(db_path = DB_PATH) -> sqlite3.Connection:
    """Return a connection with row_factory set to sqlite3.Row."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db(conn: sqlite3.Connection) -> None:
    """Create tables if they do not exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            system_prompt TEXT    NOT NULL,
            document_id   INTEGER,
            created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS messages (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id    INTEGER NOT NULL REFERENCES sessions(id),
            role          TEXT    NOT NULL,
            content       TEXT    NOT NULL,
            input_tokens  INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
        );
    """)
    conn.commit()


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns introduced after the initial schema without data loss."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "document_id" not in existing:
        conn.execute("ALTER TABLE sessions ADD COLUMN document_id INTEGER")
        conn.commit()


class ConversationStore:
    """Persist chatbot sessions and messages in a local SQLite database."""

    def __init__(self, db_path = DB_PATH) -> None:
        """
        Initialise the store and ensure the schema exists.

        Args:
            db_path: Path to the SQLite file. Created (with parent dirs)
                     automatically if absent.
        """
        self._db_path = db_path
        # For :memory: DBs, each connect() creates a new blank database, so we
        # must reuse a single connection for the lifetime of the store.
        if db_path == ":memory:":
            self._mem_conn = _get_connection(":memory:")
            _init_db(self._mem_conn)
            _migrate(self._mem_conn)
        else:
            self._mem_conn = None
            with _get_connection(self._db_path) as conn:
                _init_db(conn)
                _migrate(conn)

    def _conn(self):
        """Return the appropriate connection for this store."""
        if self._mem_conn is not None:
            return self._mem_conn
        return _get_connection(self._db_path)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def create_session(self, system_prompt: str, document_id: int | None = None) -> int:
        """
        Open a new conversation session.

        Args:
            system_prompt: The system prompt used for this session.
            document_id:   Optional ID of the document this session is about.
                           None for plain chat sessions.

        Returns:
            The integer session_id of the newly created session.
        """
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO sessions (system_prompt, document_id) VALUES (?, ?)",
                (system_prompt, document_id),
            )
            conn.commit()
            return cur.lastrowid

    def add_message(
        self,
        session_id: int,
        role: str,
        content: str,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        """
        Append a message to an existing session.

        Args:
            session_id:    ID returned by create_session().
            role:          "user" or "assistant".
            content:       Raw message text.
            input_tokens:  Input token count for this turn.
            output_tokens: Output token count for this turn.

        Raises:
            ValueError: If session_id does not exist.
        """
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"session_id {session_id} does not exist")
            conn.execute(
                """
                INSERT INTO messages
                    (session_id, role, content, input_tokens, output_tokens)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, role, content, input_tokens, output_tokens),
            )
            conn.commit()

    def get_session(self, session_id: int) -> list[dict]:
        """
        Return all messages for a session in chronological order.

        Args:
            session_id: ID of the session to retrieve.

        Returns:
            List of dicts with keys: id, session_id, role, content,
            input_tokens, output_tokens, created_at.

        Raises:
            ValueError: If session_id does not exist.
        """
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"session_id {session_id} does not exist")
            rows = conn.execute(
                """
                SELECT id, session_id, role, content,
                       input_tokens, output_tokens, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY id ASC
                """,
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_sessions(self) -> list[dict]:
        """
        Return summary metadata for every session.

        Returns:
            List of dicts with keys: id, system_prompt, created_at,
            message_count, total_input_tokens, total_output_tokens.
        """
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    s.id,
                    s.system_prompt,
                    s.created_at,
                    COUNT(m.id)              AS message_count,
                    COALESCE(SUM(m.input_tokens),  0) AS total_input_tokens,
                    COALESCE(SUM(m.output_tokens), 0) AS total_output_tokens
                FROM sessions s
                LEFT JOIN messages m ON m.session_id = s.id
                GROUP BY s.id
                ORDER BY s.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_sessions_for_document(self, document_id: int) -> list[dict]:
        """
        Return all sessions associated with a given document_id.

        Args:
            document_id: The document ID to filter by.

        Returns:
            List of session dicts ordered by created_at descending.
            Empty list if no sessions exist for that document_id.
        """
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM sessions WHERE document_id = ? ORDER BY created_at DESC",
                (document_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_total_cost_estimate(self, session_id: int) -> float:
        """
        Estimate the USD cost of a session based on token usage.

        Formula: input_tokens * 0.000003 + output_tokens * 0.000015

        Args:
            session_id: ID of the session to price.

        Returns:
            Estimated cost in USD (float).

        Raises:
            ValueError: If session_id does not exist.
        """
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"session_id {session_id} does not exist")
            totals = conn.execute(
                """
                SELECT
                    COALESCE(SUM(input_tokens),  0) AS total_input,
                    COALESCE(SUM(output_tokens), 0) AS total_output
                FROM messages
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
            return (
                totals["total_input"] * _INPUT_COST_PER_TOKEN
                + totals["total_output"] * _OUTPUT_COST_PER_TOKEN
            )

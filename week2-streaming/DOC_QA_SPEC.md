# Document Q&A Feature Spec

## What it does
Users upload a PDF through the browser. They can then ask questions 
about it. Claude answers using the document as context.
Responses stream word by word.

## New endpoints

### POST /documents/upload
- Accepts: multipart/form-data with file field
- Validates: PDF only, max 10MB, max ~50 pages (token check)
- Saves: file to data/uploads/, metadata to SQLite
- Returns: {"document_id": int, "filename": str, "pages_estimated": int, "token_estimate": int}

### POST /documents/{document_id}/chat
- Accepts: {"message": str, "history": [...]}
- Loads PDF from disk, encodes to base64
- Builds message with document block + question
- Streams response via SSE
- Same format as POST /chat

### GET /documents
- Returns list of uploaded documents with metadata
- {"documents": [{"id", "filename", "uploaded_at", "token_estimate"}]}

### DELETE /documents/{document_id}
- Deletes file from disk and metadata from SQLite
- Returns 204 No Content

## New module: modules/document_store.py
Class: DocumentStore
- save_document(filename, file_bytes) -> int (document_id)
- get_document(document_id) -> dict (metadata + file_path)
- list_documents() -> list[dict]
- delete_document(document_id) -> None
- Validates PDF magic bytes (starts with %PDF)
- Token estimation: (file_size_bytes / 1000) * 1.5 (rough heuristic)

## Frontend additions to static/index.html
- File upload button above the chat input
- Show uploaded document name when active
- "Clear document" button
- When document is active, POST /documents/{id}/chat instead of POST /chat
- Show document token estimate in status bar
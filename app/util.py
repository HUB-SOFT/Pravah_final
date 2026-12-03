"""Small shared helpers."""
from uuid import uuid4


def tmp_code() -> str:
    """A collision-free placeholder for a human-readable code column.

    Rows get their final ``code`` (e.g. ``P-2041``) from their primary key
    immediately after the first flush, so the column is never NULL and never
    collides while the row is being inserted.
    """
    return f"tmp-{uuid4().hex[:10]}"

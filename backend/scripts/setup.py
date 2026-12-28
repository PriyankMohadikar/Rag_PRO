"""One command to get the cloud side ready: tables, file bucket and the sample library. Safe to run again.

    python -m scripts.setup
"""

import asyncio
import sys

from app.core.config import REPO_DIR, get_settings
from app.core.container import open_container
from app.core.errors import MemoraError
from app.db.migrate import migrate
from app.providers.storage import SupabaseStorage

LIBRARY = {
    "Employee Handbook": "employee-handbook.pdf",
    "Fathom 3 Field Manual": "fathom-3-field-manual.pdf",
    "Travel and Expenses Policy": "travel-and-expenses.pdf",
}


async def main() -> None:
    settings = get_settings()
    missing = [n for n in ("database_url", "gemini_api_key") if not getattr(settings, n)]
    if missing:
        sys.exit(f"Fill in {', '.join(n.upper() for n in missing)} in backend/.env first.")
    if not (settings.groq_api_key or settings.openrouter_api_key):
        print("Note: no GROQ_API_KEY or OPENROUTER_API_KEY, so only Gemini will write answers.")
    async with open_container(settings) as services:
        async with services.pool.acquire() as connection:
            applied = await migrate(connection)
        print("Tables:", ", ".join(applied) or "already up to date")
        if isinstance(services.storage, SupabaseStorage):
            await services.storage.ensure_bucket()
            print("Files: Supabase Storage is ready")
        else:
            print("Files: SUPABASE_URL or SUPABASE_SECRET_KEY is empty, so files go in backend/.storage")
        for name, filename in LIBRARY.items():
            added = await services.ingestion.add_to_library(name, REPO_DIR / "sample-docs" / filename)
            print(f"{name}: {'added' if added else 'already there'}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except MemoraError as error:
        sys.exit(str(error))

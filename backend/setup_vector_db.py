from __future__ import annotations

import json

from app.services.naive_rag import DEFAULT_PDF_PATH, INDEX_DIR, ensure_vector_store


def main() -> None:
    store = ensure_vector_store(INDEX_DIR)
    manifest_path = INDEX_DIR / "manifest.json"
    manifest = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    print(
        json.dumps(
            {
                "status": "ready",
                "pdf_path": str(DEFAULT_PDF_PATH),
                "index_dir": str(INDEX_DIR),
                "vector_store_type": store.__class__.__name__,
                "manifest": manifest,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

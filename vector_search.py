"""
Stretch goal: ChromaDB semantic search over staple foods.
"""

from __future__ import annotations


class FoodSearchIndex:
    def search(self, query: str, limit: int = 10) -> list[dict]:
        raise NotImplementedError(
            "Vector search is a stretch feature and is not implemented yet."
        )
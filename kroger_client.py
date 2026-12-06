"""Kroger Public API client (OAuth 2.0 client credentials)."""

from __future__ import annotations

import base64
import json
import logging
from typing import Any

import requests

from config import Config
from database import cache_age_seconds, cache_get_entry, cache_get_fresh, cache_get_stale, cache_set

logger = logging.getLogger(__name__)

KROGER_API_BASE = "https://api.kroger.com/v1"
TOKEN_URL = f"{KROGER_API_BASE}/connect/oauth2/token"
LOCATIONS_URL = f"{KROGER_API_BASE}/locations"
PRODUCTS_URL = f"{KROGER_API_BASE}/products"

REQUEST_TIMEOUT_SECONDS = 15
TOKEN_EXPIRY_BUFFER_SECONDS = 60
LOCATIONS_CACHE_TTL_SECONDS = 7 * 24 * 60 * 60
PRODUCTS_CACHE_TTL_SECONDS = 24 * 60 * 60

TOKEN_CACHE_KEY = "kroger:token"


class KrogerClientError(Exception):
    """Kroger client misconfiguration or unrecoverable API failure."""


class KrogerClient:
    """
    Requests and caches OAuth tokens; refreshes before expiry.
    Kroger API keys belong in .env only.
    """

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
    ) -> None:
        self.client_id = (
            client_id if client_id is not None else Config.KROGER_CLIENT_ID
        ).strip()
        self.client_secret = (
            client_secret if client_secret is not None else Config.KROGER_CLIENT_SECRET
        ).strip()

    def _require_credentials(self) -> None:
        if not self.client_id or not self.client_secret:
            raise KrogerClientError(
                "KROGER_CLIENT_ID and KROGER_CLIENT_SECRET must be set in the environment."
            )

    @staticmethod
    def _locations_cache_key(zip_code: str) -> str:
        return f"kroger:locations:{zip_code.strip()}"

    @staticmethod
    def _products_cache_key(location_id: str, term: str) -> str:
        normalized = term.strip().lower()
        return f"kroger:products:{location_id}:{normalized}"

    def _ensure_token(self, force_refresh: bool = False) -> str:
        """Return a valid Bearer access token, using SQLite cache when possible."""
        self._require_credentials()

        if not force_refresh:
            entry = cache_get_entry(TOKEN_CACHE_KEY)
            if entry is not None:
                body, fetched_at = entry
                token_payload = json.loads(body)
                expires_in = int(token_payload.get("expires_in", 0))
                max_age = max(expires_in - TOKEN_EXPIRY_BUFFER_SECONDS, 0)
                if cache_age_seconds(fetched_at) <= max_age:
                    token = token_payload.get("access_token")
                    if token:
                        logger.debug("Kroger OAuth token from cache")
                        return str(token)

        logger.info("Kroger OAuth token POST (refresh)")
        auth_bytes = f"{self.client_id}:{self.client_secret}".encode("utf-8")
        auth_header = base64.b64encode(auth_bytes).decode("ascii")

        try:
            response = requests.post(
                TOKEN_URL,
                headers={
                    "Authorization": f"Basic {auth_header}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "client_credentials", "scope": "product.compact"},
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            stale = cache_get_stale(TOKEN_CACHE_KEY)
            if stale is not None:
                token = json.loads(stale).get("access_token")
                if token:
                    logger.warning("Using stale Kroger token after refresh failed: %s", exc)
                    return str(token)
            raise KrogerClientError(f"Kroger token request failed: {exc}") from exc

        cache_set(TOKEN_CACHE_KEY, response.text)
        token = response.json().get("access_token")
        if not token:
            raise KrogerClientError("Kroger token response missing access_token.")
        logger.debug("Kroger OAuth token obtained and cached")
        return str(token)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._ensure_token()}"}

    def _get_json(
        self,
        url: str,
        params: dict[str, Any],
        cache_key: str,
        cache_ttl_seconds: int,
    ) -> dict[str, Any] | None:
        cached = cache_get_fresh(cache_key, cache_ttl_seconds)
        if cached is not None:
            logger.debug("Kroger GET cache hit %s", cache_key)
            return json.loads(cached)

        logger.info("Kroger GET %s params=%s", url, {k: v for k, v in params.items()})
        try:
            response = requests.get(
                url,
                headers=self._auth_headers(),
                params=params,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            if response.status_code == 401:
                self._ensure_token(force_refresh=True)
                response = requests.get(
                    url,
                    headers=self._auth_headers(),
                    params=params,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
            response.raise_for_status()
        except requests.RequestException as exc:
            logger.warning("Kroger GET failed %s: %s", url, exc)
            stale = cache_get_stale(cache_key)
            if stale is not None:
                logger.info("Using stale Kroger cache for %s", cache_key)
                return json.loads(stale)
            return None

        cache_set(cache_key, response.text)
        logger.debug("Kroger GET cached %s", cache_key)
        return response.json()

    @staticmethod
    def _normalize_location(loc: dict[str, Any], fallback_zip: str) -> dict[str, Any]:
        address = loc.get("address") or {}
        return {
            "location_id": str(loc.get("locationId", "")),
            "name": str(loc.get("name", "")),
            "chain": str(loc.get("chain") or ""),
            "city": str(address.get("city", "")),
            "state": str(address.get("state", "")),
            "zip_code": str(address.get("zipCode", fallback_zip)),
        }

    def find_location_near_zip(
        self, zip_code: str, radius_miles: int = 25, limit: int = 1
    ) -> dict[str, Any] | None:
        """
        Return the nearest store for a ZIP code.

        Keys: location_id, name, chain, city, state, zip_code.
        Empty API results are not cached (so radius changes can succeed later).
        """
        zip_clean = zip_code.strip()
        if not zip_clean:
            raise ValueError("zip_code is required.")

        cache_key = self._locations_cache_key(zip_clean)
        cached = cache_get_fresh(cache_key, LOCATIONS_CACHE_TTL_SECONDS)
        if cached is not None:
            locations = json.loads(cached).get("data") or []
            if locations:
                logger.debug("Kroger locations cache hit zip=%s", zip_clean)
                return self._normalize_location(locations[0], zip_clean)

        logger.info("Kroger locations GET zip=%s radius=%s", zip_clean, radius_miles)
        params = {
            "filter.zipCode.near": zip_clean,
            "filter.radiusInMiles": radius_miles,
            "filter.limit": limit,
        }

        try:
            response = requests.get(
                LOCATIONS_URL,
                headers=self._auth_headers(),
                params=params,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            if response.status_code == 401:
                self._ensure_token(force_refresh=True)
                response = requests.get(
                    LOCATIONS_URL,
                    headers=self._auth_headers(),
                    params=params,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
            response.raise_for_status()
        except requests.RequestException as exc:
            logger.warning("Kroger locations failed for zip=%s: %s", zip_clean, exc)
            stale = cache_get_stale(cache_key)
            if stale is not None:
                locations = json.loads(stale).get("data") or []
                if locations:
                    return self._normalize_location(locations[0], zip_clean)
            return None

        payload = response.json()
        locations = payload.get("data") or []
        if not locations:
            return None

        cache_set(cache_key, response.text)
        loc = self._normalize_location(locations[0], zip_clean)
        logger.info(
            "Kroger store for zip=%s: %s (%s)",
            zip_clean,
            loc.get("name"),
            loc.get("location_id"),
        )
        return loc

    def search_products(
        self, term: str, location_id: str, limit: int = 5
    ) -> list[dict[str, Any]]:
        """
        Search products by term at a store location.

        Each result includes product_id, description, size, price_usd.
        """
        if not location_id:
            raise ValueError("location_id is required.")
        if not term or not term.strip():
            raise ValueError("term is required.")

        cache_key = self._products_cache_key(location_id, term)
        params = {
            "filter.term": term.strip(),
            "filter.locationId": location_id,
            "filter.limit": limit,
        }
        payload = self._get_json(PRODUCTS_URL, params, cache_key, PRODUCTS_CACHE_TTL_SECONDS)
        if not payload:
            return []

        return self._normalize_products(payload)

    @staticmethod
    def _normalize_products(payload: dict[str, Any]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for product in payload.get("data") or []:
            description = str(product.get("description", ""))
            product_id = str(product.get("productId", ""))
            for item in product.get("items") or []:
                price_usd = KrogerClient._extract_price_usd(item)
                if price_usd is None:
                    continue
                results.append(
                    {
                        "product_id": product_id,
                        "item_id": str(item.get("itemId", "")),
                        "description": description,
                        "size": str(item.get("size", "")),
                        "price_usd": price_usd,
                    }
                )
        return results

    @staticmethod
    def _extract_price_usd(item: dict[str, Any]) -> float | None:
        price = item.get("price")
        if not isinstance(price, dict):
            return None
        for key in ("promo", "regular"):
            value = price.get(key)
            if value is not None:
                return float(value)
        return None

    def find_product(self, term: str, location_id: str) -> dict[str, Any] | None:
        """Return the first product with a known price, or None."""
        products = self.search_products(term, location_id, limit=5)
        return products[0] if products else None
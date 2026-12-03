"""The providers' own list prices for the cloud AI models a person links (Option 1).

AIOS adds nothing to them: costs shown in AIOS are estimates from these prices, and the provider's
bill is the real figure. The prices are not written in the code: they come from one small dated
file. The app ships with a copy (``provider_prices.json``) so prices show without internet; a
newer copy downloaded from AIOS's price feed (``FEED_URL``) is kept in the data folder and wins.

If the list on this computer is more than 30 days old and a newer one cannot be fetched, the app
says the prices may be out of date and estimates carry on with the old prices.
"""

import json
import threading
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from aios_backend import net
from aios_common.logging import get_logger, log_event

log = get_logger("prices")

BUNDLED = Path(__file__).with_name("provider_prices.json")
STALE_AFTER = timedelta(days=30)
# Where AIOS publishes the price list: on its own update feed host, already on the network
# allowlist (net.ALLOWLIST "update-feed"; the hostname is a placeholder until B-06 records it).
# Who checks the prices each week is still to decide. None switches fetching off.
FEED_URL: str | None = "https://updates.example.eu/aios/provider_prices.json"
MAX_FEED_BYTES = 256 * 1024
# An automatic check (the list is stale) is tried at most this often; Check again always tries.
RETRY_AFTER = timedelta(hours=24)
# Tests pass a transport instead of the network.
transport: net.Transport | None = None


@dataclass(frozen=True)
class ModelPrice:
    id: str
    name: str
    price_in: float  # US dollars per million tokens read
    price_out: float  # US dollars per million tokens written
    match: tuple[str, ...] = ()  # model id prefixes the provider lists for the same model

    def fits(self, model_id: str) -> bool:
        return model_id == self.id or any(model_id.startswith(p) for p in self.match)


@dataclass(frozen=True)
class ProviderPrices:
    id: str
    provider: str
    prices_url: str
    keys_url: str
    keys_site: str
    headline: str | None
    note: str | None
    models: tuple[ModelPrice, ...]


@dataclass(frozen=True)
class PriceList:
    checked: date
    providers: dict[str, ProviderPrices]

    def stale(self, today: date | None = None) -> bool:
        return (today or datetime.now(UTC).date()) - self.checked > STALE_AFTER

    def model(self, resource_id: str, model_id: str) -> ModelPrice | None:
        found = self.providers.get(resource_id)
        if found is None:
            return None
        return next((m for m in found.models if m.fits(model_id)), None)

    def price(self, resource_id: str, model_id: str) -> tuple[float | None, float | None]:
        found = self.model(resource_id, model_id)
        return (found.price_in, found.price_out) if found else (None, None)


def parse(data: Any) -> PriceList:
    """A price list from its JSON form; raises ValueError for anything unexpected."""
    if not isinstance(data, dict) or data.get("version") != 1 or data.get("currency") != "USD":
        raise ValueError("price list")
    checked = date.fromisoformat(str(data["checked"]))
    providers: dict[str, ProviderPrices] = {}
    for rid, p in dict(data["providers"]).items():
        models = tuple(
            ModelPrice(
                id=str(m["id"]),
                name=str(m["name"]),
                price_in=float(m["in"]),
                price_out=float(m["out"]),
                match=tuple(str(x) for x in m.get("match", ())),
            )
            for m in p["models"]
        )
        if any(not 0 <= v <= 10_000 for m in models for v in (m.price_in, m.price_out)):
            raise ValueError("price")
        providers[str(rid)] = ProviderPrices(
            id=str(rid),
            provider=str(p["provider"]),
            prices_url=str(p["prices_url"]),
            keys_url=str(p["keys_url"]),
            keys_site=str(p["keys_site"]),
            headline=str(p["headline"]) if p.get("headline") else None,
            note=str(p["note"]) if p.get("note") else None,
            models=models,
        )
    return PriceList(checked=checked, providers=providers)


_lock = threading.Lock()
_current: PriceList | None = None
_downloaded: Path | None = None  # the data folder's copy, set at start-up


def use_folder(folder: Path) -> None:
    """Where a downloaded price list is kept (the data folder). Read at the next ``current``."""
    global _downloaded, _current
    with _lock:
        _downloaded = folder / "provider_prices.json"
        _current = None


def _load(path: Path) -> PriceList | None:
    try:
        return parse(json.loads(path.read_text("utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def current() -> PriceList:
    """The newest price list on this computer: a downloaded copy if it is newer, else the one
    that ships with the app."""
    global _current
    with _lock:
        if _current is None:
            bundled = _load(BUNDLED)
            if bundled is None:  # the shipped file is part of the build; a test checks it parses
                raise RuntimeError("the bundled price list cannot be read")
            downloaded = _load(_downloaded) if _downloaded is not None else None
            _current = (
                downloaded if downloaded and downloaded.checked > bundled.checked else bundled
            )
        return _current


_last_try: datetime | None = None


def _fetch(url: str) -> bytes:
    with (
        net.outbound_client(
            net.Allowlist(), timeout=net.Timeout(10.0), transport=transport
        ) as client,
        client.stream("GET", url) as resp,
    ):
        resp.raise_for_status()
        body = b""
        for chunk in resp.iter_bytes():
            body += chunk
            if len(body) > MAX_FEED_BYTES:
                raise ValueError("price list too large")
        return body


def check_again() -> bool:
    """Try to fetch a newer price list from AIOS's feed. True if a newer one was stored in the
    data folder. Any failure (offline, refused, a bad file) keeps the list already here."""
    global _current, _last_try
    _last_try = datetime.now(UTC)
    if FEED_URL is None:
        log_event(log, "price_check_no_feed")
        return False
    try:
        fetched = parse(json.loads(_fetch(FEED_URL)))
    except (net.HTTPError, net.HostNotAllowed, ValueError, KeyError, TypeError, OSError):
        log_event(log, "price_check_failed")
        return False
    if fetched.checked <= current().checked or _downloaded is None:
        log_event(log, "price_check_no_newer")
        return False
    try:
        _downloaded.parent.mkdir(parents=True, exist_ok=True)
        part = _downloaded.with_suffix(".part")
        part.write_text(json.dumps(_as_json(fetched)), "utf-8")
        part.replace(_downloaded)
    except OSError:
        log_event(log, "price_check_not_stored")
        return False
    with _lock:
        _current = None
    log_event(log, "price_list_updated")
    return True


def check_if_stale(allowed: bool, wait: bool = False) -> None:
    """The automatic check: only when the list here is stale, the person allows checks for
    updates (``allowed``), and no check was tried in the last day. It runs in the background, so
    reading the prices never waits for the network (offline, it would wait for the timeout);
    the newer list shows the next time the prices are read. ``wait``: tests."""
    global _last_try
    if not allowed or not current().stale():
        return
    with _lock:
        if _last_try is not None and datetime.now(UTC) - _last_try < RETRY_AFTER:
            return
        _last_try = datetime.now(UTC)  # one check at a time, at most once a day
    worker = threading.Thread(target=check_again, name="price-check", daemon=True)
    worker.start()
    if wait:
        worker.join()


def _as_json(found: PriceList) -> dict[str, Any]:
    """A price list in the form ``parse`` reads, to keep a downloaded copy."""
    return {
        "version": 1,
        "currency": "USD",
        "checked": found.checked.isoformat(),
        "providers": {
            p.id: {
                "provider": p.provider,
                "prices_url": p.prices_url,
                "keys_url": p.keys_url,
                "keys_site": p.keys_site,
                "headline": p.headline,
                "note": p.note,
                "models": [
                    {
                        "id": m.id,
                        "name": m.name,
                        "in": m.price_in,
                        "out": m.price_out,
                        "match": list(m.match),
                    }
                    for m in p.models
                ],
            }
            for p in found.providers.values()
        },
    }


def model_prices(
    resource_id: str,
    model_ids: list[str] | tuple[str, ...],
    overrides: dict[str, tuple[float | None, float | None]] | None = None,
) -> dict[str, tuple[float | None, float | None]]:
    """Each model's price per million tokens (read, written): the provider's list price; an
    operator's own price for a model (``aios-backend resource price --model``) wins."""
    found = current()
    out: dict[str, tuple[float | None, float | None]] = {}
    for mid in model_ids:
        own = (overrides or {}).get(mid, (None, None))
        out[mid] = own if own != (None, None) else found.price(resource_id, mid)
    return out

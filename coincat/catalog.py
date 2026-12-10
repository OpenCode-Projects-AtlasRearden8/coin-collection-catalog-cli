"""Catalog storage, totals, exports, and optional description requests."""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Iterable
from urllib import error as urlerror
from urllib import request as urlrequest

urlopen = urlrequest.urlopen

CENT = Decimal("0.01")
EXPORT_FIELDS = [
    "id",
    "country",
    "denomination",
    "year",
    "mint_mark",
    "grade",
    "series",
    "purchase_price",
    "estimated_value",
    "notes",
    "description",
]


class CatalogError(Exception):
    """Raised when catalog input, storage, or a description request fails."""


def _required_text(value: Any, label: str) -> str:
    text = str(value).strip() if value is not None else ""
    if not text:
        raise CatalogError(f"{label} is required")
    return text


def normalize_price(value: Any, label: str) -> str | None:
    """Validate a user-entered price and return it as a two-decimal string."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    cleaned = text.replace("$", "").replace(",", "").strip()
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise CatalogError(f"{label} must be a number, for example 18.50") from exc
    if not amount.is_finite():
        raise CatalogError(f"{label} must be a finite number")
    if amount < 0:
        raise CatalogError(f"{label} cannot be negative")
    return str(amount.quantize(CENT, rounding=ROUND_HALF_UP))


def as_money(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0.00")
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise CatalogError(f"stored price is not a number: {value!r}") from exc


def format_money(value: Any) -> str:
    return f"${as_money(value):,.2f}"


def build_coin(
    *,
    country: Any,
    denomination: Any,
    year: Any,
    grade: Any,
    mint_mark: Any = "",
    series: Any = "",
    purchase_price: Any = None,
    estimated_value: Any = None,
    notes: Any = "",
) -> dict[str, Any]:
    """Validate catalog fields and return a new coin record without an id."""
    return {
        "country": _required_text(country, "country"),
        "denomination": _required_text(denomination, "denomination"),
        "year": _required_text(year, "year"),
        "mint_mark": str(mint_mark or "").strip(),
        "grade": _required_text(grade, "grade"),
        "series": str(series or "").strip() or "Uncategorized",
        "purchase_price": normalize_price(purchase_price, "purchase price"),
        "estimated_value": normalize_price(estimated_value, "estimated value"),
        "notes": str(notes or "").strip(),
        "description": "",
        "added": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }


class Catalog:
    """A JSON-backed collection stored in one local file."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path).expanduser()
        self._data = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"version": 1, "coins": []}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CatalogError(f"could not read catalog {self.path}: {exc}") from exc
        if not isinstance(raw, dict) or not isinstance(raw.get("coins"), list):
            raise CatalogError(f"catalog {self.path} is not a valid coincat file")
        for coin in raw["coins"]:
            if not isinstance(coin, dict) or not isinstance(coin.get("id"), int):
                raise CatalogError(f"catalog {self.path} contains a malformed coin record")
        raw.setdefault("version", 1)
        return raw

    def save(self) -> None:
        payload = json.dumps(self._data, indent=2, ensure_ascii=False) + "\n"
        tmp_name: str | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=self.path.name + ".",
                suffix=".tmp",
                dir=str(self.path.parent),
            )
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except OSError as exc:
            if tmp_name is not None and os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            raise CatalogError(f"could not save catalog {self.path}: {exc}") from exc

    @property
    def coins(self) -> list[dict[str, Any]]:
        return self._data["coins"]

    def add(self, coin: dict[str, Any]) -> dict[str, Any]:
        ids = [item["id"] for item in self.coins]
        record = dict(coin)
        record["id"] = max(ids, default=0) + 1
        self.coins.append(record)
        self.save()
        return record

    def get(self, coin_id: int) -> dict[str, Any]:
        for coin in self.coins:
            if coin["id"] == coin_id:
                return coin
        raise CatalogError(f"no coin with id {coin_id}")

    def remove(self, coin_id: int) -> dict[str, Any]:
        coin = self.get(coin_id)
        self.coins.remove(coin)
        self.save()
        return coin

    def set_description(self, coin_id: int, description: str) -> dict[str, Any]:
        coin = self.get(coin_id)
        coin["description"] = description.strip()
        self.save()
        return coin

    def totals(self) -> dict[str, Any]:
        purchase = Decimal("0.00")
        estimated = Decimal("0.00")
        valued = 0
        for coin in self.coins:
            purchase += as_money(coin.get("purchase_price"))
            if coin.get("estimated_value") not in (None, ""):
                estimated += as_money(coin.get("estimated_value"))
                valued += 1
        return {
            "coins": len(self.coins),
            "purchase": purchase,
            "estimated": estimated,
            "valued": valued,
            "unvalued": len(self.coins) - valued,
        }

    def series_summary(self) -> list[dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = {}
        for coin in self.coins:
            label = str(coin.get("series") or "Uncategorized")
            key = label.casefold()
            group = groups.setdefault(
                key,
                {
                    "series": label,
                    "coins": 0,
                    "purchase": Decimal("0.00"),
                    "estimated": Decimal("0.00"),
                },
            )
            group["coins"] += 1
            group["purchase"] += as_money(coin.get("purchase_price"))
            group["estimated"] += as_money(coin.get("estimated_value"))
        return sorted(
            groups.values(),
            key=lambda group: (-group["coins"], group["series"].casefold()),
        )


def coins_to_csv(coins: Iterable[dict[str, Any]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=EXPORT_FIELDS, lineterminator="\n")
    writer.writeheader()
    for coin in coins:
        writer.writerow(
            {
                field: "" if coin.get(field) is None else coin.get(field)
                for field in EXPORT_FIELDS
            }
        )
    return output.getvalue()


def _markdown_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("\r\n", " ")
        .replace("\n", " ")
        .replace("\r", " ")
    )


def coins_to_markdown(coins: Iterable[dict[str, Any]], totals: dict[str, Any]) -> str:
    lines = [
        "# Coin catalog",
        "",
        f"Coins: {totals['coins']}",
        f"Purchase total: {format_money(totals['purchase'])}",
        f"Estimated value (user-entered): {format_money(totals['estimated'])}",
        f"Coins with an estimate: {totals['valued']}",
        "",
        "| ID | Year | Country | Denomination | Mint | Grade | Series | Purchase | Estimate | Notes | Description |",
        "|---:|---|---|---|---|---|---|---:|---:|---|---|",
    ]
    for coin in coins:
        row = [
            coin.get("id", ""),
            coin.get("year", ""),
            coin.get("country", ""),
            coin.get("denomination", ""),
            coin.get("mint_mark", ""),
            coin.get("grade", ""),
            coin.get("series", ""),
            format_money(coin.get("purchase_price"))
            if coin.get("purchase_price") not in (None, "")
            else "",
            format_money(coin.get("estimated_value"))
            if coin.get("estimated_value") not in (None, "")
            else "",
            coin.get("notes", ""),
            coin.get("description", ""),
        ]
        lines.append("| " + " | ".join(_markdown_cell(cell) for cell in row) + " |")
    return "\n".join(lines) + "\n"


def build_description_prompt(coin: dict[str, Any]) -> str:
    facts = [
        f"Country: {coin.get('country', '')}",
        f"Denomination: {coin.get('denomination', '')}",
        f"Year: {coin.get('year', '')}",
        f"Mint mark: {coin.get('mint_mark') or 'none'}",
        f"Grade: {coin.get('grade', '')}",
        f"Series: {coin.get('series', '')}",
        f"Collector notes: {coin.get('notes') or 'none'}",
    ]
    return (
        "Write a concise, plain-English catalog description (2-3 sentences) for "
        "the coin below. Use only the facts provided. Do not estimate value, "
        "authenticity, or condition beyond the stated grade, and do not give "
        "appraisal or financial advice. Do not invent details.\n\n"
        + "\n".join(facts)
    )


def request_description(
    coin: dict[str, Any],
    *,
    api_base: str,
    model: str,
    api_key: str | None = None,
    timeout: float = 60.0,
) -> str:
    base = (api_base or "").strip().rstrip("/")
    if not base:
        raise CatalogError("API base URL is empty")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You write catalog descriptions for collectors. Be factual, "
                    "plain, and brief. Never appraise value or give financial advice."
                ),
            },
            {"role": "user", "content": build_description_prompt(coin)},
        ],
        "temperature": 0.2,
        "stream": False,
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urlrequest.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urlerror.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace").strip()
        except Exception:
            pass
        suffix = f": {detail[:300]}" if detail else ""
        raise CatalogError(
            f"description service returned HTTP {exc.code}{suffix}"
        ) from exc
    except (urlerror.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise CatalogError(
            f"could not reach description service at {url}: {reason}"
        ) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CatalogError("description service returned invalid JSON") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise CatalogError(
            "description service response had no choices[0].message.content"
        ) from exc
    if not isinstance(content, str) or not content.strip():
        raise CatalogError("description service returned an empty description")
    return content.strip()

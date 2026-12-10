import json
from decimal import Decimal

import pytest

import coincat.catalog as catalog_module
from coincat.catalog import (
    Catalog,
    CatalogError,
    build_coin,
    build_description_prompt,
    coins_to_csv,
    coins_to_markdown,
    format_money,
    normalize_price,
    request_description,
)


def sample_coin(**overrides):
    values = dict(
        country="United States",
        denomination="10 cents",
        year="1916",
        mint_mark="D",
        grade="VG-8",
        series="Mercury Dime",
        purchase_price="18.00",
        estimated_value="35.00",
        notes="Estate lot; worn band.",
    )
    values.update(overrides)
    return build_coin(**values)


def test_normalize_price_handles_currency_and_rounding():
    assert normalize_price("$1,234.567", "purchase price") == "1234.57"
    assert normalize_price("", "purchase price") is None
    assert normalize_price(None, "purchase price") is None


@pytest.mark.parametrize("bad", ["-1", "abc", "NaN", "Infinity"])
def test_normalize_price_rejects_bad_values(bad):
    with pytest.raises(CatalogError):
        normalize_price(bad, "purchase price")


def test_build_coin_validates_and_defaults():
    coin = build_coin(
        country=" Canada ",
        denomination="25 cents",
        year="1967",
        grade="AU-50",
        mint_mark="",
        series="",
        notes="  ",
    )
    assert coin["country"] == "Canada"
    assert coin["mint_mark"] == ""
    assert coin["series"] == "Uncategorized"
    assert coin["notes"] == ""
    assert coin["purchase_price"] is None
    assert coin["added"].endswith("+00:00")
    for field in ("country", "denomination", "year", "grade"):
        with pytest.raises(CatalogError):
            build_coin(
                country="United States",
                denomination="1 dollar",
                year="1921",
                grade="MS-60",
            ) if field == "__never__" else build_coin(
                country="" if field == "country" else "United States",
                denomination="" if field == "denomination" else "1 dollar",
                year="" if field == "year" else "1921",
                grade="" if field == "grade" else "MS-60",
            )


def test_catalog_persists_adds_removes_and_ids(tmp_path):
    path = tmp_path / "nested" / "catalog.json"
    catalog = Catalog(path)
    first = catalog.add(sample_coin())
    second = catalog.add(sample_coin(denomination="25 cents", series="Washington Quarter"))
    assert (first["id"], second["id"]) == (1, 2)
    assert path.exists()

    reloaded = Catalog(path)
    assert [coin["id"] for coin in reloaded.coins] == [1, 2]
    removed = reloaded.remove(1)
    assert removed["country"] == "United States"
    assert [coin["id"] for coin in reloaded.coins] == [2]
    assert Catalog(path).add(sample_coin())["id"] == 3


def test_totals_and_series_grouping_are_arithmetic(tmp_path):
    catalog = Catalog(tmp_path / "catalog.json")
    catalog.add(sample_coin())
    catalog.add(sample_coin(estimated_value=None, purchase_price="8.00"))
    catalog.add(
        sample_coin(
            country="Canada",
            denomination="5 cents",
            year="1943",
            series="mercury dime",
            purchase_price="7.25",
            estimated_value="10.00",
        )
    )
    totals = catalog.totals()
    assert totals["coins"] == 3
    assert totals["purchase"] == Decimal("33.25")
    assert totals["estimated"] == Decimal("45.00")
    assert totals["valued"] == 2
    assert totals["unvalued"] == 1

    summary = catalog.series_summary()
    assert len(summary) == 1
    assert summary[0]["series"] == "Mercury Dime"
    assert summary[0]["coins"] == 3
    assert summary[0]["purchase"] == Decimal("33.25")


def test_format_money_and_csv_export(tmp_path):
    catalog = Catalog(tmp_path / "catalog.json")
    catalog.add(sample_coin(notes="Line one\nLine two, quoted"))
    text = coins_to_csv(catalog.coins)
    assert text.startswith("id,country,denomination,year,mint_mark,grade,series,")
    assert "1916" in text
    assert "Line one\nLine two, quoted" in text
    assert '"Line one\nLine two, quoted"' in text
    assert format_money("1234.5") == "$1,234.50"


def test_markdown_export_escapes_cells(tmp_path):
    catalog = Catalog(tmp_path / "catalog.json")
    coin = catalog.add(sample_coin(notes="A | B"))
    catalog.set_description(coin["id"], "Plain description")
    text = coins_to_markdown(catalog.coins, catalog.totals())
    assert "# Coin catalog" in text
    assert "Estimated value (user-entered): $35.00" in text
    assert "A \\| B" in text
    assert "Plain description" in text
    assert "| 1 | 1916 |" in text


def test_description_prompt_uses_facts_without_prices():
    prompt = build_description_prompt(sample_coin())
    assert "Country: United States" in prompt
    assert "Mint mark: D" in prompt
    assert "Estate lot" in prompt
    assert "Do not estimate value" in prompt
    assert "18.00" not in prompt
    assert "35.00" not in prompt


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self):
        return self.body


def test_request_description_posts_openai_compatible_payload(monkeypatch):
    calls = []
    body = json.dumps(
        {"choices": [{"message": {"content": "  A 1916 Mercury dime from Denver.  "}}]}
    ).encode("utf-8")

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))
        return FakeResponse(body)

    monkeypatch.setattr(catalog_module, "urlopen", fake_urlopen)
    description = request_description(
        sample_coin(),
        api_base="http://localhost:11434/v1/",
        model="llama3.2",
        timeout=5,
    )
    assert description == "A 1916 Mercury dime from Denver."
    request, timeout = calls[0]
    assert request.full_url == "http://localhost:11434/v1/chat/completions"
    assert timeout == 5
    payload = json.loads(request.data)
    assert payload["model"] == "llama3.2"
    assert payload["stream"] is False
    assert "1916" in payload["messages"][1]["content"]


def test_request_description_reports_unreachable_service(monkeypatch):
    def fake_urlopen(request, timeout):
        raise catalog_module.urlerror.URLError("connection refused")

    monkeypatch.setattr(catalog_module, "urlopen", fake_urlopen)
    with pytest.raises(CatalogError, match="could not reach"):
        request_description(
            sample_coin(), api_base="http://localhost:9/v1", model="test"
        )


def test_load_rejects_malformed_catalog(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(CatalogError, match="could not read"):
        Catalog(path)
    path.write_text(json.dumps({"coins": [{"country": "No id"}]}), encoding="utf-8")
    with pytest.raises(CatalogError, match="malformed"):
        Catalog(path)

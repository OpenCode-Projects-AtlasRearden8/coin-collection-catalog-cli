import json

import pytest

import coincat.cli as cli
from coincat.catalog import Catalog


def run(tmp_path, capsys, *args):
    code = cli.main(["--data", str(tmp_path / "catalog.json"), *args])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def add_coin(tmp_path, capsys, **overrides):
    args = {
        "country": "United States",
        "denomination": "10 cents",
        "year": "1916",
        "grade": "VG-8",
        "mint_mark": "D",
        "series": "Mercury Dime",
        "purchase_price": "18.00",
        "value": "35.00",
        "notes": "Estate lot",
    }
    args.update(overrides)
    command = ["add"]
    for key, value in args.items():
        command.extend([f"--{key.replace('_', '-')}", str(value)])
    return run(tmp_path, capsys, *command)


def test_cli_add_list_series_value_and_export(tmp_path, capsys):
    code, out, err = add_coin(tmp_path, capsys)
    assert code == 0
    assert "Added coin #1" in out
    assert err == ""

    add_coin(
        tmp_path,
        capsys,
        country="Canada",
        denomination="5 cents",
        year="1943",
        mint_mark="",
        series="Victory Nickel",
        purchase_price="7.25",
        value="10.00",
    )

    code, out, _ = run(tmp_path, capsys, "list")
    assert code == 0
    assert "Mercury Dime" in out
    assert "Victory Nickel" in out
    assert "$35.00" in out

    code, out, _ = run(tmp_path, capsys, "list", "--series", "mercury dime")
    assert code == 0
    assert "Mercury Dime" in out
    assert "Victory Nickel" not in out

    code, out, _ = run(tmp_path, capsys, "series")
    assert code == 0
    assert "Mercury Dime" in out
    assert "Victory Nickel" in out

    code, out, _ = run(tmp_path, capsys, "value")
    assert code == 0
    assert "Coins: 2" in out
    assert "Purchase total: $25.25" in out
    assert "Estimated collection value" in out
    assert "$45.00" in out
    assert "not an appraisal" in out

    csv_path = tmp_path / "exports" / "coins.csv"
    code, out, _ = run(
        tmp_path, capsys, "export", "--format", "csv", "--output", str(csv_path)
    )
    assert code == 0
    assert "Wrote 2 coins" in out
    assert "Mercury Dime" in csv_path.read_text(encoding="utf-8")

    code, out, _ = run(tmp_path, capsys, "export", "--format", "markdown")
    assert code == 0
    assert "# Coin catalog" in out
    assert "| 1 | 1916 |" in out


def test_cli_rejects_bad_values_and_missing_ids(tmp_path, capsys):
    code, out, err = add_coin(tmp_path, capsys, purchase_price="not-money")
    assert code == 1
    assert "purchase price must be a number" in err
    assert out == ""

    code, out, err = run(tmp_path, capsys, "remove", "99")
    assert code == 1
    assert "no coin with id 99" in err


def test_cli_remove_and_path(tmp_path, capsys):
    add_coin(tmp_path, capsys)
    code, out, _ = run(tmp_path, capsys, "remove", "1")
    assert code == 0
    assert "Removed coin #1" in out
    code, out, _ = run(tmp_path, capsys, "list")
    assert "No coins cataloged yet." in out
    code, out, _ = run(tmp_path, capsys, "path")
    assert code == 0
    assert out.strip().endswith("catalog.json")


def test_cli_describe_dry_run_does_not_need_network(tmp_path, capsys):
    add_coin(tmp_path, capsys)
    code, out, _ = run(tmp_path, capsys, "describe", "1", "--dry-run")
    assert code == 0
    assert "Write a concise" in out
    assert "Country: United States" in out


def test_cli_describe_saves_generated_text(tmp_path, capsys, monkeypatch):
    add_coin(tmp_path, capsys)

    def fake_request(coin, **kwargs):
        assert coin["id"] == 1
        assert kwargs["api_base"] == "http://example.test/v1"
        assert kwargs["model"] == "tiny-model"
        return "A 1916 Denver dime with a worn band."

    monkeypatch.setattr(cli, "request_description", fake_request)
    code, out, err = run(
        tmp_path,
        capsys,
        "describe",
        "1",
        "--api-base",
        "http://example.test/v1",
        "--model",
        "tiny-model",
    )
    assert code == 0
    assert "A 1916 Denver dime" in out
    assert "Saved description to coin #1." in err
    catalog = Catalog(tmp_path / "catalog.json")
    assert catalog.get(1)["description"] == "A 1916 Denver dime with a worn band."


def test_cli_export_to_stdout_is_valid_csv(tmp_path, capsys):
    add_coin(tmp_path, capsys, notes="has, comma")
    code, out, _ = run(tmp_path, capsys, "export")
    assert code == 0
    assert out.splitlines()[0].startswith("id,country,")
    assert '"has, comma"' in out


def test_cli_corrupt_catalog_reports_error(tmp_path, capsys):
    (tmp_path / "catalog.json").write_text(
        json.dumps({"coins": [{"id": "not-an-int"}]}), encoding="utf-8"
    )
    code = cli.main(["--data", str(tmp_path / "catalog.json"), "list"])
    captured = capsys.readouterr()
    assert code == 1
    assert "malformed coin record" in captured.err

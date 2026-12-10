"""Command-line interface for coincat."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .catalog import (
    Catalog,
    CatalogError,
    build_coin,
    build_description_prompt,
    coins_to_csv,
    coins_to_markdown,
    format_money,
    request_description,
)

DEFAULT_DATA = "catalog.json"
DEFAULT_API_BASE = "http://localhost:11434/v1"
DEFAULT_MODEL = "llama3.2"


def _env(name: str, fallback: str) -> str:
    value = os.environ.get(name)
    return value if value else fallback


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    widths = [len(str(header)) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(str(cell)))
    lines = [
        "  ".join(str(cell).ljust(widths[index]) for index, cell in enumerate(headers)).rstrip(),
        "  ".join("-" * width for width in widths),
    ]
    for row in rows:
        lines.append(
            "  ".join(
                str(cell).ljust(widths[index]) for index, cell in enumerate(row)
            ).rstrip()
        )
    return "\n".join(lines)


def _display_notes(value: Any) -> str:
    return str(value or "").replace("\r\n", " ").replace("\n", " ").replace("\r", " ")


def _cmd_add(args: argparse.Namespace, catalog: Catalog) -> int:
    coin = build_coin(
        country=args.country,
        denomination=args.denomination,
        year=args.year,
        grade=args.grade,
        mint_mark=args.mint_mark,
        series=args.series,
        purchase_price=args.purchase_price,
        estimated_value=args.value,
        notes=args.notes,
    )
    record = catalog.add(coin)
    mint = f" {record['mint_mark']}" if record["mint_mark"] else ""
    print(
        f"Added coin #{record['id']}: {record['year']}{mint} "
        f"{record['country']} {record['denomination']} ({record['series']})"
    )
    return 0


def _cmd_list(args: argparse.Namespace, catalog: Catalog) -> int:
    coins = catalog.coins
    if args.series:
        wanted = args.series.strip().casefold()
        coins = [coin for coin in coins if str(coin.get("series", "")).casefold() == wanted]
    if not coins:
        if args.series:
            print(f"No coins in series {args.series!r}.")
        else:
            print("No coins cataloged yet.")
        return 0
    rows = []
    for coin in coins:
        paid = format_money(coin["purchase_price"]) if coin.get("purchase_price") else "-"
        value = format_money(coin["estimated_value"]) if coin.get("estimated_value") else "-"
        rows.append(
            [
                coin["id"],
                coin["year"],
                coin["country"],
                coin["denomination"],
                coin.get("mint_mark") or "-",
                coin["grade"],
                coin["series"],
                paid,
                value,
                _display_notes(coin.get("notes")),
            ]
        )
    print(
        _table(
            [
                "ID",
                "Year",
                "Country",
                "Denomination",
                "Mint",
                "Grade",
                "Series",
                "Paid",
                "Est.",
                "Notes",
            ],
            rows,
        )
    )
    return 0


def _cmd_series(_args: argparse.Namespace, catalog: Catalog) -> int:
    summary = catalog.series_summary()
    if not summary:
        print("No coins cataloged yet.")
        return 0
    rows = [
        [
            group["series"],
            group["coins"],
            format_money(group["purchase"]),
            format_money(group["estimated"]),
        ]
        for group in summary
    ]
    print(_table(["Series", "Coins", "Paid", "Est."], rows))
    return 0


def _cmd_value(_args: argparse.Namespace, catalog: Catalog) -> int:
    totals = catalog.totals()
    print(f"Coins: {totals['coins']}")
    print(f"Purchase total: {format_money(totals['purchase'])}")
    print(
        "Estimated collection value (sum of prices you entered): "
        f"{format_money(totals['estimated'])}"
    )
    print(
        f"Coins with an estimate: {totals['valued']} "
        f"({totals['unvalued']} without one)"
    )
    print("These are arithmetic totals of your own entries, not an appraisal.")
    return 0


def _cmd_export(args: argparse.Namespace, catalog: Catalog) -> int:
    if args.format == "csv":
        text = coins_to_csv(catalog.coins)
    else:
        text = coins_to_markdown(catalog.coins, catalog.totals())
    if not args.output:
        sys.stdout.write(text)
        return 0
    path = Path(args.output).expanduser()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise CatalogError(f"could not write {path}: {exc}") from exc
    print(f"Wrote {len(catalog.coins)} coins to {path}")
    return 0


def _cmd_describe(args: argparse.Namespace, catalog: Catalog) -> int:
    coin = catalog.get(args.id)
    if args.dry_run:
        print(build_description_prompt(coin))
        return 0
    api_base = args.api_base or _env("COINCAT_API_BASE", DEFAULT_API_BASE)
    model = args.model or _env("COINCAT_MODEL", DEFAULT_MODEL)
    api_key = os.environ.get("COINCAT_API_KEY")
    description = request_description(
        coin,
        api_base=api_base,
        model=model,
        api_key=api_key,
        timeout=args.timeout,
    )
    catalog.set_description(coin["id"], description)
    print(description)
    print(f"Saved description to coin #{coin['id']}.", file=sys.stderr)
    return 0


def _cmd_remove(args: argparse.Namespace, catalog: Catalog) -> int:
    coin = catalog.remove(args.id)
    print(f"Removed coin #{coin['id']}: {coin['year']} {coin['denomination']}")
    return 0


def _cmd_path(_args: argparse.Namespace, catalog: Catalog) -> int:
    print(catalog.path.resolve())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coincat",
        description="Catalog coin and currency finds in one local JSON file.",
    )
    parser.add_argument(
        "--data",
        default=_env("COINCAT_DATA", DEFAULT_DATA),
        help=f"catalog file (default: {DEFAULT_DATA} or COINCAT_DATA)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    add = subparsers.add_parser("add", help="add a coin or currency note")
    add.add_argument("--country", required=True, help="country or issuing authority")
    add.add_argument("--denomination", required=True, help="face value, for example '10 cents'")
    add.add_argument("--year", required=True, help="year or date range")
    add.add_argument("--grade", required=True, help="your grade label, for example VG-8")
    add.add_argument("--mint-mark", default="", help="mint mark, for example D or S")
    add.add_argument("--series", default="", help="series name, for example 'Mercury Dime'")
    add.add_argument("--purchase-price", default=None, help="what you paid, for example 18.00")
    add.add_argument("--value", default=None, help="your own estimated value, for example 35.00")
    add.add_argument("--notes", default="", help="where found, lot details, or other notes")
    add.set_defaults(func=_cmd_add)

    listing = subparsers.add_parser("list", help="list cataloged coins")
    listing.add_argument("--series", default="", help="only show this series")
    listing.set_defaults(func=_cmd_list)

    series = subparsers.add_parser("series", help="group coins by series")
    series.set_defaults(func=_cmd_series)

    value = subparsers.add_parser("value", help="total purchase prices and user estimates")
    value.set_defaults(func=_cmd_value)

    export = subparsers.add_parser("export", help="export the catalog")
    export.add_argument("--format", choices=("csv", "markdown"), default="csv")
    export.add_argument("--output", default="", help="file to write; omit to print")
    export.set_defaults(func=_cmd_export)

    describe = subparsers.add_parser(
        "describe",
        help="write and save a plain catalog description through an OpenAI-compatible endpoint",
    )
    describe.add_argument("id", type=int, help="coin id")
    describe.add_argument("--dry-run", action="store_true", help="print the prompt only")
    describe.add_argument("--api-base", default="", help="endpoint base URL")
    describe.add_argument("--model", default="", help="model name")
    describe.add_argument("--timeout", type=float, default=60.0, help="request timeout in seconds")
    describe.set_defaults(func=_cmd_describe)

    remove = subparsers.add_parser("remove", help="remove a coin by id")
    remove.add_argument("id", type=int, help="coin id")
    remove.set_defaults(func=_cmd_remove)

    where = subparsers.add_parser("path", help="print the catalog file path")
    where.set_defaults(func=_cmd_path)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        catalog = Catalog(args.data)
        return int(args.func(args, catalog) or 0)
    except CatalogError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

# STATUS

## What was built

Coincat is a local-first Python CLI for coin and currency collectors. It stores a collection in one human-readable JSON file and supports:

- Adding coins and currency notes with country, denomination, year, mint mark, grade, series, purchase price, user-entered estimated value, and notes.
- Listing records and filtering by series.
- Grouping and summarizing by series.
- Totaling purchase prices and user-entered estimated values.
- Exporting the complete catalog as CSV or Markdown.
- Removing records and locating the catalog file.
- Optionally writing a short catalog description through a local Ollama server or any OpenAI-compatible `/chat/completions` endpoint. The prompt forbids appraisals and financial advice.

The project includes a pytest suite, README usage commands, an MIT LICENSE with the required Asdale Dynamics, LLC copyright line, and no secrets or API keys in the repository.

## How to run

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
coincat add --country "United States" --denomination "10 cents" --year 1916 \
  --mint-mark D --grade VG-8 --series "Mercury Dime" \
  --purchase-price 18.00 --value 35.00 --notes "Estate lot"
coincat list
coincat series
coincat value
coincat export --format markdown --output coins.md
```

Without installation, replace `coincat` with `python -m coincat`.

Optional local descriptions with Ollama running:

```bash
coincat describe 1 --dry-run
coincat describe 1
```

## Verification results

- `python3 -m pytest` -> **21 passed** offline.
- Editable install in a local virtual environment succeeded: `pip install -e . --no-deps --no-build-isolation`.
- Installed console script reported `coincat 0.1.0`.
- Manual smoke test added two coins, listed them, grouped them by series, totaled values, exported Markdown, and printed a description prompt without network access.
- No network calls occur during the test suite; the description request test uses a mocked URL opener.

## Known gaps

- Values are only arithmetic totals of prices the collector enters. There is no market pricing, authentication, or appraisal workflow, by design.
- Currency conversion and mixed-currency totals are not handled; prices are treated as one unitless number.
- There is no edit command. Correct a record by removing it and adding it again.
- The JSON file uses last-write-wins behavior; simultaneous writers are not coordinated.
- Descriptions require an OpenAI-compatible endpoint. When the endpoint is unavailable, the command reports an error and leaves the catalog unchanged.

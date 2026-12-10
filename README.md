# Coincat

A local-first command-line catalog for coin and currency collectors. Record finds from shoeboxes, estate lots, flea markets, and coin shows in one transparent JSON file, group them by series, total the prices you enter, and export CSV or Markdown.

No account, cloud service, API key, or appraisal service is required.

## Features

- Records country, denomination, year, mint mark, grade, series, purchase price, your estimated value, and notes.
- Groups coins by series (case-insensitive).
- Totals purchase prices and the estimated values you enter yourself.
- Exports the full catalog as CSV or Markdown.
- Optionally writes a plain catalog description through a local Ollama server or any OpenAI-compatible chat-completions endpoint.
- Keeps all collection data in the JSON file you choose. Nothing is sent anywhere unless you run `describe` against an endpoint.

## Requirements

- Python 3.10 or newer.
- Optional for descriptions: [Ollama](https://ollama.com/) running locally, or another OpenAI-compatible endpoint.

## Install

From this folder:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

The commands below use `coincat`. You can also run `python -m coincat` without installing the console script.

## Usage

Add a coin. Prices are optional; use your own numbers, not an appraisal:

```bash
coincat add \
  --country "United States" \
  --denomination "10 cents" \
  --year 1916 \
  --mint-mark D \
  --grade VG-8 \
  --series "Mercury Dime" \
  --purchase-price 18.00 \
  --value 35.00 \
  --notes "Estate lot; worn band."
```

Add a second coin, then review the catalog:

```bash
coincat add --country Canada --denomination "5 cents" --year 1943 \
  --grade VF-20 --series "Victory Nickel" --purchase-price 7.25 --value 10.00

coincat list
coincat list --series "mercury dime"
coincat series
coincat value
```

Export for a spreadsheet or a listing notebook:

```bash
coincat export --format csv --output coins.csv
coincat export --format markdown --output coins.md
coincat export --format csv
```

Remove a mistaken entry or find the data file:

```bash
coincat remove 1
coincat path
```

Use a different catalog file:

```bash
coincat --data ~/Documents/coins.json list
```

Set `COINCAT_DATA` instead if you prefer an environment variable:

```bash
export COINCAT_DATA="$HOME/Documents/coins.json"
coincat value
```

## Optional descriptions

The `describe` command sends one coin's catalog facts to an OpenAI-compatible `/chat/completions` endpoint and saves a short description back into the JSON file. The default is a local Ollama endpoint with the `llama3.2` model:

```bash
coincat describe 1
```

Preview the prompt without making a network request:

```bash
coincat describe 1 --dry-run
```

Point at another OpenAI-compatible server:

```bash
coincat describe 1 --api-base http://localhost:11434/v1 --model llama3.2
```

Or use environment variables:

```bash
export COINCAT_API_BASE="http://localhost:11434/v1"
export COINCAT_MODEL="llama3.2"
# Optional, only if your endpoint requires a bearer token:
# export COINCAT_API_KEY="..."
coincat describe 1
```

The prompt tells the model to use only the supplied facts and never to appraise value or give financial advice. No key is stored in the catalog or repository. If the endpoint is unreachable, the command exits with an error and leaves the catalog unchanged.

## Data and privacy

The default catalog is `catalog.json` in the current directory. It is human-readable JSON containing only what you enter. Writes replace the file atomically. Back it up like any other personal file. Coincat does not upload the catalog.

`value` reports arithmetic totals of prices you entered. It is not an appraisal, a market quote, or financial advice.

## Tests

The suite runs offline and does not call a real model endpoint:

```bash
python -m pytest
```

## License

MIT. See [LICENSE](LICENSE).

Copyright (c) 2026 Asdale Dynamics, LLC. Built by Asdale Dynamics, LLC.

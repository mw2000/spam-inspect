# Spam-Inspect: Ethereum Transaction Analysis Tool

A Python tool built for analyzing Ethereum rollup activity to identify spamming bot activity. Built with performance and scalability in mind.

## Features
- **Spam identification**: Identify spamming bots by analyzing transaction traces.
- **Data caching**: Cache block data locally to for performance and to avoid redundant RPC calls.
- **Backfilling**: Supports backfilling a local database with block data to speed up future analyses.
- **Batch processing**: Process multiple blocks in parallel to speed up analysis.

## Installation

```bash
# Clone the repository
git clone https://github.com/flashbots/spam-inspect.git
cd spam-inspect

# Create a virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Setup DB
spam-inspect uses a local postgres db to cache block data. Make sure you have postgres installed and running. On a Mac, you can install postgres with homebrew:
```bash
brew install postgresql
```

And run the following command:
```bash
brew services start postgresql
```

Then, you can setup the spam-inspect db. Note that "admin-user" refers to the postgres db admin user, and "app-user" are the credentials you'll add to `config.json`. You can setup the db with the following command:
```bash
python3 scripts/setup_db.py --host localhost --port 5432 --admin-user postgres --admin-password <your_password> --db-name block_cache --app-user spam_inspect --app-password <your_password>
```
Take note of your parameters for the next step.

## Configuration

Use the `config_example.json` file as a template to create a `config.json` file in the root directory:

```json
{
    "non_prod_rpc": "NON_PROD_RPC_ENDPOINT_1",
    "rpc_urls": [
        "YOUR_RPC_ENDPOINT_1",
        "YOUR_RPC_ENDPOINT_2"
    ],
    ...
}
```

Replace `YOUR_RPC_ENDPOINT_1` and `YOUR_RPC_ENDPOINT_2` with your preferred RPC endpoints, and your postgres parameters with the ones you used in the previous step.

I found it useful to have a non-prod rpc handy for usage while my production RPC was being used for backfilling, which is why there is a distinct `non_prod` section.

## Usage

### Basic Commands

```bash
# Analyze a single block
python run.py block <block_number> [-q] [-s]

# Analyze a range of blocks
python run.py blocks <start_block> <end_block> [-q] [-s]

# Process blocks in parallel (optimized for speed)
python run.py batch <start_block> <end_block> [-s]

# Show available block ranges in the database
python run.py ranges

# Backfill block data into database
python run.py backfill <start_block> <end_block>

```

My workflow is to open one tmux window on a baremetal server and run `python run.py backfill <start_block> <end_block>` to backfill a range of blocks. Then, I open another tmux window and run `python run.py batch <start_block> <end_block>` to process them. These are the main commands I use for mass analysis, but I like to run `python run.py block <block_number>` to analyze single blocks as well.

### Command Options

- `-q, --quiet`: Suppress detailed output
- `-s, --save`: Save bot transactions to CSV
- `-w, --window`: Moving average window size for statistics
- `-f, --file`: Path to transaction data CSV file

## Testing

This project uses `pytest` for testing. To run the test suite, ensure you have installed the dependencies from `requirements.txt` and then run the following command from the project's root directory:

```bash
pytest spam-inspect/tests/
```

This will automatically discover and run all tests.

## Charts

`spam-inspect` includes scripts for generating charts of the data after the database has been backfilled. You can find them in `spam-inspect/charts/`. They have common cli arguments, so you can run many charts easily with the same parameters.

```bash
python run.py charts <start_block> <end_block> 
```

## Bot Identification

`spam-inspect` identifies spam bots using the following criteria:

1. **Function Selector Analysis**: The tool tracks [specific functions](/spam-inspect/analyzer/classifier/classifier.py) that are commonly called by spam bots. When a transaction repeatedly calls the same functions (especially liquidity pool inspection functions like `slot0`, `getReserves`, etc.) beyond a configurable threshold, it's flagged as potential spam.

2. **Exclusion Criteria**: Transactions containing certain legitimate function calls (like `mint`, `transferFrom`, `rebalance`) are automatically excluded from being classified as spam, regardless of other activity. Notably, any transferFrom calls are excluded, so any transactions that are moving funds are not classified as spam.
   
3. **Threshold-Based Detection**: By default, if a transaction calls any monitored function more than 4 times without any legitimate function calls, it's classified as spam. This threshold is configurable.

4. **Transaction Trace Analysis**: The tool analyzes the complete execution trace of each transaction, not just the initial call, allowing it to detect spam patterns even in complex transactions.

The goal of this approach is to identify bots that repeatedly query DEX state without performing meaningful operations (e.g. anything that moves tokens).

## License
MIT License

----

For questions or collaborations, please reach out through [Twitter](https://x.com/bertcmiller).

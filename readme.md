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
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Configuration

Use the `config_example.json` file as a template to create a `config.json` file in the root directory:

```json
{
    "non_prod_rpc": "NON_PROD_RPC_ENDPOINT_1",
    "rpc_urls": [
        "YOUR_RPC_ENDPOINT_1",
        "YOUR_RPC_ENDPOINT_2"
    ],
    "output_file": "transaction_data.csv",
    "backfill_db": "block_cache.db"
}
```

Replace `YOUR_RPC_ENDPOINT_1` and `YOUR_RPC_ENDPOINT_2` with your preferred RPC endpoints.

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

# Generate stats and charts
python run.py stats <start_block> <end_block> [-w rolling_average_window] [-f output_file_name] 

# Analyze a single transaction
python run.py tx <tx_hash>
```

### Command Options

- `-q, --quiet`: Suppress detailed output
- `-s, --save`: Save bot transactions to CSV
- `-w, --window`: Moving average window size for statistics
- `-f, --file`: Path to transaction data CSV file

## Bot Identification
** SECTION TO COME **

## License

MIT License

----

For questions or collaborations, please reach out through [Twitter](https://x.com/bertcmiller).

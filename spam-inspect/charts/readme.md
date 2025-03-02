# Blockchain Analysis Charts

This directory contains scripts for generating visualizations of data.

## Scripts

- `block_fullness.py` - Visualize how full blocks are, and how that relates to bot priority fees
- `block_fullness.py` - Visualize how full blocks are, and how that relates to bot priority fees
- `block_fullness_only.py` - Simplified version focusing only on fullness metrics without bot priority fees
- `bot_gas_and_fee_analysis.py` - Visualizes bot gas usage, block base fee, and total bot fees 
- `bot_summarizer.py` - Generate summary statistics about bots across a range of blocks
- `cumulative_stats.py` - Calculate cumulative statistics about resource usage (as opposed to moving averages)
- `da_impact.py` - Plots the % of gas, fees, and DA for spam transactions
- `scatter_plot.py` - Create scatter plots showing gas/fee relationships for bots and non-bots

## Usage

See `README.md` in the parent directory for instructions on creating a virtual environment and installing dependencies.

All scripts support a common set of arguments:

### Common Arguments

- `--start` - Starting block number
- `--end` - Ending block number
- `--block` - Single block to analyze (alternative to start/end)
- `--output` - Output file path (PNG image)
- `--window` - Window size for moving averages (default: 50)
- `--workers` - Number of parallel workers (default: 10)
- `--max-points` - Maximum data points to plot (default: 1000)
- `--chunk-size` - Size of each processing chunk (default: 100)

## Examples

Analyze block fullness for a range of blocks:

```bash
python3 block_fullness.py --start 1000000 --end 1000100 --output block_fullness.png
```

Analyze bot gas and fee usage for a range of blocks:

```bash
python3 bot_gas_and_fee_analysis.py --start 1000000 --end 1000100 --output bot_gas_and_fee.png
```

Analyze bot DA usage for a range of blocks:

```bash
python3 da_impact.py --start 1000000 --end 1000100
```







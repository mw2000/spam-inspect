import os
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from typing import List, Dict, Optional, Tuple
import argparse

from utils.data_handler import get_read_connection, release_connection, get_tx_analysis
from utils.types import AnalysisResult

def fetch_block_data(start_block: int, end_block: int, chunk_size: int = 100) -> pd.DataFrame:
    """
    Fetch transaction data for all blocks in the range and calculate cumulative values.
    
    Args:
        start_block: First block to analyze
        end_block: Last block to analyze
        chunk_size: Number of blocks to process in each chunk
        
    Returns:
        DataFrame containing cumulative statistics by block
    """
    print(f"Fetching data for blocks {start_block} to {end_block}...")
    
    # Get a connection to the database
    conn = get_read_connection()
    
    try:
        # Initialize empty dictionary to store block-level stats
        block_stats = {}
        
        # Process blocks in chunks to avoid memory issues
        for chunk_start in range(start_block, end_block + 1, chunk_size):
            chunk_end = min(chunk_start + chunk_size - 1, end_block)
            print(f"Processing blocks {chunk_start} to {chunk_end}...")
            
            for block_number in range(chunk_start, chunk_end + 1):
                # Initialize block stats
                block_stats[block_number] = {
                    'total_txs': 0,
                    'bot_txs': 0,
                    'total_gas': 0,
                    'bot_gas': 0,
                    'total_fees': 0,
                    'bot_fees': 0
                }
                
                # Get all transactions for this block
                tx_analyses = get_tx_analysis(conn, block_number=block_number)
                
                # Aggregate stats for this block
                for analysis in tx_analyses:
                    block_stats[block_number]['total_txs'] += 1
                    block_stats[block_number]['total_gas'] += analysis.gas_used
                    block_stats[block_number]['total_fees'] += analysis.total_fee
                    
                    if analysis.is_spam:
                        block_stats[block_number]['bot_txs'] += 1
                        block_stats[block_number]['bot_gas'] += analysis.gas_used
                        block_stats[block_number]['bot_fees'] += analysis.total_fee
        
        # Convert to DataFrame
        df = pd.DataFrame.from_dict(block_stats, orient='index')
        df.index.name = 'block_number'
        df = df.sort_index()
        
        # Calculate running cumulative values
        df['cum_total_txs'] = df['total_txs'].cumsum()
        df['cum_bot_txs'] = df['bot_txs'].cumsum()
        df['cum_total_gas'] = df['total_gas'].cumsum()
        df['cum_bot_gas'] = df['bot_gas'].cumsum()
        df['cum_total_fees'] = df['total_fees'].cumsum()
        df['cum_bot_fees'] = df['bot_fees'].cumsum()
        
        # Calculate cumulative percentages
        df['cum_bot_tx_percentage'] = (df['cum_bot_txs'] / df['cum_total_txs']) * 100
        df['cum_bot_gas_percentage'] = (df['cum_bot_gas'] / df['cum_total_gas']) * 100
        df['cum_bot_fee_percentage'] = (df['cum_bot_fees'] / df['cum_total_fees']) * 100
        
        return df
    
    finally:
        release_connection(conn)

def plot_cumulative_stats(df: pd.DataFrame, output_path: str = 'cumulative_stats.png'):
    """
    Create a visualization of cumulative block statistics.
    Plots three lines (Transaction %, Gas %, Fee %) showing how the ratios
    evolve as blocks are added.
    
    Args:
        df: DataFrame containing cumulative statistics
        output_path: Path to save the output visualization
    """
    # Set up a clean, modern style
    plt.rcParams.update({
        'figure.facecolor': 'white',
        'axes.facecolor': 'white',
        'axes.grid': True,
        'grid.alpha': 0.3,
        'grid.linestyle': '--',
        'axes.edgecolor': 'black',
        'axes.linewidth': 1.0,
        'font.size': 12,
        'lines.linewidth': 2.5,
    })
    
    fig, ax = plt.subplots(figsize=(12, 8))
    
    # Get block numbers for x-axis
    block_numbers = df.index
    
    # Plot all three cumulative percentage lines
    ax.plot(block_numbers, df['cum_bot_tx_percentage'], 
           label='Cumulative Bot Transaction %', color='#ff7f0e', alpha=0.8)
    ax.plot(block_numbers, df['cum_bot_gas_percentage'], 
           label='Cumulative Bot Gas %', color='#d62728', alpha=0.8)
    ax.plot(block_numbers, df['cum_bot_fee_percentage'], 
           label='Cumulative Bot Fee %', color='#1f77b4', alpha=0.8)
    
    # Get min and max block numbers for reference
    min_block = df.index.min()
    max_block = df.index.max()
    
    # Title and axes
    title = f'Cumulative Bot Activity (Blocks {min_block:,} - {max_block:,})'
    ax.set_title(title, pad=15, fontsize=16, fontweight='bold')
    ax.set_ylabel('Percentage (%)', fontsize=14)
    ax.set_xlabel('Block Number', fontsize=14)
    ax.set_ylim(0, 100)
    
    # Choose a few block numbers for x-axis labels
    num_ticks = min(5, len(block_numbers))
    tick_indices = np.linspace(0, len(block_numbers)-1, num_ticks).astype(int)
    tick_block_numbers = [block_numbers[i] for i in tick_indices]
    ax.set_xticks(tick_block_numbers)
    ax.set_xticklabels([f'{b:,}' for b in tick_block_numbers], rotation=45)
    
    # Add data point annotations for the final values
    last_tx_pct = df['cum_bot_tx_percentage'].iloc[-1]
    last_gas_pct = df['cum_bot_gas_percentage'].iloc[-1]
    last_fee_pct = df['cum_bot_fee_percentage'].iloc[-1]
    
    # Annotate the final values
    ax.annotate(f'{last_tx_pct:.2f}%', 
               xy=(block_numbers[-1], last_tx_pct),
               xytext=(10, 0),
               textcoords='offset points',
               va='center',
               fontweight='bold',
               color='#ff7f0e')
    
    ax.annotate(f'{last_gas_pct:.2f}%', 
               xy=(block_numbers[-1], last_gas_pct),
               xytext=(10, 0),
               textcoords='offset points',
               va='center',
               fontweight='bold',
               color='#d62728')
    
    ax.annotate(f'{last_fee_pct:.2f}%', 
               xy=(block_numbers[-1], last_fee_pct),
               xytext=(10, 0),
               textcoords='offset points',
               va='center',
               fontweight='bold',
               color='#1f77b4')
    
    # Create a legend
    ax.legend(loc='upper left', frameon=True, framealpha=0.9)
    
    # Add summary statistics
    fig.text(0.02, 0.01, 
             f"Total transactions: {df['total_txs'].sum():,} | "
             f"Total gas: {df['total_gas'].sum():,} | "
             f"Total fees: {df['total_fees'].sum():.6f} ETH", 
             fontsize=10, color='gray')
    
    plt.tight_layout()
    print(f"Saving cumulative stats plot to {output_path}...")
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    # Print summary statistics
    print("\nFinal Cumulative Statistics:")
    print(f"Blocks analyzed: {min_block:,} to {max_block:,}")
    print(f"Cumulative Bot Transaction %: {last_tx_pct:.2f}%")
    print(f"Cumulative Bot Gas %: {last_gas_pct:.2f}%")
    print(f"Cumulative Bot Fee %: {last_fee_pct:.2f}%")
    print("\nThis method should match the summary statistics exactly.")

def analyze_cumulative_stats(start_block: int = None, end_block: int = None, 
                            output_path: str = None, chunk_size: int = 100):
    """
    Analyze transaction statistics and generate cumulative visualizations.
    
    Args:
        start_block: Starting block number
        end_block: Ending block number
        output_path: Path to save the output visualization
        chunk_size: Number of blocks to process in each chunk
    """
    # Generate a filename with block range if start and end blocks are provided
    if start_block is not None and end_block is not None:
        if output_path is None:
            output_dir = 'output'
            os.makedirs(output_dir, exist_ok=True)
            output_path = f'{output_dir}/cumulative_stats_{start_block}_{end_block}.png'
    else:
        if output_path is None:
            output_path = 'cumulative_stats.png'
    
    print(f"Analyzing blocks from {start_block or 'start'} to {end_block or 'end'}...")
    print(f"Output will be saved to: {output_path}")
    
    df = fetch_block_data(start_block, end_block, chunk_size)
    
    if df.empty:
        print("No transaction data found in the specified block range.")
        return
    
    plot_cumulative_stats(df, output_path)

def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Create cumulative statistics plot for blockchain transactions')
    
    # Add arguments
    parser.add_argument('--start', type=int, required=True, help='Starting block number')
    parser.add_argument('--end', type=int, required=True, help='Ending block number')
    parser.add_argument('--output', type=str, default=None, help='Output file path')
    parser.add_argument('--chunk-size', type=int, default=100, help='Number of blocks to process in each chunk')
    
    return parser.parse_args()

# Example usage
if __name__ == "__main__":
    args = parse_arguments()
    
    analyze_cumulative_stats(
        start_block=args.start,
        end_block=args.end,
        output_path=args.output,
        chunk_size=args.chunk_size
    ) 
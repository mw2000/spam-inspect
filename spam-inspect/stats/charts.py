import pandas as pd
import matplotlib.pyplot as plt
import sqlite3
from typing import Dict, List, Optional
import numpy as np
from utils.data_handler import init_db, DB_PATH

def load_and_prepare_data_from_db(db_path: str = DB_PATH, start_block: int = None, end_block: int = None) -> pd.DataFrame:
    """Load and prepare the transaction data from the database, filtering out deposit-only blocks."""
    conn = init_db(db_path)
    
    try:
        # Build query with optional block range filters
        query = "SELECT * FROM tx_analysis WHERE 1=1"
        params = []
        
        if start_block is not None:
            query += " AND block_number >= ?"
            params.append(start_block)
        if end_block is not None:
            query += " AND block_number <= ?"
            params.append(end_block)
        
        # Load data into DataFrame
        df = pd.read_sql_query(query, conn, params=params)
        
        # Convert is_spam from integer to boolean
        df['is_spam'] = df['is_spam'].astype(bool)
        
        # Convert block_number to string for grouping
        df['block_number'] = df['block_number'].astype(str)
        
        # Calculate total fees
        df['total_fee'] = df['base_fee_paid'] + df['priority_fee_paid'] + df['l1_fee']
        
        # Identify deposit-only blocks
        block_tx_counts = df.groupby('block_number').size()
        single_tx_blocks = block_tx_counts[block_tx_counts == 1].index
        
        # Among single-tx blocks, check if the transaction is to the deposit contract
        deposit_contract = '0x4200000000000000000000000000000000000015'
        deposit_only_blocks = []
        
        for block in single_tx_blocks:
            block_txs = df[df['block_number'] == block]
            if all(block_txs['to_address'] == deposit_contract):
                deposit_only_blocks.append(block)
        
        # Filter out deposit-only blocks
        df = df[~df['block_number'].isin(deposit_only_blocks)]
        
        return df
    
    finally:
        conn.close()

def calculate_block_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate statistics for each block."""
    # Group by block number
    block_stats = df.groupby('block_number').agg({
        'is_spam': ['count', lambda x: x.sum()],  # Total txs and bot txs
        'gas_used': ['sum', lambda x: x[df['is_spam']].sum()],  # Total gas and bot gas
        'total_fee': ['sum', lambda x: x[df['is_spam']].sum()]  # Total fees and bot fees
    })
    
    # Flatten column names
    block_stats.columns = [
        'total_txs', 'bot_txs',
        'total_gas', 'bot_gas',
        'total_fees', 'bot_fees'
    ]
    
    # Calculate percentages
    block_stats['bot_tx_percentage'] = (block_stats['bot_txs'] / block_stats['total_txs']) * 100
    block_stats['bot_gas_percentage'] = (block_stats['bot_gas'] / block_stats['total_gas']) * 100
    block_stats['bot_fee_percentage'] = (block_stats['bot_fees'] / block_stats['total_fees']) * 100
    
    return block_stats

def plot_block_stats(block_stats: pd.DataFrame, output_path: str = 'block_stats.png', 
                    window: int = 10, title_suffix: str = ""):
    """Create a minimal, clean visualization of block statistics with moving averages."""
    # Calculate moving averages
    ma_tx = block_stats['bot_tx_percentage'].rolling(window=window, center=True).mean()
    ma_gas = block_stats['bot_gas_percentage'].rolling(window=window, center=True).mean()
    ma_fee = block_stats['bot_fee_percentage'].rolling(window=window, center=True).mean()
    
    # Set up a clean, minimal style
    plt.rcParams.update({
        'figure.facecolor': 'white',
        'axes.facecolor': 'white',
        'axes.grid': False,
        'axes.edgecolor': 'black',
        'axes.linewidth': 1.0,
        'font.size': 10,
        'lines.linewidth': 2.0,
    })
    
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 8))
    
    # Convert index to numeric for plotting
    x = range(len(block_stats))
    
    # Plot transaction percentages
    ax1.plot(x, ma_tx, 
            label=f'Bot Transaction %', color='#ff7f0e', alpha=0.7)
    ax1.set_title(f'Bot Transaction Percentage per Block{title_suffix}', pad=10)
    ax1.set_ylabel('Percentage')
    ax1.set_ylim(0, 100)
    ax1.spines['top'].set_visible(False)
    ax1.spines['right'].set_visible(False)
    
    # Plot gas usage percentages
    ax2.plot(x, ma_gas, 
            label=f'Bot Gas Usage %', color='#2ca02c', alpha=0.7)
    ax2.set_title(f'Bot Gas Usage Percentage per Block{title_suffix}', pad=10)
    ax2.set_ylabel('Percentage')
    ax2.set_ylim(0, 100)
    ax2.spines['top'].set_visible(False)
    ax2.spines['right'].set_visible(False)
    
    # Plot fee percentages
    ax3.plot(x, ma_fee, 
            label=f'Bot Fee %', color='#d62728', alpha=0.7)
    ax3.set_title(f'Bot Fee Percentage per Block{title_suffix}', pad=10)
    ax3.set_ylabel('Percentage')
    ax3.set_xlabel('Block Number')
    ax3.set_ylim(0, 100)
    ax3.spines['top'].set_visible(False)
    ax3.spines['right'].set_visible(False)
    
    # Add a light horizontal grid to all plots
    for ax in [ax1, ax2, ax3]:
        ax.grid(True, axis='y', linestyle='--', alpha=0.2)
        ax.legend(frameon=False)
    
    # Add a note about the window size to the figure
    fig.text(0.02, 0.01, f"Moving average window: {window} blocks", fontsize=8, color='gray')
    
    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()

def print_summary_stats(block_stats: pd.DataFrame):
    """Print summary statistics."""
    print("\nOverall Statistics:")
    print("-" * 50)
    
    # Transaction stats
    total_txs = block_stats['total_txs'].sum()
    total_bot_txs = block_stats['bot_txs'].sum()
    print(f"\nTransactions:")
    print(f"Total Transactions: {total_txs:,}")
    print(f"Bot Transactions: {total_bot_txs:,}")
    print(f"Bot Transaction Percentage: {(total_bot_txs/total_txs)*100:.2f}%")
    
    # Gas stats
    total_gas = block_stats['total_gas'].sum()
    total_bot_gas = block_stats['bot_gas'].sum()
    print(f"\nGas Usage:")
    print(f"Total Gas Used: {total_gas:,}")
    print(f"Bot Gas Used: {total_bot_gas:,}")
    print(f"Bot Gas Percentage: {(total_bot_gas/total_gas)*100:.2f}%")
    
    # Fee stats
    total_fees = block_stats['total_fees'].sum()
    total_bot_fees = block_stats['bot_fees'].sum()
    print(f"\nFees:")
    print(f"Total Fees: {total_fees:.6f} ETH")
    print(f"Bot Fees: {total_bot_fees:.6f} ETH")
    print(f"Bot Fee Percentage: {(total_bot_fees/total_fees)*100:.2f}%")

def analyze_stats(db_path: str = DB_PATH, window: int = None, start_block: int = None, end_block: int = None, output_path: str = 'block_stats.png'):
    """Main function to analyze and visualize transaction statistics from the database."""
    df = load_and_prepare_data_from_db(db_path, start_block, end_block)
    
    if df.empty:
        print("No transaction data found in the specified block range.")
        return
    
    block_stats = calculate_block_stats(df)
    
    # Dynamically adjust window size if not explicitly provided
    if window is None:
        print("No window size provided, automatically selecting window size...")
        # Calculate window size based on number of blocks
        # Rule of thumb: ~5% of total blocks, with min of 2 and max of 100
        num_blocks = len(block_stats)
        window = max(2, min(100, int(num_blocks * 0.05)))
        print(f"Automatically selected window size: {window} blocks")
    else:
        print(f"Window: {window}")
    
    # Update plot title if using block range
    title_suffix = ""
    if start_block is not None and end_block is not None:
        title_suffix = f" (Blocks {start_block:,} - {end_block:,})"
    elif start_block is not None:
        title_suffix = f" (From Block {start_block:,})"
    elif end_block is not None:
        title_suffix = f" (Until Block {end_block:,})"
    
    plot_block_stats(block_stats, output_path=output_path, window=window, title_suffix=title_suffix)
    print_summary_stats(block_stats) 
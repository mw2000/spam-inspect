import os
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from typing import List, Dict, Optional, Tuple

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Import from common modules
from common.chart_args import setup_common_args, parse_args
from common.data_loader import get_comprehensive_dataframe

from utils.logger import setup_logger

# Set up logger
logger = setup_logger('cumulative_stats')

def calculate_cumulative_stats(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate cumulative statistics from block-level data.
    
    Args:
        df: DataFrame containing block-level statistics
        
    Returns:
        DataFrame with cumulative statistics added
    """
    logger.info("Calculating cumulative statistics...")
    
    # Sort by block number to ensure proper cumulative calculation
    df = df.sort_values('block_number').reset_index(drop=True)
    
    # Calculate cumulative sums
    df['cum_total_txs'] = df['total_txs'].cumsum()
    df['cum_bot_txs'] = df['bot_txs'].cumsum()
    df['cum_total_gas'] = df['total_gas'].cumsum()
    df['cum_bot_gas'] = df['bot_gas'].cumsum()
    df['cum_total_fees'] = df['total_fees'].cumsum()
    df['cum_bot_fees'] = df['bot_fees'].cumsum()
    
    # Calculate cumulative percentages
    df['cum_bot_tx_pct'] = (df['cum_bot_txs'] / df['cum_total_txs'] * 100).fillna(0)
    df['cum_bot_gas_pct'] = (df['cum_bot_gas'] / df['cum_total_gas'] * 100).fillna(0)
    df['cum_bot_fee_pct'] = (df['cum_bot_fees'] / df['cum_total_fees'] * 100).fillna(0)
    
    return df

def plot_cumulative_stats(df: pd.DataFrame, output_path: str):
    """
    Create a visualization of cumulative bot statistics.
    
    Args:
        df: DataFrame containing cumulative statistics
        output_path: Path to save the output visualization
    """
    logger.info("Creating cumulative statistics plot...")
    
    # Get min and max block for display
    min_block = df['block_number'].min()
    max_block = df['block_number'].max()
    
    # Get final percentages for display
    last_tx_pct = df['cum_bot_tx_pct'].iloc[-1]
    last_gas_pct = df['cum_bot_gas_pct'].iloc[-1]
    last_fee_pct = df['cum_bot_fee_pct'].iloc[-1]
    
    # Create figure
    plt.figure(figsize=(12, 8))
    
    # Plot cumulative percentages
    plt.plot(df['block_number'], df['cum_bot_tx_pct'], label='Bot Transaction %', color='#1f77b4', linewidth=2)
    plt.plot(df['block_number'], df['cum_bot_gas_pct'], label='Bot Gas %', color='#ff7f0e', linewidth=2)
    plt.plot(df['block_number'], df['cum_bot_fee_pct'], label='Bot Fee %', color='#2ca02c', linewidth=2)
    
    # Add labels and title
    plt.xlabel('Block Number', fontsize=12)
    plt.ylabel('Percentage (%)', fontsize=12)
    plt.title('Cumulative Bot Statistics Over Time', fontsize=14, fontweight='bold')
    
    # Add grid
    plt.grid(True, linestyle='--', alpha=0.3)
    
    # Add legend
    plt.legend(loc='upper left', fontsize=10)
    
    # Add annotations for final values
    plt.annotate(f'Final: {last_tx_pct:.2f}%', 
                xy=(df['block_number'].iloc[-1], last_tx_pct),
                xytext=(10, 0), textcoords='offset points',
                fontsize=10, color='#1f77b4')
    
    plt.annotate(f'Final: {last_gas_pct:.2f}%', 
                xy=(df['block_number'].iloc[-1], last_gas_pct),
                xytext=(10, 0), textcoords='offset points',
                fontsize=10, color='#ff7f0e')
    
    plt.annotate(f'Final: {last_fee_pct:.2f}%', 
                xy=(df['block_number'].iloc[-1], last_fee_pct),
                xytext=(10, 0), textcoords='offset points',
                fontsize=10, color='#2ca02c')
    
    # Add notes
    plt.figtext(0.02, 0.01, 
             f"Block range: {min_block:,} to {max_block:,} | "
             f"Total transactions: {df['cum_total_txs'].iloc[-1]:,} | "
             f"Total gas: {df['cum_total_gas'].sum():,} | "
             f"Total fees: {df['cum_total_fees'].sum():.6f} ETH", 
             fontsize=10, color='gray')
    
    plt.tight_layout()
    logger.info(f"Saving cumulative stats plot to {output_path}...")
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    # Print summary statistics
    logger.info("Final Cumulative Statistics:")
    logger.info(f"Blocks analyzed: {min_block:,} to {max_block:,}")
    logger.info(f"Cumulative Bot Transaction %: {last_tx_pct:.2f}%")
    logger.info(f"Cumulative Bot Gas %: {last_gas_pct:.2f}%")
    logger.info(f"Cumulative Bot Fee %: {last_fee_pct:.2f}%")

def analyze_cumulative_stats(start_block: int = None, end_block: int = None, 
                            output_path: str = None, max_points: int = 1000):
    """
    Analyze transaction statistics and generate cumulative visualizations.
    
    Args:
        start_block: Starting block number
        end_block: Ending block number
        output_path: Path to save the output visualization
        max_points: Maximum number of data points to include
    """
    # Load data using the comprehensive data loader
    logger.info(f"Analyzing blocks from {start_block or 'start'} to {end_block or 'end'}...")
    logger.info(f"Output will be saved to: {output_path}")
    
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=False,
        include_bot_metrics=True,
        include_da_metrics=False,
        include_block_variables=False,
        max_points=max_points
    )
    
    if df.empty:
        logger.warning("No transaction data found in the specified block range.")
        return
    
    # Calculate cumulative statistics
    df_cumulative = calculate_cumulative_stats(df)
    
    # Plot cumulative statistics
    plot_cumulative_stats(df_cumulative, output_path)

def main():
    # Set up argument parser
    parser = setup_common_args('Analyze cumulative transaction statistics.')
    
    # Parse arguments
    args_dict = parse_args(parser, 'cumulative_stats.png')
    
    # Run analysis
    analyze_cumulative_stats(
        start_block=args_dict['start'],
        end_block=args_dict['end'],
        output_path=args_dict['output'],
        max_points=args_dict.get('max_points', 1000)
    )

if __name__ == "__main__":
    main()

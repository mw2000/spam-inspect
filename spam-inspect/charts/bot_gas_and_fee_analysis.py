import os
import json
import zlib
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict, Tuple, Optional
import psycopg2
from psycopg2.extras import execute_values

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Import from common modules
from common.chart_args import setup_common_args, parse_args
from common.data_loader import get_comprehensive_dataframe, calculate_moving_averages

# Import necessary utilities from your existing codebase
from utils.connection_factory import get_read_connection, get_write_connection, release_connection
from utils.logger import setup_logger

# Set up logger
logger = setup_logger('bot_metrics_chart')

def decompress_data(data: bytes) -> str:
    """Decompress BYTEA to JSON string"""
    return zlib.decompress(data).decode()

def analyze_bot_metrics(start_block: int = None, end_block: int = None, 
                        output_path: str = 'bot_metrics_chart.png',
                        window: int = 50, max_points: int = 1000):
    """
    Create a comprehensive chart showing base fee, bot gas usage, and bot fees.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the output visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot
    """
    logger.info(f"Analyzing bot metrics for blocks {start_block or 'start'} to {end_block or 'end'}")
    
    # Load data using the comprehensive data loader
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=False,
        include_bot_metrics=True,
        include_da_metrics=False,
        include_block_variables=True,
        max_points=max_points
    )
    
    if df.empty:
        logger.warning("No data found for the specified block range.")
        return
    
    # Calculate moving averages for key metrics
    columns_for_ma = ['base_fee_gwei', 'bot_gas', 'bot_fees']
    df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
    
    # Create visualization
    create_combined_metrics_chart(df_with_ma, output_path, actual_window)

def create_combined_metrics_chart(df: pd.DataFrame, output_path: str, window: int):
    """
    Create a combined chart showing base fee, bot gas usage, and bot fees.
    
    Args:
        df: DataFrame with block data and moving averages
        output_path: Path to save the output visualization
        window: Window size used for moving averages
    """
    logger.info("Creating combined metrics chart...")
    
    try:
        # Create figure with primary and secondary y-axes
        fig, ax1 = plt.subplots(figsize=(12, 8))
        
        # Plot base fee on primary y-axis
        color1 = '#1f77b4'
        ax1.set_xlabel('Block Number', fontsize=12)
        ax1.set_ylabel('Base Fee (Gwei)', fontsize=12, color=color1)
        ax1.plot(df['block_number'], df['ma_base_fee_gwei'], color=color1, linewidth=2, label='Base Fee (Gwei)')
        ax1.tick_params(axis='y', labelcolor=color1)
        
        # Create first secondary y-axis for bot gas
        ax2 = ax1.twinx()
        color2 = '#ff7f0e'
        ax2.set_ylabel('Bot Gas Used', fontsize=12, color=color2)
        ax2.plot(df['block_number'], df['ma_bot_gas'], color=color2, linewidth=2, label='Bot Gas Used')
        ax2.tick_params(axis='y', labelcolor=color2)
        
        # Create second secondary y-axis for bot fees
        ax3 = ax1.twinx()
        # Offset the second secondary axis
        ax3.spines['right'].set_position(('outward', 60))
        color3 = '#2ca02c'
        ax3.set_ylabel('Bot Fees (ETH)', fontsize=12, color=color3)
        ax3.plot(df['block_number'], df['ma_bot_fees'], color=color3, linewidth=2, label='Bot Fees (ETH)')
        ax3.tick_params(axis='y', labelcolor=color3)
        
        # Add title
        plt.title('Combined Bot Metrics Over Time', fontsize=14, fontweight='bold')
        
        # Add grid
        ax1.grid(True, linestyle='--', alpha=0.3)
        
        # Add legend
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        lines3, labels3 = ax3.get_legend_handles_labels()
        ax1.legend(lines1 + lines2 + lines3, labels1 + labels2 + labels3, loc='upper left')
        
        # Add notes
        min_block = df['block_number'].min()
        max_block = df['block_number'].max()
        fig.text(0.02, 0.01, f"Moving average window: {window} blocks", fontsize=8, color='gray')
        fig.text(0.98, 0.01, f"Block range: {min_block} - {max_block}", fontsize=8, color='gray', ha='right')
        
        # Add correlation information
        corr_gas_fee = df['bot_gas'].corr(df['bot_fees'])
        corr_base_fee = df['base_fee_gwei'].corr(df['bot_fees'])
        fig.text(0.02, 0.04, f"Correlation - Gas/Fees: {corr_gas_fee:.3f}, Base Fee/Bot Fees: {corr_base_fee:.3f}", 
                fontsize=8, color='gray')
        
        plt.tight_layout()
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        logger.info(f"Saved combined chart to {output_path}")
    except Exception as e:
        logger.error(f"Error creating combined chart: {str(e)}")
        import traceback
        traceback.print_exc()

def main():
    # Set up argument parser
    parser = setup_common_args('Analyze bot metrics in relation to base fees.')
    
    # Parse arguments
    args_dict = parse_args(parser, 'bot_gas_and_fee_analysis.png')
    
    # Run analysis
    analyze_bot_metrics(
        start_block=args_dict['start'],
        end_block=args_dict['end'],
        window=args_dict.get('window', 50),
        output_path=args_dict['output'],
        max_points=args_dict.get('max_points', 1000)
    )

if __name__ == "__main__":
    main()
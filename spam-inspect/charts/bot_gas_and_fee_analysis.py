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
from common.chart_utils import (
    COLORS, create_figure, create_twin_axes, create_offset_twin_axes,
    add_block_range_info, add_correlation_info, save_figure
)

# Import necessary utilities from your existing codebase
from utils.connection_factory import get_read_connection, get_write_connection, release_connection
from utils.logger import setup_logger

# Set up logger
logger = setup_logger('bot_gas_and_fee_analysis')

def analyze_bot_metrics(start_block: int = None, end_block: int = None, 
                        output_path: str = 'bot_gas_and_fee_analysis.png',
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
        # Create figure with primary axis
        fig, ax1 = create_figure()
        
        # Plot base fee on primary y-axis
        ax1.set_xlabel('Block Number', fontsize=12)
        ax1.set_ylabel('Base Fee (Gwei)', fontsize=12, color=COLORS['base_fee'])
        ax1.plot(df['block_number'], df['ma_base_fee_gwei'], 
                color=COLORS['base_fee'], linewidth=2, label='Base Fee (Gwei)')
        ax1.tick_params(axis='y', labelcolor=COLORS['base_fee'])
        
        # Create first secondary y-axis for bot gas
        ax2 = create_twin_axes(ax1, 'Bot Gas Used', COLORS['gas'])
        ax2.plot(df['block_number'], df['ma_bot_gas'], 
                color=COLORS['gas'], linewidth=2, label='Bot Gas Used')
        
        # Create second secondary y-axis for bot fees
        ax3 = create_offset_twin_axes(ax1, 'Bot Fees (ETH)', COLORS['fees'], offset=60)
        ax3.plot(df['block_number'], df['ma_bot_fees'], 
                color=COLORS['fees'], linewidth=2, label='Bot Fees (ETH)')
        
        # Add title
        plt.title('Combined Bot Metrics Over Time', fontsize=14, fontweight='bold')
        
        # Add legend
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        lines3, labels3 = ax3.get_legend_handles_labels()
        ax1.legend(lines1 + lines2 + lines3, labels1 + labels2 + labels3, loc='upper left')
        
        # Add block range info
        add_block_range_info(fig, df['block_number'].min(), df['block_number'].max(), window)
        
        # Add correlation information
        correlations = [
            ('Bot Gas', 'Bot Fees', df['bot_gas'].corr(df['bot_fees'])),
            ('Base Fee', 'Bot Fees', df['base_fee_gwei'].corr(df['bot_fees']))
        ]
        add_correlation_info(fig, correlations)
        
        # Save the figure
        save_figure(fig, output_path)
        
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
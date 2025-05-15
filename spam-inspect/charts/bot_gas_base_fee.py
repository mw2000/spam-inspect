import os
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict, Tuple, Optional

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Now import from the root package
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger

# Import from common modules
from common.chart_args import setup_common_args, parse_args, get_block_range, generate_output_path
from common.data_loader import get_comprehensive_dataframe, calculate_moving_averages
from common.chart_utils import (
    COLORS, create_figure, add_block_range_info, save_figure,
    add_axes_annotation, apply_chart_style, create_twin_axes,
    add_correlation_info
)

# Set up logger
logger = setup_logger('bot_gas_base_fee')

def create_bot_gas_base_fee_chart(df: pd.DataFrame, output_path: str, window: int = 50, title_suffix: str = ""):
    """
    Create a visualization showing bot gas usage over time against the base fee.
    
    Args:
        df: DataFrame with block data
        output_path: Path to save the output visualization
        window: Window size for moving averages
        title_suffix: Optional suffix to add to the plot title
    """
    # Ensure we have the necessary columns
    required_columns = ['bot_gas', 'base_fee_gwei']
    if not all(col in df.columns for col in required_columns):
        logger.error(f"Missing required columns. Available columns: {df.columns.tolist()}")
        return
    
    try:
        # Calculate moving averages
        columns_for_ma = ['bot_gas', 'base_fee_gwei']
        df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
        
        # Create figure
        fig, ax1 = create_figure(figsize=(12, 7))
        
        # Plot ONLY the moving average for bot gas usage on primary y-axis (in millions)
        bot_gas_in_millions = df_with_ma['ma_bot_gas'] / 1_000_000
        ax1.plot(df_with_ma.index, bot_gas_in_millions, 
                color=COLORS['primary_blue'], linewidth=2.5, label='Bot Gas Usage (MA)')
        ax1.set_xlabel('Block Number', fontsize=12, fontweight='bold')
        ax1.set_ylabel('Gas Used (millions)', fontsize=12, fontweight='bold', color=COLORS['primary_blue'])
        ax1.tick_params(axis='y', labelcolor=COLORS['primary_blue'])
        
        # Format x-axis to show full block numbers
        min_block = df_with_ma.index.min()
        max_block = df_with_ma.index.max()
        
        # Set appropriate number of ticks based on the range
        num_ticks = min(5, max(3, (max_block - min_block) // 1000))
        tick_positions = np.linspace(min_block, max_block, num_ticks)
        ax1.set_xticks(tick_positions)
        ax1.set_xticklabels([f"{int(pos):,}" for pos in tick_positions], rotation=0)
        
        # Create secondary y-axis for base fee
        ax2 = create_twin_axes(ax1, 'Base Fee (Gwei)', COLORS['fees'])
        # Plot ONLY the moving average for base fee
        ax2.plot(df_with_ma.index, df_with_ma['ma_base_fee_gwei'], 
                color=COLORS['fees'], linewidth=2.5, label='Base Fee (MA)')
        
        # Add title
        plt.title(f'Bot Gas Usage vs Base Fee Over Time{title_suffix}', fontsize=14, fontweight='bold')
        
        # Add grid
        ax1.grid(True, linestyle='--', alpha=0.3)
        
        # Combine legends from both axes
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left')
        
        # Add correlation and block range info
        add_correlation_info(fig, df, 'bot_gas', 'base_fee_gwei')
        add_block_range_info(fig, df.index.min(), df.index.max(), actual_window)
        
        # Save the plot
        save_figure(fig, output_path)
        
        logger.info(f"Saved bot gas vs base fee plot to {output_path}")
    except Exception as e:
        logger.error(f"Error creating bot gas vs base fee plot: {str(e)}")
        import traceback
        traceback.print_exc()

def analyze_bot_gas_base_fee(start_block: int = None, end_block: int = None, 
                            output_path: str = 'bot_gas_base_fee.png',
                            window: int = 50, max_points: int = 1000):
    """
    Analyze and visualize bot gas usage vs base fee over time.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot
    """
    logger.info(f"Analyzing bot gas usage vs base fee for blocks {start_block or 'start'} to {end_block or 'end'}")
    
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
        logger.warning("No data found in the specified block range.")
        return
    
    # Set block_number as index for plotting if not already
    if 'block_number' in df.columns and df.index.name != 'block_number':
        df = df.set_index('block_number')
    
    # Create title suffix based on block range
    title_suffix = ""
    if start_block is not None and end_block is not None:
        title_suffix = f" (Blocks {start_block:,} - {end_block:,})"
    elif start_block is not None:
        title_suffix = f" (From Block {start_block:,})"
    elif end_block is not None:
        title_suffix = f" (Until Block {end_block:,})"
    
    # Create the visualization
    create_bot_gas_base_fee_chart(df, output_path, window, title_suffix)
    
    # Print summary statistics
    print_summary_statistics(df)

def print_summary_statistics(df: pd.DataFrame):
    """
    Print summary statistics for bot gas usage and base fee.
    
    Args:
        df: DataFrame with block data
    """
    logger.info("Bot Gas vs Base Fee Summary Statistics:")
    logger.info("--------------------------------------------------")
    
    # Check if we have data
    if df.empty:
        logger.warning("No data available.")
        return
    
    # Calculate statistics
    total_blocks = len(df)
    avg_bot_gas = df['bot_gas'].mean()
    avg_base_fee = df['base_fee_gwei'].mean()
    correlation = df['bot_gas'].corr(df['base_fee_gwei'])
    
    # Calculate recent statistics (last 100 blocks)
    recent_stats = df.iloc[-100:] if len(df) >= 100 else df
    recent_bot_gas = recent_stats['bot_gas'].mean()
    recent_base_fee = recent_stats['base_fee_gwei'].mean()
    recent_correlation = recent_stats['bot_gas'].corr(recent_stats['base_fee_gwei'])
    
    # Print statistics
    logger.info(f"Total Blocks: {total_blocks:,}")
    logger.info(f"Block Range: {df.index.min():,} - {df.index.max():,}")
    logger.info("")
    logger.info("Average Statistics:")
    logger.info(f"Bot Gas Usage: {avg_bot_gas:,.0f}")
    logger.info(f"Base Fee: {avg_base_fee:.2f} Gwei")
    logger.info(f"Correlation: {correlation:.3f}")
    logger.info("")
    logger.info("Recent Statistics (last 100 blocks):")
    logger.info(f"Bot Gas Usage: {recent_bot_gas:,.0f}")
    logger.info(f"Base Fee: {recent_base_fee:.2f} Gwei")
    logger.info(f"Correlation: {recent_correlation:.3f}")
    
    # Print additional insights
    if correlation > 0.5:
        logger.info("\nInsight: Strong positive correlation between bot gas usage and base fee.")
        logger.info("This suggests bots may be more active during high network congestion periods.")
    elif correlation < -0.5:
        logger.info("\nInsight: Strong negative correlation between bot gas usage and base fee.")
        logger.info("This suggests bots may be more active during low network congestion periods.")
    else:
        logger.info("\nInsight: No strong correlation between bot gas usage and base fee.")
        logger.info("Bot activity appears to be relatively independent of network congestion.")

def main():
    """Main function to run the bot gas vs base fee analysis."""
    # Set up argument parser
    parser = setup_common_args('Analyze bot gas usage vs base fee over time.')
    
    # Parse arguments
    args_dict = parse_args(parser, 'bot_gas_base_fee.png')
    
    # Get block range
    start_block, end_block = get_block_range(args_dict)
    
    # Run analysis
    analyze_bot_gas_base_fee(
        start_block=start_block,
        end_block=end_block,
        output_path=args_dict['output'],
        window=args_dict.get('window', 50),
        max_points=args_dict.get('max_points', 1000)
    )

if __name__ == "__main__":
    main() 
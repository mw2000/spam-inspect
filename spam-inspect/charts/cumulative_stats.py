#!/usr/bin/env python3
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
from common.chart_utils import (
    COLORS, create_figure, add_block_range_info, save_figure,
    add_data_point_annotation, add_axes_annotation
)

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
    df['cum_bot_txs'] = df['bot_tx_count'].cumsum()

    df['cum_total_gas'] = df['total_gas'].cumsum()
    df['cum_bot_gas'] = df['bot_gas'].cumsum()
    
    df['cum_total_fees'] = df['total_fees'].cumsum()
    df['cum_bot_fees'] = df['bot_fees'].cumsum()
    
    # Calculate data availability cumulative metrics if available
    if 'all_tx_da_size' in df.columns and 'collective_impact' in df.columns:
        df['cum_all_tx_da_size'] = df['all_tx_da_size'].cumsum()
        df['cum_collective_impact'] = df['collective_impact'].cumsum()
    
    # Calculate cumulative percentages
    df['cum_bot_tx_pct'] = (df['cum_bot_txs'] / df['cum_total_txs'] * 100).fillna(0)
    df['cum_bot_gas_pct'] = (df['cum_bot_gas'] / df['cum_total_gas'] * 100).fillna(0)
    df['cum_bot_fee_pct'] = (df['cum_bot_fees'] / df['cum_total_fees'] * 100).fillna(0)
    
    # Calculate cumulative DA percentage if data is available
    if 'cum_all_tx_da_size' in df.columns and 'cum_collective_impact' in df.columns:
        df['cum_bot_da_pct'] = (df['cum_collective_impact'] / df['cum_all_tx_da_size'] * 100).fillna(0)
    
    return df

def plot_cumulative_stats(df: pd.DataFrame, output_path: str, include_da: bool = True):
    """
    Create a visualization of cumulative bot statistics.
    
    Args:
        df: DataFrame containing cumulative statistics
        output_path: Path to save the output visualization
        include_da: Whether to include data availability metrics
    """
    logger.info("Creating cumulative statistics plot...")
    
    try:
        # Get min and max block for display
        min_block = df['block_number'].min()
        max_block = df['block_number'].max()
        
        # Get final percentages for display
        last_tx_pct = df['cum_bot_tx_pct'].iloc[-1]
        last_gas_pct = df['cum_bot_gas_pct'].iloc[-1]
        last_fee_pct = df['cum_bot_fee_pct'].iloc[-1]
        last_da_pct = df['cum_bot_da_pct'].iloc[-1] if include_da and 'cum_bot_da_pct' in df.columns else None
        
        # Create figure using the utility function with adjusted figsize
        fig, ax = create_figure(figsize=(10, 6))  # Reduced height to minimize whitespace
        
        # Plot cumulative percentages with consistent colors
        ax.plot(df['block_number'], df['cum_bot_tx_pct'], 
                label='Bot Transaction %', color=COLORS['primary_blue'], linewidth=2.5)
        ax.plot(df['block_number'], df['cum_bot_gas_pct'], 
                label='Bot Gas %', color=COLORS['gas'], linewidth=2.5)
        ax.plot(df['block_number'], df['cum_bot_fee_pct'], 
                label='Bot Fee %', color=COLORS['fees'], linewidth=2.5)
        
        # Add DA percentage line if available
        if include_da and 'cum_bot_da_pct' in df.columns:
            ax.plot(df['block_number'], df['cum_bot_da_pct'], 
                   label='Bot DA %', color=COLORS['da'], linewidth=2.5)
        
        # Set y-axis to start from 0 and add some padding at the top
        max_columns = ['cum_bot_tx_pct', 'cum_bot_gas_pct', 'cum_bot_fee_pct']
        if include_da and 'cum_bot_da_pct' in df.columns:
            max_columns.append('cum_bot_da_pct')
        max_pct = max(df[max_columns].max())
        ax.set_ylim(0, max_pct * 1.1)  # Add 10% padding at the top
        
        # Adjust x-axis to reduce whitespace on the left
        ax.set_xlim(min_block - (max_block - min_block) * 0.01, max_block + (max_block - min_block) * 0.05)
        
        # Add grid for better readability
        ax.grid(True, linestyle='--', alpha=0.7)
        
        # Add labels and title with less padding
        ax.set_xlabel('Block Number', fontsize=12, fontweight='bold')
        ax.set_ylabel('Percentage (%)', fontsize=12, fontweight='bold')
        
        # Create a more descriptive title with block range
        title = f'Cumulative Bot Statistics (Blocks {min_block:,} - {max_block:,})'
        if not include_da:
            title = f'Cumulative Bot Statistics (No DA, Blocks {min_block:,} - {max_block:,})'
        ax.set_title(title, fontsize=14, fontweight='bold', pad=10)
        
        # Add legend with better formatting
        ax.legend(loc='upper left', fontsize=10, framealpha=0.9, edgecolor='gray')
        
        # Add final value annotations directly at the end of each line without arrows
        # Use text instead of annotations for cleaner appearance
        ax.text(
            df['block_number'].iloc[-1] + (max_block - min_block) * 0.01,  # Slight offset
            last_tx_pct,
            f'{last_tx_pct:.2f}%',
            color=COLORS['primary_blue'],
            fontsize=10,
            va='center',
            ha='left',
            fontweight='bold'
        )
        
        ax.text(
            df['block_number'].iloc[-1] + (max_block - min_block) * 0.01,
            last_gas_pct,
            f'{last_gas_pct:.2f}%',
            color=COLORS['gas'],
            fontsize=10,
            va='center',
            ha='left',
            fontweight='bold'
        )
        
        ax.text(
            df['block_number'].iloc[-1] + (max_block - min_block) * 0.01,
            last_fee_pct,
            f'{last_fee_pct:.2f}%',
            color=COLORS['fees'],
            fontsize=10,
            va='center',
            ha='left',
            fontweight='bold'
        )
        
        # Add DA percentage annotation if available
        if last_da_pct is not None:
            ax.text(
                df['block_number'].iloc[-1] + (max_block - min_block) * 0.01,
                last_da_pct,
                f'{last_da_pct:.2f}%',
                color=COLORS['da'],
                fontsize=10,
                va='center',
                ha='left',
                fontweight='bold'
            )
        
        # Add block range info using the utility function
        add_block_range_info(fig, min_block, max_block)
        
        # Adjust layout to minimize whitespace
        plt.subplots_adjust(top=0.9, bottom=0.15, left=0.1, right=0.95)
        
        # Save the figure using the utility function
        save_figure(fig, output_path)
        
        # Print summary statistics
        logger.info("Final Cumulative Statistics:")
        logger.info(f"Blocks analyzed: {min_block:,} to {max_block:,}")
        logger.info(f"Cumulative Bot Transaction %: {last_tx_pct:.2f}%")
        logger.info(f"Cumulative Bot Gas %: {last_gas_pct:.2f}%")
        logger.info(f"Cumulative Bot Fee %: {last_fee_pct:.2f}%")
        if last_da_pct is not None:
            logger.info(f"Cumulative Bot DA %: {last_da_pct:.2f}%")
    except Exception as e:
        logger.error(f"Error creating cumulative stats plot: {str(e)}")
        import traceback
        traceback.print_exc()

def analyze_cumulative_stats(start_block: int = None, end_block: int = None, 
                            output_path: str = None, max_points: int = 1000,
                            include_da: bool = True):
    """
    Analyze transaction statistics and generate cumulative visualizations.
    
    Args:
        start_block: Starting block number
        end_block: Ending block number
        output_path: Path to save the output visualization
        max_points: Maximum number of data points to include
        include_da: Whether to include data availability metrics
    """
    # Load data using the comprehensive data loader
    logger.info(f"Analyzing blocks from {start_block or 'start'} to {end_block or 'end'}...")
    logger.info(f"Output will be saved to: {output_path}")
    logger.info(f"Including DA metrics: {include_da}")
    
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=False,
        include_bot_metrics=True,
        include_da_metrics=include_da,  # Only include DA metrics if requested
        include_block_variables=False,
        max_points=max_points
    )
    
    if df.empty:
        logger.warning("No transaction data found in the specified block range.")
        return
    
    # Calculate cumulative statistics
    df_cumulative = calculate_cumulative_stats(df)
    
    # Plot cumulative statistics
    plot_cumulative_stats(df_cumulative, output_path, include_da=include_da)

def main():
    # Set up argument parser
    parser = setup_common_args('Analyze cumulative transaction statistics.')
    
    # Add DA toggle flag
    parser.add_argument('--no-da', action='store_true',
                       help='Exclude data availability metrics from charts')
    
    # Parse arguments
    args_dict = parse_args(parser, 'cumulative_stats.png')
    
    # Get the value of the no-da flag
    include_da = not args_dict.get('no_da', False)
    
    # Generate output path, appending "_no_da" if the flag is on
    output_path = args_dict['output']
    if not include_da:
        base_name, extension = os.path.splitext(output_path)
        output_path = f"{base_name}_no_da{extension}"
    
    # Run analysis
    analyze_cumulative_stats(
        start_block=args_dict['start'],
        end_block=args_dict['end'],
        output_path=output_path,
        max_points=args_dict.get('max_points', 1000),
        include_da=include_da
    )

if __name__ == "__main__":
    main()

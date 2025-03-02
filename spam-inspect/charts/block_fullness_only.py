import os
import json
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict, Tuple, Optional
import psycopg2
import concurrent.futures
import time
import sys

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Import from the root package
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger
from utils.data_handler import decompress_data

# Import from common modules
from common.chart_args import setup_common_args, parse_args
from common.data_loader import get_comprehensive_dataframe, calculate_moving_averages
from common.chart_utils import (
    COLORS, create_figure, add_horizontal_line, highlight_regions,
    add_text_box, add_block_range_info, save_figure, plot_with_scatter_and_ma,
    add_axes_annotation
)

# Set up logger
logger = setup_logger('plot_block_fullness')

def analyze_block_fullness(start_block: int = None, end_block: int = None, 
                          output_path: str = 'block_fullness_plot_only.png',
                          window: int = 50, max_points: int = 1000,
                          max_workers: int = 4):
    """
    Analyze and visualize block fullness (gas used / gas limit) over time.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the output visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot
        max_workers: Maximum number of parallel workers
    """
    start_time = time.time()
    logger.info(f"Analyzing block fullness for blocks {start_block or 'start'} to {end_block or 'end'}")
    
    try:
        # Load data using the comprehensive data loader
        df = get_comprehensive_dataframe(
            start_block=start_block,
            end_block=end_block,
            include_spam_metrics=False,
            include_bot_metrics=False,
            include_da_metrics=False,
            include_block_variables=True,
            max_points=max_points * 2  # Get more points initially to ensure we capture all full blocks
        )
        
        if df.empty:
            logger.warning("No blocks with valid data found in the specified range.")
            return
        
        # Ensure required columns exist
        required_columns = ['block_number', 'total_gas', 'gas_limit', 'fullness']
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            logger.error(f"Missing required columns: {missing_columns}")
            return
        
        # Sort by block number
        df = df.sort_values('block_number').reset_index(drop=True)
        logger.info(f"Processed {len(df)} blocks with valid data")
        
        # Store all 100% full blocks before any downsampling
        all_full_blocks = df[df['fullness'] >= 1.0].copy()
        
        # Calculate moving averages
        columns_for_ma = ['fullness']
        df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
        
        # Downsample if needed, but ensure 100% full blocks are included
        if len(df) > max_points:
            logger.info(f"Downsampling from {len(df)} to approximately {max_points} points while preserving full blocks")
            
            # Identify blocks that are 100% full
            full_blocks = df[df['fullness'] >= 1.0]
            non_full_blocks = df[df['fullness'] < 1.0]
            
            # Calculate how many non-full blocks we can include
            remaining_points = max_points - len(full_blocks)
            
            if remaining_points > 0 and len(non_full_blocks) > remaining_points:
                # Downsample only the non-full blocks
                sample_step = len(non_full_blocks) // remaining_points
                sampled_non_full = non_full_blocks.iloc[::sample_step].reset_index(drop=True)
                
                # Combine full blocks with sampled non-full blocks
                df = pd.concat([full_blocks, sampled_non_full])
                df = df.sort_values('block_number').reset_index(drop=True)
                
                # Recalculate moving averages after downsampling
                df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
                
                logger.info(f"Final dataset has {len(df)} points, including all {len(full_blocks)} full blocks")
            else:
                logger.info("No downsampling needed after accounting for full blocks")
        
        # Create visualization with all full blocks highlighted
        create_fullness_plot(df_with_ma, all_full_blocks, output_path, actual_window)
        
        # Print summary statistics
        print_fullness_summary(df)
        
        end_time = time.time()
        elapsed_time = end_time - start_time
        logger.info(f"Analysis complete in {elapsed_time:.2f} seconds")
        
    except Exception as e:
        logger.error(f"Error analyzing block fullness: {str(e)}")
        import traceback
        traceback.print_exc()

def create_fullness_plot(df: pd.DataFrame, all_full_blocks: pd.DataFrame, output_path: str, window_size: int):
    """
    Create a visualization of block fullness with moving averages.
    Highlight ALL blocks that are 100% full or more with vertical lines, even those not in the downsampled dataset.
    
    Args:
        df: DataFrame containing the metrics (potentially downsampled)
        all_full_blocks: DataFrame containing all 100% full blocks (not downsampled)
        output_path: Path to save the output visualization
        window_size: Window size used for moving averages
    """
    logger.info("Creating block fullness plot...")
    
    try:
        # Create figure using the utility function
        fig, ax = create_figure(figsize=(12, 7))
        
        # Plot block fullness using the utility function
        plot_with_scatter_and_ma(
            ax=ax,
            df=df,
            x_col='block_number',
            y_col='fullness',
            ma_col='ma_fullness',
            color=COLORS['fullness'],
            label=f'Block Fullness (MA, window={window_size})',
            alpha=0.4,
            scatter_size=15
        )
        
        # Add a horizontal line at 100% fullness using the utility function
        add_horizontal_line(ax, 1.0, label='100% Full')
        
        # Highlight ALL blocks that are 100% full or more with vertical lines
        if not all_full_blocks.empty:
            # Use the highlight_regions utility to add vertical lines for full blocks
            full_blocks_count = highlight_regions(
                ax=ax,
                df=all_full_blocks,
                x_col='block_number',
                condition_col='fullness',
                threshold=1.0,
                color=COLORS['reference_line'],
                alpha=0.15,
                linewidth=1.5
            )
            
            # Add annotation about full blocks using the new utility
            total_blocks = df['block_number'].nunique()
            full_blocks_pct = (full_blocks_count / total_blocks) * 100 if total_blocks > 0 else 0
            
            add_axes_annotation(
                ax=ax,
                text=f"{full_blocks_count} blocks at 100%+ fullness ({full_blocks_pct:.1f}% of total)",
                position=(0.5, 0.95),
                color=COLORS['reference_line'],
                fontsize=9,
                ha='center',
                va='top',
                bbox_props=dict(boxstyle="round,pad=0.3", fc="white", ec=COLORS['reference_line'], alpha=0.8)
            )
            
            # Add note about downsampling but preserving full blocks
            if len(df) < total_blocks:
                add_axes_annotation(
                    ax=ax,
                    text=f"Note: Chart shows {len(df)} of {total_blocks} blocks, but ALL {full_blocks_count} full blocks are highlighted",
                    position=(0.5, 0.02),
                    color=COLORS['reference_line'],
                    fontsize=8,
                    ha='center',
                    va='bottom'
                )
        
        # Set labels and title
        ax.set_xlabel('Block Number', fontsize=12)
        ax.set_ylabel('Block Fullness (Gas Used / Gas Limit)', fontsize=12)
        ax.set_title('Block Fullness Over Time', fontsize=14, fontweight='bold')
        
        # Set y-axis limits with some padding
        ax.set_ylim(0, max(1.1, df['fullness'].max() * 1.1))
        
        # Add legend
        ax.legend(loc='upper left')
        
        # Add block range info using the utility function
        add_block_range_info(fig, df['block_number'].min(), df['block_number'].max(), window_size)
        
        # Save the figure using the utility function
        save_figure(fig, output_path)
        
        logger.info(f"Saved block fullness plot to {output_path}")
    except Exception as e:
        logger.error(f"Error creating block fullness plot: {str(e)}")
        import traceback
        traceback.print_exc()

def print_fullness_summary(df: pd.DataFrame):
    """Print summary statistics for block fullness data."""
    print("\nBlock Fullness Statistics:")
    print("--------------------------------------------------")
    
    # Calculate statistics
    avg_fullness = df['fullness'].mean() * 100  # Convert to percentage
    median_fullness = df['fullness'].median() * 100
    min_fullness = df['fullness'].min() * 100
    max_fullness = df['fullness'].max() * 100
    
    # Count blocks by fullness ranges
    full_blocks = (df['fullness'] >= 0.99).sum()
    nearly_full = ((df['fullness'] >= 0.9) & (df['fullness'] < 0.99)).sum()
    half_full = ((df['fullness'] >= 0.5) & (df['fullness'] < 0.9)).sum()
    under_half = (df['fullness'] < 0.5).sum()
    
    # Print statistics
    print(f"Total Blocks Analyzed: {len(df):,}")
    print(f"Average Block Fullness: {avg_fullness:.2f}%")
    print(f"Median Block Fullness: {median_fullness:.2f}%")
    print(f"Minimum Block Fullness: {min_fullness:.2f}%")
    print(f"Maximum Block Fullness: {max_fullness:.2f}%")
    print()
    print("Block Fullness Distribution:")
    print(f"Full Blocks (≥99%): {full_blocks:,} ({full_blocks/len(df)*100:.2f}%)")
    print(f"Nearly Full (90-99%): {nearly_full:,} ({nearly_full/len(df)*100:.2f}%)")
    print(f"Half to Nearly Full (50-90%): {half_full:,} ({half_full/len(df)*100:.2f}%)")
    print(f"Under Half Full (<50%): {under_half:,} ({under_half/len(df)*100:.2f}%)")

def main():
    # Set up parser with common arguments
    parser = setup_common_args('Analyze and plot block fullness')
    
    # Parse arguments
    args_dict = parse_args(parser, 'block_fullness_plot_only.png')
    
    # Run analysis
    analyze_block_fullness(
        start_block=args_dict['start'],
        end_block=args_dict['end'],
        window=args_dict.get('window', 50),
        output_path=args_dict['output'],
        max_points=args_dict.get('max_points', 1000)
    )

if __name__ == "__main__":
    main() 
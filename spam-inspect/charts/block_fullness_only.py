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

# Set up logger
logger = setup_logger('plot_block_fullness')

def process_block_batch(batch_range: Tuple[int, int]):
    """
    Process a batch of blocks and return block fullness data.
    
    Args:
        batch_range: Tuple of (start_block, end_block) for this batch
        
    Returns:
        List of dictionaries with block fullness data
    """
    batch_start, batch_end = batch_range
    blocks_data = []
    
    # Get a dedicated connection for this worker
    conn = get_read_connection()
    
    try:
        logger.info(f"Worker processing blocks {batch_start} to {batch_end}...")
        
        # Build query conditions
        conditions = ["ta.block_number >= %s", "ta.block_number <= %s"]
        params = [batch_start, batch_end]
        
        where_clause = " AND ".join(conditions)
        if where_clause:
            where_clause = "WHERE " + where_clause
        
        # Query to get block stats
        block_stats_query = f"""
            SELECT 
                ta.block_number,
                SUM(ta.gas_used) AS total_gas
            FROM tx_analysis ta
            {where_clause}
            GROUP BY ta.block_number
        """
        cursor = conn.cursor()
        cursor.execute(block_stats_query, params)
        
        # Store results in a dictionary for later joining
        block_stats = {}
        for row in cursor.fetchall():
            block_num, total_gas = row
            if total_gas and total_gas > 0:
                block_stats[block_num] = {
                    'total_gas': float(total_gas)
                }
        
        if not block_stats:
            logger.warning(f"No blocks with transaction data found in batch {batch_start}-{batch_end}.")
            return blocks_data
        
        # Now get block data for blocks that have stats
        block_list = list(block_stats.keys())
        placeholders = ','.join(['%s'] * len(block_list))
        
        block_data_query = f"""
            SELECT block_number, block_txs
            FROM block_data
            WHERE block_number IN ({placeholders})
        """
        cursor.execute(block_data_query, block_list)
        
        # Process results
        for row in cursor.fetchall():
            block_num, block_txs_compressed = row
            
            # Skip if we don't have stats for this block (shouldn't happen)
            if block_num not in block_stats:
                continue
                
            # Decompress and parse block data to get gas limit
            block_json = decompress_data(block_txs_compressed)
            block_data = json.loads(block_json)
            
            # Extract gas limit
            gas_limit = int(block_data.get('gasLimit', '0x0'), 16)
            
            # Get stats for this block
            total_gas = block_stats[block_num]['total_gas']
            
            # Calculate block fullness
            fullness = total_gas / gas_limit if gas_limit > 0 else 0
            
            blocks_data.append({
                'block_number': block_num,
                'gas_limit': float(gas_limit),
                'total_gas': float(total_gas),
                'fullness': float(fullness)
            })
        
        return blocks_data
    
    except Exception as e:
        logger.error(f"Error processing batch {batch_start}-{batch_end}: {str(e)}")
        import traceback
        traceback.print_exc()
        return []
    
    finally:
        release_connection(conn)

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
        # Create figure
        fig, ax = plt.subplots(figsize=(12, 7))
        
        # Plot block fullness
        color = '#1f77b4'  # blue
        color_light = '#9ecae1'  # lighter blue for scatter points
        
        # Plot individual data points with small dots
        ax.scatter(df['block_number'], df['fullness'], color=color_light, s=15, alpha=0.4, label='_nolegend_')
        
        # Plot moving average line
        ax.plot(df['block_number'], df['ma_fullness'], color=color, linewidth=2.5, label=f'Block Fullness (MA, window={window_size})')
        
        # Add a horizontal line at 100% fullness
        ax.axhline(y=1.0, color='#d62728', linestyle='--', alpha=0.5, label='100% Full')
        
        # Highlight ALL blocks that are 100% full or more with vertical lines
        if not all_full_blocks.empty:
            for block_num in all_full_blocks['block_number']:
                ax.axvline(x=block_num, color='#d62728', alpha=0.15, linewidth=1.5)
            
            # Add a note about the number of 100% full blocks
            full_blocks_count = len(all_full_blocks)
            total_blocks = df['block_number'].nunique()
            full_blocks_pct = (full_blocks_count / total_blocks) * 100 if total_blocks > 0 else 0
            
            # Add annotation about full blocks
            fig.text(0.5, 0.95, 
                     f"{full_blocks_count} blocks at 100%+ fullness ({full_blocks_pct:.1f}% of total)",
                     fontsize=9, color='#d62728', ha='center', va='top',
                     bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#d62728", alpha=0.8))
            
            # Add note about downsampling but preserving full blocks
            if len(df) < total_blocks:
                fig.text(0.5, 0.02, 
                         f"Note: Chart shows {len(df)} of {total_blocks} blocks, but ALL {full_blocks_count} full blocks are highlighted",
                         fontsize=8, color='#d62728', ha='center', va='bottom')
        
        # Set labels and title
        ax.set_xlabel('Block Number', fontsize=12)
        ax.set_ylabel('Block Fullness (Gas Used / Gas Limit)', fontsize=12)
        ax.set_title('Block Fullness Over Time', fontsize=14, fontweight='bold')
        
        # Set y-axis limits with some padding
        ax.set_ylim(0, max(1.1, df['fullness'].max() * 1.1))
        
        # Add grid
        ax.grid(True, linestyle='--', alpha=0.3)
        
        # Add legend
        ax.legend(loc='upper left')
        
        # Add notes
        min_block = df['block_number'].min()
        max_block = df['block_number'].max()
        fig.text(0.02, 0.01, f"Moving average window: {window_size} blocks", fontsize=8, color='gray')
        fig.text(0.98, 0.01, f"Block range: {min_block} - {max_block}", fontsize=8, color='gray', ha='right')
        
        plt.tight_layout()
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.close()
        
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
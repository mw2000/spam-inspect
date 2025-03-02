import concurrent.futures
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from typing import List, Dict, Any, Tuple
from collections import defaultdict
import argparse
import os
import time
from mpl_toolkits.axes_grid1 import make_axes_locatable

from common.path_setup import setup_path
setup_path()

# Import from common modules
from common.chart_args import setup_common_args, parse_args, generate_output_path
from common.data_loader import get_comprehensive_dataframe

from utils.data_handler import get_read_connection, release_connection, get_tx_analysis, find_or_fetch_block
from utils.types import AnalysisResult, TransactionFees
from analyzer.block_analyzer import BlockAnalyzer
from utils.config import Config, get_config
from utils.logger import setup_logger


### NOTE: THIS SCRIPT DOESN'T USE THE SHARED CHART UTILS because it has a unique look designed for this specific chart.

# Set up logger
logger = setup_logger('scatter_plot')

def process_block_batch(batch_range: Tuple[int, int], config: Config) -> Dict[str, Dict]:
    """
    Process a batch of blocks and return transaction data.
    
    Args:
        batch_range: Tuple of (start_block, end_block) for this batch
        config: Configuration object
        
    Returns:
        Dictionary of transaction data keyed by tx_hash
    """
    batch_start, batch_end = batch_range
    batch_txs = {}
    
    # Get a dedicated connection for this worker
    conn = get_read_connection()
    try:
        print(f"Worker processing blocks {batch_start} to {batch_end}...")
        
        # Fetch and use transaction analyses directly for all blocks in the batch
        for block_number in range(batch_start, batch_end + 1):
            tx_analyses = get_tx_analysis(conn, block_number=block_number)
            
            # Directly convert each AnalysisResult to our required format
            for analysis in tx_analyses:
                batch_txs[analysis.tx_hash] = {
                    'tx_hash': analysis.tx_hash,
                    'from_address': analysis.from_address,
                    'to_address': analysis.to_address,
                    'gas_used': analysis.gas_used,
                    'total_fee': analysis.total_fee,  # Using property accessor
                    'is_spam': analysis.is_spam
                }
        
        return batch_txs
    
    finally:
        release_connection(conn)

def create_gas_fee_scatter_plot_range(start_block: int, end_block: int, config: Config = None, 
                                     max_workers: int = 4, min_tx_threshold: int = 10, 
                                     output: str = None):
    """
    Create a scatter plot at the ADDRESS level showing gas usage vs fees.
    
    Args:
        start_block: First block to analyze
        end_block: Last block to analyze
        config: Configuration object
        max_workers: Maximum number of parallel workers
        min_tx_threshold: Minimum number of transactions for an address to be included
        output: Path to save the output visualization
    """
    start_time = time.time()
    
    if config is None:
        config = get_config()
    
    # Determine if this is a large run
    is_large_run = (end_block - start_block + 1) > 500
    min_tx_threshold = min_tx_threshold if is_large_run else 1
    
    if is_large_run:
        logger.info(f"Large block range detected ({end_block - start_block + 1} blocks). "
                   f"Will filter out addresses with fewer than {min_tx_threshold} transactions.")
    
    # Load data using the comprehensive data loader
    logger.info(f"Loading transaction data for blocks {start_block} to {end_block}...")
    
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=True,
        include_bot_metrics=True,
        include_da_metrics=False,
        include_block_variables=False,
        include_transaction_details=True,  # Changed from include_tx_details
        max_points=None  # Don't downsample for scatter plot
    )
    
    if df.empty:
        logger.warning("No transaction data found in the specified block range.")
        return
    
    logger.info(f"Loaded data for {len(df)} blocks with transactions.")
    
    # -------------------------------------------------------
    # 1. Extract transaction data
    # -------------------------------------------------------
    all_txs = {}
    
    # Process each transaction
    for _, row in df.iterrows():
        # Extract transaction details
        tx_details = row.get('tx_details', [])
        
        for tx in tx_details:
            tx_hash = tx.get('tx_hash')
            if not tx_hash:
                continue
                
            all_txs[tx_hash] = {
                'block_number': row['block_number'],
                'from_address': tx.get('from_address'),
                'to_address': tx.get('to_address'),
                'gas_used': tx.get('gas_used'),
                'total_fee': tx.get('total_fee'),
                'is_spam': tx.get('is_spam', False)
            }
    
    logger.info(f"Extracted {len(all_txs)} transactions for analysis.")
    
    # -------------------------------------------------------
    # 2. Group by Address (Bot = to_address, Non-Bot = from_address)
    # -------------------------------------------------------
    bot_groups = defaultdict(list)
    non_bot_groups = defaultdict(list)
    
    for tx_hash, tx_data in all_txs.items():
        if tx_data['gas_used'] is None or tx_data['total_fee'] is None:
            continue  # skip incomplete
    
        if tx_data['is_spam']:
            bot_groups[tx_data['to_address']].append(tx_data)
        else:
            non_bot_groups[tx_data['from_address']].append(tx_data)
    
    # -------------------------------------------------------
    # 3. Calculate average fee, total gas used, and tx_count
    # -------------------------------------------------------
    bot_data = []
    for address, txs in bot_groups.items():
        if not txs:
            continue
        tx_count = len(txs)
        # Skip addresses with few transactions for large runs
        if tx_count < min_tx_threshold:
            continue
            
        avg_fee = np.mean([tx['total_fee'] for tx in txs])
        total_gas = sum(tx['gas_used'] for tx in txs)
        bot_data.append({
            'address': address,
            'avg_fee': avg_fee,
            'total_gas_used': total_gas,
            'tx_count': tx_count
        })
    
    non_bot_data = []
    for address, txs in non_bot_groups.items():
        if not txs:
            continue
        tx_count = len(txs)
        # Skip addresses with few transactions for large runs
        if tx_count < min_tx_threshold:
            continue
            
        avg_fee = np.mean([tx['total_fee'] for tx in txs])
        total_gas = sum(tx['gas_used'] for tx in txs)
        non_bot_data.append({
            'address': address,
            'avg_fee': avg_fee,
            'total_gas_used': total_gas,
            'tx_count': tx_count
        })
    
    bot_df = pd.DataFrame(bot_data)
    non_bot_df = pd.DataFrame(non_bot_data)
    
    # -------------------------------------------------------
    # 4. Compute overall ratios for the Title
    # -------------------------------------------------------
    total_bot_gas_all_txs = sum(
        tx['gas_used'] for tx_hash, tx in all_txs.items() 
        if tx['is_spam'] and tx['gas_used'] is not None
    )
    total_bot_fee_all_txs = sum(
        tx['total_fee'] for tx_hash, tx in all_txs.items() 
        if tx['is_spam'] and tx['total_fee'] is not None
    )
    
    total_non_bot_gas_all_txs = sum(
        tx['gas_used'] for tx_hash, tx in all_txs.items() 
        if not tx['is_spam'] and tx['gas_used'] is not None
    )
    total_non_bot_fee_all_txs = sum(
        tx['total_fee'] for tx_hash, tx in all_txs.items() 
        if not tx['is_spam'] and tx['total_fee'] is not None
    )
    
    overall_gas = total_bot_gas_all_txs + total_non_bot_gas_all_txs
    overall_fee = total_bot_fee_all_txs + total_non_bot_fee_all_txs
    
    if overall_gas > 0:
        bot_gas_ratio = 100.0 * (total_bot_gas_all_txs / overall_gas)
    else:
        bot_gas_ratio = 0.0
    
    if overall_fee > 0:
        bot_fee_ratio = 100.0 * (total_bot_fee_all_txs / overall_fee)
    else:
        bot_fee_ratio = 0.0
    
    # -------------------------------------------------------
    # 5. Dynamically determine bubble scale
    # -------------------------------------------------------
    # We'll define a "maximum marker area" for the address with the highest tx_count
    MAX_MARKER_AREA = 1200  # in points^2, tweak to taste
    
    # Find the largest tx_count across both dataframes (if they're not empty)
    max_bot_tx = bot_df['tx_count'].max() if not bot_df.empty else 1
    max_non_bot_tx = non_bot_df['tx_count'].max() if not non_bot_df.empty else 1
    max_tx_count = max(max_bot_tx, max_non_bot_tx)
    
    # Avoid division by zero if there's no data
    if max_tx_count == 0:
        max_tx_count = 1
    
    # scale_factor ensures the largest bubble is ~ MAX_MARKER_AREA
    scale_factor = MAX_MARKER_AREA / np.sqrt(max_tx_count)
    
    # -------------------------------------------------------
    # 6. Create the Scatter Plot
    # -------------------------------------------------------
    plt.figure(figsize=(14, 9))
    ax = plt.gca()
    
    # Log scales for better separation
    ax.set_xscale('log')
    ax.set_yscale('log')
    
    # Plot Non-Bot (gray)
    if not non_bot_df.empty:
        ax.scatter(
            non_bot_df['avg_fee'],
            non_bot_df['total_gas_used'],
            s=scale_factor * np.sqrt(non_bot_df['tx_count']),
            alpha=0.3,
            color='gray',
            label='Non-Bot',
            edgecolors='none'
        )
    
    # Plot Bot (red)
    if not bot_df.empty:
        ax.scatter(
            bot_df['avg_fee'],
            bot_df['total_gas_used'],
            s=scale_factor * np.sqrt(bot_df['tx_count']),
            alpha=0.7,
            color='red',
            label='Bot',
            edgecolors='none'
        )
    
    # Add filtering info to the title
    title_text = (
        f'Bots consume {bot_gas_ratio:.2f}% of total gas but pay only {bot_fee_ratio:.2f}% of total fees.\n'
        f'Blocks {start_block} to {end_block}'
    )
    if is_large_run:
        title_text += f' (Showing addresses with {min_tx_threshold}+ transactions)'
        
    ax.set_title(title_text, fontsize=15, fontweight='bold', pad=15)
    ax.set_xlabel('Average Fee (ETH)', fontsize=13, fontweight='bold')
    ax.set_ylabel('Total Gas Used', fontsize=13, fontweight='bold')
    
    # Force y-axis to start at 10^4 if you wish
    ax.set_ylim(bottom=1e6)
    
    # Light grid
    ax.grid(True, which='both', alpha=0.2, linestyle='--')
    
    # Create the main legend
    main_legend = ax.legend(loc='upper right', fontsize=11, framealpha=0.9, edgecolor='black')
    
    # -------------------------------------------------------
    # 7. Dynamically choose reference sizes for the legend
    # -------------------------------------------------------
    # Analyze the actual transaction count distribution
    all_tx_counts = []
    if not bot_df.empty:
        all_tx_counts.extend(bot_df['tx_count'].tolist())
    if not non_bot_df.empty:
        all_tx_counts.extend(non_bot_df['tx_count'].tolist())
    
    if all_tx_counts:
        # Calculate the actual min and max tx counts
        min_tx = min(all_tx_counts)
        max_tx = max(all_tx_counts)
        
        # Choose 3-4 reference sizes that span the range in a log scale
        # Always include the min_tx_threshold as the first size
        sizes_for_legend = [min_tx_threshold]
        
        if max_tx > min_tx_threshold:
            # Calculate potential intermediate points on a log scale
            if max_tx > 10 * min_tx_threshold:
                # For ranges spanning multiple orders of magnitude
                log_min = np.log10(min_tx_threshold)
                log_max = np.log10(max_tx)
                
                # Choose 2-4 points between min and max on a log scale
                num_points = 4 if log_max - log_min > 2 else 2
                
                for i in range(1, num_points):
                    # Calculate intermediate points and round to nice numbers
                    log_val = log_min + (i * (log_max - log_min) / num_points)
                    val = 10 ** log_val
                    
                    # Round to a nice number (nearest power of 10 or 5*power of 10)
                    magnitude = 10 ** int(np.log10(val))
                    if val < 2 * magnitude:
                        nice_val = magnitude
                    elif val < 5 * magnitude:
                        nice_val = 2 * magnitude
                    else:
                        nice_val = 5 * magnitude
                    
                    sizes_for_legend.append(int(nice_val))
            else:
                # For smaller ranges, just add one intermediate point
                sizes_for_legend.append(int((min_tx_threshold + max_tx) / 2))
            
            # Add the maximum as the last reference size
            sizes_for_legend.append(int(max_tx))
        
        # Remove duplicates and sort
        sizes_for_legend = sorted(list(set(sizes_for_legend)))
    else:
        # Fallback if no transaction data
        sizes_for_legend = [10, 100, 1000]
    
    size_handles = []
    size_labels = []
    for val in sizes_for_legend:
        handle = plt.scatter(
            [], [], 
            s=scale_factor * np.sqrt(val), 
            color='gray', alpha=0.5, edgecolors='none'
        )
        size_handles.append(handle)
        size_labels.append(f"{val} TXs")
    
    size_legend = ax.legend(
        size_handles, size_labels, 
        title="Bubble Size", loc='lower right',
        fontsize=10, framealpha=0.9, edgecolor='black'
    )
    ax.add_artist(main_legend)  # keep main legend
    ax.add_artist(size_legend)  # add size legend
    
    plt.tight_layout()
    
    plt.savefig(output, dpi=300, bbox_inches='tight')
    plt.close()
    
    # -------------------------------------------------------
    # 8. Print Summary
    # -------------------------------------------------------
    end_time = time.time()
    elapsed_time = end_time - start_time
    
    logger.info(f"Analysis complete in {elapsed_time:.2f} seconds")
    logger.info(f"Blocks {start_block} to {end_block} Analysis (Grouped by Address):")
    logger.info(f"Total transactions: {len(all_txs)}")
    logger.info(f"Unique bot addresses (after filtering): {len(bot_df)}")
    logger.info(f"Unique non-bot addresses (after filtering): {len(non_bot_df)}")
    if is_large_run:
        logger.info(f"Note: Only showing addresses with {min_tx_threshold}+ transactions")
    logger.info(f"Bots consume {bot_gas_ratio:.2f}% of total gas but pay only {bot_fee_ratio:.2f}% of total fees.")
    logger.info(f"Plot saved to: {output}")

def main():
    # Set up argument parser
    parser = setup_common_args('Create gas fee scatter plot for blockchain transactions')

    parser.add_argument('-min', type=int, default=10, 
                        help='Minimum number of transactions to include in the analysis')
    
    # Parse arguments
    args_dict = parse_args(parser, 'scatter_plot.png')
    
    # Run analysis
    create_gas_fee_scatter_plot_range(
        start_block=args_dict['start'],
        end_block=args_dict['end'],
        config=get_config(),
        max_workers=args_dict['workers'],
        min_tx_threshold=args_dict['min'],
        output=args_dict['output']
    )

if __name__ == "__main__":
    main()
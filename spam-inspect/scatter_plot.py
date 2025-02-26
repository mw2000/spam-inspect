import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from typing import List, Dict, Any
from collections import defaultdict
import argparse
from mpl_toolkits.axes_grid1 import make_axes_locatable

from utils.data_handler import get_read_connection, release_connection, get_tx_analysis, find_or_fetch_block
from utils.types import AnalysisResult, TransactionFees
from analyzer.block_analyzer import BlockAnalyzer
from utils.config import Config, get_config

def create_gas_fee_scatter_plot_range(start_block: int, end_block: int, config: Config = None):
    """
    Create a scatter plot at the ADDRESS level:
      - X-axis: Average Fee (ETH) for all txs by that address
      - Y-axis: Total Gas Used by that address
    Distinguishes between bot and non-bot addresses, highlighting the
    disproportionate gas usage vs. fees paid by bots.
    
    Dynamically sizes bubbles using sqrt(tx_count), scaled so that the address
    with the highest tx_count hits a fixed maximum marker area.
    
    For large block ranges (>500 blocks), filters out addresses with <10 transactions.
    """
    if config is None:
        config = get_config()
    
    # Determine if this is a large run
    is_large_run = (end_block - start_block + 1) > 500
    min_tx_threshold = 10 if is_large_run else 1
    
    if is_large_run:
        print(f"Large block range detected ({end_block - start_block + 1} blocks). "
              f"Will filter out addresses with fewer than {min_tx_threshold} transactions.")
    
    conn = get_read_connection()
    try:
        all_txs = {}

        # -------------------------------------------------------
        # 1. Gather transactions for each block in the range
        # -------------------------------------------------------
        for block_number in range(start_block, end_block + 1):
            print(f"Processing block {block_number}...")

            # Known transaction analyses (spam, fees, etc.)
            tx_analyses = get_tx_analysis(conn, block_number=block_number)

            # Fetch block data
            rpc_url = config["non_prod_rpc"]
            try:
                block_traces, block_receipts, block_txs = find_or_fetch_block(
                    block_number, rpc_url, quiet=True
                )
            except Exception as e:
                print(f"Error fetching block {block_number}: {e}")
                continue

            # Index transactions in this block
            for tx in block_txs.transactions:
                tx_hash = tx['hash']
                all_txs[tx_hash] = {
                    'tx_hash': tx_hash,
                    'from_address': tx['from'],
                    'to_address': tx.get('to', 'Contract Creation'),
                    'gas_used': None,
                    'total_fee': None,
                    'is_spam': False,
                }

            # Fill gas_used from receipts
            for receipt in block_receipts:
                tx_hash = receipt.transactionHash
                if tx_hash in all_txs:
                    all_txs[tx_hash]['gas_used'] = receipt.gasUsed

            # Update spam/fee data from analyses
            for tx_info in tx_analyses:
                tx_hash = tx_info['tx_hash']
                if tx_hash in all_txs:
                    all_txs[tx_hash]['is_spam'] = tx_info['is_spam']
                    all_txs[tx_hash]['total_fee'] = (
                        tx_info['base_fee_paid']
                        + tx_info['priority_fee_paid']
                        + tx_info['l1_fee']
                    )

            # Calculate missing fees
            analyzer = BlockAnalyzer(config=config, quiet=True)
            analyzer.block_receipts = block_receipts
            analyzer.block_txs = block_txs
            analyzer._set_base_fee()

            for tx_hash, tx_data in all_txs.items():
                if tx_data['total_fee'] is None and tx_data['gas_used'] is not None:
                    try:
                        fee_details = analyzer._get_tx_fee(tx_hash, tx_data['gas_used'])
                        tx_data['total_fee'] = fee_details.total_fee
                    except Exception as e:
                        print(f"Error calculating fee for {tx_hash}: {e}")
                        tx_data['total_fee'] = 0
        
        # -------------------------------------------------------
        # 2. Group by Address (Bot = to_address, Non-Bot = from_address)
        # -------------------------------------------------------
        from collections import defaultdict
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

        ax.set_title(
            f'Bots consume {bot_gas_ratio:.2f}% of total gas but pay only {bot_fee_ratio:.2f}% of total fees.\n'
            f'Blocks {start_block} to {end_block}'
        )

        ax.set_xlabel('Average Fee (ETH)', fontsize=13, fontweight='bold')
        ax.set_ylabel('Total Gas Used', fontsize=13, fontweight='bold')

        # Force y-axis to start at 10^4 if you wish
        ax.set_ylim(bottom=1e4)

        # Light grid
        ax.grid(True, which='both', alpha=0.2, linestyle='--')

        # Create the main legend
        main_legend = ax.legend(loc='upper right', fontsize=11, framealpha=0.9, edgecolor='black')

        # -------------------------------------------------------
        # 7. (Optional) Bubble-Size Legend
        # -------------------------------------------------------
        # We'll show 3 reference sizes (10, 100, 1000 TXs), for example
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
        plt.savefig(f'blocks_{start_block}_to_{end_block}_dynamic_size.png', dpi=300, bbox_inches='tight')
        plt.close()

        # -------------------------------------------------------
        # 8. Print Summary
        # -------------------------------------------------------
        print(f"Blocks {start_block} to {end_block} Analysis (Grouped by Address):")
        print(f"Total transactions: {len(all_txs)}")
        print(f"Unique bot addresses (after filtering): {len(bot_df)}")
        print(f"Unique non-bot addresses (after filtering): {len(non_bot_df)}")
        if is_large_run:
            print(f"Note: Only showing addresses with {min_tx_threshold}+ transactions")
        print(f"Bots consume {bot_gas_ratio:.2f}% of total gas but pay only {bot_fee_ratio:.2f}% of total fees.")

        # Add filtering info to the title
        title_text = (
            f'Bots consume {bot_gas_ratio:.2f}% of total gas but pay only {bot_fee_ratio:.2f}% of total fees.\n'
            f'Blocks {start_block} to {end_block}'
        )
        if is_large_run:
            title_text += f' (Showing addresses with {min_tx_threshold}+ transactions)'
            
        ax.set_title(title_text, fontsize=15, fontweight='bold', pad=15)

    finally:
        release_connection(conn)

def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Create gas fee scatter plot for blockchain transactions')
    
    # Add arguments
    parser.add_argument('--start', type=int, default=None, help='Starting block number')
    parser.add_argument('--end', type=int, default=None, help='Ending block number')
    parser.add_argument('--block', type=int, default=None, help='Single block number to analyze')
    
    return parser.parse_args()

# Example usage
if __name__ == "__main__":
    args = parse_arguments()
    config = get_config()
    
    if args.start is not None and args.end is not None:
        # Block range analysis
        print(f"Analyzing blocks from {args.start} to {args.end}")
        create_gas_fee_scatter_plot_range(start_block=args.start, end_block=args.end, config=config)
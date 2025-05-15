import pandas as pd
import numpy as np
from typing import Dict, List, Tuple
import matplotlib.pyplot as plt
from collections import defaultdict
import argparse
import logging
import sys
import os

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

from common.data_loader import (
    get_read_connection,
    release_connection,
    get_transaction_details_by_block,
    build_block_range_condition,
    build_address_filter_condition
)
from common.chart_utils import (
    create_figure,
    save_figure,
    COLORS,
    add_block_range_info,
    add_text_box
)

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def check_database_connection():
    """Check if we can connect to the database and if it has data."""
    try:
        conn = get_read_connection()
        with conn.cursor() as cursor:
            # Check if tx_analysis table exists and has data
            cursor.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'tx_analysis'
                )
            """)
            table_exists = cursor.fetchone()[0]
            
            if not table_exists:
                logger.error("tx_analysis table does not exist in the database")
                return False
            
            # Check if we have any data
            cursor.execute("SELECT COUNT(*) FROM tx_analysis")
            count = cursor.fetchone()[0]
            
            if count == 0:
                logger.error("tx_analysis table is empty")
                return False
            
            # Get the block range in the database
            cursor.execute("""
                SELECT MIN(block_number), MAX(block_number) 
                FROM tx_analysis
            """)
            min_block, max_block = cursor.fetchone()
            
            logger.info(f"Database contains blocks from {min_block:,} to {max_block:,}")
            return True
            
    except Exception as e:
        logger.error(f"Database connection error: {str(e)}")
        return False
    finally:
        if 'conn' in locals():
            release_connection(conn)

def analyze_spam_positions(
    start_block: int = None,
    end_block: int = None,
    bot_addresses: List[str] = None
) -> Dict[int, List[int]]:
    """
    Analyze the positions of spam transactions within blocks.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        bot_addresses: Optional list of bot addresses to analyze
        
    Returns:
        Dictionary mapping block numbers to lists of spam transaction positions
    """
    if start_block and end_block and start_block > end_block:
        raise ValueError(f"Start block ({start_block}) cannot be greater than end block ({end_block})")

    # Check database connection and data availability
    if not check_database_connection():
        raise RuntimeError("Database connection check failed")

    conn = get_read_connection()
    try:
        logger.info(f"Analyzing spam positions from block {start_block} to {end_block}")
        
        # Get transaction details for the block range
        tx_details = get_transaction_details_by_block(
            conn,
            start_block=start_block,
            end_block=end_block,
            bot_addresses=bot_addresses
        )
        
        if not tx_details:
            logger.warning("No transaction details found in the specified block range")
            return {}
        
        # Analyze positions
        spam_positions = {}
        total_txs = 0
        spam_txs = 0
        
        for block_num, transactions in tx_details.items():
            total_txs += len(transactions)
            positions = []
            for i, tx in enumerate(transactions):
                if tx.get('is_spam', False):
                    positions.append(i + 1)  # 1-based position
                    spam_txs += 1
            if positions:
                spam_positions[block_num] = positions
        
        logger.info(f"Analyzed {total_txs:,} total transactions")
        logger.info(f"Found {spam_txs:,} spam transactions")
        logger.info(f"Spam transactions found in {len(spam_positions):,} blocks")
                
        return spam_positions
    
    finally:
        release_connection(conn)

def create_position_histogram(
    spam_positions: Dict[int, List[int]],
    output_path: str,
    max_position: int = 100,
    bin_size: int = 5
) -> None:
    """
    Create a histogram showing the distribution of spam transaction positions.
    
    Args:
        spam_positions: Dictionary mapping block numbers to lists of spam positions
        output_path: Path to save the output figure
        max_position: Maximum position to show in the histogram
        bin_size: Size of histogram bins
    """
    if not spam_positions:
        logger.error("No spam positions data available to create histogram")
        return

    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # Flatten all positions
    all_positions = []
    for positions in spam_positions.values():
        all_positions.extend(positions)
    
    if not all_positions:
        logger.error("No spam positions found in the data")
        return
    
    # Create histogram data
    bins = list(range(0, max_position + bin_size, bin_size))
    hist, bin_edges = np.histogram(all_positions, bins=bins)
    
    # Create figure
    fig, ax = create_figure(figsize=(12, 6))
    
    # Plot histogram
    ax.bar(bin_edges[:-1], hist, width=bin_size, alpha=0.7, color=COLORS['spam'])
    
    # Customize plot
    ax.set_xlabel('Transaction Position in Block')
    ax.set_ylabel('Number of Spam Transactions')
    ax.set_title('Distribution of Spam Transaction Positions in Blocks')
    
    # Add block range info
    if spam_positions:
        min_block = min(spam_positions.keys())
        max_block = max(spam_positions.keys())
        add_block_range_info(fig, min_block, max_block)
    
    # Add statistics
    stats_text = [
        f"Total spam transactions: {len(all_positions):,}",
        f"Average position: {np.mean(all_positions):.1f}",
        f"Median position: {np.median(all_positions):.1f}",
        f"Most common position: {max(set(all_positions), key=all_positions.count)}"
    ]
    add_text_box(fig, '\n'.join(stats_text), (0.02, 0.95))
    
    # Save figure
    save_figure(fig, output_path)
    logger.info(f"Histogram saved to {output_path}")

def create_relative_position_histogram(
    spam_positions: Dict[int, List[int]],
    tx_details: Dict[int, List[dict]],
    output_path: str,
    bins: int = 20
) -> None:
    """
    Create a histogram of relative spam transaction positions in blocks.
    """
    relative_positions = []
    for block_num, positions in spam_positions.items():
        total_txs = len(tx_details[block_num])
        if total_txs == 0:
            continue
        for pos in positions:
            relative_positions.append(pos / total_txs)
    
    if not relative_positions:
        logger.error("No relative spam positions found in the data")
        return

    fig, ax = create_figure(figsize=(12, 6))
    ax.hist(relative_positions, bins=bins, color=COLORS['spam'], alpha=0.7)
    ax.set_xlabel('Relative Position in Block (0=start, 1=end)')
    ax.set_ylabel('Number of Spam Transactions')
    ax.set_title('Relative Position of Spam Transactions in Blocks')
    save_figure(fig, output_path)
    logger.info(f"Relative position histogram saved to {output_path}")

def parse_args():
    parser = argparse.ArgumentParser(description='Analyze spam transaction positions in blocks')
    parser.add_argument('--start', type=int, help='Starting block number')
    parser.add_argument('--end', type=int, help='Ending block number')
    parser.add_argument('--output', type=str, default='output/spam_position_histogram.png',
                      help='Output path for the histogram (default: output/spam_position_histogram.png)')
    parser.add_argument('--max-position', type=int, default=100,
                      help='Maximum position to show in histogram (default: 100)')
    parser.add_argument('--bin-size', type=int, default=5,
                      help='Size of histogram bins (default: 5)')
    parser.add_argument('--relative-bins', type=int, default=100,
                      help='Number of bins for the relative position histogram (default: 100)')
    return parser.parse_args()

def main():
    args = parse_args()
    
    if not args.start or not args.end:
        logger.error("Both --start and --end block numbers are required")
        sys.exit(1)
    
    try:
        # Analyze positions
        spam_positions = analyze_spam_positions(
            start_block=args.start,
            end_block=args.end
        )
        
        if not spam_positions:
            logger.error("No spam transactions found in the specified block range")
            sys.exit(1)
        
        # Get all transaction details for relative position calculation
        conn = get_read_connection()
        try:
            tx_details = get_transaction_details_by_block(
                conn,
                start_block=args.start,
                end_block=args.end
            )
        finally:
            release_connection(conn)
        
        # Create and save absolute position histogram
        create_position_histogram(
            spam_positions,
            args.output,
            max_position=args.max_position,
            bin_size=args.bin_size
        )
        # Create and save relative position histogram
        rel_output = os.path.splitext(args.output)[0] + '_relative.png'
        create_relative_position_histogram(
            spam_positions,
            tx_details,
            rel_output,
            bins=args.relative_bins
        )
        
    except Exception as e:
        logger.error(f"Error during analysis: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main() 
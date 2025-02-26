#!/usr/bin/env python3
import argparse
from web3 import Web3
from multiprocessing import Pool
from tqdm import tqdm
import time
import multiprocessing
import os
from analyzer.block_analyzer import BlockAnalyzer
from stats.charts import analyze_stats
from utils.config import get_config, get_rpc_urls, get_w3
from utils.data_handler import init_db, find_block_data, fetch_and_store_block_data
from utils.logger import setup_logger
from utils.connection_factory import initialize_database, get_read_connection, get_write_connection

logger = setup_logger('spam-inspect', 'INFO')

def process_tx(tx_hash: str, config: dict, w3: Web3) -> None:
    """Process a single transaction"""
    from analyzer.tx import analyze_transaction
    analyze_transaction(tx_hash, config['non_prod_rpc'])

def process_block(block_number: int, config: dict, quiet: bool = False, save: bool = False) -> None:
    """Process a single block"""
    analyzer = BlockAnalyzer(config=config, quiet=quiet, save=save)
    analyzer.analyze_block(block_number)

def process_block_range(start_block: int, end_block: int, config: dict, quiet: bool = False, save: bool = False) -> None:
    """Process a range of blocks sequentially"""
    for block_num in range(start_block, end_block + 1):
        process_block(block_num, config, quiet=quiet, save=save)

def backfill_blocks(start_block: int, end_block: int, config: dict) -> None:
    """Pre-fills the database with block data"""
    rpc_urls = get_rpc_urls(config)
    
    # Calculate optimal number of processes
    cpu_count = multiprocessing.cpu_count()
    processes_per_rpc = max(1, cpu_count // len(rpc_urls))  # At least 1 process per RPC
    max_processes = 35
    
    # Create block range, alternating between RPC URLs
    blocks = []
    for i, block_num in enumerate(range(start_block, end_block + 1)):
        rpc_url = rpc_urls[i % len(rpc_urls)]
        blocks.append((block_num, rpc_url))
    
    logger.info(f"Using {max_processes} processes ({processes_per_rpc} per RPC) across {len(rpc_urls)} RPCs")
    
    progress_bar = tqdm(total=len(blocks), desc="Filling blocks")
    processed_blocks = 0
    start_time = time.time()
    
    with Pool(max_processes) as pool:
        for block_num, success, message in pool.imap_unordered(backfill_block_wrapper, blocks):
            processed_blocks += 1
            elapsed_time = time.time() - start_time
            blocks_per_second = processed_blocks / elapsed_time if elapsed_time > 0 else 0
            
            if not success or message == "already cached":
                logger.error(f"Error: {message}")
            
            status = f"Block {block_num}: {'Success' if success else message} | {blocks_per_second:.2f} blocks/sec"
            progress_bar.set_description(status)
            progress_bar.update(1)
    
    progress_bar.close()

def backfill_block_wrapper(args):
    """Wrapper for backfill processing"""
    block_number, rpc_url = args
    conn = get_read_connection()  # Use read connection for checking
    
    try:
        if find_block_data(conn, block_number):
            return (block_number, False, "already cached")
        
        # Switch to write connection for storing
        conn.close()
        conn = get_write_connection()
        fetch_and_store_block_data(block_number, rpc_url, conn)
        return (block_number, True, None)
    except Exception as e:
        return (block_number, False, str(e))
    finally:
        conn.close()

def process_block_batch(start_block: int, end_block: int, config: dict, save: bool = True) -> None:
    """Process a range of blocks concurrently, optimized for data processing and saving"""
    rpc_urls = get_rpc_urls(config)
    
    # Create block range, alternating between RPC URLs
    blocks = []
    for i, block_num in enumerate(range(start_block, end_block + 1)):
        rpc_url = rpc_urls[i % len(rpc_urls)]
        blocks.append((block_num, rpc_url, save, config))
    
    max_processes = 18
    logger.info(f"Using {max_processes} processes across {len(rpc_urls)} RPCs")
    
    progress_bar = tqdm(total=len(blocks), desc="Processing blocks")
    processed_blocks = 0
    start_time = time.time()
    
    with Pool(max_processes) as pool:
        for block_num, success, message in pool.imap_unordered(batch_block_wrapper, blocks):
            processed_blocks += 1
            elapsed_time = time.time() - start_time
            blocks_per_second = processed_blocks / elapsed_time if elapsed_time > 0 else 0
            
            status = f"Block {block_num}: {'Success' if success else message} | {blocks_per_second:.2f} blocks/sec"
            progress_bar.set_description(status)
            progress_bar.update(1)
    
    progress_bar.close()

def batch_block_wrapper(args):
    """Wrapper for batch processing"""
    block_number, _, _, config = args
    try:
        analyzer = BlockAnalyzer(config=config, quiet=True, save=True)
        analyzer.analyze_block(block_number)
        return (block_number, True, None)
    except Exception as e:
        return (block_number, False, str(e))

def main():
    parser = argparse.ArgumentParser(
        description="Ethereum block and transaction analysis tool",
        formatter_class=argparse.RawTextHelpFormatter
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command to execute')
    
    # Transaction parser
    tx_parser = subparsers.add_parser('tx', help='Process and view a single transaction')
    tx_parser.add_argument('tx_hash', help='Transaction hash to analyze')
    
    # Block parser
    block_parser = subparsers.add_parser('block', help='Process and view a single block')
    block_parser.add_argument('block_number', type=int, help='Block number to analyze')
    
    # Range parser
    blocks_parser = subparsers.add_parser('blocks', help='Process and view a range of blocks')
    blocks_parser.add_argument('start_block', type=int, help='Start block number')
    blocks_parser.add_argument('end_block', type=int, help='End block number')
    
    # Backfill parser
    backfill_parser = subparsers.add_parser('backfill', help='Backfill block data into database')
    backfill_parser.add_argument('start_block', type=int, help='Start block number')
    backfill_parser.add_argument('end_block', type=int, help='End block number')
    
    # Batch parser
    batch_parser = subparsers.add_parser('batch', help='Process and save a range of blocks concurrently. Optimized for speed.')
    batch_parser.add_argument('start_block', type=int, help='Start block number')
    batch_parser.add_argument('end_block', type=int, help='End block number')
    batch_parser.add_argument('-s', '--save', action='store_true', help='Save bot transactions to database', default=True)
    
    # Stats parser
    stats_parser = subparsers.add_parser('stats', help='Analyze and visualize transaction statistics for processed blocks')
    stats_parser.add_argument('start_block', type=int, help='Start block number for analysis')
    stats_parser.add_argument('end_block', type=int, help='End block number for analysis')
    stats_parser.add_argument('-w', '--window', type=int, help='Moving average window size (auto-calculated if not specified)')
    stats_parser.add_argument('-o', '--output', type=str, default='block_stats.png', 
                            help='Path to output chart image file')
    stats_parser.add_argument('-d', '--daily', action='store_true', help='Generate daily statistics')
    stats_parser.add_argument('-m', '--mapping_csv', type=str, help='Path to block date mapping CSV file')
    stats_parser.add_argument('-od', '--output_dir', type=str, help='Output directory for daily statistics')
    
    # Ranges parser
    subparsers.add_parser('ranges', help='Show available block ranges in the database')
    
    # Common arguments
    for p in [block_parser, blocks_parser]:
        p.add_argument('-q', '--quiet', action='store_true', help='Suppress detailed output')
        p.add_argument('-v', '--verbose', action='store_true', help='Enable detailed output')
        p.add_argument('-s', '--save', action='store_true', help='Save bot transactions to database')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    config = get_config()
    
    if args.command == 'tx':
        w3 = get_w3(config)
    
        if not w3.is_connected():
            logger.error("Error: Unable to connect to RPC endpoint")
            return
        process_tx(args.tx_hash, config, w3)
    elif args.command == 'block':
        process_block(args.block_number, config, args.quiet, args.save)
    elif args.command == 'blocks':
        if args.start_block > args.end_block:
            logger.error("Error: start_block must be less than or equal to end_block")
            return
        process_block_range(args.start_block, args.end_block, config, args.quiet, args.save)
    elif args.command == 'backfill':
        if args.start_block > args.end_block:
            logger.error("Error: start_block must be less than or equal to end_block")
            return
        backfill_blocks(args.start_block, args.end_block, config)
    elif args.command == 'batch':
        if args.start_block > args.end_block:
            logger.error("Error: start_block must be less than or equal to end_block")
            return
        process_block_batch(args.start_block, args.end_block, config, args.save)
    elif args.command == 'stats':
        if args.start_block > args.end_block:
            logger.error("Error: start_block must be less than or equal to end_block")
            return
        
        # Set default values for optional parameters
        output_dir = args.output_dir if args.output_dir is not None else 'daily_stats'
        mapping_csv = args.mapping_csv if args.mapping_csv is not None else 'block_date_mapping.csv'
        
        analyze_stats(
            window=args.window,
            start_block=args.start_block, 
            end_block=args.end_block,
            output_path=args.output,
            daily=args.daily,
            mapping_csv=mapping_csv,
            output_dir=output_dir
        )
    elif args.command == 'ranges':
        from utils.block_ranges import print_block_ranges
        print_block_ranges()

if __name__ == "__main__":
    initialize_database()
    main()

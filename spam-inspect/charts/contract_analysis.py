#!/usr/bin/env python3
import os
import pandas as pd
import numpy as np
from typing import Optional, List, Dict
from tabulate import tabulate

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Import from common modules
from common.chart_args import setup_common_args, parse_args
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger

logger = setup_logger('contract_gas_analysis')

def analyze_contract_gas_usage(start_block: Optional[int] = None, 
                             end_block: Optional[int] = None,
                             chunk_size: int = 100000,
                             min_transactions: int = 10,
                             output_dir: str = 'output',
                             output_filename: str = 'contract_gas_analysis.csv'):
    """
    Analyze gas usage by smart contracts that are used by spam bots.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        chunk_size: Size of block chunks for processing
        min_transactions: Minimum number of transactions to include a contract
        output_dir: Directory to save output files
        output_filename: Name of the output CSV file
    """
    logger.info(f"Analyzing contract gas usage for blocks {start_block or 'start'} to {end_block or 'end'}")
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    # Get database connection
    conn = get_read_connection()
    
    try:
        # Get total number of blocks to process
        block_range_query = """
        SELECT MIN(block_number), MAX(block_number)
        FROM tx_analysis
        """
        if start_block is not None:
            block_range_query += f" WHERE block_number >= {start_block}"
        if end_block is not None:
            block_range_query += f" AND block_number <= {end_block}"
            
        cursor = conn.cursor()
        cursor.execute(block_range_query)
        min_block, max_block = cursor.fetchone()
        cursor.close()
        
        if min_block is None or max_block is None:
            logger.warning("No transaction data found in the specified block range.")
            return
            
        # Adjust block range based on input parameters
        start_block = start_block or min_block
        end_block = end_block or max_block
        total_blocks = end_block - start_block + 1
        
        logger.info(f"Processing {total_blocks:,} blocks from {start_block:,} to {end_block:,}")
        
        # Process in chunks to avoid memory issues
        all_contract_data = {}  # {contract_address: {'tx_count': count, 'gas_used': total_gas, 'unique_bots': set()}}
        current_start = start_block
        
        num_chunks = (total_blocks + chunk_size - 1) // chunk_size  # Ceiling division
        logger.info(f"Processing {num_chunks:,} chunks of {chunk_size:,} blocks each")
        
        # Query for each chunk
        while current_start <= end_block:
            current_end = min(current_start + chunk_size - 1, end_block)
            
            chunk_query = """
            SELECT 
                to_address as contract_address,
                COUNT(*) as transaction_count,
                SUM(gas_used) as total_gas_used,
                COUNT(DISTINCT from_address) as unique_bot_count
            FROM tx_analysis
            WHERE is_spam = 1
            AND block_number BETWEEN %s AND %s
            GROUP BY to_address
            """
            
            cursor = conn.cursor()
            cursor.execute(chunk_query, (current_start, current_end))
            
            # Process results
            for row in cursor.fetchall():
                contract_address = row[0]
                count = row[1]
                gas = row[2]
                unique_bots = row[3]
                
                if contract_address in all_contract_data:
                    all_contract_data[contract_address]['tx_count'] += count
                    all_contract_data[contract_address]['gas_used'] += gas
                    all_contract_data[contract_address]['unique_bots'] += unique_bots
                else:
                    all_contract_data[contract_address] = {
                        'tx_count': count,
                        'gas_used': gas,
                        'unique_bots': unique_bots
                    }
            
            cursor.close()
            current_start = current_end + 1
            logger.info(f"Processed blocks {current_start:,} to {current_end:,}")
        
        # Convert aggregated data to DataFrame
        df = pd.DataFrame([
            {
                'contract_address': addr,
                'transaction_count': data['tx_count'],
                'total_gas_used': data['gas_used'],
                'unique_bots': data['unique_bots'],
                'avg_gas_per_tx': data['gas_used'] / data['tx_count']
            }
            for addr, data in all_contract_data.items()
            if data['tx_count'] >= min_transactions
        ])
        
        if df.empty:
            logger.warning(f"No contracts found with {min_transactions}+ transactions in the specified block range.")
            return
        
        # Sort by total gas used
        df = df.sort_values('total_gas_used', ascending=False)
        
        # Add Basescan link
        df['basescan_link'] = df['contract_address'].apply(
            lambda x: f'https://basescan.org/address/{x}'
        )
        
        # Format numbers for display
        display_df = df.copy()
        display_df['total_gas_used'] = display_df['total_gas_used'].apply(lambda x: f"{x:,.0f}")
        display_df['avg_gas_per_tx'] = display_df['avg_gas_per_tx'].apply(lambda x: f"{x:,.2f}")
        display_df['transaction_count'] = display_df['transaction_count'].apply(lambda x: f"{x:,}")
        display_df['unique_bots'] = display_df['unique_bots'].apply(lambda x: f"{x:,}")
        
        # Save to CSV
        output_path = os.path.join(output_dir, output_filename)
        df.to_csv(output_path, index=False)
        logger.info(f"Saved contract analysis to {output_path}")
        
        # Print summary
        block_range_text = f" (Blocks {start_block:,} - {end_block:,})"
        print(f"\nTop Gas-Consuming Smart Contracts Used by Spam Bots{block_range_text}")
        print("=" * (50 + len(block_range_text)))
        
        # Print top 20 contracts
        print(tabulate(
            display_df.head(20),
            headers='keys',
            tablefmt='grid',
            showindex=False
        ))
        
        if len(df) > 20:
            print(f"\n... and {len(df) - 20} more contracts. See {output_path} for complete list.")
        
        # Print overall statistics
        total_contracts = len(df)
        total_transactions = df['transaction_count'].str.replace(',', '').astype(int).sum()
        total_gas = df['total_gas_used'].str.replace(',', '').astype(float).sum()
        avg_gas_per_tx = total_gas / total_transactions if total_transactions > 0 else 0
        
        print("\nOverall Statistics")
        print("=================")
        print(f"Total Unique Contracts: {total_contracts:,}")
        print(f"Total Bot Transactions: {total_transactions:,}")
        print(f"Total Gas Used: {total_gas:,.0f}")
        print(f"Average Gas per Transaction: {avg_gas_per_tx:,.2f}")
        
    finally:
        release_connection(conn)

def main():
    """Main function to run the contract gas analysis."""
    # Set up argument parser
    parser = setup_common_args('Analyze gas usage by smart contracts used by spam bots.')
    
    # Add specific arguments
    parser.add_argument('--min-transactions', type=int, default=10,
                       help='Minimum number of transactions to include a contract (default: 10)')
    parser.add_argument('--chunk-size', type=int, default=100000,
                       help='Number of blocks to process at once (default: 100000)')
    parser.add_argument('--output-dir', type=str, default='output',
                       help='Directory to save output files (default: output)')
    parser.add_argument('--output-filename', type=str, default='contract_gas_analysis.csv',
                       help='Name of the output CSV file (default: contract_gas_analysis.csv)')
    
    # Parse arguments
    args_dict = parse_args(parser, 'contract_gas_analysis.png')
    
    # Run analysis
    analyze_contract_gas_usage(
        start_block=args_dict.get('start'),
        end_block=args_dict.get('end'),
        chunk_size=args_dict.get('chunk_size', 100000),
        min_transactions=args_dict.get('min_transactions', 10),
        output_dir=args_dict.get('output_dir', 'output'),
        output_filename=args_dict.get('output_filename', 'contract_gas_analysis.csv')
    )

if __name__ == "__main__":
    main()
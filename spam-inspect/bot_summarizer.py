#!/usr/bin/env python3
import pandas as pd
import argparse
import os
from utils.logger import setup_logger
from utils.connection_factory import get_read_connection, get_write_connection, release_connection
from tqdm import tqdm

logger = setup_logger('bot_summarizer')

def create_indexes(conn):
    """Create indexes to speed up queries if they don't exist."""
    logger.info("Creating indexes if they don't exist...")
    cursor = conn.cursor()
    
    # Create indexes for faster querying
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_spam_block ON tx_analysis(is_spam, block_number)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_to_address ON tx_analysis(to_address)")
    
    # Commit the changes
    conn.commit()
    cursor.close()
    logger.info("Indexes created or already exist.")

def summarize_bot_transactions(start_block: int = None, end_block: int = None, 
                              chunk_size: int = 100000, limit: int = None, output_dir: str = 'reports'):
    """
    Summarize bot transactions from the database within an optional block range.
    
    Args:
        start_block: Optional starting block number for the analysis
        end_block: Optional ending block number for the analysis
        chunk_size: Number of blocks to process in each chunk
        limit: Optional limit on number of top bots to include in the report
        output_dir: Directory to save output files
    """
    # Initialize database connection
    conn = get_write_connection()
    
    try:
        # Create indexes to speed up queries
        create_indexes(conn)
        
        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)
        
        # First, get the block range if not specified
        if start_block is None or end_block is None:
            cursor = conn.cursor()
            if start_block is None:
                cursor.execute("SELECT MIN(block_number) FROM tx_analysis WHERE is_spam = 1")
                result = cursor.fetchone()
                start_block = result[0] if result and result[0] is not None else 0
            
            if end_block is None:
                cursor.execute("SELECT MAX(block_number) FROM tx_analysis WHERE is_spam = 1")
                result = cursor.fetchone()
                end_block = result[0] if result and result[0] is not None else 0
            
            cursor.close()
        
        # Check if we have a valid block range
        if start_block > end_block:
            logger.error(f"Invalid block range: start ({start_block}) > end ({end_block})")
            return
        
        logger.info(f"Analyzing bot transactions from block {start_block:,} to {end_block:,}")
        
        # Skip the slow COUNT query - we don't actually need the exact count
        # Just estimate based on block range for progress tracking
        total_blocks = end_block - start_block + 1
        num_chunks = (total_blocks + chunk_size - 1) // chunk_size  # Ceiling division
        
        # Process in chunks to avoid memory issues
        all_bot_data = {}  # {address: {'tx_count': count, 'gas_used': total_gas}}
        current_start = start_block
        
        logger.info(f"Processing {num_chunks:,} chunks of {chunk_size:,} blocks each")
        
        with tqdm(total=num_chunks, desc="Processing block chunks") as pbar:
            while current_start <= end_block:
                current_end = min(current_start + chunk_size - 1, end_block)
                
                # Query for this chunk - now including gas_used
                chunk_query = """
                SELECT to_address, COUNT(*) as transaction_count, SUM(gas_used) as total_gas_used
                FROM tx_analysis
                WHERE is_spam = 1
                AND block_number BETWEEN %s AND %s
                GROUP BY to_address
                """
                
                # Load chunk data
                cursor = conn.cursor()
                cursor.execute(chunk_query, (current_start, current_end))
                
                # Process results
                for row in cursor.fetchall():
                    address = row[0]
                    count = row[1]
                    gas = row[2]
                    
                    if address in all_bot_data:
                        all_bot_data[address]['tx_count'] += count
                        all_bot_data[address]['gas_used'] += gas
                    else:
                        all_bot_data[address] = {'tx_count': count, 'gas_used': gas}
                
                cursor.close()
                current_start = current_end + 1
                pbar.update(1)
        
        # Convert aggregated data to DataFrame
        addresses = list(all_bot_data.keys())
        tx_counts = [data['tx_count'] for data in all_bot_data.values()]
        gas_used = [data['gas_used'] for data in all_bot_data.values()]
        
        df = pd.DataFrame({
            'to_address': addresses,
            'transaction_count': tx_counts,
            'total_gas_used': gas_used
        })
        
        # Calculate gas per transaction
        df['avg_gas_per_tx'] = df['total_gas_used'] / df['transaction_count']
        
        # Sort by transaction count
        df = df.sort_values('transaction_count', ascending=False)
        
        # Apply limit if specified
        if limit:
            df = df.head(limit)
        
        # If no results, exit early
        if df.empty:
            block_range_text = f" in blocks {start_block:,} to {end_block:,}"
            logger.info(f"No bot transactions found{block_range_text}.")
            return
        
        # Create a new dataframe for the summary
        summary_df = pd.DataFrame({
            'bot_address': df['to_address'],
            'number_of_transactions': df['transaction_count'],
            'total_gas_used': df['total_gas_used'],
            'avg_gas_per_tx': df['avg_gas_per_tx'],
            'basescan_link': [f'https://basescan.org/address/{addr}' for addr in df['to_address']]
        })
        
        # Generate output filename based on block range
        output_filename = os.path.join(output_dir, 'bots.csv')
        if start_block is not None and end_block is not None:
            output_filename = os.path.join(output_dir, f'bots_{start_block}_{end_block}.csv')
        
        # Save to CSV
        summary_df.to_csv(output_filename, index=False)
        logger.info(f"Saved bot summary to {output_filename}")
        
        # Print results
        block_range_text = f" (Blocks {start_block:,} - {end_block:,})"
            
        print(f"\nBot Transaction Summary{block_range_text}")
        print("=" * (24 + len(block_range_text)))
        
        # Print top 10 bots for console output
        display_df = df.head(10) if len(df) > 10 else df
        
        for _, row in display_df.iterrows():
            bot_address = row['to_address']
            count = row['transaction_count']
            gas = row['total_gas_used']
            avg_gas = row['avg_gas_per_tx']
            
            print(f"\nBot Address: {bot_address}")
            print(f"Transaction Count: {count:,}")
            print(f"Total Gas Used: {gas:,}")
            print(f"Avg Gas per Tx: {avg_gas:,.2f}")
            print(f"Basescan Link: https://basescan.org/address/{bot_address}")
        
        if len(df) > 10:
            print(f"\n... and {len(df) - 10} more bots. See {output_filename} for complete list.")
        
        # Print overall statistics
        total_bots = len(df)
        total_transactions = df['transaction_count'].sum()
        total_gas = df['total_gas_used'].sum()
        avg_transactions = df['transaction_count'].mean()
        avg_gas_overall = total_gas / total_transactions if total_transactions > 0 else 0
        max_transactions = df['transaction_count'].max()
        
        print("\nOverall Statistics")
        print("=================")
        print(f"Total Unique Bots: {total_bots:,}")
        print(f"Total Bot Transactions: {total_transactions:,}")
        print(f"Total Gas Used: {total_gas:,}")
        print(f"Average Gas per Transaction: {avg_gas_overall:,.2f}")
        print(f"Average Transactions per Bot: {avg_transactions:.2f}")
        print(f"Max Transactions by Single Bot: {max_transactions:,}")
        
    finally:
        release_connection(conn)

def main():
    parser = argparse.ArgumentParser(description="Summarize bot transactions from the database")
    parser.add_argument('-s', '--start', type=int, help='Starting block number for analysis')
    parser.add_argument('-e', '--end', type=int, help='Ending block number for analysis')
    parser.add_argument('-c', '--chunk-size', type=int, default=100000, 
                        help='Number of blocks to process in each chunk (default: 100,000)')
    parser.add_argument('-l', '--limit', type=int, help='Limit results to top N bots')
    parser.add_argument('-o', '--output-dir', default='reports', 
                        help='Directory to save output files (default: reports)')
    
    args = parser.parse_args()
    
    summarize_bot_transactions(
        args.start, 
        args.end, 
        args.chunk_size,
        args.limit,
        args.output_dir
    )

if __name__ == "__main__":
    main()



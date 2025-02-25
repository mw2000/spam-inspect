#!/usr/bin/env python3
import pandas as pd
import sqlite3
import argparse
from utils.data_handler import init_db, DB_PATH
from utils.logger import setup_logger

logger = setup_logger('bot_summarizer')

def summarize_bot_transactions(db_path: str = DB_PATH, start_block: int = None, end_block: int = None):
    """
    Summarize bot transactions from the database within an optional block range.
    
    Args:
        db_path: Path to the SQLite database file
        start_block: Optional starting block number for the analysis
        end_block: Optional ending block number for the analysis
    """
    # Initialize database connection
    conn = init_db(db_path)
    
    try:
        # Build query with optional block range filters
        query = """
        SELECT to_address, COUNT(*) as transaction_count
        FROM tx_analysis
        WHERE is_spam = 1
        """
        
        params = []
        
        # Add block range filters if provided
        if start_block is not None:
            query += " AND block_number >= ?"
            params.append(start_block)
        
        if end_block is not None:
            query += " AND block_number <= ?"
            params.append(end_block)
        
        # Complete the query
        query += " GROUP BY to_address ORDER BY transaction_count DESC"
        
        # Load data into DataFrame
        df = pd.read_sql_query(query, conn, params=params)
        
        # If no results, exit early
        if df.empty:
            block_range_text = ""
            if start_block is not None and end_block is not None:
                block_range_text = f" in blocks {start_block} to {end_block}"
            elif start_block is not None:
                block_range_text = f" from block {start_block} onwards"
            elif end_block is not None:
                block_range_text = f" up to block {end_block}"
                
            logger.info(f"No bot transactions found{block_range_text}.")
            return
        
        # Create a new dataframe for the summary
        summary_df = pd.DataFrame({
            'bot_address': df['to_address'],
            'number_of_transactions': df['transaction_count'],
            'basescan_link': [f'https://basescan.org/address/{addr}' for addr in df['to_address']]
        })
        
        # Generate output filename based on block range
        output_filename = 'bots.csv'
        if start_block is not None and end_block is not None:
            output_filename = f'bots_{start_block}_{end_block}.csv'
        elif start_block is not None:
            output_filename = f'bots_from_{start_block}.csv'
        elif end_block is not None:
            output_filename = f'bots_to_{end_block}.csv'
        
        # Save to CSV
        summary_df.to_csv(output_filename, index=False)
        logger.info(f"Saved bot summary to {output_filename}")
        
        # Print results
        block_range_text = ""
        if start_block is not None and end_block is not None:
            block_range_text = f" (Blocks {start_block:,} - {end_block:,})"
        elif start_block is not None:
            block_range_text = f" (From Block {start_block:,})"
        elif end_block is not None:
            block_range_text = f" (Until Block {end_block:,})"
            
        print(f"\nBot Transaction Summary{block_range_text}")
        print("=" * (24 + len(block_range_text)))
        
        for _, row in df.iterrows():
            bot_address = row['to_address']
            count = row['transaction_count']
            print(f"\nBot Address: {bot_address}")
            print(f"Transaction Count: {count}")
            print(f"Basescan Link: https://basescan.org/address/{bot_address}")
        
        # Print overall statistics
        total_bots = len(df)
        total_transactions = df['transaction_count'].sum()
        avg_transactions = df['transaction_count'].mean()
        max_transactions = df['transaction_count'].max()
        
        print("\nOverall Statistics")
        print("=================")
        print(f"Total Unique Bots: {total_bots}")
        print(f"Total Bot Transactions: {total_transactions}")
        print(f"Average Transactions per Bot: {avg_transactions:.2f}")
        print(f"Max Transactions by Single Bot: {max_transactions}")
        
    finally:
        conn.close()

def main():
    parser = argparse.ArgumentParser(description="Summarize bot transactions from the database")
    parser.add_argument('-s', '--start', type=int, help='Starting block number for analysis')
    parser.add_argument('-e', '--end', type=int, help='Ending block number for analysis')
    parser.add_argument('-d', '--db', default=DB_PATH, help=f'Path to SQLite database file (default: {DB_PATH})')
    
    args = parser.parse_args()
    
    summarize_bot_transactions(args.db, args.start, args.end)

if __name__ == "__main__":
    main()



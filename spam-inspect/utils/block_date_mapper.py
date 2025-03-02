import sqlite3
import pandas as pd
import os
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
from utils.data_handler import init_db, find_block_txs, DB_PATH
from utils.connection_factory import get_read_connection, release_connection

def extract_block_timestamps(db_path: str = DB_PATH, start_block: Optional[int] = None, 
                            end_block: Optional[int] = None) -> pd.DataFrame:
    """
    Extract block numbers and timestamps from the database.
    
    Args:
        db_path: Path to the database (not used with PostgreSQL)
        start_block: Optional starting block number
        end_block: Optional ending block number
        
    Returns:
        DataFrame with block numbers and timestamps
    """
    print(f"Extracting block timestamps from {start_block or 'earliest'} to {end_block or 'latest'}...")
    
    # Convert NumPy int64 to Python int if needed
    if start_block is not None:
        start_block = int(start_block)
    if end_block is not None:
        end_block = int(end_block)
    
    conn = get_read_connection()
    try:
        # Query to get all block numbers in the database
        cursor = conn.cursor()
        query = "SELECT block_number FROM block_data WHERE 1=1"
        params = []
        
        if start_block is not None:
            query += " AND block_number >= %s"
            params.append(start_block)
        if end_block is not None:
            query += " AND block_number <= %s"
            params.append(end_block)
            
        query += " ORDER BY block_number"
        cursor.execute(query, params)
        
        block_numbers = [row[0] for row in cursor.fetchall()]
        
        if not block_numbers:
            print("No blocks found in the specified range.")
            return pd.DataFrame()
            
        print(f"Found {len(block_numbers)} blocks. Extracting timestamps...")
        
        # Extract timestamps for each block
        data = []
        for i, block_number in enumerate(block_numbers):
            if i % 1000 == 0:
                print(f"Processing block {i}/{len(block_numbers)}...")
                
            # Get the block data which contains the timestamp
            block = find_block_txs(conn, int(block_number))
            
            if block:
                # Extract timestamp from the block data
                timestamp = block.timestamp
                
                # Convert timestamp to datetime
                dt = datetime.fromtimestamp(timestamp)
                
                data.append({
                    'block_number': int(block_number),
                    'timestamp': timestamp,
                    'datetime': dt,
                    'date': dt.date().isoformat()
                })
        
        return pd.DataFrame(data)
        
    finally:
        release_connection(conn)

def create_daily_block_mapping(blocks_df: pd.DataFrame) -> pd.DataFrame:
    """
    Create a mapping of dates to their first and last blocks.
    
    Args:
        blocks_df: DataFrame with block numbers and timestamps
        
    Returns:
        DataFrame with dates and their corresponding block ranges
    """
    if blocks_df.empty:
        return pd.DataFrame()
        
    print("Creating daily block mapping...")
    
    # Group by date and find min/max block numbers
    daily_blocks = blocks_df.groupby('date').agg({
        'block_number': ['min', 'max'],
        'datetime': ['min', 'max']
    })
    
    # Flatten the column names
    daily_blocks.columns = ['first_block', 'last_block', 'start_time', 'end_time']
    daily_blocks = daily_blocks.reset_index()
    
    # Add count of blocks per day
    block_counts = blocks_df.groupby('date').size()
    daily_blocks['block_count'] = daily_blocks['date'].map(block_counts)
    
    return daily_blocks

def save_block_date_mapping(mapping_df: pd.DataFrame, output_path: str = 'block_date_mapping.csv'):
    """
    Save the block-to-date mapping to a CSV file.
    
    Args:
        mapping_df: DataFrame with the mapping data
        output_path: Path where to save the CSV file
    """
    if mapping_df.empty:
        print("No mapping data to save.")
        return
        
    # Convert datetime columns to string for CSV storage
    mapping_df['start_time'] = mapping_df['start_time'].astype(str)
    mapping_df['end_time'] = mapping_df['end_time'].astype(str)
    
    # Save to CSV
    mapping_df.to_csv(output_path, index=False)
    print(f"Block-to-date mapping saved to {output_path}")

def load_block_date_mapping(csv_path: str = 'block_date_mapping.csv') -> pd.DataFrame:
    """
    Load the block-to-date mapping from a CSV file.
    
    Args:
        csv_path: Path to the CSV file
        
    Returns:
        DataFrame with the mapping data
    """
    if not os.path.exists(csv_path):
        print(f"Mapping file {csv_path} not found.")
        return pd.DataFrame()
        
    mapping_df = pd.read_csv(csv_path)
    
    # Convert string date columns back to datetime if needed
    if 'start_time' in mapping_df.columns and 'end_time' in mapping_df.columns:
        mapping_df['start_time'] = pd.to_datetime(mapping_df['start_time'])
        mapping_df['end_time'] = pd.to_datetime(mapping_df['end_time'])
        
    return mapping_df

def get_blocks_for_date(date_str: str, mapping_df: Optional[pd.DataFrame] = None, 
                       csv_path: str = 'block_date_mapping.csv') -> Tuple[Optional[int], Optional[int]]:
    """
    Get the first and last block numbers for a specific date.
    
    Args:
        date_str: Date string in ISO format (YYYY-MM-DD)
        mapping_df: Optional DataFrame with mapping data (will load from CSV if not provided)
        csv_path: Path to the CSV file (used if mapping_df is not provided)
        
    Returns:
        Tuple of (first_block, last_block) for the specified date
    """
    if mapping_df is None:
        mapping_df = load_block_date_mapping(csv_path)
        
    if mapping_df.empty:
        return None, None
        
    # Find the row for the specified date
    date_row = mapping_df[mapping_df['date'] == date_str]
    
    if date_row.empty:
        print(f"No data found for date {date_str}")
        return None, None
        
    return date_row.iloc[0]['first_block'], date_row.iloc[0]['last_block']

def get_blocks_for_date_range(start_date: str, end_date: str, mapping_df: Optional[pd.DataFrame] = None,
                             csv_path: str = 'block_date_mapping.csv') -> Tuple[Optional[int], Optional[int]]:
    """
    Get the first and last block numbers for a date range.
    
    Args:
        start_date: Start date string in ISO format (YYYY-MM-DD)
        end_date: End date string in ISO format (YYYY-MM-DD)
        mapping_df: Optional DataFrame with mapping data (will load from CSV if not provided)
        csv_path: Path to the CSV file (used if mapping_df is not provided)
        
    Returns:
        Tuple of (first_block, last_block) for the specified date range
    """
    if mapping_df is None:
        mapping_df = load_block_date_mapping(csv_path)
        
    if mapping_df.empty:
        return None, None
        
    # Find rows within the date range
    date_range = mapping_df[(mapping_df['date'] >= start_date) & (mapping_df['date'] <= end_date)]
    
    if date_range.empty:
        print(f"No data found for date range {start_date} to {end_date}")
        return None, None
        
    first_block = date_range['first_block'].min()
    last_block = date_range['last_block'].max()
        
    return first_block, last_block

def generate_block_date_mapping(db_path: str = DB_PATH, output_path: str = 'block_date_mapping.csv',
                               start_block: Optional[int] = None, end_block: Optional[int] = None):
    """
    Main function to generate and save the block-to-date mapping.
    
    Args:
        db_path: Path to the database (not used with PostgreSQL)
        output_path: Path where to save the CSV file
        start_block: Optional starting block number
        end_block: Optional ending block number
    """
    # Extract block timestamps
    blocks_df = extract_block_timestamps(db_path, start_block, end_block)
    
    if blocks_df.empty:
        print("No block data found. Exiting.")
        return
    
    # Create daily mapping
    daily_mapping = create_daily_block_mapping(blocks_df)
    
    # Save mapping to CSV
    save_block_date_mapping(daily_mapping, output_path)
    
    # Print summary
    print("\nBlock-to-Date Mapping Summary:")
    print(f"Total days: {len(daily_mapping)}")
    print(f"Date range: {daily_mapping['date'].min()} to {daily_mapping['date'].max()}")
    print(f"Block range: {daily_mapping['first_block'].min()} to {daily_mapping['last_block'].max()}")
    
    # Print a few sample entries
    print("\nSample entries:")
    print(daily_mapping.head())

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate block number to date mapping")
    parser.add_argument("--db", default=DB_PATH, help="Path to the database (not used with PostgreSQL)")
    parser.add_argument("--output", default="block_date_mapping.csv", help="Output CSV file path")
    parser.add_argument("--start-block", type=int, help="Starting block number")
    parser.add_argument("--end-block", type=int, help="Ending block number")
    
    args = parser.parse_args()
    
    generate_block_date_mapping(args.db, args.output, args.start_block, args.end_block) 
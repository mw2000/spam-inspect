from utils.data_handler import init_db, DB_PATH

def get_block_range():
    """
    Queries the block_cache database to find the minimum and maximum block numbers stored.
    Returns a tuple of (min_block, max_block) or (None, None) if the database is empty.
    """
    conn = init_db(DB_PATH)
    cursor = conn.cursor()
    
    # Query for min and max block numbers
    cursor.execute("""
        SELECT MIN(block_number), MAX(block_number)
        FROM block_data
    """)
    
    min_block, max_block = cursor.fetchone()
    conn.close()
    
    return min_block, max_block

if __name__ == "__main__":
    min_block, max_block = get_block_range()
    
    if min_block is None or max_block is None:
        print("No blocks found in the database.")
    else:
        print(f"Block range in database:")
        print(f"Minimum block: {min_block:,}")
        print(f"Maximum block: {max_block:,}")
        print(f"Total blocks stored: {max_block - min_block + 1:,}")

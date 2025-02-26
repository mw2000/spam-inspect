from typing import List, Tuple
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger

logger = setup_logger('block_ranges')

def get_block_ranges() -> List[Tuple[int, int]]:
    """
    Find continuous block ranges in the database.
    Returns a list of tuples containing (start_block, end_block) for each range.
    """
    conn = get_read_connection()
    try:
        cursor = conn.cursor()
        
        # Get all block numbers ordered
        cursor.execute("SELECT block_number FROM block_data ORDER BY block_number")
        blocks = [row[0] for row in cursor.fetchall()]
        
        if not blocks:
            return []
        
        ranges = []
        range_start = blocks[0]
        prev_block = blocks[0]
        
        for block in blocks[1:]:
            if block != prev_block + 1:
                # Gap found, end the current range
                ranges.append((range_start, prev_block))
                range_start = block
            prev_block = block
        
        # Add the last range
        ranges.append((range_start, prev_block))
        
        return ranges
    finally:
        release_connection(conn)

def print_block_ranges():
    """Print available block ranges in a formatted way."""    
    ranges = get_block_ranges()
    
    if not ranges:
        print("No blocks found in the database.")
        return
    
    print("\nAvailable Block Ranges:")
    print("-" * 50)
    print(f"{'Range #':<8} {'Start Block':<12} {'End Block':<12} {'# of Blocks':<12}")
    print("-" * 50)
    
    for i, (start, end) in enumerate(ranges, 1):
        block_count = end - start + 1
        print(f"{i:<8} {start:<12} {end:<12} {block_count:<12,}")
    
    # Print total statistics
    total_blocks = sum(end - start + 1 for start, end in ranges)
    print("-" * 50)
    print(f"Total Ranges: {len(ranges)}")
    print(f"Total Blocks: {total_blocks:,}")
    
    # Print example usage
    print("\nExample Usage:")
    print("python run.py stats --start-block <start_block> --end-block <end_block>")

if __name__ == "__main__":
    print_block_ranges() 
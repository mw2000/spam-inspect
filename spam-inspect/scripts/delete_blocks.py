#!/usr/bin/env python3
import sqlite3
import argparse
from pathlib import Path

def delete_blocks(start_block: int, end_block: int):
    """Delete blocks within the specified range from the database."""
    db_path = Path(__file__).parent.parent / 'block_cache.db'
    
    if not db_path.exists():
        print(f"Error: Database not found at {db_path}")
        return
    
    try:
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        
        # Get count of blocks to be deleted
        c.execute("""
            SELECT COUNT(*) FROM block_data 
            WHERE block_number >= ? AND block_number <= ?
        """, (start_block, end_block))
        count = c.fetchone()[0]
        
        # Delete the blocks
        c.execute("""
            DELETE FROM block_data 
            WHERE block_number >= ? AND block_number <= ?
        """, (start_block, end_block))
        
        conn.commit()
        conn.close()
        
        print(f"Successfully deleted {count} blocks between {start_block} and {end_block}")
        
    except Exception as e:
        print(f"Error deleting blocks: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Delete blocks from the cache database")
    parser.add_argument("start_block", type=int, help="Start block number")
    parser.add_argument("end_block", type=int, help="End block number")
    args = parser.parse_args()
    
    if args.start_block > args.end_block:
        print("Error: Start block cannot be greater than end block")
    else:
        delete_blocks(args.start_block, args.end_block) 
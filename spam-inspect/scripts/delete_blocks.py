#!/usr/bin/env python3
import argparse
from pathlib import Path
from utils.connection_factory import get_write_connection, release_connection
from utils.logger import setup_logger

logger = setup_logger('delete_blocks')

def delete_blocks(start_block: int, end_block: int):
    """Delete blocks within the specified range from the database."""
    conn = get_write_connection()
    
    try:
        cursor = conn.cursor()
        
        # Get count of blocks to be deleted
        cursor.execute("""
            SELECT COUNT(*) FROM block_data 
            WHERE block_number >= %s AND block_number <= %s
        """, (start_block, end_block))
        count = cursor.fetchone()[0]
        
        # First delete related transaction data to maintain referential integrity
        cursor.execute("""
            DELETE FROM tx_analysis 
            WHERE block_number >= %s AND block_number <= %s
        """, (start_block, end_block))
        
        # Then delete the blocks
        cursor.execute("""
            DELETE FROM block_data 
            WHERE block_number >= %s AND block_number <= %s
        """, (start_block, end_block))
        
        conn.commit()
        
        logger.info(f"Successfully deleted {count} blocks between {start_block} and {end_block}")
        print(f"Successfully deleted {count} blocks between {start_block} and {end_block}")
        
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting blocks: {e}")
        print(f"Error deleting blocks: {e}")
    finally:
        release_connection(conn)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Delete blocks from the cache database")
    parser.add_argument("start_block", type=int, help="Start block number")
    parser.add_argument("end_block", type=int, help="End block number")
    args = parser.parse_args()
    
    if args.start_block > args.end_block:
        print("Error: Start block cannot be greater than end block")
    else:
        delete_blocks(args.start_block, args.end_block) 
#!/usr/bin/env python3
import sqlite3
import zlib
from pathlib import Path
from tqdm import tqdm

def migrate_to_compressed():
    db_path = Path(__file__).parent.parent / 'block_cache.db'
    temp_db_path = db_path.parent / 'block_cache_compressed.db'
    
    # Connect to existing database
    old_conn = sqlite3.connect(db_path)
    old_c = old_conn.cursor()
    
    # Create new database with compressed schema
    new_conn = sqlite3.connect(temp_db_path)
    new_c = new_conn.cursor()
    
    # Set up new database
    new_c.executescript("""
        PRAGMA page_size = 4096;
        PRAGMA journal_mode = WAL;
        PRAGMA synchronous = NORMAL;
        
        CREATE TABLE block_data (
            block_number INTEGER PRIMARY KEY,
            traces BLOB,
            receipts BLOB,
            block_txs BLOB
        );
        
        CREATE INDEX idx_block_number ON block_data(block_number);
    """)
    
    # Get total count for progress bar
    old_c.execute("SELECT COUNT(*) FROM block_data")
    total_rows = old_c.fetchone()[0]
    
    # Migrate data
    old_c.execute("SELECT block_number, traces, receipts, block_txs FROM block_data")
    
    print("\nMigrating database to compressed format...")
    print("This may take a while depending on the database size.")
    
    for row in tqdm(old_c, total=total_rows, desc="Migrating blocks"):
        block_number, traces, receipts, block_txs = row
        
        # Compress the data
        compressed_traces = zlib.compress(traces.encode())
        compressed_receipts = zlib.compress(receipts.encode())
        compressed_block = zlib.compress(block_txs.encode())
        
        # Store in new database
        new_c.execute("""
            INSERT INTO block_data (block_number, traces, receipts, block_txs)
            VALUES (?, ?, ?, ?)
        """, (block_number, compressed_traces, compressed_receipts, compressed_block))
    
    # Commit and optimize the new database
    new_c.execute("PRAGMA optimize")
    new_conn.commit()
    
    # Close connections
    old_conn.close()
    new_conn.close()
    
    # Provide instructions for switching to new database
    print("\nMigration completed!")
    print(f"\nNew compressed database created at: {temp_db_path}")
    print("\nTo switch to the compressed database:")
    print(f"1. Backup your current database: mv {db_path} {db_path}.backup")
    print(f"2. Move new database into place: mv {temp_db_path} {db_path}")
    print("\nIf you need to rollback: mv {db_path}.backup {db_path}")

if __name__ == "__main__":
    migrate_to_compressed() 
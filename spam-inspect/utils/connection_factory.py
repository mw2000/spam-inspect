#!/usr/bin/env python3
import sqlite3
import os
from utils.logger import setup_logger

logger = setup_logger('connection_factory')

# Define the path for the SQLite database file
DB_PATH = "block_cache.db"

def initialize_database(db_path=DB_PATH):
    """Initialize database with all settings before multiprocessing starts"""
    logger.info(f"Initializing database at {db_path}")
    
    # Check if database exists
    db_exists = os.path.exists(db_path)
    
    # Connect and set up schema
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    # Set performance optimizations
    c.executescript("""
        PRAGMA page_size = 4096;
        PRAGMA journal_mode = WAL;
        PRAGMA synchronous = NORMAL;
        PRAGMA temp_store = MEMORY;
        PRAGMA mmap_size = 30000000000;
        PRAGMA cache_size = -2000;
    """)
    
    # Create tables if they don't exist
    c.execute("""
        CREATE TABLE IF NOT EXISTS block_data (
            block_number INTEGER PRIMARY KEY,
            traces BLOB,
            receipts BLOB,
            block_txs BLOB
        )
    """)
    
    c.execute("""
        CREATE TABLE IF NOT EXISTS tx_analysis (
            tx_hash TEXT PRIMARY KEY,
            block_number INTEGER,
            is_spam INTEGER,
            gas_used INTEGER,
            base_fee_paid REAL,
            priority_fee_paid REAL,
            l1_fee REAL,
            from_address TEXT,
            to_address TEXT,
            FOREIGN KEY (block_number) REFERENCES block_data(block_number)
        )
    """)
    
    # Create indexes
    c.execute("CREATE INDEX IF NOT EXISTS idx_block_number ON block_data(block_number)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tx_block_number ON tx_analysis(block_number)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tx_is_spam ON tx_analysis(is_spam)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_spam_block ON tx_analysis(is_spam, block_number)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_to_address ON tx_analysis(to_address)")
    
    conn.commit()
    conn.close()
    
    logger.info("Database initialization complete")
    return db_exists

def get_read_connection(db_path=DB_PATH):
    """Get a read-only connection to the database"""
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.execute("PRAGMA query_only = TRUE")
    return conn

def get_write_connection(db_path=DB_PATH):
    """Get a write connection to the database"""
    conn = sqlite3.connect(db_path, timeout=30.0)
    return conn 
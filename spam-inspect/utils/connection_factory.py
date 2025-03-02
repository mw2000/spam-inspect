#!/usr/bin/env python3
import os
import psycopg2
from psycopg2.extras import execute_values
from utils.logger import setup_logger
from utils.config import get_config

logger = setup_logger('connection_factory')

def get_connection():
    """Create a direct database connection"""
    config = get_config()
    
    # Create a direct connection with SSL explicitly disabled
    conn = psycopg2.connect(
        host=config.get('pg_host', 'localhost'),
        port=config.get('pg_port', 5432),
        database=config.get('pg_database', 'block_cache'),
        user=config.get('pg_user', 'postgres'),
        password=config.get('pg_password', ''),
        sslmode='disable'
    )
    
    return conn

def get_read_connection():
    """Get a read-only connection"""
    conn = get_connection()
    
    # Set read-only mode for this connection
    with conn.cursor() as cursor:
        cursor.execute("SET default_transaction_read_only = true")
        conn.commit()
    
    return conn

def get_write_connection():
    """Get a write connection"""
    conn = get_connection()
    
    # Ensure we're in read-write mode
    with conn.cursor() as cursor:
        cursor.execute("SET default_transaction_read_only = false")
        conn.commit()
    
    return conn

def release_connection(conn):
    """Close a connection"""
    if conn is not None:
        conn.close()

def initialize_database():
    """Initialize database with all settings before multiprocessing starts"""
    logger.info("Initializing PostgreSQL database")
    
    conn = get_write_connection()
    try:
        with conn.cursor() as cursor:
            # Create tables if they don't exist - maintaining exact schema
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS block_data (
                    block_number BIGINT PRIMARY KEY,
                    traces BYTEA,
                    receipts BYTEA,
                    block_txs BYTEA
                )
            """)
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tx_analysis (
                    tx_hash TEXT PRIMARY KEY,
                    block_number BIGINT,
                    is_spam INTEGER,
                    gas_used BIGINT,
                    base_fee_paid REAL,
                    priority_fee_paid REAL,
                    l1_fee REAL,
                    from_address TEXT,
                    to_address TEXT,
                    FOREIGN KEY (block_number) REFERENCES block_data(block_number)
                )
            """)
            
            # Create indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_block_number ON block_data(block_number)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_block_number ON tx_analysis(block_number)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_is_spam ON tx_analysis(is_spam)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_spam_block ON tx_analysis(is_spam, block_number)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_to_address ON tx_analysis(to_address)")
            
            conn.commit()
            logger.info("Database initialization complete")
            
            # Check if database already had data
            cursor.execute("SELECT COUNT(*) FROM block_data")
            count = cursor.fetchone()[0]
            db_exists = count > 0
            
            return db_exists
    except Exception as e:
        logger.error(f"Error initializing database: {str(e)}")
        conn.rollback()
        raise
    finally:
        release_connection(conn)

def close_all_connections():
    """Function kept for API compatibility"""
    logger.info("close_all_connections called (no-op with direct connections)")
    pass 
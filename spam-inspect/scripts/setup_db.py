#!/usr/bin/env python3
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import argparse
import sys

import os

# Add the parent directory to sys.path to allow imports from the root package
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import setup_logger

logger = setup_logger('db_setup')

def setup_postgres_db(host, port, admin_user, admin_password, 
                     db_name, app_user, app_password):
    """
    Set up PostgreSQL database, user, and schema for the application.
    
    Args:
        host: PostgreSQL host
        port: PostgreSQL port
        admin_user: Admin username (usually 'postgres')
        admin_password: Admin password
        db_name: Name of the database to create
        app_user: Application user to create
        app_password: Password for application user
    """
    # Connect to PostgreSQL server with admin privileges
    try:
        # First connect to 'postgres' database to be able to create a new database
        conn = psycopg2.connect(
            host=host,
            port=port,
            user=admin_user,
            password=admin_password,
            database="postgres"
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        # Check if database exists
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
        db_exists = cursor.fetchone()
        
        if not db_exists:
            logger.info(f"Creating database '{db_name}'...")
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
            logger.info(f"Database '{db_name}' created successfully")
        else:
            logger.info(f"Database '{db_name}' already exists")
        
        # Check if user exists
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (app_user,))
        user_exists = cursor.fetchone()
        
        if not user_exists:
            logger.info(f"Creating user '{app_user}'...")
            cursor.execute(sql.SQL("CREATE USER {} WITH ENCRYPTED PASSWORD %s").format(
                sql.Identifier(app_user)), (app_password,))
            logger.info(f"User '{app_user}' created successfully")
        else:
            logger.info(f"User '{app_user}' already exists")
            # Update password
            cursor.execute(sql.SQL("ALTER USER {} WITH ENCRYPTED PASSWORD %s").format(
                sql.Identifier(app_user)), (app_password,))
            logger.info(f"Updated password for user '{app_user}'")
        
        # Grant privileges
        cursor.execute(sql.SQL("GRANT ALL PRIVILEGES ON DATABASE {} TO {}").format(
            sql.Identifier(db_name), sql.Identifier(app_user)))
        logger.info(f"Granted privileges on database '{db_name}' to '{app_user}'")
        
        cursor.close()
        conn.close()
        
        # Now connect to the new database to create schema
        conn = psycopg2.connect(
            host=host,
            port=port,
            user=admin_user,
            password=admin_password,
            database=db_name
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        # Grant schema privileges
        cursor.execute(sql.SQL("GRANT ALL ON SCHEMA public TO {}").format(sql.Identifier(app_user)))
        
        # Create tables
        logger.info("Creating tables...")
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

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS block_da (
                block_number BIGINT PRIMARY KEY,
                da_size BIGINT,
                collective_impact BIGINT,
                FOREIGN KEY (block_number) REFERENCES block_data(block_number)
            )
        """)
        
        # Create indexes
        logger.info("Creating indexes...")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_block_number ON block_data(block_number)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_block_number ON tx_analysis(block_number)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_is_spam ON tx_analysis(is_spam)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_spam_block ON tx_analysis(is_spam, block_number)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tx_analysis_to_address ON tx_analysis(to_address)")
        
        # Grant table privileges
        cursor.execute(sql.SQL("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {}").format(
            sql.Identifier(app_user)))
        
        logger.info("Database setup completed successfully!")
        
    except Exception as e:
        logger.error(f"Error setting up database: {str(e)}")
        sys.exit(1)
    finally:
        if 'cursor' in locals() and cursor:
            cursor.close()
        if 'conn' in locals() and conn:
            conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Set up PostgreSQL database for spam-inspect')
    parser.add_argument('--host', default='localhost', help='PostgreSQL host')
    parser.add_argument('--port', type=int, default=5432, help='PostgreSQL port')
    parser.add_argument('--admin-user', default='postgres', help='PostgreSQL admin username')
    parser.add_argument('--admin-password', required=True, help='PostgreSQL admin password')
    parser.add_argument('--db-name', default='block_cache', help='Database name to create')
    parser.add_argument('--app-user', default='spam_inspect', help='Application username to create')
    parser.add_argument('--app-password', required=True, help='Application user password')
    
    args = parser.parse_args()
    
    setup_postgres_db(
        args.host,
        args.port,
        args.admin_user,
        args.admin_password,
        args.db_name,
        args.app_user,
        args.app_password
    )
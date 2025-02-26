import atexit
import sqlite3
import json
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from typing import List, Tuple, Optional
from utils.types import Trace, Receipt, Block
from utils.rpc import get_block_traces, get_block_receipts, get_block_with_txs
from utils.logger import setup_logger
from utils.connection_factory import get_read_connection, get_write_connection


logger = setup_logger('data_handler')

# Define the path for the SQLite database file.
DB_PATH = "block_cache.db"

# Create a module-level thread pool
_thread_pool = ThreadPoolExecutor(max_workers=4)

def init_db(db_path: str = DB_PATH) -> sqlite3.Connection:
    """
    Initializes the database with compression enabled and performance optimizations.
    """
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
    
    # Create table with BLOB types for compressed data
    c.execute("""
        CREATE TABLE IF NOT EXISTS block_data (
            block_number INTEGER PRIMARY KEY,
            traces BLOB,
            receipts BLOB,
            block_txs BLOB
        )
    """)
    
    # Create table for transaction analysis results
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
    
    c.execute("CREATE INDEX IF NOT EXISTS idx_block_number ON block_data(block_number)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tx_block_number ON tx_analysis(block_number)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tx_is_spam ON tx_analysis(is_spam)")
    
    conn.commit()
    return conn

def compress_data(data: str) -> bytes:
    """Compress JSON string to BLOB"""
    return zlib.compress(data.encode())

def decompress_data(data: bytes) -> str:
    """Decompress BLOB to JSON string"""
    return zlib.decompress(data).decode()

def find_traces_and_receipts(conn: sqlite3.Connection, block_number: int) -> Optional[Tuple[List[Trace], List[Receipt]]]:
    """Retrieve and decompress traces and receipts data"""
    try:
        c = conn.cursor()
        c.execute("SELECT traces, receipts FROM block_data WHERE block_number = ?", (block_number,))
        row = c.fetchone()
        
        if not row:
            return None
            
        # Decompress and parse the data
        traces_json = decompress_data(row[0])
        receipts_json = decompress_data(row[1])
        
        # Parse JSON into objects with explicit encoding handling
        traces = [Trace.model_validate(t) for t in json.loads(traces_json)]
        receipts = [Receipt.model_validate(r) for r in json.loads(receipts_json)]
        
        return traces, receipts
    except Exception as e: 
        logger.error(f"Error retrieving traces and receipts for block {block_number}: {str(e)}")
        return None

def find_block_data(conn: sqlite3.Connection, block_number: int) -> Optional[Tuple[List[Trace], List[Receipt], Block]]:
    """Retrieve and decompress block data"""
    try:
        c = conn.cursor()
        c.execute("SELECT traces, receipts, block_txs FROM block_data WHERE block_number = ?", 
                 (block_number,))
        row = c.fetchone()
        
        if not row:
            return None
            
        # Decompress and parse the data
        traces_json = decompress_data(row[0])
        receipts_json = decompress_data(row[1])
        block_json = decompress_data(row[2])
        
        # Parse JSON into objects with explicit encoding handling
        traces = [Trace.model_validate(t) for t in json.loads(traces_json)]
        receipts = [Receipt.model_validate(r) for r in json.loads(receipts_json)]
        block = Block.model_validate_json(block_json)
        
        return traces, receipts, block
    except Exception as e:
        logger.error(f"Error retrieving block {block_number}: {str(e)}")
        return None

def store_block_data(conn: sqlite3.Connection, block_number: int, traces: List[Trace], receipts: List[Receipt], block_txs: Block, do_not_store: bool) -> None:
    """Store block data with compression"""
    if do_not_store:
        print(f"do_not_store set to True, skipping storing.")
        return

    try:
        # Convert to JSON strings with explicit encoding handling
        traces_json = json.dumps([t.model_dump(mode='json', by_alias=True) for t in traces], ensure_ascii=False)
        receipts_json = json.dumps([r.model_dump(mode='json', by_alias=True) for r in receipts], ensure_ascii=False)
        block_json = block_txs.model_dump_json(by_alias=True)
        
        # Compress the data
        compressed_traces = compress_data(traces_json)
        compressed_receipts = compress_data(receipts_json)
        compressed_block = compress_data(block_json)
        
        c = conn.cursor()
        c.execute("""
            INSERT OR REPLACE INTO block_data (block_number, traces, receipts, block_txs)
            VALUES (?, ?, ?, ?)
        """, (block_number, compressed_traces, compressed_receipts, compressed_block))
        conn.commit()
    except Exception as e:
        logger.error(f"Error storing block {block_number}: {str(e)}")
        raise

def fetch_block_data(block_number: int, RPC_URL: str) -> Tuple[List[Trace], List[Receipt], Block]:
    """
    Fetches block data concurrently using shared ThreadPoolExecutor.
    """
    # Submit all requests concurrently
    futures = {
        _thread_pool.submit(get_block_traces, block_number, RPC_URL): 'traces',
        _thread_pool.submit(get_block_receipts, block_number, RPC_URL): 'receipts',
        _thread_pool.submit(get_block_with_txs, block_number, RPC_URL): 'block'
    }
    
    results = {}
    for future in as_completed(futures):
        try:
            data = future.result()
            results[futures[future]] = data
        except Exception as e:
            logger.error(f"Error fetching {futures[future]}: {str(e)}")
            raise

    return results['traces'], results['receipts'], results['block']

def fetch_and_store_block_data(block_number: int, RPC_URL: str, conn: sqlite3.Connection, do_not_store: bool = False) -> Tuple[List[Trace], List[Receipt], Block]:
    """
    Fetches block data from the RPC endpoint and stores it in the database.
    
    Args:
        block_number: Block number to fetch
        RPC_URL: RPC endpoint URL
        conn: Database connection to use
        do_not_store: Whether to not store the block in the database
    
    Returns:
        Tuple containing traces, receipts, and block data
    """
    traces, receipts, block_txs = fetch_block_data(block_number, RPC_URL)
    store_block_data(conn, block_number, traces, receipts, block_txs, do_not_store)
    return traces, receipts, block_txs

def find_or_fetch_block(block_number: int, RPC_URL: str, quiet: bool = False, do_not_store: bool = False, conn: sqlite3.Connection = None) -> Tuple[List[Trace], List[Receipt], Block]:
    """
    Checks the database for a block's data. If found, returns it; otherwise, fetches
    the block traces, receipts, and transactions from the RPC endpoint, stores them, and returns them.
    
    Args:
        block_number: Block number to check/fetch
        RPC_URL: RPC endpoint URL
        quiet: Whether to suppress output
        do_not_store: Whether to not store the block in the database
        conn: Optional existing database connection to reuse
    
    Returns:
        Tuple containing traces, receipts, and block data
    """
    # Create a new connection only if one wasn't provided
    connection_provided = conn is not None
    if not connection_provided:
        conn = get_read_connection()
        
    try:
        data = find_block_data(conn, block_number)
        conn.close()
        if data:
            if not quiet:
                logger.info(f"Block {block_number} found in cache.")
            return data
        else:
            if not quiet:
                logger.info(f"Fetching block {block_number} data from RPC...")
            conn = get_write_connection()
            traces, receipts, block_txs = fetch_and_store_block_data(block_number, RPC_URL, conn, do_not_store)
            conn.close()
            return traces, receipts, block_txs
    finally:
        # Only close the connection if we created it in this function
        if not connection_provided:
            conn.close()

def optimize_db(conn: sqlite3.Connection) -> None:
    """
    Optimize the database indexes and storage.
    Can be run periodically to maintain performance.
    """
    c = conn.cursor()
    c.executescript("""
        PRAGMA optimize;
        PRAGMA analysis_limit=1000;
        PRAGMA analyze;
    """)
    conn.commit()

def check_block_exists(conn: sqlite3.Connection, block_number: int) -> bool:
    """Check if a block exists in the database"""
    c = conn.cursor()
    c.execute("SELECT 1 FROM block_data WHERE block_number = ? LIMIT 1", (block_number,))
    return c.fetchone() is not None

def find_block_traces(conn: sqlite3.Connection, block_number: int) -> Optional[List[Trace]]:
    """Retrieve and decompress only traces data"""
    try:
        c = conn.cursor()
        c.execute("SELECT traces FROM block_data WHERE block_number = ?", (block_number,))
        row = c.fetchone()
        
        if not row or row[0] is None:
            return None
            
        traces_json = decompress_data(row[0])
        return [Trace.model_validate(t) for t in json.loads(traces_json)]
    except Exception as e:
        logger.error(f"Error retrieving traces for block {block_number}: {str(e)}")
        return None

def find_block_receipts(conn: sqlite3.Connection, block_number: int) -> Optional[List[Receipt]]:
    """Retrieve and decompress only receipts data"""
    try:
        c = conn.cursor()
        c.execute("SELECT receipts FROM block_data WHERE block_number = ?", (block_number,))
        row = c.fetchone()
        
        if not row or row[0] is None:
            return None
            
        receipts_json = decompress_data(row[0])
        return [Receipt.model_validate(r) for r in json.loads(receipts_json)]
    except Exception as e:
        logger.error(f"Error retrieving receipts for block {block_number}: {str(e)}")
        return None

def find_block_txs(conn: sqlite3.Connection, block_number: int) -> Optional[Block]:
    """Retrieve and decompress only block transactions data"""
    try:
        c = conn.cursor()
        c.execute("SELECT block_txs FROM block_data WHERE block_number = ?", (block_number,))
        row = c.fetchone()
        
        if not row or row[0] is None:
            return None
            
        block_json = decompress_data(row[0])
        return Block.model_validate_json(block_json)
    except Exception as e:
        logger.error(f"Error retrieving block transactions for block {block_number}: {str(e)}")
        return None

def store_tx_analysis(block_number: int, analysis_results: List) -> None:
    """
    Store transaction analysis results in the database.
    
    Args:
        conn: SQLite connection
        block_number: Block number
        analysis_results: List of AnalysisResult objects
    """
    conn = get_write_connection()
    try:
        c = conn.cursor()
        for analysis in analysis_results:
            data = analysis.to_dict()
            c.execute("""
                INSERT OR REPLACE INTO tx_analysis 
                (block_number, tx_hash, is_spam, gas_used, base_fee_paid, 
                priority_fee_paid, l1_fee, from_address, to_address)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                block_number,
                data['tx_hash'],
                1 if data['is_spam'] else 0,  # Convert boolean to integer
                data['gas_used'],
                data['base_fee_paid'],
                data['priority_fee_paid'],
                data['l1_fee'],
                data['from'],
                data['to']
            ))
        conn.commit()
        conn.close()
    except Exception as e:
        conn.close()
        logger.error(f"Error storing transaction analysis for block {block_number}: {str(e)}")
        raise

def get_tx_analysis(conn: sqlite3.Connection, block_number: int = None, tx_hash: str = None, is_spam: bool = None) -> List[dict]:
    """
    Retrieve transaction analysis results from the database.
    
    Args:
        conn: SQLite connection
        block_number: Optional block number filter
        tx_hash: Optional transaction hash filter
        is_spam: Optional spam filter (True/False)
        
    Returns:
        List of dictionaries containing transaction analysis data
    """
    try:
        c = conn.cursor()
        query = "SELECT * FROM tx_analysis WHERE 1=1"
        params = []
        
        if block_number is not None:
            query += " AND block_number = ?"
            params.append(block_number)
            
        if tx_hash is not None:
            query += " AND tx_hash = ?"
            params.append(tx_hash)
            
        if is_spam is not None:
            query += " AND is_spam = ?"
            params.append(1 if is_spam else 0)
            
        c.execute(query, params)
        columns = [column[0] for column in c.description]
        results = []
        
        for row in c.fetchall():
            # Convert integer is_spam back to boolean
            result = dict(zip(columns, row))
            result['is_spam'] = bool(result['is_spam'])
            results.append(result)
            
        return results
    except Exception as e:
        logger.error(f"Error retrieving transaction analysis: {str(e)}")
        return []

# Ensure thread pool is cleaned up on program exit
atexit.register(_thread_pool.shutdown)

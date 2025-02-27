import atexit
import json
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from typing import List, Tuple, Optional, Union
import psycopg2
from psycopg2.extras import execute_values
from utils.types import Trace, Receipt, Block, AnalysisResult, TransactionFees
from utils.rpc import get_block_traces, get_block_receipts, get_block_with_txs
from utils.logger import setup_logger
from utils.connection_factory import get_read_connection, get_write_connection, release_connection

DB_PATH = "block_cache.db"

logger = setup_logger('data_handler')

# Create a module-level thread pool
_thread_pool = ThreadPoolExecutor(max_workers=4)

def init_db() -> psycopg2.extensions.connection:
    """
    Get a connection to the database.
    This is kept for backward compatibility.
    """
    return get_write_connection()

def compress_data(data: str) -> bytes:
    """Compress JSON string to BYTEA"""
    return zlib.compress(data.encode())

def decompress_data(data: bytes) -> str:
    """Decompress BYTEA to JSON string"""
    return zlib.decompress(data).decode()

def find_traces_and_receipts(conn, block_number: int) -> Optional[Tuple[List[Trace], List[Receipt]]]:
    """Retrieve and decompress traces and receipts data"""
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT traces, receipts FROM block_data WHERE block_number = %s", (block_number,))
            row = cursor.fetchone()
            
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

def find_block_data(conn, block_number: int) -> Optional[Tuple[List[Trace], List[Receipt], Block]]:
    """Retrieve and decompress block data"""
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT traces, receipts, block_txs FROM block_data WHERE block_number = %s", 
                        (block_number,))
            row = cursor.fetchone()
            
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

def store_block_data(conn, block_number: int, traces: List[Trace], receipts: List[Receipt], block_txs: Block, do_not_store: bool) -> None:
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
        
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO block_data (block_number, traces, receipts, block_txs)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (block_number) 
                DO UPDATE SET 
                    traces = EXCLUDED.traces,
                    receipts = EXCLUDED.receipts,
                    block_txs = EXCLUDED.block_txs
            """, (block_number, compressed_traces, compressed_receipts, compressed_block))
            conn.commit()
    except Exception as e:
        conn.rollback()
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

def fetch_and_store_block_data(block_number: int, RPC_URL: str, conn, do_not_store: bool = False) -> Tuple[List[Trace], List[Receipt], Block]:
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

def find_or_fetch_block(block_number: int, RPC_URL: str, quiet: bool = False, do_not_store: bool = False) -> Tuple[List[Trace], List[Receipt], Block]:
    """
    Checks the database for a block's data. If found, returns it; otherwise, fetches
    the block traces, receipts, and transactions from the RPC endpoint, stores them, and returns them.
    
    Args:
        block_number: Block number to check/fetch
        RPC_URL: RPC endpoint URL
        quiet: Whether to suppress output
        do_not_store: Whether to not store the block in the database
    
    Returns:
        Tuple containing traces, receipts, and block data
    """
    # Create a new connection only if one wasn't provided
    conn = get_read_connection()
        
    try:
        data = find_block_data(conn, block_number)
        release_connection(conn)
        
        if data:
            if not quiet:
                logger.info(f"Block {block_number} found in cache.")
            return data
        else:
            if not quiet:
                logger.info(f"Fetching block {block_number} data from RPC...")
            conn = get_write_connection()
            try:
                traces, receipts, block_txs = fetch_and_store_block_data(block_number, RPC_URL, conn, do_not_store)
                return traces, receipts, block_txs
            finally:
                release_connection(conn)
    except Exception as e:
        release_connection(conn)
        raise

def optimize_db(conn) -> None:
    """
    Optimize the database indexes.
    Can be run periodically to maintain performance.
    """
    try:
        with conn.cursor() as cursor:
            # PostgreSQL equivalent of ANALYZE
            cursor.execute("ANALYZE block_data")
            cursor.execute("ANALYZE tx_analysis")
            conn.commit()
    except Exception as e:
        logger.error(f"Error optimizing database: {str(e)}")
        conn.rollback()

def check_block_exists(conn, block_number: int) -> bool:
    """Check if a block exists in the database"""
    with conn.cursor() as cursor:
        cursor.execute("SELECT 1 FROM block_data WHERE block_number = %s LIMIT 1", (block_number,))
        return cursor.fetchone() is not None

def find_block_traces(conn, block_number: int) -> Optional[List[Trace]]:
    """Retrieve and decompress only traces data"""
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT traces FROM block_data WHERE block_number = %s", (block_number,))
            row = cursor.fetchone()
            
            if not row or row[0] is None:
                return None
                
            traces_json = decompress_data(row[0])
            return [Trace.model_validate(t) for t in json.loads(traces_json)]
    except Exception as e:
        logger.error(f"Error retrieving traces for block {block_number}: {str(e)}")
        return None

def find_block_receipts(conn, block_number: int) -> Optional[List[Receipt]]:
    """Retrieve and decompress only receipts data"""
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT receipts FROM block_data WHERE block_number = %s", (block_number,))
            row = cursor.fetchone()
            
            if not row or row[0] is None:
                return None
                
            receipts_json = decompress_data(row[0])
            return [Receipt.model_validate(r) for r in json.loads(receipts_json)]
    except Exception as e:
        logger.error(f"Error retrieving receipts for block {block_number}: {str(e)}")
        return None

def find_block_txs(conn, block_number: int) -> Optional[Block]:
    """Retrieve and decompress only block transactions data"""
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT block_txs FROM block_data WHERE block_number = %s", (block_number,))
            row = cursor.fetchone()
            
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
        block_number: Block number
        analysis_results: List of AnalysisResult objects
    """
    conn = get_write_connection()
    try:
        with conn.cursor() as cursor:
            # Prepare data for batch insert
            values = []
            for analysis in analysis_results:
                data = analysis.to_dict()
                values.append((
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
            
            # Use execute_values for efficient batch insert
            execute_values(cursor, """
                INSERT INTO tx_analysis 
                (block_number, tx_hash, is_spam, gas_used, base_fee_paid, 
                priority_fee_paid, l1_fee, from_address, to_address)
                VALUES %s
                ON CONFLICT (tx_hash) 
                DO UPDATE SET 
                    block_number = EXCLUDED.block_number,
                    is_spam = EXCLUDED.is_spam,
                    gas_used = EXCLUDED.gas_used,
                    base_fee_paid = EXCLUDED.base_fee_paid,
                    priority_fee_paid = EXCLUDED.priority_fee_paid,
                    l1_fee = EXCLUDED.l1_fee,
                    from_address = EXCLUDED.from_address,
                    to_address = EXCLUDED.to_address
            """, values)
            
            conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Error storing transaction analysis for block {block_number}: {str(e)}")
        raise
    finally:
        release_connection(conn)

def get_tx_analysis(conn, block_number: int = None, tx_hash: str = None, is_spam: bool = None) -> List[AnalysisResult]:
    """
    Retrieve transaction analysis results from the database.
    
    Args:
        conn: Database connection
        block_number: Optional block number filter
        tx_hash: Optional transaction hash filter
        is_spam: Optional spam filter (True/False)
        
    Returns:
        List of AnalysisResult objects containing transaction analysis data
    """
    try:
        with conn.cursor() as cursor:
            query = "SELECT * FROM tx_analysis WHERE 1=1"
            params = []
            
            if block_number is not None:
                query += " AND block_number = %s"
                params.append(block_number)
                
            if tx_hash is not None:
                query += " AND tx_hash = %s"
                params.append(tx_hash)
                
            if is_spam is not None:
                query += " AND is_spam = %s"
                params.append(1 if is_spam else 0)
                
            cursor.execute(query, params)
            columns = [desc[0] for desc in cursor.description]
            results = []
            
            for row in cursor.fetchall():
                record = dict(zip(columns, row))
                record['is_spam'] = bool(record['is_spam'])
                
                # Convert database record to AnalysisResult object
                fee_details = TransactionFees(
                    base_fee_paid=record['base_fee_paid'],
                    priority_fee_paid=record['priority_fee_paid'],
                    l1_fee=record['l1_fee']
                )
                
                analysis_result = AnalysisResult(
                    tx_hash=record['tx_hash'],
                    is_spam=record['is_spam'],
                    gas_used=record['gas_used'],
                    from_address=record['from_address'],
                    to_address=record['to_address'],
                    fee_details=fee_details,
                    unknown_calls=None,  # Not stored in database
                    selector_counts=None  # Not stored in database
                )
                
                results.append(analysis_result)
                
            return results
    except Exception as e:
        logger.error(f"Error retrieving transaction analysis: {str(e)}")
        return []

# Ensure thread pool is cleaned up on program exit
atexit.register(_thread_pool.shutdown)

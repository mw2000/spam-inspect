import os
import json
import zlib
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple, Optional, Any, Union
import psycopg2
import concurrent.futures
import time
from collections import defaultdict
from tqdm import tqdm

# Import from parent directory
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger
from utils.data_handler import decompress_data
from utils.types import AnalysisResult, TransactionFees

# Set up logger
logger = setup_logger('chart_data_loader')

def execute_query_with_params(query: str, params: Tuple, conn=None) -> List[Tuple]:
    """Execute a query with parameters and return results."""
    close_conn = False
    if conn is None:
        conn = get_read_connection()
        close_conn = True
    
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        results = cursor.fetchall()
        cursor.close()
        return results
    finally:
        if close_conn:
            release_connection(conn)

def build_block_range_condition(start_block: Optional[int], end_block: Optional[int]) -> Tuple[str, List]:
    """Build a WHERE clause for block range and corresponding parameters."""
    conditions = []
    params = []
    
    if start_block is not None:
        conditions.append("block_number >= %s")
        params.append(start_block)
    
    if end_block is not None:
        conditions.append("block_number <= %s")
        params.append(end_block)
    
    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)
    else:
        where_clause = ""
    
    return where_clause, params

def build_address_filter_condition(where_clause: str, bot_addresses: Optional[List[str]]) -> Tuple[str, List[str]]:
    """
    Build a WHERE clause for filtering by bot addresses.
    
    Args:
        where_clause: Existing WHERE clause (can be empty)
        bot_addresses: List of bot addresses to filter by
        
    Returns:
        Tuple of (updated where clause, list of address parameters)
    """
    address_params = []
    
    if bot_addresses and len(bot_addresses) > 0:
        # Normalize addresses to lowercase
        normalized_addresses = [addr.lower() if isinstance(addr, str) else addr for addr in bot_addresses]
        
        # Build the address filter condition
        if where_clause:
            # Add to existing WHERE clause
            address_condition = " AND to_address IN (" + ",".join(["%s"] * len(normalized_addresses)) + ")"
            where_clause += address_condition
        else:
            # Create new WHERE clause
            address_condition = "WHERE to_address IN (" + ",".join(["%s"] * len(normalized_addresses)) + ")"
            where_clause = address_condition
        
        address_params.extend(normalized_addresses)
    
    return where_clause, address_params

def get_block_variables(block_numbers: List[int], conn=None) -> Dict[int, Dict[str, Union[int, float]]]:
    """
    Get gas limits and base fees for specified blocks in a single query.
    
    Args:
        block_numbers: List of block numbers to fetch data for
        conn: Optional database connection
        
    Returns:
        Dictionary mapping block numbers to their gas_limit and base_fee_gwei values
    """
    if not block_numbers:
        return {}
    
    close_conn = False
    if conn is None:
        conn = get_read_connection()
        close_conn = True
    
    try:
        # Create placeholders for the IN clause
        placeholders = ','.join(['%s'] * len(block_numbers))
        
        query = f"""
            SELECT 
                block_number,
                block_txs
            FROM block_data
            WHERE block_number IN ({placeholders})
        """
        
        cursor = conn.cursor()
        cursor.execute(query, block_numbers)
        results = cursor.fetchall()
        cursor.close()
        
        # Process results
        block_vars = {}
        for row in results:
            block_num = row[0]
            block_data = json.loads(decompress_data(row[1]))
            
            # Extract gas limit and base fee
            gas_limit = int(block_data.get('gasLimit', 0), 16)
            base_fee_wei = int(block_data.get('baseFeePerGas', 0), 16)
            base_fee_gwei = base_fee_wei / 1e9  # Convert to Gwei
            
            # Store values in a dictionary
            block_vars[block_num] = {
                'gas_limit': gas_limit,
                'base_fee_gwei': base_fee_gwei
            }
        
        return block_vars
    
    finally:
        if close_conn:
            release_connection(conn)

def calculate_moving_averages(df: pd.DataFrame, columns: List[str], window: int = 50) -> Tuple[pd.DataFrame, int]:
    """
    Calculate moving averages for specified columns.
    
    Args:
        df: DataFrame containing the data
        columns: List of column names to calculate moving averages for
        window: Window size for moving average
        
    Returns:
        Tuple of (DataFrame with moving averages, actual window size used)
    """
    # Determine appropriate window size based on data length
    window_size = min(window, len(df) // 2) if len(df) > 2 else 1
    
    # Create a copy to avoid modifying the original
    result_df = df.copy()
    
    # Calculate moving averages for each column
    for col in columns:
        if col in df.columns:
            result_df[f'ma_{col}'] = df[col].rolling(window=window_size, center=True).mean()
    
    return result_df, window_size

def downsample_dataframe(df: pd.DataFrame, max_points: int = 1000, 
                        preserve_columns: Optional[List[str]] = None) -> pd.DataFrame:
    """
    Downsample a DataFrame to a maximum number of points.
    
    Args:
        df: DataFrame to downsample
        max_points: Maximum number of points to include
        preserve_columns: List of columns where high values should be preserved
        
    Returns:
        Downsampled DataFrame
    """
    if len(df) <= max_points:
        return df
    
    logger.info(f"Downsampling from {len(df)} to approximately {max_points} points")
    
    # If we need to preserve certain values
    if preserve_columns and len(preserve_columns) > 0:
        # Create a mask for rows to preserve
        preserve_mask = pd.Series(False, index=df.index)
        
        for col in preserve_columns:
            if col in df.columns:
                # Find high values to preserve (e.g., top 5%)
                threshold = df[col].quantile(0.95)
                preserve_mask = preserve_mask | (df[col] >= threshold)
        
        # Get preserved rows
        preserved_rows = df[preserve_mask].copy()
        
        # Get remaining rows for sampling
        remaining_rows = df[~preserve_mask].copy()
        
        # Calculate how many points we can sample from remaining rows
        remaining_points = max_points - len(preserved_rows)
        
        if remaining_points <= 0:
            # If we already have more preserved points than max_points, sample from preserved
            return preserved_rows.sample(max_points) if len(preserved_rows) > max_points else preserved_rows
        
        # Sample from remaining rows
        sample_step = len(remaining_rows) // remaining_points
        sampled_rows = remaining_rows.iloc[::sample_step].copy()
        
        # Combine preserved and sampled rows
        result = pd.concat([preserved_rows, sampled_rows])
        return result.sort_index().reset_index(drop=True)
    
    # Simple downsampling if no preservation needed
    sample_step = len(df) // max_points
    return df.iloc[::sample_step].reset_index(drop=True)

def get_transaction_details_by_block(
    conn, 
    start_block: Optional[int] = None, 
    end_block: Optional[int] = None,
    bot_addresses: Optional[List[str]] = None
) -> Dict[int, List[Dict]]:
    """
    Get transaction details organized by block number.
    
    Args:
        conn: Database connection
        start_block: Optional starting block number
        end_block: Optional ending block number
        bot_addresses: Optional list of bot addresses to filter by
        
    Returns:
        Dictionary mapping block numbers to lists of transaction details
    """
    # Build query conditions
    where_clause, params = build_block_range_condition(start_block, end_block)
    
    # Add bot address filter if provided
    if bot_addresses:
        where_clause, address_params = build_address_filter_condition(where_clause, bot_addresses)
        params.extend(address_params)
    
    # Query for transaction details
    query = f"""
        SELECT 
            tx_hash,
            block_number,
            is_spam,
            gas_used,
            base_fee_paid,
            priority_fee_paid,
            l1_fee,
            from_address,
            to_address
        FROM tx_analysis
        {where_clause}
        ORDER BY block_number
    """
    
    tx_results = execute_query_with_params(query, tuple(params), conn)
    
    # Process results
    transaction_details_by_block = defaultdict(list)
    for row in tx_results:
        tx_hash, block_number, is_spam, gas_used, base_fee_paid, priority_fee_paid, l1_fee, from_address, to_address = row
        
        # Calculate total fee
        total_fee = 0
        if base_fee_paid is not None:
            total_fee += float(base_fee_paid)
        if priority_fee_paid is not None:
            total_fee += float(priority_fee_paid)
        if l1_fee is not None:
            total_fee += float(l1_fee)
        
        # Add transaction details to the block
        transaction_details_by_block[block_number].append({
            'tx_hash': tx_hash,
            'block_number': block_number,
            'is_spam': bool(is_spam),
            'gas_used': gas_used,
            'base_fee_paid': float(base_fee_paid or 0),
            'priority_fee_paid': float(priority_fee_paid or 0),
            'l1_fee': float(l1_fee or 0),
            'total_fee': total_fee,
            'from_address': from_address,
            'to_address': to_address
        })
    
    return dict(transaction_details_by_block)

def get_da_metrics(conn, block_numbers: List[int]) -> Dict[int, Dict]:
    """
    Get data availability metrics for a list of block numbers.
    
    Args:
        conn: Database connection
        block_numbers: List of block numbers to get DA metrics for
        
    Returns:
        Dictionary mapping block numbers to DA metrics
    """
    if not block_numbers:
        return {}
        
    # Create placeholders for the IN clause
    placeholders = ','.join(['%s'] * len(block_numbers))
    
    # Query for DA metrics
    da_query = f"""
        SELECT 
            block_number,
            all_tx_da_size,
            collective_impact
        FROM block_da
        WHERE block_number IN ({placeholders})
    """
    
    da_results = execute_query_with_params(da_query, block_numbers, conn)
    
    # Process results
    da_metrics = {}
    for row in da_results:
        block_num = row[0]
        da_metrics[block_num] = {
            'all_tx_da_size': row[1],
            'collective_impact': row[2]
        }
    
    return da_metrics

def get_bot_transaction_metrics(
    conn, 
    start_block: Optional[int] = None, 
    end_block: Optional[int] = None,
    bot_addresses: Optional[List[str]] = None
) -> Dict[int, Dict]:
    """
    Get bot transaction metrics organized by block number.
    
    Args:
        conn: Database connection
        start_block: Optional starting block number
        end_block: Optional ending block number
        bot_addresses: Optional list of bot addresses to filter by
        
    Returns:
        Dictionary mapping block numbers to bot transaction metrics
    """
    # Build query conditions
    where_clause, params = build_block_range_condition(start_block, end_block)
    
    # Add bot address filter if provided
    if bot_addresses:
        where_clause, address_params = build_address_filter_condition(where_clause, bot_addresses)
        params.extend(address_params)
    
    # Query for bot transactions
    query = f"""
        SELECT 
            block_number,
            SUM(CASE WHEN is_spam = 1 THEN 1 ELSE 0 END) AS bot_tx_count,
            SUM(CASE WHEN is_spam = 1 THEN gas_used ELSE 0 END) AS bot_gas,
            SUM(CASE WHEN is_spam = 1 THEN base_fee_paid ELSE 0 END) AS bot_base_fees,
            SUM(CASE WHEN is_spam = 1 THEN priority_fee_paid ELSE 0 END) AS bot_priority_fees,
            SUM(CASE WHEN is_spam = 1 THEN l1_fee ELSE 0 END) AS bot_l1_fees,
            SUM(CASE WHEN is_spam = 1 THEN base_fee_paid + priority_fee_paid + l1_fee ELSE 0 END) AS bot_fees
        FROM tx_analysis
        {where_clause}
        GROUP BY block_number
    """
    
    bot_results = execute_query_with_params(query, tuple(params), conn)
    
    # Process results
    bot_transactions = {}
    for row in bot_results:
        block_num = row[0]
        bot_transactions[block_num] = {
            'bot_tx_count': row[1],
            'bot_gas': float(row[2] or 0),
            'bot_base_fees': float(row[3] or 0),
            'bot_priority_fees': float(row[4] or 0),
            'bot_l1_fees': float(row[5] or 0),
            'bot_fees': float(row[6] or 0)
        }
    
    return bot_transactions

def get_block_statistics(
    conn, 
    start_block: Optional[int] = None, 
    end_block: Optional[int] = None,
    include_spam_metrics: bool = True
) -> Dict[int, Dict]:
    """
    Get block-level statistics from the database.
    
    Args:
        conn: Database connection
        start_block: Optional starting block number
        end_block: Optional ending block number
        include_spam_metrics: Whether to include spam-related metrics
        
    Returns:
        Dictionary mapping block numbers to block statistics
    """
    # Build query conditions
    where_clause, params = build_block_range_condition(start_block, end_block)
    
    # Prepare the query for block statistics
    select_clause = """
        SELECT 
            block_number,
            COUNT(*) AS total_txs,
            SUM(gas_used) AS total_gas,
            SUM(base_fee_paid) AS total_base_fees,
            SUM(priority_fee_paid) AS total_priority_fees,
            SUM(l1_fee) AS total_l1_fees,
            SUM(base_fee_paid + priority_fee_paid + l1_fee) AS total_fees
    """
    
    # Add spam metrics if requested
    if include_spam_metrics:
        select_clause += """,
            SUM(CASE WHEN is_spam = 1 THEN 1 ELSE 0 END) AS spam_txs,
            SUM(CASE WHEN is_spam = 1 THEN gas_used ELSE 0 END) AS spam_gas,
            SUM(CASE WHEN is_spam = 1 THEN base_fee_paid ELSE 0 END) AS spam_base_fees,
            SUM(CASE WHEN is_spam = 1 THEN priority_fee_paid ELSE 0 END) AS spam_priority_fees,
            SUM(CASE WHEN is_spam = 1 THEN l1_fee ELSE 0 END) AS spam_l1_fees,
            SUM(CASE WHEN is_spam = 1 THEN base_fee_paid + priority_fee_paid + l1_fee ELSE 0 END) AS spam_fees
        """
    
    # Complete the query
    query = f"""
        {select_clause}
        FROM tx_analysis
        {where_clause}
        GROUP BY block_number
        ORDER BY block_number
    """
    
    # Execute the query
    results = execute_query_with_params(query, tuple(params) if params else None, conn)
    
    # Process results for block stats
    block_stats = {}
    for row in results:
        block_num = row[0]
        stats = {
            'total_txs': row[1],
            'total_gas': float(row[2] or 0),
            'total_base_fees': float(row[3] or 0),
            'total_priority_fees': float(row[4] or 0),
            'total_l1_fees': float(row[5] or 0),
            'total_fees': float(row[6] or 0)
        }
        
        # Add spam metrics if included
        if include_spam_metrics:
            stats.update({
                'spam_txs': row[7],
                'spam_gas': float(row[8] or 0),
                'spam_base_fees': float(row[9] or 0),
                'spam_priority_fees': float(row[10] or 0),
                'spam_l1_fees': float(row[11] or 0),
                'spam_fees': float(row[12] or 0)
            })
        
        block_stats[block_num] = stats
    
    return block_stats

def get_comprehensive_data(
    start_block: Optional[int] = None,
    end_block: Optional[int] = None,
    include_spam_metrics: bool = True,
    include_bot_metrics: bool = True,
    include_da_metrics: bool = False,
    include_block_variables: bool = True,
    include_transaction_details: bool = False,
    bot_addresses: Optional[List[str]] = None,
    conn=None
) -> Dict[str, Any]:
    """
    Comprehensive function to retrieve all transaction and block data in one call.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        include_spam_metrics: Whether to include spam-related metrics
        include_bot_metrics: Whether to include bot-related metrics
        include_da_metrics: Whether to include data availability metrics
        include_block_variables: Whether to include block variables (gas limit, base fee)
        include_transaction_details: Whether to include detailed transaction data
        bot_addresses: Optional list of bot addresses to filter by
        conn: Optional database connection
        
    Returns:
        Dictionary containing all requested data:
        {
            'block_stats': Dict mapping block numbers to block statistics,
            'block_variables': Dict mapping block numbers to gas limits and base fees,
            'bot_transactions': Dict mapping block numbers to bot transaction data,
            'transaction_details': Dict mapping block numbers to lists of transaction details
        }
    """
    close_conn = False
    if conn is None:
        conn = get_read_connection()
        close_conn = True
    
    try:
        result = {}
        
        # Get block statistics
        block_stats = get_block_statistics(conn, start_block, end_block, include_spam_metrics)
        result['block_stats'] = block_stats
        
        # Get block numbers from the stats
        block_numbers = list(block_stats.keys())
        
        # Get DA metrics if requested
        if include_da_metrics and block_numbers:
            da_metrics = get_da_metrics(conn, block_numbers)
            
            # Add DA metrics to block stats
            for block_num, metrics in da_metrics.items():
                if block_num in block_stats:
                    block_stats[block_num].update(metrics)
        
        # Get block variables if requested
        if include_block_variables and block_numbers:
            block_variables = get_block_variables(block_numbers, conn)
            result['block_variables'] = block_variables
        
        # Get bot transactions if requested
        if include_bot_metrics:
            bot_transactions = get_bot_transaction_metrics(conn, start_block, end_block, bot_addresses)
            result['bot_transactions'] = bot_transactions
        
        # Get detailed transaction data if requested
        if include_transaction_details:
            transaction_details = get_transaction_details_by_block(conn, start_block, end_block, bot_addresses)
            result['transaction_details'] = transaction_details
        
        return result
    
    finally:
        if close_conn:
            release_connection(conn)

def convert_comprehensive_data_to_dataframe(data):
    """Helper function to convert the comprehensive data dict to a DataFrame."""
    # Extract block stats and construct main dataframe
    block_stats = data.get('block_stats', {})
    
    if not block_stats:
        return pd.DataFrame()
    
    # Create a DataFrame from block stats
    df = pd.DataFrame.from_dict(block_stats, orient='index').reset_index()
    df.rename(columns={'index': 'block_number'}, inplace=True)
    
    # Add block variables if available
    block_variables = data.get('block_variables', {})
    if block_variables:
        # Add gas limit and base fee to the dataframe
        for block_num, variables in block_variables.items():
            mask = df['block_number'] == block_num
            for var_name, var_value in variables.items():
                df.loc[mask, var_name] = var_value
    
    # Add bot transaction metrics if available
    bot_transactions = data.get('bot_transactions', {})
    if bot_transactions:
        # Add bot metrics to the dataframe
        for block_num, metrics in bot_transactions.items():
            mask = df['block_number'] == block_num
            for metric_name, metric_value in metrics.items():
                df.loc[mask, metric_name] = metric_value
                
    # Add DA metrics if available
    da_metrics = data.get('da_metrics', {})
    if da_metrics:
        # Add DA metrics to the dataframe
        for block_num, metrics in da_metrics.items():
            mask = df['block_number'] == block_num
            for metric_name, metric_value in metrics.items():
                df.loc[mask, metric_name] = metric_value
    
    # Add transaction details if available
    transaction_details = data.get('transaction_details', {})
    if transaction_details:
        # Add transaction details as a list in a new column
        df['tx_details'] = df['block_number'].map(
            lambda x: transaction_details.get(x, [])
        )
    
    # Calculate block fullness if gas_limit is available
    if 'gas_limit' in df.columns and 'total_gas' in df.columns:
        df['fullness'] = df['total_gas'] / df['gas_limit']
    
    return df

def get_comprehensive_dataframe_non_parallel(
    start_block: Optional[int] = None,
    end_block: Optional[int] = None,
    include_spam_metrics: bool = True,
    include_bot_metrics: bool = True,
    include_da_metrics: bool = False,
    include_block_variables: bool = True,
    include_transaction_details: bool = False,
    bot_addresses: Optional[List[str]] = None,
    max_points: Optional[int] = 1000
) -> pd.DataFrame:
    """
    Get a comprehensive DataFrame with all block and transaction metrics.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        include_spam_metrics: Whether to include spam-related metrics
        include_bot_metrics: Whether to include bot-related metrics
        include_da_metrics: Whether to include data availability metrics
        include_block_variables: Whether to include block variables (gas limit, base fee)
        include_transaction_details: Whether to include detailed transaction data
        bot_addresses: Optional list of bot addresses to filter by
        max_points: Maximum number of points to include (for downsampling)
        
    Returns:
        DataFrame with all requested metrics
    """
    # Get comprehensive data
    data = get_comprehensive_data(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=include_spam_metrics,
        include_bot_metrics=include_bot_metrics,
        include_da_metrics=include_da_metrics,
        include_block_variables=include_block_variables,
        include_transaction_details=include_transaction_details,
        bot_addresses=bot_addresses
    )
    
    # Convert to DataFrame
    df = convert_comprehensive_data_to_dataframe(data)
    
    if max_points is not None and len(df) > max_points:
        # Downsample if needed
        if len(df) > max_points:
            # If we have transaction details, we need to preserve them during downsampling
            if include_transaction_details:
                preserve_columns = ['tx_details']
                return downsample_dataframe(df, max_points, preserve_columns)
            else:
                sample_step = len(df) // max_points
                df = df.iloc[::sample_step].reset_index(drop=True)
    
    return df

def process_block_chunk(start_block, end_block, include_spam_metrics, include_bot_metrics, 
                        include_da_metrics, include_block_variables, include_transaction_details=False,
                        bot_addresses=None):
    """Process a single chunk of blocks and return the DataFrame for that chunk."""
    # Get a connection for this worker
    conn = get_read_connection()
    try:
        # Get comprehensive data for this chunk (reusing existing code)
        chunk_data = get_comprehensive_data(
            start_block=start_block,
            end_block=end_block,
            include_spam_metrics=include_spam_metrics,
            include_bot_metrics=include_bot_metrics,
            include_da_metrics=include_da_metrics,
            include_block_variables=include_block_variables,
            include_transaction_details=include_transaction_details,
            bot_addresses=bot_addresses,
            conn=conn
        )
        
        # Convert to DataFrame (similar to the existing function)
        chunk_df = convert_comprehensive_data_to_dataframe(chunk_data)
        return chunk_df
    finally:
        release_connection(conn)

def get_comprehensive_dataframe(
        start_block=None, end_block=None,
        include_spam_metrics=True, include_bot_metrics=True,
        include_da_metrics=False, include_block_variables=True,
        include_transaction_details=False, bot_addresses=None,
        max_points=1000, num_workers=10, show_progress=True, chunk_size=100):
    """
    Get a comprehensive DataFrame with all metrics using parallel processing.
    
    This is a parallel version of get_comprehensive_dataframe that processes blocks
    in chunks across multiple threads for faster loading of large block ranges.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        include_spam_metrics: Whether to include spam-related metrics
        include_bot_metrics: Whether to include bot-related metrics
        include_da_metrics: Whether to include data availability metrics
        include_block_variables: Whether to include block variables (gas limit, base fee)
        include_transaction_details: Whether to include detailed transaction data
        bot_addresses: Optional list of bot addresses to filter by
        max_points: Maximum number of points to include in the final DataFrame
        num_workers: Number of parallel workers to use
        show_progress: Whether to show a progress bar during loading
        chunk_size: Size of block chunks to process in parallel (auto-calculated if None)
        
    Returns:
        DataFrame containing block data with requested metrics
    """
    # Get database connection for initial queries
    conn = get_read_connection()
    try:
        if start_block is None:
            # Query for first block with data
            cursor = conn.cursor()
            cursor.execute("SELECT MIN(block_number) FROM tx_analysis")
            result = cursor.fetchone()
            start_block = result[0] if result and result[0] is not None else 0
            cursor.close()
        
        if end_block is None:
            # Query for last block with data
            cursor = conn.cursor()
            cursor.execute("SELECT MAX(block_number) FROM tx_analysis")
            result = cursor.fetchone()
            end_block = result[0] if result and result[0] is not None else 0
            cursor.close()
        
        if start_block > end_block:
            logger.warning(f"Invalid block range: start ({start_block}) > end ({end_block})")
            return pd.DataFrame()
            
        # Calculate optimal chunk size if not provided
        total_blocks = end_block - start_block + 1
        if chunk_size is None:
            # Aim for at least num_workers*2 chunks but not too small
            chunk_size = max(100, min(5000, total_blocks // (num_workers * 2))) 
        
        # Create chunks
        chunks = []
        current_start = start_block
        while current_start <= end_block:
            current_end = min(current_start + chunk_size - 1, end_block)
            chunks.append((current_start, current_end))
            current_start = current_end + 1
            
        # Process chunks in parallel
        import concurrent.futures
        chunk_dfs = []
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as executor:
            # Create futures
            futures = [
                executor.submit(
                    process_block_chunk,
                    chunk_start, chunk_end,
                    include_spam_metrics, include_bot_metrics,
                    include_da_metrics, include_block_variables,
                    include_transaction_details, bot_addresses
                )
                for chunk_start, chunk_end in chunks
            ]
            
            # Process results with progress bar if requested
            if show_progress:
                # Show progress as futures complete
                for future in tqdm(
                    concurrent.futures.as_completed(futures),
                    total=len(futures),
                    desc="Loading block data",
                    unit="chunk"
                ):
                    try:
                        chunk_df = future.result()
                        if not chunk_df.empty:
                            chunk_dfs.append(chunk_df)
                    except Exception as e:
                        logger.error(f"Error processing chunk: {e}")
            else:
                # Without progress bar
                for future in concurrent.futures.as_completed(futures):
                    try:
                        chunk_df = future.result()
                        if not chunk_df.empty:
                            chunk_dfs.append(chunk_df)
                    except Exception as e:
                        logger.error(f"Error processing chunk: {e}")
        
        # Combine results
        if not chunk_dfs:
            logger.warning("No data found for specified block range.")
            return pd.DataFrame()
            
        combined_df = pd.concat(chunk_dfs, ignore_index=True)
        
        # Sort by block number
        if 'block_number' in combined_df.columns:
            combined_df = combined_df.sort_values('block_number').reset_index(drop=True)
            
        # Apply downsampling if needed
        if max_points and len(combined_df) > max_points:
            preserve_columns = []
            if include_bot_metrics:
                preserve_columns.extend(['bot_tx_count', 'bot_gas'])
            combined_df = downsample_dataframe(combined_df, max_points, preserve_columns)
            
        return combined_df
        
    finally:
        release_connection(conn) 
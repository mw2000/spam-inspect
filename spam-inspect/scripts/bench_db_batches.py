#!/usr/bin/env python3
import time
import multiprocessing
from multiprocessing import Pool
from tqdm import tqdm
from typing import List, Tuple
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import logging
import psutil
import os
from collections import deque
from datetime import datetime

import sys

# Add the parent directory to sys.path to allow imports from the root package
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import load_config, get_rpc_urls
from utils.data_handler import (
    init_db,
    fetch_block_data,  # We'll use this instead of fetch_and_store
    store_block_data,   # We'll need to separate this from fetch
    compress_data        # Import the compression function
)
from utils.rpc import get_block_receipts, get_block_traces, get_block_with_txs
from utils.types import Block, Receipt, Trace

# Set up logging at the top of the file
logging.basicConfig(
    filename='bench_data_debug.log',  # New log file to avoid mixing with HTTP logs
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

from web3 import Web3
from requests import Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import json

def create_session():
    """Create a session with connection pooling and retries"""
    session = Session()
    retry = Retry(
        total=3,
        backoff_factor=0.1,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["POST"]  # Allow retries on POST requests
    )
    adapter = HTTPAdapter(
        pool_connections=10,  # Number of connection pools to cache
        pool_maxsize=100,    # Maximum number of connections to save in the pool
        max_retries=retry,
        pool_block=False     # Don't block when pool is full
    )
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    return session

def make_rpc_call(session: Session, url: str, method: str, params: list):
    """Make an RPC call using the provided session"""
    headers = {'Content-Type': 'application/json'}
    payload = {
        'jsonrpc': '2.0',
        'method': method,
        'params': params,
        'id': 1
    }
    
    response = session.post(url, json=payload, headers=headers)
    response.raise_for_status()
    return response.json()

def fetch_block_data(block_num: int, rpc_url: str, session: Session = None) -> Tuple[List[Trace], List[Receipt], Block]:
    """Fetch block data using a persistent session"""
    if session is None:
        session = create_session()
    
    # Fetch block with transactions
    block_response = make_rpc_call(
        session, 
        rpc_url, 
        'eth_getBlockByNumber', 
        [hex(block_num), True]
    )
    result = block_response.get("result", [])
    block = Block(**result)

    receipt_response = make_rpc_call(
        session,
        rpc_url,
        'eth_getBlockReceipts',
        [hex(block_num)]
    )
    result = receipt_response.get("result", [])
    receipts = [Receipt(**receipt) for receipt in result]
    
    # Fetch traces via debug_traceBlockByNumber with callTracer
    from utils.rpc import _flatten_debug_call_trace
    traces_response = make_rpc_call(
        session,
        rpc_url,
        'debug_traceBlockByNumber',
        [hex(block_num), {"tracer": "callTracer"}]
    )
    raw_result = traces_response.get("result", [])
    all_trace_dicts = []
    for tx_pos, tx_trace in enumerate(raw_result):
        tx_hash = tx_trace.get("txHash", "")
        call_tree = tx_trace.get("result", {})
        all_trace_dicts.extend(
            _flatten_debug_call_trace(call_tree, tx_hash, block_num, tx_pos)
        )
    traces = [Trace(**t) for t in all_trace_dicts]
    
    return traces, receipts, block

def fetch_and_prepare_block(args):
    """Fetch block data and prepare it for storage in the worker process"""
    block_num, rpc_url = args
    
    try:
        timing = {}
        
        # Time RPC fetches using direct RPC calls
        fetch_start = time.time()
        block_txs = get_block_with_txs(block_num, rpc_url)
        receipts = get_block_receipts(block_num, rpc_url)
        traces = get_block_traces(block_num, rpc_url)
        timing['fetch'] = time.time() - fetch_start
        
        # Time serialization
        serialize_start = time.time()
        traces_json = json.dumps([t.model_dump(mode='json', by_alias=True) for t in traces], ensure_ascii=False)
        receipts_json = json.dumps([r.model_dump(mode='json', by_alias=True) for r in receipts], ensure_ascii=False)
        block_json = block_txs.model_dump_json(by_alias=True)
        timing['serialize'] = time.time() - serialize_start
        
        # Time compression
        compress_start = time.time()
        compressed_traces = compress_data(traces_json)
        compressed_receipts = compress_data(receipts_json)
        compressed_block = compress_data(block_json)
        timing['compress'] = time.time() - compress_start
        
        # Record sizes
        sizes = {
            'traces': (len(traces_json), len(compressed_traces)),
            'receipts': (len(receipts_json), len(compressed_receipts)),
            'block': (len(block_json), len(compressed_block))
        }
        
        return block_num, (compressed_traces, compressed_receipts, compressed_block), timing, sizes, "success"
    except Exception as e:
        logging.error(f"Error fetching block {block_num}: {str(e)}")
        return block_num, None, None, None, str(e)

def store_batch_true(blocks_data: List[Tuple[int, tuple]], conn: sqlite3.Connection) -> float:
    """Store multiple blocks in a single transaction - data already compressed"""
    try:
        batch_start = time.time()
        conn.execute("BEGIN TRANSACTION")
        
        # Prepare all statements first
        stmt = "INSERT OR REPLACE INTO block_data (block_number, traces, receipts, block_txs) VALUES (?, ?, ?, ?)"
        conn.executemany(stmt, [(num, *data) for num, data in blocks_data])
        
        conn.commit()
        batch_time = time.time() - batch_start
        
        return batch_time
    except Exception as e:
        print(f"Batch storage failed: {str(e)}")
        conn.rollback()
        raise e

class SystemMonitor:
    def __init__(self, sample_interval=1.0):
        self.process = psutil.Process(os.getpid())
        self.samples = deque(maxlen=3600)  # Store up to 1 hour of samples
        self.sample_interval = sample_interval
        
    def take_sample(self):
        try:
            # Get CPU info
            cpu_percent = psutil.cpu_percent(percpu=True)
            
            # Get memory info
            mem = psutil.virtual_memory()
            
            # Get network info - handle None case
            try:
                net_io = psutil.net_io_counters()
            except Exception as e:
                logging.warning(f"Could not get network stats: {e}")
                net_io = None
            
            # Get disk info - handle None case
            try:
                disk_io = psutil.disk_io_counters()
            except Exception as e:
                logging.warning(f"Could not get disk stats: {e}")
                disk_io = None
            
            # Get process info - handle missing attributes
            try:
                process_info = {
                    'cpu_percent': self.process.cpu_percent(),
                    'memory_percent': self.process.memory_percent(),
                    'num_threads': self.process.num_threads(),
                }
                # Only add these if available
                if hasattr(self.process, 'num_fds'):
                    process_info['num_fds'] = self.process.num_fds()
                if hasattr(self.process, 'io_counters'):
                    process_info['io_counters'] = self.process.io_counters()
            except Exception as e:
                logging.warning(f"Could not get some process stats: {e}")
                process_info = {}
            
            sample = {
                'timestamp': datetime.now(),
                'system': {
                    'cpu_per_core': cpu_percent,
                    'cpu_avg': sum(cpu_percent) / len(cpu_percent),
                    'memory': {
                        'total': mem.total,
                        'available': mem.available,
                        'percent': mem.percent,
                    },
                }
            }
            
            # Add network info if available
            if net_io:
                sample['system']['network'] = {
                    'bytes_sent': net_io.bytes_sent,
                    'bytes_recv': net_io.bytes_recv,
                }
            
            # Add disk info if available
            if disk_io:
                sample['system']['disk'] = {
                    'read_bytes': disk_io.read_bytes,
                    'write_bytes': disk_io.write_bytes,
                }
            
            # Add process info if available
            if process_info:
                sample['process'] = process_info
            
            self.samples.append(sample)
            return sample
            
        except Exception as e:
            logging.error(f"Error taking system sample: {e}", exc_info=True)
            return None

def benchmark_backfill_true_batch(start_block: int, end_block: int, batch_size: int = 20):
    config = load_config()
    rpc_urls = get_rpc_urls(config)
    
    # More aggressive process allocation
    cpu_count = multiprocessing.cpu_count()
    processes_per_rpc = max(3, cpu_count // len(rpc_urls))  # Increased to 3 minimum
    max_processes = min(len(rpc_urls) * processes_per_rpc, 45)  # Increased cap
    
    # Keep batch size moderate
    if batch_size == 20:
        batch_size = 50
    
    print(f"Using {max_processes} processes across {len(rpc_urls)} RPCs")
    print(f"Processes per RPC: {processes_per_rpc}")
    print(f"Batch size: {batch_size} blocks")
    
    # Group blocks by RPC for better locality
    blocks = []
    chunk_size = (end_block - start_block + 1) // len(rpc_urls)
    for i, rpc_url in enumerate(rpc_urls):
        start = start_block + (i * chunk_size)
        end = start + chunk_size if i < len(rpc_urls) - 1 else end_block + 1
        blocks.extend((block_num, rpc_url) for block_num in range(start, end))
    
    # Initialize system monitor
    monitor = SystemMonitor()
    last_sample_time = time.time()
    
    # Tracking metrics
    metrics = {
        'total_fetch_time': 0.0,
        'total_serialize_time': 0.0,
        'total_compress_time': 0.0,
        'total_db_time': 0.0,
        'max_batch_time': 0.0,
        'batch_count': 0,
        'total_raw_size': 0,
        'total_compressed_size': 0,
        'blocks_by_size': [],
        'system_samples': []
    }
    
    progress_bar = tqdm(total=end_block - start_block + 1, desc="Processing", unit="blocks")
    processed_blocks = 0
    start_time = time.time()
    
    conn = init_db()
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA cache_size = -2000000")
    
    current_batch = []
    batch_start_time = time.time()
    
    try:
        with Pool(max_processes) as pool:
            for block_num, block_data, timing, sizes, status in pool.imap_unordered(fetch_and_prepare_block, blocks):
                # Take system measurements every second
                current_time = time.time()
                if current_time - last_sample_time >= 1.0:
                    sample = monitor.take_sample()
                    if sample:
                        metrics['system_samples'].append(sample)
                    last_sample_time = current_time
                
                if status == "success" and block_data:
                    current_batch.append((block_num, block_data))
                    
                    # Update metrics
                    if timing:
                        metrics['total_fetch_time'] += timing['fetch']
                        metrics['total_serialize_time'] += timing['serialize']
                        metrics['total_compress_time'] += timing['compress']
                    
                    if sizes:
                        raw_size = sum(s[0] for s in sizes.values())
                        compressed_size = sum(s[1] for s in sizes.values())
                        metrics['total_raw_size'] += raw_size
                        metrics['total_compressed_size'] += compressed_size
                        metrics['blocks_by_size'].append((block_num, raw_size, compressed_size))
                    
                    if len(current_batch) >= batch_size:
                        batch_time = store_batch_true(current_batch, conn)
                        metrics['total_db_time'] += batch_time
                        metrics['max_batch_time'] = max(metrics['max_batch_time'], batch_time)
                        metrics['batch_count'] += 1
                        current_batch = []
                        
                        # Log batch timing
                        batch_total_time = time.time() - batch_start_time
                        logging.debug(f"Batch processing time: {batch_total_time:.3f}s (DB: {batch_time:.3f}s)")
                        batch_start_time = time.time()
                    
                    processed_blocks += 1
                    progress_bar.update(1)
                    
                    blocks_per_second = processed_blocks / (time.time() - start_time)
                    progress_bar.set_description(f"{processed_blocks} blocks | {blocks_per_second:.2f} blocks/sec")
                else:
                    logging.error(f"Failed to fetch block {block_num}: {status}")
        
        if current_batch:
            batch_time = store_batch_true(current_batch, conn)
            metrics['total_db_time'] += batch_time
            metrics['batch_count'] += 1
    
    finally:
        conn.close()
        progress_bar.close()
        
        total_time = time.time() - start_time
        
        # Print system metrics summary BEFORE the benchmark results
        if metrics['system_samples']:
            print("\nSystem Resource Usage:")
            
            # CPU Usage
            cpu_usage = [s['system']['cpu_avg'] for s in metrics['system_samples']]
            print(f"CPU Usage:")
            print(f"  Average: {sum(cpu_usage)/len(cpu_usage):.1f}%")
            print(f"  Peak: {max(cpu_usage):.1f}%")
            
            # Memory Usage
            mem_usage = [s['system']['memory']['percent'] for s in metrics['system_samples']]
            print(f"Memory Usage:")
            print(f"  Average: {sum(mem_usage)/len(mem_usage):.1f}%")
            print(f"  Peak: {max(mem_usage):.1f}%")
            
            # Network I/O
            net_samples = [s['system']['network'] for s in metrics['system_samples']]
            total_received = max(s['bytes_recv'] for s in net_samples) - min(s['bytes_recv'] for s in net_samples)
            total_sent = max(s['bytes_sent'] for s in net_samples) - min(s['bytes_sent'] for s in net_samples)
            duration = (metrics['system_samples'][-1]['timestamp'] - metrics['system_samples'][0]['timestamp']).total_seconds()
            
            print(f"\nNetwork I/O:")
            print(f"  Received: {total_received/1024/1024:.1f}MB ({total_received/duration/1024/1024:.1f}MB/s)")
            print(f"  Sent: {total_sent/1024/1024:.1f}MB ({total_sent/duration/1024/1024:.1f}MB/s)")
            
            # Disk I/O
            disk_samples = [s['system']['disk'] for s in metrics['system_samples']]
            total_read = max(s['read_bytes'] for s in disk_samples) - min(s['read_bytes'] for s in disk_samples)
            total_written = max(s['write_bytes'] for s in disk_samples) - min(s['write_bytes'] for s in disk_samples)
            
            print(f"\nDisk I/O:")
            print(f"  Read: {total_read/1024/1024:.1f}MB ({total_read/duration/1024/1024:.1f}MB/s)")
            print(f"  Written: {total_written/1024/1024:.1f}MB ({total_written/duration/1024/1024:.1f}MB/s)")
            
            # Process specific
            process_cpu = [s['process']['cpu_percent'] for s in metrics['system_samples']]
            process_mem = [s['process']['memory_percent'] for s in metrics['system_samples']]
            
            print(f"\nProcess Stats:")
            print(f"  CPU Usage: {sum(process_cpu)/len(process_cpu):.1f}% (Peak: {max(process_cpu):.1f}%)")
            print(f"  Memory Usage: {sum(process_mem)/len(process_mem):.1f}% (Peak: {max(process_mem):.1f}%)")
        
        # Print detailed metrics
        print("\nDetailed Performance Metrics:")
        print(f"Total time: {total_time:.2f}s")
        print(f"Average speed: {processed_blocks/total_time:.2f} blocks/sec")
        print("\nTime Breakdown:")
        print(f"Fetch time: {metrics['total_fetch_time']:.2f}s ({metrics['total_fetch_time']/total_time*100:.1f}%)")
        print(f"Serialize time: {metrics['total_serialize_time']:.2f}s ({metrics['total_serialize_time']/total_time*100:.1f}%)")
        print(f"Compress time: {metrics['total_compress_time']:.2f}s ({metrics['total_compress_time']/total_time*100:.1f}%)")
        print(f"DB time: {metrics['total_db_time']:.2f}s ({metrics['total_db_time']/total_time*100:.1f}%)")
        print(f"\nBatch Statistics:")
        print(f"Number of batches: {metrics['batch_count']}")
        
        # Add checks for zero division
        if metrics['batch_count'] > 0:
            print(f"Average batch time: {metrics['total_db_time']/metrics['batch_count']:.3f}s")
            print(f"Max batch time: {metrics['max_batch_time']:.3f}s")
        else:
            print("No batches completed")
        
        print(f"\nData Size Statistics:")
        print(f"Total raw size: {metrics['total_raw_size']/1024/1024:.1f}MB")
        print(f"Total compressed size: {metrics['total_compressed_size']/1024/1024:.1f}MB")
        if metrics['total_raw_size'] > 0:
            print(f"Compression ratio: {metrics['total_compressed_size']/metrics['total_raw_size']*100:.1f}%")
        else:
            print("No data processed")
        
    return processed_blocks, total_time

def delete_blocks(start_block: int, end_block: int) -> None:
    """Delete blocks within the specified range from the database."""
    conn = init_db()
    try:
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
        print(f"\nDeleted {count} blocks between {start_block} and {end_block}")
        
    except Exception as e:
        print(f"Error deleting blocks: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Benchmark block backfilling")
    parser.add_argument("start_block", type=int, help="Start block number")
    parser.add_argument("end_block", type=int, help="End block number")
    parser.add_argument("--batch-size", type=int, default=20, help="Number of blocks to fetch in parallel")
    parser.add_argument("--true-batch", action="store_true", help="Use true batch commits")
    parser.add_argument("--keep-blocks", action="store_true", help="Don't delete blocks after benchmarking")
    args = parser.parse_args()
    
    print("\nRunning benchmark with the following parameters:")
    print(f"Start block: {args.start_block}")
    print(f"End block: {args.end_block}")
    print(f"Batch size: {args.batch_size}")
    print(f"Using: {'true batch commits' if args.true_batch else 'individual commits'}")
    print("\nStarting benchmark...\n")
    
    if args.true_batch:
        total_blocks, duration = benchmark_backfill_true_batch(args.start_block, args.end_block, args.batch_size)
   
    print(f"\nBenchmark Results:")
    print(f"Total blocks processed: {total_blocks}")
    print(f"Total time: {duration:.2f} seconds")
    print(f"Average speed: {total_blocks/duration:.2f} blocks/sec")
    
    if not args.keep_blocks:
        delete_blocks(args.start_block, args.end_block)
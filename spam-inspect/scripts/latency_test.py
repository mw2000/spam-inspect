import time
from typing import List, Tuple
import statistics
import sys

# Add the parent directory to sys.path to allow imports from the root package
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.config import load_config
from utils.rpc import get_block_traces, get_block_receipts, get_block_with_txs

def measure_latency(func, block_number: int, rpc_url: str, iterations: int = 10) -> List[float]:
    """Measure latency of a single RPC function over multiple iterations."""
    latencies = []
    for _ in range(iterations):
        start = time.time()
        try:
            func(block_number, rpc_url)
            end = time.time()
            latencies.append(end - start)
        except Exception as e:
            print(f"Error in {func.__name__}: {e}")
    return latencies

def analyze_latencies(latencies: List[float]) -> Tuple[float, float, float, float]:
    """Calculate statistics for a list of latencies."""
    if not latencies:
        return 0, 0, 0, 0
    return (
        min(latencies),
        max(latencies),
        statistics.mean(latencies),
        statistics.stdev(latencies) if len(latencies) > 1 else 0
    )

def test_rpc_latencies(block_number: int, rpc_url: str, iterations: int = 10):
    """Test and compare latencies of different RPC calls."""
    functions = [
        get_block_traces,
        get_block_receipts,
        get_block_with_txs
    ]
    
    print(f"\nTesting RPC latencies for block {block_number}")
    print(f"Iterations per function: {iterations}")
    print("-" * 80)
    
    for func in functions:
        print(f"\nTesting {func.__name__}:")
        latencies = measure_latency(func, block_number, rpc_url, iterations)
        min_lat, max_lat, avg_lat, std_lat = analyze_latencies(latencies)
        
        print(f"  Min latency:     {min_lat:.3f}s")
        print(f"  Max latency:     {max_lat:.3f}s")
        print(f"  Average latency: {avg_lat:.3f}s")
        print(f"  Std deviation:   {std_lat:.3f}s")
        print(f"  Success rate:    {len(latencies)}/{iterations}")

if __name__ == "__main__":
    # Example usage
    config = load_config()
    BLOCK_NUMBER = 26160485  # Example block number
    RPC_URL = config['chainstack1']  # Replace with your RPC URL
    ITERATIONS = 5
    
    test_rpc_latencies(BLOCK_NUMBER, RPC_URL, ITERATIONS)
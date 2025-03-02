from typing import List, Tuple, Dict
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger

logger = setup_logger('block_ranges')

def get_block_ranges() -> Dict[str, List[Tuple[int, int]]]:
    """
    Find continuous block ranges in the database for both block_data and tx_analysis.
    Returns a dictionary with keys 'block_data' and 'tx_analysis', each containing
    a list of tuples with (start_block, end_block) for each range.
    """
    conn = get_read_connection()
    try:
        cursor = conn.cursor()
        
        # Get all block numbers from block_data ordered
        cursor.execute("SELECT block_number FROM block_data ORDER BY block_number")
        block_data_blocks = [row[0] for row in cursor.fetchall()]
        
        # Get all block numbers from tx_analysis ordered
        cursor.execute("SELECT DISTINCT block_number FROM tx_analysis ORDER BY block_number")
        tx_analysis_blocks = [row[0] for row in cursor.fetchall()]
        
        result = {
            'block_data': _calculate_ranges(block_data_blocks),
            'tx_analysis': _calculate_ranges(tx_analysis_blocks)
        }
        
        return result
    finally:
        release_connection(conn)

def _calculate_ranges(blocks: List[int]) -> List[Tuple[int, int]]:
    """Helper function to calculate continuous ranges from a list of block numbers."""
    if not blocks:
        return []
    
    ranges = []
    range_start = blocks[0]
    prev_block = blocks[0]
    
    for block in blocks[1:]:
        if block != prev_block + 1:
            # Gap found, end the current range
            ranges.append((range_start, prev_block))
            range_start = block
        prev_block = block
    
    # Add the last range
    ranges.append((range_start, prev_block))
    
    return ranges

def print_block_ranges():
    """Print available block ranges in a formatted way."""    
    ranges = get_block_ranges()
    
    if not ranges['block_data'] and not ranges['tx_analysis']:
        print("No blocks found in the database.")
        return
    
    # Combine all ranges for a comprehensive view
    all_ranges = _merge_ranges(ranges['block_data'], ranges['tx_analysis'])
    
    print("\nBlock Data Availability:")
    print("-" * 80)
    print(f"{'Range #':<8} {'Start':<12} {'End':<12} {'# Blocks':<12} {'Block Data':<12} {'TX Analysis':<12}")
    print("-" * 80)
    
    for i, (start, end, has_block_data, has_tx_analysis) in enumerate(all_ranges, 1):
        block_count = end - start + 1
        block_data_status = "✓" if has_block_data else "✗"
        tx_analysis_status = "✓" if has_tx_analysis else "✗"
        
        print(f"{i:<8} {start:<12} {end:<12} {block_count:<12,} {block_data_status:<12} {tx_analysis_status:<12}")
    
    # Print total statistics
    total_blocks = sum(end - start + 1 for start, end, _, _ in all_ranges)
    total_block_data = sum(end - start + 1 for start, end, has_data, _ in all_ranges if has_data)
    total_tx_analysis = sum(end - start + 1 for start, end, _, has_analysis in all_ranges if has_analysis)
    
    print("-" * 80)
    print(f"Total Ranges: {len(all_ranges)}")
    print(f"Total Blocks: {total_blocks:,}")
    print(f"Blocks with Block Data: {total_block_data:,} ({total_block_data/total_blocks*100:.1f}%)")
    print(f"Blocks with TX Analysis: {total_tx_analysis:,} ({total_tx_analysis/total_blocks*100:.1f}%)")
    
    # Print example usage
    print("\nExample Usage:")
    print("python run.py stats --start-block <start_block> --end-block <end_block>")

def _merge_ranges(block_data_ranges: List[Tuple[int, int]], tx_analysis_ranges: List[Tuple[int, int]]) -> List[Tuple[int, int, bool, bool]]:
    """
    Merge block_data and tx_analysis ranges into a comprehensive list of ranges.
    Each range in the result will indicate whether it has block_data and/or tx_analysis.
    
    Returns:
        List of tuples (start_block, end_block, has_block_data, has_tx_analysis)
    """
    # Create a set of all unique start and end points
    breakpoints = set()
    
    for start, end in block_data_ranges:
        breakpoints.add(start)
        breakpoints.add(end + 1)  # Add the point after the end
    
    for start, end in tx_analysis_ranges:
        breakpoints.add(start)
        breakpoints.add(end + 1)  # Add the point after the end
    
    # Sort the breakpoints
    sorted_breakpoints = sorted(breakpoints)
    
    # If there are no breakpoints, return empty list
    if not sorted_breakpoints:
        return []
    
    # Create ranges between consecutive breakpoints
    result = []
    for i in range(len(sorted_breakpoints) - 1):
        start = sorted_breakpoints[i]
        end = sorted_breakpoints[i + 1] - 1  # Adjust to inclusive end
        
        # Check if this range has block_data
        has_block_data = any(_range_overlaps(start, end, bd_start, bd_end) 
                            for bd_start, bd_end in block_data_ranges)
        
        # Check if this range has tx_analysis
        has_tx_analysis = any(_range_overlaps(start, end, ta_start, ta_end) 
                             for ta_start, ta_end in tx_analysis_ranges)
        
        # Only add the range if it has either block_data or tx_analysis
        if has_block_data or has_tx_analysis:
            result.append((start, end, has_block_data, has_tx_analysis))
    
    return result

def _range_overlaps(start1: int, end1: int, start2: int, end2: int) -> bool:
    """Check if two ranges overlap."""
    return max(start1, start2) <= min(end1, end2)

if __name__ == "__main__":
    print_block_ranges() 
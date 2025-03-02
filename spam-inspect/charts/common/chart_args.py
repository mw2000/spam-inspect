import os
import argparse
from typing import Dict, Any, Optional, Tuple

def setup_common_args(description: str) -> argparse.ArgumentParser:
    """
    Create an argument parser with common chart arguments.
    
    Args:
        description: Description of the specific chart script
        
    Returns:
        Configured ArgumentParser with common arguments
    """
    parser = argparse.ArgumentParser(description=description)
    
    # Block range arguments
    parser.add_argument('--start', type=int, help='Starting block number')
    parser.add_argument('--end', type=int, help='Ending block number')
    parser.add_argument('--block', type=int, help='Single block number to analyze (alternative to start/end)')
    
    # Output arguments
    parser.add_argument('--output', type=str, help='Output file path')
    
    # Processing arguments
    parser.add_argument('--window', type=int, default=50, 
                        help='Window size for moving averages (default: 50)')
    parser.add_argument('--workers', type=int, default=4, 
                        help='Maximum number of parallel workers (default: 4)')
    parser.add_argument('--max-points', type=int, default=1000, 
                        help='Maximum number of data points to plot (default: 1000)')
    parser.add_argument('--chunk-size', type=int, default=10000, 
                        help='Number of blocks to process in each chunk (default: 10000)')
    
    return parser

def parse_args(parser: argparse.ArgumentParser, default_filename: str) -> Dict[str, Any]:
    """
    Parse arguments and perform common validations and transformations.
    
    Args:
        parser: Configured ArgumentParser
        
    Returns:
        Dictionary of parsed and validated arguments
    """
    args = parser.parse_args()
    args_dict = vars(args)
    
    # Handle single block case
    if args.block is not None:
        if args.start is not None or args.end is not None:
            print("Warning: --block specified along with --start or --end. Using --block value for both.")
        args_dict['start'] = args.block
        args_dict['end'] = args.block

    if not args.output:
        args_dict['output'] = generate_output_path(args_dict, default_filename)
    
    # Create output directory if needed
    if args.output:
        output_dir = os.path.dirname(args.output)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)
    
    return args_dict

def get_block_range(args_dict: Dict[str, Any]) -> Tuple[Optional[int], Optional[int]]:
    """
    Extract the block range from parsed arguments.
    
    Args:
        args_dict: Dictionary of parsed arguments
        
    Returns:
        Tuple of (start_block, end_block)
    """
    return args_dict.get('start'), args_dict.get('end')

def generate_output_path(args_dict: Dict[str, Any], default_filename: str, 
                         output_dir: str = 'charts/output') -> str:
    """
    Generate an output path based on arguments or defaults.
    
    Args:
        args_dict: Dictionary of parsed arguments
        default_filename: Default filename to use if not specified
        output_dir: Default output directory
        
    Returns:
        Full output path
    """
    if args_dict.get('output'):
        return args_dict['output']
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    # Generate filename based on block range if available
    start_block = args_dict.get('start')
    end_block = args_dict.get('end')
    
    if start_block is not None and end_block is not None:
        # Extract base name without extension
        base_name = os.path.splitext(default_filename)[0]
        extension = os.path.splitext(default_filename)[1]
        return f"{output_dir}/{base_name}_{start_block}_{end_block}{extension}"
    
    return f"{output_dir}/{default_filename}" 
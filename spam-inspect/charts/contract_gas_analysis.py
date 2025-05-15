#!/usr/bin/env python3
import os
import pandas as pd
import numpy as np
from typing import Optional, List, Dict
from tabulate import tabulate

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Import from common modules
from common.chart_args import setup_common_args, parse_args
from common.data_loader import get_comprehensive_dataframe
from utils.logger import setup_logger

logger = setup_logger('contract_gas_analysis')

def analyze_contract_gas_usage(start_block: Optional[int] = None, 
                             end_block: Optional[int] = None,
                             min_transactions: int = 10,
                             output_dir: str = 'output',
                             output_filename: str = 'contract_gas_analysis.csv',
                             num_workers: int = 4,
                             chunk_size: int = 10000):
    """
    Analyze gas usage by smart contracts that are used by spam bots.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        min_transactions: Minimum number of transactions to include a contract
        output_dir: Directory to save output files
        output_filename: Name of the output CSV file
        num_workers: Number of parallel workers for data loading
        chunk_size: Size of block chunks for data loading
    """
    logger.info(f"Analyzing contract gas usage for blocks {start_block or 'start'} to {end_block or 'end'}")
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    # Load data using the comprehensive data loader
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=True,
        include_bot_metrics=True,
        include_da_metrics=False,
        include_block_variables=False,
        include_transaction_details=True,  # We need transaction details for contract analysis
        max_points=None,  # Don't downsample for this analysis
        num_workers=num_workers,
        chunk_size=chunk_size,
        show_progress=True
    )
    
    if df.empty:
        logger.warning("No transaction data found in the specified block range.")
        return
    
    # Extract transaction details
    all_txs = []
    for _, row in df.iterrows():
        tx_details = row.get('tx_details', [])
        for tx in tx_details:
            if tx.get('is_spam', False):  # Only include spam transactions
                all_txs.append({
                    'contract_address': tx.get('to_address'),
                    'gas_used': tx.get('gas_used'),
                    'from_address': tx.get('from_address')
                })
    
    # Convert to DataFrame
    txs_df = pd.DataFrame(all_txs)
    
    if txs_df.empty:
        logger.warning("No spam transactions found in the specified block range.")
        return
    
    # Group by contract address and calculate metrics
    contract_stats = txs_df.groupby('contract_address').agg({
        'gas_used': ['count', 'sum'],
        'from_address': 'nunique'
    }).reset_index()
    
    # Flatten column names
    contract_stats.columns = ['contract_address', 'transaction_count', 'total_gas_used', 'unique_bots']
    
    # Calculate average gas per transaction
    contract_stats['avg_gas_per_tx'] = contract_stats['total_gas_used'] / contract_stats['transaction_count']
    
    # Filter by minimum transactions
    contract_stats = contract_stats[contract_stats['transaction_count'] >= min_transactions]
    
    if contract_stats.empty:
        logger.warning(f"No contracts found with {min_transactions}+ transactions in the specified block range.")
        return
    
    # Sort by total gas used
    contract_stats = contract_stats.sort_values('total_gas_used', ascending=False)
    
    # Add Basescan link
    contract_stats['basescan_link'] = contract_stats['contract_address'].apply(
        lambda x: f'https://worldscan.org/address/{x}'
    )
    
    # Format numbers for display
    display_df = contract_stats.copy()
    display_df['total_gas_used'] = display_df['total_gas_used'].apply(lambda x: f"{x:,.0f}")
    display_df['avg_gas_per_tx'] = display_df['avg_gas_per_tx'].apply(lambda x: f"{x:,.2f}")
    display_df['transaction_count'] = display_df['transaction_count'].apply(lambda x: f"{x:,}")
    display_df['unique_bots'] = display_df['unique_bots'].apply(lambda x: f"{x:,}")
    
    # Save to CSV
    output_path = os.path.join(output_dir, output_filename)
    contract_stats.to_csv(output_path, index=False)
    logger.info(f"Saved contract analysis to {output_path}")
    
    # Print summary
    block_range_text = f" (Blocks {start_block:,} - {end_block:,})"
    print(f"\nTop Gas-Consuming Smart Contracts Used by Spam Bots{block_range_text}")
    print("=" * (50 + len(block_range_text)))
    
    # Print top 20 contracts
    print(tabulate(
        display_df.head(20),
        headers='keys',
        tablefmt='grid',
        showindex=False
    ))
    
    if len(contract_stats) > 20:
        print(f"\n... and {len(contract_stats) - 20} more contracts. See {output_path} for complete list.")
    
    # Print overall statistics
    total_contracts = len(contract_stats)
    total_transactions = contract_stats['transaction_count'].sum()
    total_gas = contract_stats['total_gas_used'].sum()
    avg_gas_per_tx = total_gas / total_transactions if total_transactions > 0 else 0
    
    print("\nOverall Statistics")
    print("=================")
    print(f"Total Unique Contracts: {total_contracts:,}")
    print(f"Total Bot Transactions: {total_transactions:,}")
    print(f"Total Gas Used: {total_gas:,.0f}")
    print(f"Average Gas per Transaction: {avg_gas_per_tx:,.2f}")

def main():
    """Main function to run the contract gas analysis."""
    # Set up argument parser
    parser = setup_common_args('Analyze gas usage by smart contracts used by spam bots.')
    
    # Add specific arguments
    parser.add_argument('--min-transactions', type=int, default=10,
                       help='Minimum number of transactions to include a contract (default: 10)')
    parser.add_argument('--output-dir', type=str, default='output',
                       help='Directory to save output files (default: output)')
    parser.add_argument('--output-filename', type=str, default='contract_gas_analysis.csv',
                       help='Name of the output CSV file (default: contract_gas_analysis.csv)')
    
    # Parse arguments
    args_dict = parse_args(parser, 'contract_gas_analysis.png')
    
    # Run analysis
    analyze_contract_gas_usage(
        start_block=args_dict.get('start'),
        end_block=args_dict.get('end'),
        min_transactions=args_dict.get('min_transactions', 10),
        output_dir=args_dict.get('output_dir', 'output'),
        output_filename=args_dict.get('output_filename', 'contract_gas_analysis.csv'),
        num_workers=args_dict.get('workers', 4),
        chunk_size=args_dict.get('chunk_size', 10000)
    )

if __name__ == "__main__":
    main() 
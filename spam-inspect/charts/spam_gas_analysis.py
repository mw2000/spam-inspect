#!/usr/bin/env python3
import pandas as pd
import os
import matplotlib.pyplot as plt
import numpy as np
from typing import Dict, Optional, Tuple
from tabulate import tabulate

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Import from common modules
from common.chart_args import setup_common_args, parse_args
from common.data_loader import get_comprehensive_dataframe
from common.chart_utils import (
    COLORS, create_figure, add_block_range_info, save_figure,
    add_axes_annotation
)

from utils.logger import setup_logger

logger = setup_logger('spam_gas_analysis')

def analyze_spam_gas_metrics(start_block: Optional[int] = None, 
                            end_block: Optional[int] = None, 
                            output_path: str = 'reports/spam_gas_analysis.png',
                            max_points: int = 1000):
    """
    Analyze gas usage and priority fees for spam vs. non-spam transactions.
    
    Args:
        start_block: Optional starting block number for the analysis
        end_block: Optional ending block number for the analysis
        output_path: Path to save the output visualization
        max_points: Maximum number of data points to include
    """
    # Load data using the comprehensive data loader
    logger.info(f"Analyzing blocks from {start_block or 'start'} to {end_block or 'end'}...")
    logger.info(f"Output will be saved to: {output_path}")
    
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=True,
        include_bot_metrics=False,
        include_da_metrics=False,
        include_block_variables=False,
        max_points=max_points
    )
    
    if df.empty:
        logger.warning("No transaction data found in the specified block range.")
        return
    
    # Print column names for debugging
    print(f"Available columns: {df.columns.tolist()}")
    
    # Calculate spam vs non-spam metrics
    spam_metrics = calculate_spam_metrics(df)
    
    # Create visualizations
    create_spam_gas_charts(spam_metrics, start_block, end_block, output_path)
    
    # Print summary statistics in a table
    print_summary_table(spam_metrics, start_block, end_block)

def calculate_spam_metrics(df: pd.DataFrame) -> Dict:
    """
    Calculate metrics comparing spam and non-spam transactions.
    
    Args:
        df: DataFrame containing block-level statistics
        
    Returns:
        Dictionary with calculated metrics
    """
    logger.info("Calculating spam vs non-spam metrics...")
    
    # Sum up the values across all blocks
    total_gas = df['total_gas'].sum()
    spam_gas = df['spam_gas'].sum()
    non_spam_gas = total_gas - spam_gas
    
    total_txs = df['total_txs'].sum()
    spam_txs = df['spam_txs'].sum()
    non_spam_txs = total_txs - spam_txs
    
    # Calculate priority fees - using the correct column names with 's' at the end
    total_priority_fee = df['total_priority_fees'].sum()
    spam_priority_fee = df['spam_priority_fees'].sum()
    non_spam_priority_fee = total_priority_fee - spam_priority_fee
    
    # Calculate base fees
    total_base_fee = df['total_base_fees'].sum()
    spam_base_fee = df['spam_base_fees'].sum()
    non_spam_base_fee = total_base_fee - spam_base_fee
    
    # Calculate L1 (DA) fees
    total_l1_fee = df['total_l1_fees'].sum()
    spam_l1_fee = df['spam_l1_fees'].sum()
    non_spam_l1_fee = total_l1_fee - spam_l1_fee
    
    # Calculate total fees
    total_fees = df['total_fees'].sum()
    spam_fees = df['spam_fees'].sum()
    non_spam_fees = total_fees - spam_fees

    # Calculate average priority fee per gas
    spam_avg_priority_fee_per_gas = spam_priority_fee / spam_gas if spam_gas > 0 else 0
    non_spam_avg_priority_fee_per_gas = non_spam_priority_fee / non_spam_gas if non_spam_gas > 0 else 0
    overall_avg_priority_fee_per_gas = total_priority_fee / total_gas if total_gas > 0 else 0
    
    # Calculate average base fee per gas
    spam_avg_base_fee_per_gas = spam_base_fee / spam_gas if spam_gas > 0 else 0
    non_spam_avg_base_fee_per_gas = non_spam_base_fee / non_spam_gas if non_spam_gas > 0 else 0
    overall_avg_base_fee_per_gas = total_base_fee / total_gas if total_gas > 0 else 0
    
    # Calculate average L1 fee per gas
    spam_avg_l1_fee_per_gas = spam_l1_fee / spam_gas if spam_gas > 0 else 0
    non_spam_avg_l1_fee_per_gas = non_spam_l1_fee / non_spam_gas if non_spam_gas > 0 else 0
    overall_avg_l1_fee_per_gas = total_l1_fee / total_gas if total_gas > 0 else 0
    
    # Calculate average total fee per gas
    spam_avg_total_fee_per_gas = spam_fees / spam_gas if spam_gas > 0 else 0
    non_spam_avg_total_fee_per_gas = non_spam_fees / non_spam_gas if non_spam_gas > 0 else 0
    overall_avg_total_fee_per_gas = total_fees / total_gas if total_gas > 0 else 0

    # Calculate percentages
    spam_gas_pct = (spam_gas / total_gas * 100) if total_gas > 0 else 0
    non_spam_gas_pct = (non_spam_gas / total_gas * 100) if total_gas > 0 else 0
    
    spam_tx_pct = (spam_txs / total_txs * 100) if total_txs > 0 else 0
    non_spam_tx_pct = (non_spam_txs / total_txs * 100) if total_txs > 0 else 0
    
    # Calculate fee percentages of total fees
    spam_priority_fee_pct = (spam_priority_fee / total_fees * 100) if total_fees > 0 else 0
    non_spam_priority_fee_pct = (non_spam_priority_fee / total_fees * 100) if total_fees > 0 else 0
    
    spam_base_fee_pct = (spam_base_fee / total_fees * 100) if total_fees > 0 else 0
    non_spam_base_fee_pct = (non_spam_base_fee / total_fees * 100) if total_fees > 0 else 0
    
    spam_l1_fee_pct = (spam_l1_fee / total_fees * 100) if total_fees > 0 else 0
    non_spam_l1_fee_pct = (non_spam_l1_fee / total_fees * 100) if total_fees > 0 else 0
    
    spam_total_fee_pct = (spam_fees / total_fees * 100) if total_fees > 0 else 0
    non_spam_total_fee_pct = (non_spam_fees / total_fees * 100) if total_fees > 0 else 0

    # Calculate priority fee ratio
    priority_fee_ratio = (non_spam_avg_priority_fee_per_gas / spam_avg_priority_fee_per_gas) if spam_avg_priority_fee_per_gas > 0 else float('inf')
    
    # Calculate potential additional fees if spam paid the same as non-spam
    potential_spam_priority_fee = spam_gas * non_spam_avg_priority_fee_per_gas
    additional_fees = potential_spam_priority_fee - spam_priority_fee
    additional_fees_pct = (additional_fees / total_priority_fee * 100) if total_priority_fee > 0 else 0
    
    # Return all metrics in a dictionary
    metrics = {
        'total_gas': total_gas, 'spam_gas': spam_gas, 'non_spam_gas': non_spam_gas,
        'spam_gas_pct': spam_gas_pct, 'non_spam_gas_pct': non_spam_gas_pct,
        
        'total_txs': total_txs, 'spam_txs': spam_txs, 'non_spam_txs': non_spam_txs,
        'spam_tx_pct': spam_tx_pct, 'non_spam_tx_pct': non_spam_tx_pct,
        
        # Priority Fees
        'total_priority_fee': total_priority_fee, 'spam_priority_fee': spam_priority_fee, 'non_spam_priority_fee': non_spam_priority_fee,
        'spam_priority_fee_pct': spam_priority_fee_pct, 'non_spam_priority_fee_pct': non_spam_priority_fee_pct,
        'spam_avg_priority_fee_per_gas': spam_avg_priority_fee_per_gas, 'non_spam_avg_priority_fee_per_gas': non_spam_avg_priority_fee_per_gas,
        'overall_avg_priority_fee_per_gas': overall_avg_priority_fee_per_gas, 'priority_fee_ratio': priority_fee_ratio,
        
        # Base Fees
        'total_base_fee': total_base_fee, 'spam_base_fee': spam_base_fee, 'non_spam_base_fee': non_spam_base_fee,
        'spam_base_fee_pct': spam_base_fee_pct, 'non_spam_base_fee_pct': non_spam_base_fee_pct,
        'spam_avg_base_fee_per_gas': spam_avg_base_fee_per_gas, 'non_spam_avg_base_fee_per_gas': non_spam_avg_base_fee_per_gas,
        'overall_avg_base_fee_per_gas': overall_avg_base_fee_per_gas,
        
        # L1 Fees (DA Fees)
        'total_l1_fee': total_l1_fee, 'spam_l1_fee': spam_l1_fee, 'non_spam_l1_fee': non_spam_l1_fee,
        'spam_l1_fee_pct': spam_l1_fee_pct, 'non_spam_l1_fee_pct': non_spam_l1_fee_pct,
        'spam_avg_l1_fee_per_gas': spam_avg_l1_fee_per_gas, 'non_spam_avg_l1_fee_per_gas': non_spam_avg_l1_fee_per_gas,
        'overall_avg_l1_fee_per_gas': overall_avg_l1_fee_per_gas,
        
        # Total Fees
        'total_fees': total_fees, 'spam_fees': spam_fees, 'non_spam_fees': non_spam_fees,
        'spam_total_fee_pct': spam_total_fee_pct, 'non_spam_total_fee_pct': non_spam_total_fee_pct,
        'spam_avg_total_fee_per_gas': spam_avg_total_fee_per_gas, 'non_spam_avg_total_fee_per_gas': non_spam_avg_total_fee_per_gas,
        'overall_avg_total_fee_per_gas': overall_avg_total_fee_per_gas,
        
        # Potential additional fees
        'potential_spam_priority_fee': potential_spam_priority_fee,
        'additional_fees': additional_fees,
        'additional_fees_pct': additional_fees_pct
    }
    
    # Add ratio calculations for other fees
    metrics['base_fee_ratio'] = (metrics['non_spam_avg_base_fee_per_gas'] / metrics['spam_avg_base_fee_per_gas']) if metrics['spam_avg_base_fee_per_gas'] > 0 else float('inf')
    metrics['l1_fee_ratio'] = (metrics['non_spam_avg_l1_fee_per_gas'] / metrics['spam_avg_l1_fee_per_gas']) if metrics['spam_avg_l1_fee_per_gas'] > 0 else float('inf')
    metrics['total_fee_ratio'] = (metrics['non_spam_avg_total_fee_per_gas'] / metrics['spam_avg_total_fee_per_gas']) if metrics['spam_avg_total_fee_per_gas'] > 0 else float('inf')
        
    return metrics

def create_spam_gas_charts(metrics: Dict, start_block: Optional[int], 
                          end_block: Optional[int], output_path: str):
    """
    Create visualizations comparing spam and non-spam gas usage and priority fees.
    
    Args:
        metrics: Dictionary containing the calculated metrics
        start_block: Starting block number
        end_block: Ending block number
        output_path: Path to save the output visualization
    """
    logger.info("Creating spam gas analysis charts...")
    
    # Create figure for gas usage comparison
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
    
    # Prepare data for charts
    categories = ['Spam', 'Non-Spam']
    gas_values = [metrics['spam_gas'], metrics['non_spam_gas']]
    tx_values = [metrics['spam_txs'], metrics['non_spam_txs']]
    gas_pcts = [metrics['spam_gas_pct'], metrics['non_spam_gas_pct']]
    tx_pcts = [metrics['spam_tx_pct'], metrics['non_spam_tx_pct']]
    
    # Colors for spam and non-spam
    colors = [COLORS.get('spam', '#FF5733'), COLORS.get('normal', '#33B5FF')]
    
    # Create gas usage pie chart
    ax1.pie(gas_values, labels=categories, autopct='%1.1f%%', colors=colors,
           wedgeprops={'edgecolor': 'w', 'linewidth': 1}, startangle=90)
    ax1.set_title('Gas Usage Distribution', fontsize=14, fontweight='bold')
    
    # Create transaction count pie chart
    ax2.pie(tx_values, labels=categories, autopct='%1.1f%%', colors=colors,
           wedgeprops={'edgecolor': 'w', 'linewidth': 1}, startangle=90)
    ax2.set_title('Transaction Count Distribution', fontsize=14, fontweight='bold')
    
    # Add overall title
    block_range_text = f"(Blocks {start_block:,} - {end_block:,})" if start_block and end_block else ""
    fig.suptitle(f'Spam vs. Non-Spam Analysis {block_range_text}', 
                fontsize=16, fontweight='bold', y=0.98)
    
    # Add priority fee information
    priority_fee_text = (
        f"Average Priority Fee per Gas:\n"
        f"Spam: {metrics['spam_avg_priority_fee_per_gas']:.9f} ETH\n"
        f"Non-Spam: {metrics['non_spam_avg_priority_fee_per_gas']:.9f} ETH\n"
        f"Ratio (Non-Spam/Spam): {metrics['priority_fee_ratio']:.2f}x\n\n"
        f"Potential Additional Fees: {metrics['additional_fees']:.6f} ETH (+{metrics['additional_fees_pct']:.1f}%)"
    )
    
    fig.text(0.5, 0.01, priority_fee_text, ha='center', va='bottom', 
            fontsize=10, bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="gray", alpha=0.9))
    
    # Add block range info
    if start_block and end_block:
        add_block_range_info(fig, start_block, end_block)
    
    # Add summary statistics
    summary_text = (
        f"Total Gas: {metrics['total_gas']:,}"
    )
    
    fig.text(0.5, 0.05, summary_text, ha='center', va='bottom', 
            fontsize=10, bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="gray", alpha=0.9))
    
    # Adjust layout
    plt.tight_layout()
    plt.subplots_adjust(bottom=0.15)
    
    # Save the figure
    save_figure(fig, output_path)
    logger.info(f"Saved chart to {output_path}")

def print_summary_table(metrics: Dict, start_block: Optional[int], end_block: Optional[int]):
    """
    Print a summary table of the spam vs non-spam statistics.
    
    Args:
        metrics: Dictionary containing the calculated metrics
        start_block: Starting block number
        end_block: Ending block number
    """
    block_range_text = f" (Blocks {start_block:,} - {end_block:,})" if start_block and end_block else ""
        
    print(f"\nSpam vs. Non-Spam Analysis{block_range_text}")
    print("=" * (30 + len(block_range_text)))
    
    # Create tables for different metric categories
    
    # Gas Usage Table
    gas_table = [
        ["Category", "Gas Used", "Percentage"],
        ["Spam", f"{metrics['spam_gas']:,}", f"{metrics['spam_gas_pct']:.2f}%"],
        ["Non-Spam", f"{metrics['non_spam_gas']:,}", f"{metrics['non_spam_gas_pct']:.2f}%"],
        ["Total", f"{metrics['total_gas']:,}", "100.00%"]
    ]
    
    # Transaction Count Table
    tx_table = [
        ["Category", "Transactions", "Percentage"],
        ["Spam", f"{metrics['spam_txs']:,}", f"{metrics['spam_tx_pct']:.2f}%"],
        ["Non-Spam", f"{metrics['non_spam_txs']:,}", f"{metrics['non_spam_tx_pct']:.2f}%"],
        ["Total", f"{metrics['total_txs']:,}", "100.00%"]
    ]
    
    # Priority Fee Table - Percentage relative to total priority fees
    priority_fee_table = [
        ["Category", "Priority Fee", "% of Total Priority Fees"],
        ["Spam", f"{metrics['spam_priority_fee']:.6f} ETH", 
         f"{(metrics['spam_priority_fee']/metrics['total_priority_fee']*100):.2f}%" if metrics['total_priority_fee'] > 0 else "0.00%"],
        ["Non-Spam", f"{metrics['non_spam_priority_fee']:.6f} ETH", 
         f"{(metrics['non_spam_priority_fee']/metrics['total_priority_fee']*100):.2f}%" if metrics['total_priority_fee'] > 0 else "0.00%"],
        ["Total", f"{metrics['total_priority_fee']:.6f} ETH", 
         "100.00%"]
    ]

    # Base Fee Table - Percentage relative to total base fees
    base_fee_table = [
        ["Category", "Base Fee", "% of Total Base Fees"],
        ["Spam", f"{metrics['spam_base_fee']:.6f} ETH", 
         f"{(metrics['spam_base_fee']/metrics['total_base_fee']*100):.2f}%" if metrics['total_base_fee'] > 0 else "0.00%"],
        ["Non-Spam", f"{metrics['non_spam_base_fee']:.6f} ETH", 
         f"{(metrics['non_spam_base_fee']/metrics['total_base_fee']*100):.2f}%" if metrics['total_base_fee'] > 0 else "0.00%"],
        ["Total", f"{metrics['total_base_fee']:.6f} ETH", 
         "100.00%"]
    ]

    # L1 (DA) Fee Table - Percentage relative to total L1 fees
    l1_fee_table = [
        ["Category", "L1 (DA) Fee", "% of Total L1 Fees"],
        ["Spam", f"{metrics['spam_l1_fee']:.6f} ETH", 
         f"{(metrics['spam_l1_fee']/metrics['total_l1_fee']*100):.2f}%" if metrics['total_l1_fee'] > 0 else "0.00%"],
        ["Non-Spam", f"{metrics['non_spam_l1_fee']:.6f} ETH", 
         f"{(metrics['non_spam_l1_fee']/metrics['total_l1_fee']*100):.2f}%" if metrics['total_l1_fee'] > 0 else "0.00%"],
        ["Total", f"{metrics['total_l1_fee']:.6f} ETH", 
         "100.00%"]
    ]

    # Total Fee Table - Percentage relative to total fees (remains the same)
    total_fee_table = [
        ["Category", "Total Fee", "% of Total Fees"],
        ["Spam", f"{metrics['spam_fees']:.6f} ETH", 
         f"{metrics['spam_total_fee_pct']:.2f}%"], # Uses pre-calculated percentage
        ["Non-Spam", f"{metrics['non_spam_fees']:.6f} ETH", 
         f"{metrics['non_spam_total_fee_pct']:.2f}%"], # Uses pre-calculated percentage
        ["Total", f"{metrics['total_fees']:.6f} ETH", 
         "100.00%"]
    ]
    
    # Potential Additional Fees Table (using priority fees) - Simplified
    potential_table = [
        ["Metric", "Value", "% Increase in Priority Fees"],
        ["Current Spam Priority Fees", f"{metrics['spam_priority_fee']:.6f} ETH", "Baseline"],
        ["Potential Spam Priority Fees", f"{metrics['potential_spam_priority_fee']:.6f} ETH", 
         f"+{(metrics['additional_fees']/metrics['total_priority_fee']*100):.2f}%" if metrics['total_priority_fee'] > 0 else "N/A"],
        ["Additional Priority Fees", f"{metrics['additional_fees']:.6f} ETH", 
         f"+{(metrics['additional_fees']/metrics['total_priority_fee']*100):.2f}%" if metrics['total_priority_fee'] > 0 else "N/A"]
    ]
    
    # Print tables with headers
    print("\nGas Usage:")
    print(tabulate(gas_table, headers="firstrow", tablefmt="grid"))
    
    print("\nTransaction Counts:")
    print(tabulate(tx_table, headers="firstrow", tablefmt="grid"))
    
    print("\nPriority Fees:")
    print(tabulate(priority_fee_table, headers="firstrow", tablefmt="grid"))
    
    print("\nBase Fees:")
    print(tabulate(base_fee_table, headers="firstrow", tablefmt="grid"))
    
    print("\nL1 (DA) Fees:")
    print(tabulate(l1_fee_table, headers="firstrow", tablefmt="grid"))
    
    print("\nTotal Fees:")
    print(tabulate(total_fee_table, headers="firstrow", tablefmt="grid"))
    
    print("\nPotential Additional Priority Fees:")
    print(tabulate(potential_table, headers="firstrow", tablefmt="grid"))
    
    # Print key insights (updated to reflect removed metrics)
    print("\nKey Insights:")
    print(f"• Spam transactions account for {metrics['spam_tx_pct']:.2f}% of txs but consume {metrics['spam_gas_pct']:.2f}% of gas")
    print(f"• Spam transactions account for {metrics['spam_total_fee_pct']:.2f}% of total fees")
    
    # Keep gas ratio insight
    gas_tx_ratio = metrics['spam_gas_pct'] / metrics['spam_tx_pct'] if metrics['spam_tx_pct'] > 0 else 0
    print(f"• Each spam transaction uses {gas_tx_ratio:.2f}x the gas relative to its transaction count proportion")
    
    # Insight based on priority fees (can still be calculated)
    print(f"• Non-spam transactions pay {metrics['priority_fee_ratio']:.2f}x more in priority fees per gas than spam transactions")
    
    print(f"• If spam txs paid the same priority fee per gas as non-spam txs,")
    print(f"  sequencer priority fee revenue would increase by {(metrics['additional_fees']/metrics['total_priority_fee']*100):.2f}% (+{metrics['additional_fees']:.6f} ETH)")

def main():
    # Set up argument parser
    parser = setup_common_args('Analyze gas usage and priority fees for spam vs. non-spam transactions.')
    
    # Parse arguments
    args_dict = parse_args(parser, 'spam_gas_analysis.png')
    
    # Run the analysis
    analyze_spam_gas_metrics(
        start_block=args_dict['start'],
        end_block=args_dict['end'],
        output_path=args_dict['output'],
        max_points=args_dict.get('max_points', None)
    )

if __name__ == "__main__":
    main() 
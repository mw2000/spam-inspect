import os
import json
import zlib
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict, Tuple, Optional
import psycopg2
from psycopg2.extras import execute_values
import re # Added for parsing bot list string
from tabulate import tabulate # Added for summary table

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Import from common modules
from common.chart_args import setup_common_args, parse_args
from common.data_loader import get_comprehensive_dataframe, calculate_moving_averages
from common.chart_utils import (
    COLORS, create_figure, create_twin_axes, create_offset_twin_axes,
    add_block_range_info, add_correlation_info, save_figure
)

# Import necessary utilities from your existing codebase
from utils.connection_factory import get_read_connection, get_write_connection, release_connection
from utils.logger import setup_logger

# Set up logger
logger = setup_logger('bot_gas_and_fee_analysis')

def calculate_bot_summary_metrics(df: pd.DataFrame) -> Dict:
    """
    Calculate summary metrics comparing bot and non-bot transactions across the DataFrame.
    
    Args:
        df: DataFrame containing block-level statistics including bot metrics.
        
    Returns:
        Dictionary with aggregated metrics.
    """
    logger.info("Calculating bot vs non-bot summary metrics...")
    
    # Ensure required columns exist, fill with 0 if not
    required_cols = [
        'total_gas', 'total_txs', 'total_base_fees', 'total_priority_fees', 
        'total_l1_fees', 'total_fees', 'bot_gas', 'bot_tx_count', 
        'bot_base_fees', 'bot_priority_fees', 'bot_l1_fees', 'bot_fees'
    ]
    for col in required_cols:
        if col not in df.columns:
            logger.warning(f"Column '{col}' not found in DataFrame, filling with 0.")
            df[col] = 0

    # Sum up the values across all blocks
    total_gas = df['total_gas'].sum()
    bot_gas = df['bot_gas'].sum()
    non_bot_gas = total_gas - bot_gas
    
    total_txs = df['total_txs'].sum()
    bot_txs = df['bot_tx_count'].sum() # Use bot_tx_count from data loader
    non_bot_txs = total_txs - bot_txs
    
    # Calculate priority fees
    total_priority_fee = df['total_priority_fees'].sum()
    bot_priority_fee = df['bot_priority_fees'].sum()
    non_bot_priority_fee = total_priority_fee - bot_priority_fee
    
    # Calculate base fees
    total_base_fee = df['total_base_fees'].sum()
    bot_base_fee = df['bot_base_fees'].sum()
    non_bot_base_fee = total_base_fee - bot_base_fee
    
    # Calculate L1 (DA) fees
    total_l1_fee = df['total_l1_fees'].sum()
    bot_l1_fee = df['bot_l1_fees'].sum()
    non_bot_l1_fee = total_l1_fee - bot_l1_fee
    
    # Calculate total fees
    total_fees = df['total_fees'].sum()
    bot_fees = df['bot_fees'].sum()
    non_bot_fees = total_fees - bot_fees

    # --- Calculate Averages Per Gas --- 
    # Average priority fee per gas
    bot_avg_priority_fee_per_gas = bot_priority_fee / bot_gas if bot_gas > 0 else 0
    non_bot_avg_priority_fee_per_gas = non_bot_priority_fee / non_bot_gas if non_bot_gas > 0 else 0
    overall_avg_priority_fee_per_gas = total_priority_fee / total_gas if total_gas > 0 else 0
    
    # Average base fee per gas
    bot_avg_base_fee_per_gas = bot_base_fee / bot_gas if bot_gas > 0 else 0
    non_bot_avg_base_fee_per_gas = non_bot_base_fee / non_bot_gas if non_bot_gas > 0 else 0
    overall_avg_base_fee_per_gas = total_base_fee / total_gas if total_gas > 0 else 0
    
    # Average L1 fee per gas
    bot_avg_l1_fee_per_gas = bot_l1_fee / bot_gas if bot_gas > 0 else 0
    non_bot_avg_l1_fee_per_gas = non_bot_l1_fee / non_bot_gas if non_bot_gas > 0 else 0
    overall_avg_l1_fee_per_gas = total_l1_fee / total_gas if total_gas > 0 else 0
    
    # Average total fee per gas
    bot_avg_total_fee_per_gas = bot_fees / bot_gas if bot_gas > 0 else 0
    non_bot_avg_total_fee_per_gas = non_bot_fees / non_bot_gas if non_bot_gas > 0 else 0
    overall_avg_total_fee_per_gas = total_fees / total_gas if total_gas > 0 else 0

    # --- Calculate Percentages --- 
    # Gas percentages
    bot_gas_pct = (bot_gas / total_gas * 100) if total_gas > 0 else 0
    non_bot_gas_pct = (non_bot_gas / total_gas * 100) if total_gas > 0 else 0
    
    # Transaction percentages
    bot_tx_pct = (bot_txs / total_txs * 100) if total_txs > 0 else 0
    non_bot_tx_pct = (non_bot_txs / total_txs * 100) if total_txs > 0 else 0
    
    # Fee percentages (relative to their respective total fees)
    bot_priority_fee_pct_of_total_priority = (bot_priority_fee / total_priority_fee * 100) if total_priority_fee > 0 else 0
    non_bot_priority_fee_pct_of_total_priority = (non_bot_priority_fee / total_priority_fee * 100) if total_priority_fee > 0 else 0
    
    bot_base_fee_pct_of_total_base = (bot_base_fee / total_base_fee * 100) if total_base_fee > 0 else 0
    non_bot_base_fee_pct_of_total_base = (non_bot_base_fee / total_base_fee * 100) if total_base_fee > 0 else 0
    
    bot_l1_fee_pct_of_total_l1 = (bot_l1_fee / total_l1_fee * 100) if total_l1_fee > 0 else 0
    non_bot_l1_fee_pct_of_total_l1 = (non_bot_l1_fee / total_l1_fee * 100) if total_l1_fee > 0 else 0
    
    # Fee percentages (relative to overall total fees)
    bot_total_fee_pct_of_total = (bot_fees / total_fees * 100) if total_fees > 0 else 0
    non_bot_total_fee_pct_of_total = (non_bot_fees / total_fees * 100) if total_fees > 0 else 0

    # --- Calculate Ratios --- 
    priority_fee_ratio = (non_bot_avg_priority_fee_per_gas / bot_avg_priority_fee_per_gas) if bot_avg_priority_fee_per_gas > 0 else float('inf')
    base_fee_ratio = (non_bot_avg_base_fee_per_gas / bot_avg_base_fee_per_gas) if bot_avg_base_fee_per_gas > 0 else float('inf')
    l1_fee_ratio = (non_bot_avg_l1_fee_per_gas / bot_avg_l1_fee_per_gas) if bot_avg_l1_fee_per_gas > 0 else float('inf')
    total_fee_ratio = (non_bot_avg_total_fee_per_gas / bot_avg_total_fee_per_gas) if bot_avg_total_fee_per_gas > 0 else float('inf')
    
    # --- Potential additional fees (similar to spam analysis) --- 
    potential_bot_priority_fee = bot_gas * non_bot_avg_priority_fee_per_gas
    additional_priority_fees = potential_bot_priority_fee - bot_priority_fee
    additional_priority_fees_pct_increase = (additional_priority_fees / total_priority_fee * 100) if total_priority_fee > 0 else 0

    # Return all metrics in a dictionary
    metrics = {
        'total_gas': total_gas, 'bot_gas': bot_gas, 'non_bot_gas': non_bot_gas,
        'bot_gas_pct': bot_gas_pct, 'non_bot_gas_pct': non_bot_gas_pct,
        
        'total_txs': total_txs, 'bot_txs': bot_txs, 'non_bot_txs': non_bot_txs,
        'bot_tx_pct': bot_tx_pct, 'non_bot_tx_pct': non_bot_tx_pct,
        
        # Priority Fees
        'total_priority_fee': total_priority_fee, 'bot_priority_fee': bot_priority_fee, 'non_bot_priority_fee': non_bot_priority_fee,
        'bot_priority_fee_pct_of_total_priority': bot_priority_fee_pct_of_total_priority,
        'non_bot_priority_fee_pct_of_total_priority': non_bot_priority_fee_pct_of_total_priority,
        'bot_avg_priority_fee_per_gas': bot_avg_priority_fee_per_gas, 'non_bot_avg_priority_fee_per_gas': non_bot_avg_priority_fee_per_gas,
        'overall_avg_priority_fee_per_gas': overall_avg_priority_fee_per_gas, 'priority_fee_ratio': priority_fee_ratio,
        
        # Base Fees
        'total_base_fee': total_base_fee, 'bot_base_fee': bot_base_fee, 'non_bot_base_fee': non_bot_base_fee,
        'bot_base_fee_pct_of_total_base': bot_base_fee_pct_of_total_base,
        'non_bot_base_fee_pct_of_total_base': non_bot_base_fee_pct_of_total_base,
        'bot_avg_base_fee_per_gas': bot_avg_base_fee_per_gas, 'non_bot_avg_base_fee_per_gas': non_bot_avg_base_fee_per_gas,
        'overall_avg_base_fee_per_gas': overall_avg_base_fee_per_gas, 'base_fee_ratio': base_fee_ratio,
        
        # L1 Fees (DA Fees)
        'total_l1_fee': total_l1_fee, 'bot_l1_fee': bot_l1_fee, 'non_bot_l1_fee': non_bot_l1_fee,
        'bot_l1_fee_pct_of_total_l1': bot_l1_fee_pct_of_total_l1,
        'non_bot_l1_fee_pct_of_total_l1': non_bot_l1_fee_pct_of_total_l1,
        'bot_avg_l1_fee_per_gas': bot_avg_l1_fee_per_gas, 'non_bot_avg_l1_fee_per_gas': non_bot_avg_l1_fee_per_gas,
        'overall_avg_l1_fee_per_gas': overall_avg_l1_fee_per_gas, 'l1_fee_ratio': l1_fee_ratio,
        
        # Total Fees
        'total_fees': total_fees, 'bot_fees': bot_fees, 'non_bot_fees': non_bot_fees,
        'bot_total_fee_pct_of_total': bot_total_fee_pct_of_total,
        'non_bot_total_fee_pct_of_total': non_bot_total_fee_pct_of_total,
        'bot_avg_total_fee_per_gas': bot_avg_total_fee_per_gas, 'non_bot_avg_total_fee_per_gas': non_bot_avg_total_fee_per_gas,
        'overall_avg_total_fee_per_gas': overall_avg_total_fee_per_gas, 'total_fee_ratio': total_fee_ratio,
        
        # Potential additional fees
        'potential_bot_priority_fee': potential_bot_priority_fee,
        'additional_priority_fees': additional_priority_fees,
        'additional_priority_fees_pct_increase': additional_priority_fees_pct_increase
    }
        
    return metrics

def print_bot_summary_table(metrics: Dict, start_block: Optional[int], end_block: Optional[int]):
    """
    Print a summary table of the bot vs non-bot statistics.
    
    Args:
        metrics: Dictionary containing the calculated summary metrics.
        start_block: Starting block number.
        end_block: Ending block number.
    """
    block_range_text = f" (Blocks {start_block:,} - {end_block:,})" if start_block and end_block else ""
        
    print(f"\nBot vs. Non-Bot Summary Analysis{block_range_text}")
    print("=" * (35 + len(block_range_text)))
    
    # Create tables for different metric categories
    
    # Gas Usage Table
    gas_table = [
        ["Category", "Gas Used", "Percentage"],
        ["Bot", f"{metrics['bot_gas']:,}", f"{metrics['bot_gas_pct']:.2f}%"],
        ["Non-Bot", f"{metrics['non_bot_gas']:,}", f"{metrics['non_bot_gas_pct']:.2f}%"],
        ["Total", f"{metrics['total_gas']:,}", "100.00%"]
    ]
    
    # Transaction Count Table
    tx_table = [
        ["Category", "Transactions", "Percentage"],
        ["Bot", f"{metrics['bot_txs']:,}", f"{metrics['bot_tx_pct']:.2f}%"],
        ["Non-Bot", f"{metrics['non_bot_txs']:,}", f"{metrics['non_bot_tx_pct']:.2f}%"],
        ["Total", f"{metrics['total_txs']:,}", "100.00%"]
    ]
    
    # Priority Fee Table
    priority_fee_table = [
        ["Category", "Priority Fee (ETH)", "% of Total Priority Fees", "Avg Fee/Gas (Gwei)"],
        ["Bot", f"{metrics['bot_priority_fee']:.6f}", f"{metrics['bot_priority_fee_pct_of_total_priority']:.2f}%", f"{metrics['bot_avg_priority_fee_per_gas'] * 1e9:.4f}"],
        ["Non-Bot", f"{metrics['non_bot_priority_fee']:.6f}", f"{metrics['non_bot_priority_fee_pct_of_total_priority']:.2f}%", f"{metrics['non_bot_avg_priority_fee_per_gas'] * 1e9:.4f}"],
        ["Total", f"{metrics['total_priority_fee']:.6f}", "100.00%", f"{metrics['overall_avg_priority_fee_per_gas'] * 1e9:.4f}"]
    ]

    # Base Fee Table
    base_fee_table = [
        ["Category", "Base Fee (ETH)", "% of Total Base Fees", "Avg Fee/Gas (Gwei)"],
        ["Bot", f"{metrics['bot_base_fee']:.6f}", f"{metrics['bot_base_fee_pct_of_total_base']:.2f}%", f"{metrics['bot_avg_base_fee_per_gas'] * 1e9:.4f}"],
        ["Non-Bot", f"{metrics['non_bot_base_fee']:.6f}", f"{metrics['non_bot_base_fee_pct_of_total_base']:.2f}%", f"{metrics['non_bot_avg_base_fee_per_gas'] * 1e9:.4f}"],
        ["Total", f"{metrics['total_base_fee']:.6f}", "100.00%", f"{metrics['overall_avg_base_fee_per_gas'] * 1e9:.4f}"]
    ]

    # L1 (DA) Fee Table
    l1_fee_table = [
        ["Category", "L1 Fee (ETH)", "% of Total L1 Fees", "Avg Fee/Gas (ETH)"], # L1 fee per gas is usually very small, keep ETH
        ["Bot", f"{metrics['bot_l1_fee']:.6f}", f"{metrics['bot_l1_fee_pct_of_total_l1']:.2f}%", f"{metrics['bot_avg_l1_fee_per_gas']:.9f}"],
        ["Non-Bot", f"{metrics['non_bot_l1_fee']:.6f}", f"{metrics['non_bot_l1_fee_pct_of_total_l1']:.2f}%", f"{metrics['non_bot_avg_l1_fee_per_gas']:.9f}"],
        ["Total", f"{metrics['total_l1_fee']:.6f}", "100.00%", f"{metrics['overall_avg_l1_fee_per_gas']:.9f}"]
    ]

    # Total Fee Table
    total_fee_table = [
        ["Category", "Total Fee (ETH)", "% of Total Fees", "Avg Fee/Gas (Gwei)"],
        ["Bot", f"{metrics['bot_fees']:.6f}", f"{metrics['bot_total_fee_pct_of_total']:.2f}%", f"{metrics['bot_avg_total_fee_per_gas'] * 1e9:.4f}"],
        ["Non-Bot", f"{metrics['non_bot_fees']:.6f}", f"{metrics['non_bot_total_fee_pct_of_total']:.2f}%", f"{metrics['non_bot_avg_total_fee_per_gas'] * 1e9:.4f}"],
        ["Total", f"{metrics['total_fees']:.6f}", "100.00%", f"{metrics['overall_avg_total_fee_per_gas'] * 1e9:.4f}"]
    ]
    
    # Potential Additional Fees Table
    potential_table = [
        ["Metric", "Value (ETH)", "% Increase in Total Priority Fees"],
        ["Current Bot Priority Fees", f"{metrics['bot_priority_fee']:.6f}", "Baseline"],
        ["Potential Bot Priority Fees (if paid like Non-Bots)", f"{metrics['potential_bot_priority_fee']:.6f}", f"{metrics['additional_priority_fees_pct_increase']:.2f}%"],
        ["Additional Priority Fees", f"{metrics['additional_priority_fees']:.6f}", f"{metrics['additional_priority_fees_pct_increase']:.2f}%"],
    ]
    
    # Print tables with headers
    print("\nGas Usage:")
    print(tabulate(gas_table, headers="firstrow", tablefmt="grid", floatfmt=",.0f"))
    
    print("\nTransaction Counts:")
    print(tabulate(tx_table, headers="firstrow", tablefmt="grid", floatfmt=",.0f"))
    
    print("\nPriority Fees:")
    print(tabulate(priority_fee_table, headers="firstrow", tablefmt="grid", floatfmt=("", ".6f", ".2f", ".4f")))
    
    print("\nBase Fees:")
    print(tabulate(base_fee_table, headers="firstrow", tablefmt="grid", floatfmt=("", ".6f", ".2f", ".4f")))
    
    print("\nL1 (DA) Fees:")
    print(tabulate(l1_fee_table, headers="firstrow", tablefmt="grid", floatfmt=("", ".6f", ".2f", ".9f")))
    
    print("\nTotal Fees:")
    print(tabulate(total_fee_table, headers="firstrow", tablefmt="grid", floatfmt=("", ".6f", ".2f", ".4f")))
    
    print("\nPotential Additional Priority Fees:")
    print(tabulate(potential_table, headers="firstrow", tablefmt="grid", floatfmt=("", ".6f", ".2f")))
    
    # Print key insights
    print("\nKey Insights:")
    print(f"• Bot transactions account for {metrics['bot_tx_pct']:.2f}% of txs and consume {metrics['bot_gas_pct']:.2f}% of gas.")
    print(f"• Bot transactions account for {metrics['bot_total_fee_pct_of_total']:.2f}% of total fees paid.")
    
    gas_tx_ratio_bot = (metrics['bot_gas_pct'] / metrics['bot_tx_pct']) if metrics['bot_tx_pct'] > 0 else 0
    gas_tx_ratio_non_bot = (metrics['non_bot_gas_pct'] / metrics['non_bot_tx_pct']) if metrics['non_bot_tx_pct'] > 0 else 0
    print(f"• Bot txs use {gas_tx_ratio_bot:.2f}x gas relative to count proportion; Non-Bot txs use {gas_tx_ratio_non_bot:.2f}x.")
        
    print(f"• Non-bot transactions pay {metrics['priority_fee_ratio']:.2f}x more in priority fees per gas than bot transactions.")
    print(f"• Non-bot transactions pay {metrics['total_fee_ratio']:.2f}x more in total fees per gas than bot transactions.")
    
    if metrics['additional_priority_fees'] > 0:
        print(f"• If these bot txs paid the same priority fee/gas as non-bots,")
        print(f"  total priority fee revenue would increase by {metrics['additional_priority_fees_pct_increase']:.2f}% (+{metrics['additional_priority_fees']:.6f} ETH).")
    else:
        print("• Bot transactions already pay priority fees per gas equal to or higher than non-bot transactions.")

def analyze_bot_metrics(start_block: int = None, end_block: int = None, 
                        output_path: str = 'bot_gas_and_fee_analysis.png',
                        window: int = 50, max_points: int = 1000000,
                        bot_addresses: List[str] = None, 
                        num_workers: int = 4, chunk_size: int = 10000): # Added bot_addresses, num_workers, chunk_size parameters
    """
    Analyze bot gas/fees, create chart, and print summary table.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the output visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot/load
        bot_addresses: List of bot addresses to aggregate metrics for.
        num_workers: Number of parallel workers for data loading.
        chunk_size: Size of block chunks for data loading.
    """
    if not bot_addresses:
        logger.error("No bot addresses provided for analysis.")
        return
        
    logger.info(f"Analyzing bot metrics for {len(bot_addresses)} addresses for blocks {start_block or 'start'} to {end_block or 'end'}")
    logger.info(f"Output chart path: {output_path}")
    
    # Load data using the comprehensive data loader
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=False,
        include_bot_metrics=True,
        include_da_metrics=False, # DA fees are included in total_l1_fees and bot_l1_fees
        include_block_variables=False,
        bot_addresses=bot_addresses, # Pass the list here
        # max_points=max_points,
        num_workers=num_workers,
        chunk_size=chunk_size,
        show_progress=True
    )
    
    if df.empty:
        logger.warning("No data found for the specified block range and bot addresses.")
        return

    # --- Calculate and Print Summary Table ---    
    summary_metrics = calculate_bot_summary_metrics(df.copy()) # Use a copy to avoid modifying the original df
    # Determine actual start/end blocks from the loaded data
    actual_start_block = df['block_number'].min() if not df.empty else start_block
    actual_end_block = df['block_number'].max() if not df.empty else end_block
    print_bot_summary_table(summary_metrics, actual_start_block, actual_end_block)

    # # --- Create Chart --- 
    # # Calculate moving averages for key metrics for the chart
    # columns_for_ma = ['base_fee_gwei', 'bot_gas', 'bot_fees']
    # # Ensure bot columns exist for MA calculation
    # if 'bot_gas' not in df.columns: df['bot_gas'] = 0
    # if 'bot_fees' not in df.columns: df['bot_fees'] = 0.0
        
    # df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
    
    # # Create visualization
    # create_combined_metrics_chart(df_with_ma, output_path, actual_window)


# [create_combined_metrics_chart function remains unchanged, omitted for brevity]
def create_combined_metrics_chart(df: pd.DataFrame, output_path: str, window: int):
    """
    Create a combined chart showing base fee, bot gas usage, and bot fees.
    
    Args:
        df: DataFrame with block data and moving averages
        output_path: Path to save the output visualization
        window: Window size used for moving averages
    """
    logger.info("Creating combined metrics chart...")
    
    try:
        # Create figure with primary axis
        fig, ax1 = create_figure()
        
        # Plot base fee on primary y-axis
        ax1.set_xlabel('Block Number', fontsize=12)
        ax1.set_ylabel('Base Fee (Gwei)', fontsize=12, color=COLORS['base_fee'])
        ax1.plot(df['block_number'], df['ma_base_fee_gwei'], 
                color=COLORS['base_fee'], linewidth=2, label='Base Fee (Gwei)')
        ax1.tick_params(axis='y', labelcolor=COLORS['base_fee'])
        
        # Create first secondary y-axis for bot gas
        ax2 = create_twin_axes(ax1, 'Bot Gas Used', COLORS['gas'])
        # Check if moving average column exists before plotting
        if 'ma_bot_gas' in df.columns:
            ax2.plot(df['block_number'], df['ma_bot_gas'], 
                    color=COLORS['gas'], linewidth=2, label='Bot Gas Used')
        else:
             ax2.plot([], [], color=COLORS['gas'], linewidth=2, label='Bot Gas Used (No Data)') # Plot empty if no data
        
        # Create second secondary y-axis for bot fees
        ax3 = create_offset_twin_axes(ax1, 'Bot Fees (ETH)', COLORS['fees'], offset=60)
        # Check if moving average column exists before plotting
        if 'ma_bot_fees' in df.columns:
            ax3.plot(df['block_number'], df['ma_bot_fees'], 
                    color=COLORS['fees'], linewidth=2, label='Bot Fees (ETH)')
        else:
            ax3.plot([], [], color=COLORS['fees'], linewidth=2, label='Bot Fees (ETH) (No Data)') # Plot empty if no data
            
        # Add title
        plt.title('Combined Bot Metrics Over Time', fontsize=14, fontweight='bold')
        
        # Add legend
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        lines3, labels3 = ax3.get_legend_handles_labels()
        ax1.legend(lines1 + lines2 + lines3, labels1 + labels2 + labels3, loc='upper left')
        
        # Add block range info
        add_block_range_info(fig, df['block_number'].min(), df['block_number'].max(), window)
        
        # Add correlation information
        correlations = []
        # Ensure columns exist before calculating correlation
        valid_corr_cols = [col for col in ['bot_gas', 'bot_fees', 'base_fee_gwei'] if col in df.columns]
        if 'bot_gas' in valid_corr_cols and 'bot_fees' in valid_corr_cols:
             # Check for variance before calculating correlation
             if df['bot_gas'].var() > 1e-9 and df['bot_fees'].var() > 1e-9:
                 correlations.append(('Bot Gas', 'Bot Fees', df['bot_gas'].corr(df['bot_fees'])))
             else:
                 logger.warning("Skipping Bot Gas/Fee correlation due to zero variance.")
        if 'base_fee_gwei' in valid_corr_cols and 'bot_fees' in valid_corr_cols:
             if df['base_fee_gwei'].var() > 1e-9 and df['bot_fees'].var() > 1e-9:
                 correlations.append(('Base Fee', 'Bot Fees', df['base_fee_gwei'].corr(df['bot_fees'])))
             else:
                logger.warning("Skipping Base Fee/Bot Fee correlation due to zero variance.")
        
        if correlations: # Only add if correlations were calculated
             add_correlation_info(fig, correlations)
        
        # Save the figure
        save_figure(fig, output_path)
        
        logger.info(f"Saved combined chart to {output_path}")
    except Exception as e:
        logger.error(f"Error creating combined chart: {str(e)}")
        import traceback
        traceback.print_exc()


def main():
    # Set up argument parser
    parser = setup_common_args('Analyze bot metrics: plot time series and print summary table using a bot address CSV.')
    
    # Add argument for the bot CSV file
    parser.add_argument('--csv', type=str, required=True,
                        help='Path to the CSV file containing bot funding addresses and their contract lists.')

    # Parse arguments
    # Use a distinct default filename to avoid overwriting other analyses
    args_dict = parse_args(parser, 'bot_summary_and_timeseries.png') 
    
    # Read the bot CSV file
    bot_csv_path = args_dict['csv']
    all_bot_addresses = set() # Use a set to avoid duplicates
    try:
        bot_df = pd.read_csv(bot_csv_path)
        # Check if 'bots_list' column exists
        if 'bots_list' not in bot_df.columns:
             parser.error(f"CSV file '{bot_csv_path}' must contain a 'bots_list' column.")
             
        # Iterate through rows and parse the bot list string
        for bots_str in bot_df['bots_list']:
            if isinstance(bots_str, str):
                # Use regex to find all addresses within the string
                addresses_found = re.findall(r'(0x[a-fA-F0-9]{40})', bots_str)
                for addr in addresses_found:
                    all_bot_addresses.add(addr.lower()) # Add addresses in lowercase
                    
    except FileNotFoundError:
        parser.error(f"Bot CSV file not found: {bot_csv_path}")
    except Exception as e:
        parser.error(f"Error reading or parsing bot CSV file '{bot_csv_path}': {str(e)}")

    if not all_bot_addresses:
        logger.warning(f"No valid bot addresses found in {bot_csv_path}.")
        return

    # Convert set to list
    bot_addresses_list = list(all_bot_addresses)

    # Run analysis
    analyze_bot_metrics(
        start_block=args_dict['start'],
        end_block=args_dict['end'],
        window=args_dict.get('window', 50),
        output_path=args_dict['output'],
        max_points=args_dict.get('max_points', 1000000), # Pass max_points
        bot_addresses=bot_addresses_list, # Pass the extracted list
        num_workers=args_dict.get('workers', 32), # Pass workers
        chunk_size=args_dict.get('chunk_size', 10000) # Pass chunk_size
    )

if __name__ == "__main__":
    main()

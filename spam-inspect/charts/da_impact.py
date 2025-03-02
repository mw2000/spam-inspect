import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import os

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Now import from the root package
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger

# Import from common modules
from common.chart_args import setup_common_args, parse_args, generate_output_path
from common.data_loader import get_comprehensive_dataframe, calculate_moving_averages

# Set up logger
logger = setup_logger('da_impact')

def plot_spam_resource_impact(block_stats: pd.DataFrame, output_path: str = 'spam_resource_impact.png', 
                             window: int = 50, title_suffix: str = "", max_points: int = 1000):
    """
    Create a visualization showing the percentage of blockchain resources consumed by spam transactions.
    
    Args:
        block_stats: DataFrame with block statistics
        output_path: Path to save the output visualization
        window: Window size for moving averages
        title_suffix: Optional suffix to add to the plot title
        max_points: Maximum number of points to plot
    """
    if block_stats.empty:
        print("No data to plot.")
        return
    
    # Calculate percentages if not already present
    if 'spam_gas_percentage' not in block_stats.columns and 'spam_gas' in block_stats.columns and 'total_gas' in block_stats.columns:
        block_stats['spam_gas_percentage'] = (block_stats['spam_gas'] / block_stats['total_gas'] * 100).fillna(0)
    
    if 'spam_fee_percentage' not in block_stats.columns and 'spam_fees' in block_stats.columns and 'total_fees' in block_stats.columns:
        block_stats['spam_fee_percentage'] = (block_stats['spam_fees'] / block_stats['total_fees'] * 100).fillna(0)
    
    if 'collective_impact_percentage' not in block_stats.columns and 'collective_impact' in block_stats.columns and 'all_tx_da_size' in block_stats.columns:
        block_stats['collective_impact_percentage'] = (block_stats['collective_impact'] / block_stats['all_tx_da_size'] * 100).fillna(0)
    
    # Calculate moving averages
    columns_for_ma = ['spam_gas_percentage', 'spam_fee_percentage', 'collective_impact_percentage']
    block_stats_with_ma, actual_window = calculate_moving_averages(block_stats, columns_for_ma, window)
    
    # Create the plot
    plt.figure(figsize=(12, 8))
    
    # Set up a clean, modern style
    plt.style.use('seaborn-v0_8-whitegrid')
    plt.rcParams.update({
        'font.size': 12,
        'axes.titlesize': 16,
        'axes.labelsize': 14,
        'xtick.labelsize': 12,
        'ytick.labelsize': 12,
        'lines.linewidth': 2.5,
    })
    
    # Plot the data
    plt.plot(block_stats_with_ma.index, block_stats_with_ma['ma_spam_gas_percentage'], label='Gas Used %', color='#FF9800', alpha=0.9)
    plt.plot(block_stats_with_ma.index, block_stats_with_ma['ma_spam_fee_percentage'], label='Fees Paid %', color='#F44336', alpha=0.9)
    plt.plot(block_stats_with_ma.index, block_stats_with_ma['ma_collective_impact_percentage'], label='Collective DA %', color='#2196F3', alpha=0.9)
    
    # Add a light fill below each line for better visibility
    plt.fill_between(block_stats_with_ma.index, 0, block_stats_with_ma['ma_spam_gas_percentage'], color='#FF9800', alpha=0.1)
    plt.fill_between(block_stats_with_ma.index, 0, block_stats_with_ma['ma_spam_fee_percentage'], color='#F44336', alpha=0.1)
    plt.fill_between(block_stats_with_ma.index, 0, block_stats_with_ma['ma_collective_impact_percentage'], color='#2196F3', alpha=0.1)
    
    # Set labels and title
    plt.xlabel('Block Number')
    plt.ylabel('Percentage (%)')
    plt.title(f'Blockchain Resources Consumed by Spam Transactions{title_suffix}', pad=20)
    
    # Set y-axis limits
    plt.ylim(0, min(100, block_stats_with_ma[['ma_spam_gas_percentage', 'ma_spam_fee_percentage', 'ma_collective_impact_percentage']].max().max() * 1.1))
    
    # Add a grid
    plt.grid(True, linestyle='--', alpha=0.7)
    
    # Create a legend with a semi-transparent background
    legend = plt.legend(loc='upper right', framealpha=0.9, facecolor='white', edgecolor='lightgray')
    
    # Choose x-axis tick positions
    min_block = block_stats_with_ma.index.min()
    max_block = block_stats_with_ma.index.max()
    num_ticks = 5
    tick_positions = np.linspace(min_block, max_block, num_ticks)
    plt.xticks(tick_positions, [f"{int(pos):,}" for pos in tick_positions])
    
    # Add a note about the window size
    plt.figtext(0.02, 0.01, f"Moving average window: {actual_window} blocks", fontsize=8, color='gray')
    # Add a note about the actual block range
    plt.figtext(0.98, 0.01, f"Block range: {min_block:,} - {max_block:,}", fontsize=8, color='gray', ha='right')
    
    plt.tight_layout()
    print(f"Saving plot to {output_path}...")
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()

def print_spam_resource_summary(block_stats: pd.DataFrame):
    """Print summary statistics for the spam resource impact data."""
    print("\nSpam Resource Impact Statistics:")
    print("--------------------------------------------------")
    
    # Check if we have data
    if block_stats.empty:
        print("No data available.")
        return
    
    # Calculate percentages if not already present
    if 'spam_gas_percentage' not in block_stats.columns and 'spam_gas' in block_stats.columns and 'total_gas' in block_stats.columns:
        print(f"Calculating spam gas percentage for {len(block_stats)} blocks...")
        block_stats['spam_gas_percentage'] = (block_stats['spam_gas'] / block_stats['total_gas'] * 100).fillna(0)
    
    if 'spam_fee_percentage' not in block_stats.columns and 'spam_fees' in block_stats.columns and 'total_fees' in block_stats.columns:
        print(f"Calculating spam fee percentage for {len(block_stats)} blocks...")
        block_stats['spam_fee_percentage'] = (block_stats['spam_fees'] / block_stats['total_fees'] * 100).fillna(0)
    
    if 'collective_impact_percentage' not in block_stats.columns and 'collective_impact' in block_stats.columns and 'all_tx_da_size' in block_stats.columns:
        print(f"Calculating collective impact percentage for {len(block_stats)} blocks...")
        block_stats['collective_impact_percentage'] = (block_stats['collective_impact'] / block_stats['all_tx_da_size'] * 100).fillna(0)
    
    # Calculate overall statistics
    total_blocks = len(block_stats)
    
    # Calculate average percentages
    avg_spam_gas_pct = block_stats['spam_gas_percentage'].mean()
    avg_spam_fee_pct = block_stats['spam_fee_percentage'].mean()
    avg_collective_impact_pct = block_stats['collective_impact_percentage'].mean()
    
    # Calculate recent averages (last 100 blocks)
    recent_stats = block_stats.iloc[-100:] if len(block_stats) >= 100 else block_stats
    recent_spam_gas_pct = recent_stats['spam_gas_percentage'].mean()
    recent_spam_fee_pct = recent_stats['spam_fee_percentage'].mean()
    recent_collective_impact_pct = recent_stats['collective_impact_percentage'].mean()
    
    # Print statistics
    print(f"Total Blocks: {total_blocks:,}")
    print(f"Block Range: {block_stats.index.min():,} - {block_stats.index.max():,}")
    print()
    print("Average Resource Usage by Spam Transactions:")
    print(f"Gas Used %: {avg_spam_gas_pct:.2f}%")
    print(f"Fees Paid %: {avg_spam_fee_pct:.2f}%")
    print(f"Data Availability %: {avg_collective_impact_pct:.2f}%")
    print()
    print("Recent Resource Usage by Spam Transactions (last 100 blocks):")
    print(f"Gas Used %: {recent_spam_gas_pct:.2f}%")
    print(f"Fees Paid %: {recent_spam_fee_pct:.2f}%")
    print(f"Data Availability %: {recent_collective_impact_pct:.2f}%")

def main():
    """Main function to run the DA impact analysis."""
    # Set up argument parser
    parser = setup_common_args('Analyze DA impact from spam transactions.')
    
    # Parse arguments
    args_dict = parse_args(parser, 'spam_resource_impact.png')
    
    # Load data using the comprehensive data loader
    print(f"Loading data for blocks {args_dict.get('start') or 'earliest'} to {args_dict.get('end') or 'latest'}...")
    df = get_comprehensive_dataframe(
        start_block=args_dict.get('start'),
        end_block=args_dict.get('end'),
        include_spam_metrics=True,
        include_bot_metrics=False,
        include_da_metrics=True,
        include_block_variables=True,
        max_points=args_dict.get('max_points', 1000)
    )
    
    if df.empty:
        print("No data found for the specified block range.")
        return
    
    # Set block_number as index for plotting
    df = df.set_index('block_number')
    
    # Create title suffix based on block range
    title_suffix = ""
    if args_dict.get('start') is not None and args_dict.get('end') is not None:
        title_suffix = f" (Blocks {args_dict['start']:,} - {args_dict['end']:,})"
    elif args_dict.get('start') is not None:
        title_suffix = f" (From Block {args_dict['start']:,})"
    elif args_dict.get('end') is not None:
        title_suffix = f" (Until Block {args_dict['end']:,})"
    
    # Plot and print summary
    plot_spam_resource_impact(
        df, 
        output_path=args_dict['output'],
        window=args_dict.get('window', 50),
        title_suffix=title_suffix,
        max_points=args_dict.get('max_points', 1000)
    )
    
    print_spam_resource_summary(df)

if __name__ == "__main__":
    main()
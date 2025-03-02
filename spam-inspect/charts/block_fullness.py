import os
import json
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict, Tuple, Optional

# Import path setup first to ensure proper imports
from common.path_setup import setup_path
setup_path()

# Now import from the root package
from utils.connection_factory import get_read_connection, release_connection
from utils.logger import setup_logger
from utils.data_handler import decompress_data

# Import from common modules
from common.chart_args import setup_common_args, parse_args, get_block_range, generate_output_path
from common.data_loader import get_comprehensive_dataframe, calculate_moving_averages

# Set up logger
logger = setup_logger('block_fullness')

def analyze_block_fullness(start_block: int = None, end_block: int = None, 
                          output_path: str = 'block_fullness.png',
                          scatter_output_path: str = 'fullness_priority_fees.png',
                          window: int = 50, max_points: int = 1000):
    """
    Analyze and visualize block fullness and its relationship with bot priority fees.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the time series visualization
        scatter_output_path: Path to save the scatter plot visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot
    """
    logger.info(f"Analyzing block fullness for blocks {start_block or 'start'} to {end_block or 'end'}")
    
    # Load data using the comprehensive data loader
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=False,
        include_bot_metrics=True,
        include_da_metrics=False,
        include_block_variables=True,
        max_points=max_points
    )
    
    if df.empty:
        logger.warning("No data found for the specified block range.")
        return
    
    # Create title suffix based on block range
    title_suffix = ""
    if start_block is not None and end_block is not None:
        title_suffix = f" (Blocks {start_block:,} - {end_block:,})"
    
    # Create a time series plot of block fullness and bot priority fees
    create_fullness_time_series(df, output_path, window, title_suffix)
    
    # Create a scatter plot of block fullness vs. bot priority fees
    create_fullness_scatter_plot(df, scatter_output_path)
    
    # Print summary statistics
    print_fullness_summary(df)

def create_fullness_time_series(df: pd.DataFrame, output_path: str, window: int = 50, title_suffix: str = ""):
    """
    Create a time series visualization showing block fullness and bot priority fees over time.
    
    Args:
        df: DataFrame with block data
        output_path: Path to save the output visualization
        window: Window size for moving averages
        title_suffix: Optional suffix to add to the plot title
    """
    # Ensure we have the necessary columns
    required_columns = ['block_number', 'fullness', 'bot_priority_fees']
    if not all(col in df.columns for col in required_columns):
        logger.error(f"Missing required columns. Available columns: {df.columns.tolist()}")
        return
    
    try:
        # Set block_number as index for plotting
        df = df.set_index('block_number')
        
        # Calculate moving averages
        columns_for_ma = ['fullness', 'bot_priority_fees']
        df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
        
        # Create figure with two y-axes
        fig, ax1 = plt.subplots(figsize=(12, 8))
        ax2 = ax1.twinx()
        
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
        
        # Plot raw data as scatter points (with low opacity)
        ax1.scatter(df.index, df['fullness'], color='#1f77b4', alpha=0.2, s=15, label='_nolegend_')
        ax2.scatter(df.index, df['bot_priority_fees'], color='#ff7f0e', alpha=0.2, s=15, label='_nolegend_')
        
        # Plot moving averages as lines
        ax1.plot(df_with_ma.index, df_with_ma['ma_fullness'], color='#1f77b4', 
                 linewidth=2.5, label='Block Fullness (MA)')
        ax2.plot(df_with_ma.index, df_with_ma['ma_bot_priority_fees'], color='#ff7f0e', 
                 linewidth=2.5, label='Bot Priority Fees (MA)')
        
        # Add a horizontal line at 100% fullness
        ax1.axhline(y=1.0, color='#d62728', linestyle='--', alpha=0.5, label='100% Full')
        
        # Set labels and title
        ax1.set_xlabel('Block Number')
        ax1.set_ylabel('Block Fullness (Gas Used / Gas Limit)', color='#1f77b4')
        ax2.set_ylabel('Bot Priority Fees (ETH)', color='#ff7f0e')
        plt.title(f'Block Fullness and Bot Priority Fees Over Time{title_suffix}', pad=20)
        
        # Set y-axis limits
        ax1.set_ylim(0, 1.1)  # Block fullness from 0 to 110%
        
        # Set tick colors to match axis colors
        ax1.tick_params(axis='y', colors='#1f77b4')
        ax2.tick_params(axis='y', colors='#ff7f0e')
        
        # Add grid
        ax1.grid(True, linestyle='--', alpha=0.3)
        
        # Combine legends from both axes
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left')
        
        # Add correlation coefficient
        corr = df['fullness'].corr(df['bot_priority_fees'])
        fig.text(0.5, 0.01, f'Correlation: {corr:.3f}', ha='center', fontsize=10)
        
        # Add moving average window info
        fig.text(0.01, 0.01, f'Moving average window: {actual_window} blocks', ha='left', fontsize=10)
        
        # Add block range info
        fig.text(0.99, 0.01, f'Block range: {df.index.min():,} - {df.index.max():,}', ha='right', fontsize=10)
        
        # Save the plot
        plt.tight_layout(rect=[0, 0.02, 1, 0.98])
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        logger.info(f"Saved time series plot to {output_path}")
    except Exception as e:
        logger.error(f"Error creating time series plot: {str(e)}")
        import traceback
        traceback.print_exc()

def create_fullness_scatter_plot(df: pd.DataFrame, output_path: str):
    """
    Create a scatter plot showing the relationship between block fullness and bot priority fees.
    
    Args:
        df: DataFrame with block data
        output_path: Path to save the output visualization
    """
    # Ensure we have the necessary columns
    required_columns = ['block_number', 'fullness', 'bot_priority_fees']
    if not all(col in df.columns for col in required_columns):
        logger.error(f"Missing required columns. Available columns: {df.columns.tolist()}")
        return
    
    try:
        # Create figure
        plt.figure(figsize=(10, 8))
        
        # Create scatter plot with color gradient based on block number
        scatter = plt.scatter(
            df['fullness'], 
            df['bot_priority_fees'],
            c=df['block_number'], 
            cmap='viridis',
            alpha=0.7,
            s=30
        )
        
        # Add colorbar to show block progression
        cbar = plt.colorbar(scatter)
        cbar.set_label('Block Number')
        
        # Add labels and title
        plt.xlabel('Block Fullness (Gas Used / Gas Limit)', fontsize=12)
        plt.ylabel('Bot Priority Fees (ETH)', fontsize=12)
        plt.title('Relationship Between Block Fullness and Bot Priority Fees', fontsize=14, fontweight='bold')
        
        # Add grid
        plt.grid(True, linestyle='--', alpha=0.3)
        
        # Add a vertical line at 100% fullness
        plt.axvline(x=1.0, color='#d62728', linestyle='--', alpha=0.5, label='100% Full')
        
        # Add a trend line
        z = np.polyfit(df['fullness'], df['bot_priority_fees'], 1)
        p = np.poly1d(z)
        plt.plot(sorted(df['fullness']), p(sorted(df['fullness'])), 
                 "r--", alpha=0.8, label=f'Trend: y={z[0]:.2e}x+{z[1]:.2e}')
        
        # Add legend
        plt.legend(loc='upper left')
        
        # Add correlation coefficient
        corr = df['fullness'].corr(df['bot_priority_fees'])
        plt.annotate(f'Correlation: {corr:.3f}', 
                     xy=(0.05, 0.95), 
                     xycoords='axes fraction',
                     bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="gray", alpha=0.8))
        
        # Save the plot
        plt.tight_layout()
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        logger.info(f"Saved scatter plot to {output_path}")
    except Exception as e:
        logger.error(f"Error creating scatter plot: {str(e)}")
        import traceback
        traceback.print_exc()

def print_fullness_summary(df: pd.DataFrame):
    """
    Print summary statistics about block fullness.
    
    Args:
        df: DataFrame with block data
    """
    if df.empty or 'fullness' not in df.columns:
        logger.warning("No fullness data available for summary.")
        return
    
    # Calculate statistics
    avg_fullness = df['fullness'].mean()
    median_fullness = df['fullness'].median()
    min_fullness = df['fullness'].min()
    max_fullness = df['fullness'].max()
    
    # Calculate percentiles
    p25 = df['fullness'].quantile(0.25)
    p75 = df['fullness'].quantile(0.75)
    p90 = df['fullness'].quantile(0.90)
    p95 = df['fullness'].quantile(0.95)
    
    # Count blocks above certain thresholds
    high_blocks = (df['fullness'] >= 0.90).sum()
    very_high_blocks = (df['fullness'] >= 0.95).sum()
    full_blocks = (df['fullness'] >= 0.99).sum()
    
    # Calculate correlation with bot priority fees if available
    corr = df['fullness'].corr(df['bot_priority_fees']) if 'bot_priority_fees' in df.columns else None
    
    # Print summary
    print("\nBlock Fullness Summary")
    print("=" * 50)
    print(f"Total Blocks: {len(df):,}")
    print(f"Block Range: {df['block_number'].min():,} - {df['block_number'].max():,}")
    print("\nFullness Statistics:")
    print(f"  Average: {avg_fullness:.2%}")
    print(f"  Median:  {median_fullness:.2%}")
    print(f"  Minimum: {min_fullness:.2%}")
    print(f"  Maximum: {max_fullness:.2%}")
    print("\nPercentiles:")
    print(f"  25th: {p25:.2%}")
    print(f"  75th: {p75:.2%}")
    print(f"  90th: {p90:.2%}")
    print(f"  95th: {p95:.2%}")
    print("\nBlock Fullness Distribution:")
    print(f"  Blocks ≥ 90% full: {high_blocks:,} ({high_blocks/len(df)*100:.2f}%)")
    print(f"  Blocks ≥ 95% full: {very_high_blocks:,} ({very_high_blocks/len(df)*100:.2f}%)")
    print(f"  Blocks ≥ 99% full: {full_blocks:,} ({full_blocks/len(df)*100:.2f}%)")
    
    if corr is not None:
        print("\nCorrelation with Bot Priority Fees:")
        print(f"  Correlation coefficient: {corr:.3f}")

def main():
    # Set up argument parser
    parser = setup_common_args('Analyze block fullness over time.')
    
    # Parse arguments
    args_dict = parse_args(parser, 'block_fullness.png')
    
    # Get block range
    start_block, end_block = get_block_range(args_dict)
    
    # Generate scatter output path by modifying the main output path
    output_path = args_dict['output']
    base_name, extension = os.path.splitext(output_path)
    scatter_output_path = f"{base_name}_scatter{extension}"
    
    # Run analysis
    analyze_block_fullness(
        start_block=start_block,
        end_block=end_block,
        window=args_dict.get('window', 50),
        output_path=output_path,
        scatter_output_path=scatter_output_path,
        max_points=args_dict.get('max_points', 1000)
    )

if __name__ == "__main__":
    main()
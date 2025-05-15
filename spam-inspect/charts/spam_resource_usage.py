import os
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

# Import from common modules
from common.chart_args import setup_common_args, parse_args, generate_output_path
from common.data_loader import get_comprehensive_dataframe, calculate_moving_averages
from common.chart_utils import (
    COLORS, create_figure, add_block_range_info, save_figure,
    add_axes_annotation, apply_chart_style, create_twin_axes, create_offset_twin_axes,
    add_correlation_info, plot_with_scatter_and_ma
)

# Set up logger
logger = setup_logger('spam_resource_usage')

def plot_spam_absolute_usage(df: pd.DataFrame, output_path: str, 
                            window: int = 50, title_suffix: str = "", include_da: bool = True):
    """
    Create a visualization showing the absolute values of resources consumed by spam transactions.
    
    Args:
        df: DataFrame with block statistics
        output_path: Path to save the output visualization
        window: Window size for moving averages
        title_suffix: Optional suffix to add to the plot title
        include_da: Whether to include data availability metrics
    """
    if df.empty:
        logger.warning("No data to plot.")
        return
    
    # Calculate moving averages for absolute values
    columns_for_ma = ['spam_gas', 'spam_fees', 'collective_impact'] if include_da else ['spam_gas', 'spam_fees']
    df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
    
    try:
        # Create figure with primary axis
        fig, ax1 = create_figure(figsize=(12, 7))
        
        # Plot spam gas on primary y-axis (in millions)
        ax1.set_xlabel('Block Number', fontsize=12, fontweight='bold')
        ax1.set_ylabel('Spam Gas Used (millions)', fontsize=12, fontweight='bold', color=COLORS['gas'])
        gas_in_millions = df_with_ma['ma_spam_gas'] / 1_000_000
        ax1.plot(df_with_ma.index, gas_in_millions, 
                color=COLORS['gas'], linewidth=2.5, label='Spam Gas (millions)')
        ax1.tick_params(axis='y', labelcolor=COLORS['gas'])
        
        # Create first secondary y-axis for spam fees
        ax2 = create_twin_axes(ax1, 'Spam Fees (ETH)', COLORS['fees'])
        ax2.plot(df_with_ma.index, df_with_ma['ma_spam_fees'], 
                color=COLORS['fees'], linewidth=2.5, label='Spam Fees (ETH)')
        
        # Create second secondary y-axis for DA usage (in KB)
        ax3 = None
        da_in_kb = None
        if include_da and 'ma_collective_impact' in df_with_ma.columns:
            ax3 = create_offset_twin_axes(ax1, 'Spam DA Usage (KB)', COLORS['da'], offset=60)
            da_in_kb = df_with_ma['ma_collective_impact'] / 1_024
            ax3.plot(df_with_ma.index, da_in_kb, 
                    color=COLORS['da'], linewidth=2.5, label='Spam DA (KB)')
        
        # Add title
        plt.title(f'Spam Transaction Resource Usage{title_suffix}', 
                fontsize=14, fontweight='bold', pad=15)
        
        # Add grid for better readability
        ax1.grid(True, linestyle='--', alpha=0.7)
        
        # Combine legends from all axes
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        lines3, labels3 = [], []
        if include_da and ax3 is not None:
            lines3, labels3 = ax3.get_legend_handles_labels()
        
        ax1.legend(lines1 + lines2 + lines3, labels1 + labels2 + labels3, 
                  loc='upper left', framealpha=0.9, facecolor='white', 
                  edgecolor='lightgray', fontsize=10)
        
        # Add block range info
        add_block_range_info(fig, df_with_ma.index.min(), df_with_ma.index.max(), actual_window)
        
        # Save the figure
        save_figure(fig, output_path)
        
        logger.info(f"Absolute usage plot saved to {output_path}")
    except Exception as e:
        logger.error(f"Error creating spam absolute usage plot: {str(e)}")
        import traceback
        traceback.print_exc()

def plot_spam_percentage_usage(df: pd.DataFrame, output_path: str, 
                              window: int = 50, title_suffix: str = "", include_da: bool = True):
    """
    Create a visualization showing the percentage of blockchain resources consumed by spam transactions.
    
    Args:
        df: DataFrame with block statistics
        output_path: Path to save the output visualization
        window: Window size for moving averages
        title_suffix: Optional suffix to add to the plot title
        include_da: Whether to include data availability metrics
    """
    if df.empty:
        logger.warning("No data to plot.")
        return
    
    # Calculate percentages if not already present
    if 'spam_gas_percentage' not in df.columns:
        df['spam_gas_percentage'] = (df['spam_gas'] / df['total_gas'] * 100).fillna(0)
    
    if 'spam_fee_percentage' not in df.columns:
        df['spam_fee_percentage'] = (df['spam_fees'] / df['total_fees'] * 100).fillna(0)
    
    if include_da and 'collective_impact' in df.columns and 'all_tx_da_size' in df.columns:
        if 'spam_da_percentage' not in df.columns:
            df['spam_da_percentage'] = (df['collective_impact'] / df['all_tx_da_size'] * 100).fillna(0)
    
    # Calculate moving averages
    columns_for_ma = ['spam_gas_percentage', 'spam_fee_percentage']
    if include_da and 'spam_da_percentage' in df.columns:
        columns_for_ma.append('spam_da_percentage')
        
    df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
    
    try:
        # Create the plot
        fig, ax = create_figure(figsize=(12, 7))
        
        # Plot the data with consistent colors
        ax.plot(df_with_ma.index, df_with_ma['ma_spam_gas_percentage'], 
                label='Gas Used %', color=COLORS['gas'], linewidth=2.5)
        ax.plot(df_with_ma.index, df_with_ma['ma_spam_fee_percentage'], 
                label='Fees Paid %', color=COLORS['fees'], linewidth=2.5)
        
        # Add DA percentage if included
        if include_da and 'ma_spam_da_percentage' in df_with_ma.columns:
            ax.plot(df_with_ma.index, df_with_ma['ma_spam_da_percentage'], 
                    label='DA Used %', color=COLORS['da'], linewidth=2.5)
        
        # Add a light fill below each line for better visibility
        ax.fill_between(df_with_ma.index, 0, df_with_ma['ma_spam_gas_percentage'], 
                        color=COLORS['gas'], alpha=0.1)
        ax.fill_between(df_with_ma.index, 0, df_with_ma['ma_spam_fee_percentage'], 
                        color=COLORS['fees'], alpha=0.1)
        
        if include_da and 'ma_spam_da_percentage' in df_with_ma.columns:
            ax.fill_between(df_with_ma.index, 0, df_with_ma['ma_spam_da_percentage'], 
                            color=COLORS['da'], alpha=0.1)
        
        # Set labels and title
        ax.set_xlabel('Block Number', fontsize=12, fontweight='bold')
        ax.set_ylabel('Percentage (%)', fontsize=12, fontweight='bold')
        title = f'Resources Consumed by Spam Transactions (Percentage){title_suffix}'
        if not include_da:
            title = f'Resources Consumed by Spam Transactions (Percentage, No DA){title_suffix}'
        ax.set_title(title, fontsize=14, fontweight='bold', pad=15)
        
        # Set y-axis limits
        percentage_columns = ['ma_spam_gas_percentage', 'ma_spam_fee_percentage']
        if include_da and 'ma_spam_da_percentage' in df_with_ma.columns:
            percentage_columns.append('ma_spam_da_percentage')
            
        max_value = df_with_ma[percentage_columns].max().max()
        ax.set_ylim(0, min(100, max_value * 1.1))
        
        # Add a grid
        ax.grid(True, linestyle='--', alpha=0.7)
        
        # Create a legend with a semi-transparent background
        legend = ax.legend(loc='upper right', framealpha=0.9, facecolor='white', 
                          edgecolor='lightgray', fontsize=10)
        
        # Add block range info
        add_block_range_info(fig, df_with_ma.index.min(), df_with_ma.index.max(), actual_window)
        
        # Save the figure
        save_figure(fig, output_path)
        
        logger.info(f"Percentage usage plot saved to {output_path}")
    except Exception as e:
        logger.error(f"Error creating spam percentage usage plot: {str(e)}")
        import traceback
        traceback.print_exc()

def print_spam_resource_summary(df: pd.DataFrame, include_da: bool = True):
    """Print summary statistics for the spam resource usage data."""
    logger.info("Spam Resource Usage Statistics:")
    logger.info("--------------------------------------------------")
    
    # Check if we have data
    if df.empty:
        logger.warning("No data available.")
        return
    
    # Calculate percentages if not already present
    if 'spam_gas_percentage' not in df.columns:
        df['spam_gas_percentage'] = (df['spam_gas'] / df['total_gas'] * 100).fillna(0)
    
    if 'spam_fee_percentage' not in df.columns:
        df['spam_fee_percentage'] = (df['spam_fees'] / df['total_fees'] * 100).fillna(0)
    
    if 'spam_da_percentage' not in df.columns:
        df['spam_da_percentage'] = (df['collective_impact'] / df['all_tx_da_size'] * 100).fillna(0)
    
    # Calculate overall statistics
    total_blocks = len(df)
    
    # Absolute values
    total_spam_gas = df['spam_gas'].sum()
    total_spam_fees = df['spam_fees'].sum()
    total_spam_da = df['collective_impact'].sum() if include_da else None
    
    # Average absolute values
    avg_spam_gas = df['spam_gas'].mean()
    avg_spam_fees = df['spam_fees'].mean()
    avg_spam_da = df['collective_impact'].mean() if include_da else None
    
    # Average percentages
    avg_spam_gas_pct = df['spam_gas_percentage'].mean()
    avg_spam_fee_pct = df['spam_fee_percentage'].mean()
    avg_spam_da_pct = df['spam_da_percentage'].mean() if include_da else None
    
    # Calculate recent averages (last 100 blocks)
    recent_stats = df.iloc[-100:] if len(df) >= 100 else df
    recent_spam_gas = recent_stats['spam_gas'].mean()
    recent_spam_fees = recent_stats['spam_fees'].mean()
    recent_spam_da = recent_stats['collective_impact'].mean() if include_da else None
    recent_spam_gas_pct = recent_stats['spam_gas_percentage'].mean()
    recent_spam_fee_pct = recent_stats['spam_fee_percentage'].mean()
    recent_spam_da_pct = recent_stats['spam_da_percentage'].mean() if include_da else None
    
    # Print statistics
    logger.info(f"Total Blocks: {total_blocks:,}")
    logger.info(f"Block Range: {df.index.min():,} - {df.index.max():,}")
    logger.info("")
    logger.info("Total Resource Usage by Spam Transactions:")
    logger.info(f"Gas Used: {total_spam_gas:,.0f} ({total_spam_gas/1_000_000:.2f} million)")
    logger.info(f"Fees Paid: {total_spam_fees:.6f} ETH")
    if include_da:
        logger.info(f"Data Availability: {total_spam_da:,.0f} bytes ({total_spam_da/1_024:.2f} KB)")
    logger.info("")
    logger.info("Average Resource Usage per Block by Spam Transactions:")
    logger.info(f"Gas Used: {avg_spam_gas:,.0f} ({avg_spam_gas_pct:.2f}%)")
    logger.info(f"Fees Paid: {avg_spam_fees:.6f} ETH ({avg_spam_fee_pct:.2f}%)")
    if include_da:
        logger.info(f"Data Availability: {avg_spam_da:,.0f} bytes ({avg_spam_da_pct:.2f}%)")
    logger.info("")
    logger.info("Recent Resource Usage by Spam Transactions (last 100 blocks):")
    logger.info(f"Gas Used: {recent_spam_gas:,.0f} ({recent_spam_gas_pct:.2f}%)")
    logger.info(f"Fees Paid: {recent_spam_fees:.6f} ETH ({recent_spam_fee_pct:.2f}%)")
    if include_da:
        logger.info(f"Data Availability: {recent_spam_da:,.0f} bytes ({recent_spam_da_pct:.2f}%)")
    
    # Print correlations
    logger.info("")
    logger.info("Correlations between Spam Resource Metrics:")
    logger.info(f"Gas vs Fees: {df['spam_gas'].corr(df['spam_fees']):.3f}")
    if include_da:
        logger.info(f"Gas vs DA: {df['spam_gas'].corr(df['collective_impact']):.3f}")
        logger.info(f"Fees vs DA: {df['spam_fees'].corr(df['collective_impact']):.3f}")

def analyze_spam_resource_usage(start_block: int = None, end_block: int = None, 
                               output_path: str = 'spam_resource_usage.png',
                               pct_output_path: str = 'spam_resource_percentage.png',
                               window: int = 50, max_points: int = 1000,
                               include_da: bool = True):
    """
    Analyze and visualize spam transaction resource usage.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the absolute values visualization
        pct_output_path: Path to save the percentage visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot
        include_da: Whether to include data availability metrics
    """
    logger.info(f"Analyzing spam resource usage for blocks {start_block or 'start'} to {end_block or 'end'}")
    
    # Load data using the comprehensive data loader
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=True,
        include_bot_metrics=False,
        include_da_metrics=include_da,
        include_block_variables=True,
        max_points=max_points
    )
    
    if df.empty:
        logger.warning("No data found for the specified block range.")
        return
    
    # Set block_number as index for plotting if not already
    if 'block_number' in df.columns and df.index.name != 'block_number':
        df = df.set_index('block_number')
    
    # Create title suffix based on block range
    title_suffix = ""
    if start_block is not None and end_block is not None:
        title_suffix = f" (Blocks {start_block:,} - {end_block:,})"
    elif start_block is not None:
        title_suffix = f" (From Block {start_block:,})"
    elif end_block is not None:
        title_suffix = f" (Until Block {end_block:,})"
    
    # Plot absolute values
    plot_spam_absolute_usage(df, output_path, window, title_suffix, include_da=include_da)
    
    # Plot percentages
    plot_spam_percentage_usage(df, pct_output_path, window, title_suffix, include_da=include_da)
    
    # Print summary statistics
    print_spam_resource_summary(df, include_da=include_da)

def main():
    """Main function to run the spam resource usage analysis."""
    # Set up argument parser
    parser = setup_common_args('Analyze spam transaction resource usage.')
    
    # Add DA toggle flag
    parser.add_argument('--no-da', action='store_true',
                       help='Exclude data availability metrics from charts')
    
    # Parse arguments
    args_dict = parse_args(parser, 'spam_resource_usage.png')
    
    # Get the value of the no-da flag
    include_da = not args_dict.get('no_da', False)
    
    # Generate output paths, appending "_no_da" if the flag is on
    output_path = args_dict['output']
    base_name, extension = os.path.splitext(output_path)
    
    if not include_da:
        base_name += "_no_da"
    
    output_path = f"{base_name}{extension}"
    pct_output_path = f"{base_name}_percentage{extension}"
    
    # Run analysis
    analyze_spam_resource_usage(
        start_block=args_dict.get('start'),
        end_block=args_dict.get('end'),
        window=args_dict.get('window', 50),
        output_path=output_path,
        pct_output_path=pct_output_path,
        max_points=args_dict.get('max_points', 1000),
        include_da=include_da
    )

if __name__ == "__main__":
    main()
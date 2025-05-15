#!/usr/bin/env python3
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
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
from common.chart_utils import (
    COLORS, create_figure, add_block_range_info, add_correlation_info, 
    create_twin_axes, add_horizontal_line, add_vertical_line, save_figure,
    plot_with_scatter_and_ma, add_axes_annotation, apply_chart_style, add_text_box
)

# Set up logger
logger = setup_logger('bot_analysis')

def analyze_bot_profile(bot_address: str, start_block: int = None, end_block: int = None, 
                       output_path: str = 'bot_analysis.png', window: int = 50, 
                       max_points: int = 1000):
    """
    Analyze and visualize metrics for a specific bot address:
    - Base fee per block
    - Bot's gas usage
    - Bot's fees (priority and base)
    - Bot's data availability usage
    
    Args:
        bot_address: The address of the bot to analyze
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot
    """
    logger.info(f"Analyzing bot profile for address: {bot_address}")
    logger.info(f"Block range: {start_block if start_block else 'earliest'} to {end_block if end_block else 'latest'}")
    
    # Normalize bot address (lowercase, with 0x prefix)
    bot_address = bot_address.lower()
    if not bot_address.startswith('0x'):
        bot_address = '0x' + bot_address
    
    # Fetch comprehensive block data with bot filtering
    df = get_comprehensive_dataframe(
        start_block=start_block,
        end_block=end_block,
        include_spam_metrics=False,
        include_bot_metrics=True,
        include_da_metrics=False,
        include_block_variables=True,
        bot_addresses=[bot_address],  # Filter for specific bot address
        max_points=None
    )
    
    if df.empty:
        logger.error(f"No data found for bot address {bot_address} in the specified block range.")
        return
    
    # Log available columns for debugging
    logger.info(f"Available columns in DataFrame: {df.columns.tolist()}")
    
    # Calculate moving averages for key metrics
    columns_for_ma = [
        'base_fee_gwei',          # Network base fee
        'bot_gas',                # Bot gas usage
    ]
    
    # Check and add fee columns if they exist
    if 'bot_priority_fees' in df.columns:
        columns_for_ma.append('bot_priority_fees')
    if 'bot_base_fees' in df.columns:
        columns_for_ma.append('bot_base_fees')
    
    # # Check and add DA column if it exists
    # if 'collective_impact' in df.columns:
    #     columns_for_ma.append('collective_impact')
    
    # Add total fees column if both fee components exist
    if 'bot_priority_fees' in df.columns and 'bot_base_fees' in df.columns:
        df['bot_total_fees'] = df['bot_priority_fees'] + df['bot_base_fees']
        columns_for_ma.append('bot_total_fees')
    
    # Calculate moving averages
    df_with_ma, actual_window = calculate_moving_averages(df, columns_for_ma, window)
    
    # Create visualization
    create_bot_profile_visualization(df_with_ma, bot_address, output_path, actual_window)

def create_bot_profile_visualization(df: pd.DataFrame, bot_address: str, 
                                    output_path: str, window: int):
    """
    Create a multi-panel visualization for bot profile metrics.
    
    Args:
        df: DataFrame with block data and bot metrics
        bot_address: Bot address
        output_path: Path to save the visualization
        window: Window size used for moving averages
    """
    logger.info("Creating bot profile visualization...")
    
    try:
        # Apply chart style
        apply_chart_style()
        
        # Create figure with 2 panels instead of 3 (removing the DA panel)
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 12), sharex=True, 
                                      gridspec_kw={'height_ratios': [3, 2]})
        
        # Panel 1: Base Fee and Bot Gas Usage
        # -------------------------------------------------------------
        # Plot base fee with scatter and moving average
        plot_with_scatter_and_ma(
            ax=ax1,
            df=df,
            x_col='block_number',
            y_col='base_fee_gwei',
            ma_col='ma_base_fee_gwei',
            color=COLORS['base_fee'],
            label=f'Base Fee (MA, window={window})',
            alpha=0.2,
            scatter_size=10
        )
        
        ax1.set_ylabel('Base Fee (Gwei)', fontsize=12, color=COLORS['base_fee'])
        ax1.tick_params(axis='y', labelcolor=COLORS['base_fee'])
        
        # Create secondary y-axis for bot gas usage
        ax1_2 = create_twin_axes(ax1, 'Bot Gas Usage (millions)', COLORS['gas'])
        
        # Convert gas values to millions for better readability
        gas_in_millions = df['ma_bot_gas'] / 1_000_000
        
        # Plot bot gas usage with moving average only (no scatter)
        ax1_2.plot(df['block_number'], gas_in_millions, 
                  color=COLORS['gas'], linewidth=2.5, 
                  label=f'Bot Gas Usage (MA, window={window})')
        
        # Add title
        ax1.set_title(f'Bot Profile for {bot_address}', fontsize=14, fontweight='bold')
        
        # Combine legends from both axes
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax1_2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left')
        
        # Panel 2: Bot Fee Breakdown
        # -------------------------------------------------------------
        # Plot priority fees if available
        if 'bot_priority_fees' in df.columns and 'ma_bot_priority_fees' in df.columns:
            ax2.plot(df['block_number'], df['ma_bot_priority_fees'], 
                    color=COLORS['fees'], linewidth=2.5, 
                    label=f'Priority Fees (MA, window={window})')
        
        # Plot base fees paid if available
        if 'bot_base_fees' in df.columns and 'ma_bot_base_fees' in df.columns:
            ax2.plot(df['block_number'], df['ma_bot_base_fees'], 
                    color=COLORS['base_fee'], linewidth=2.5, 
                    label=f'Base Fees (MA, window={window})')
        
        ax2.set_ylabel('Fee Amount (ETH)', fontsize=12)
        ax2.legend(loc='upper left')
        ax2.set_title('Bot Fee Breakdown', fontsize=12, fontweight='bold')
        
        # Set common x-axis label
        ax2.set_xlabel('Block Number', fontsize=12)
        
        # Add grids to all panels
        ax1.grid(True, linestyle='--', alpha=0.3)
        ax2.grid(True, linestyle='--', alpha=0.3)
        
        # Add block range info
        add_block_range_info(fig, df['block_number'].min(), df['block_number'].max(), window)
        
        # Add statistics about the bot
        blocks_with_activity = (df['bot_gas'] > 0).sum()
        total_gas_used = df['bot_gas'].sum()
        
        stats_text = f"Stats Summary:\nActive Blocks: {blocks_with_activity} ({blocks_with_activity/len(df)*100:.1f}% of blocks)\nTotal Gas Used: {total_gas_used:,.0f}"
        
        # Add fee stats if available with correct units (ETH)
        if 'bot_total_fees' in df.columns:
            # Convert from Gwei to ETH (1 ETH = 10^9 Gwei)
            total_fees_paid_eth = df['bot_total_fees'].sum()
            stats_text += f"\nTotal Fees Paid: {total_fees_paid_eth:.6f} ETH"
        
        add_text_box(
            fig, 
            stats_text, 
            position=(0.98, 0.95),
            ha='right', 
            va='top'
        )
        
        # Adjust layout - replace tight_layout with more specific adjustments
        plt.subplots_adjust(top=0.95, hspace=0.2, left=0.1, right=0.9, bottom=0.08)
        
        # Save the figure
        save_figure(fig, output_path)
        
        logger.info(f"Saved bot profile visualization to {output_path}")
    except Exception as e:
        logger.error(f"Error creating bot profile visualization: {str(e)}")
        import traceback
        traceback.print_exc()

def main():
    # Set up argument parser
    parser = setup_common_args('Analyze metrics for a specific bot address.')
    
    # Add bot address argument
    parser.add_argument('--address', '-a', type=str, required=True,
                        help='Bot address to analyze (with or without 0x prefix)')
    
    # Parse arguments
    args_dict = parse_args(parser, 'bot_analysis.png')
    
    # Generate output path
    output_path = generate_output_path(args_dict, f"bot_analysis_{args_dict['address']}.png")
    
    # Run analysis
    analyze_bot_profile(
        bot_address=args_dict['address'],
        start_block=args_dict.get('start'),
        end_block=args_dict.get('end'),
        window=args_dict.get('window', 50),
        output_path=output_path,
        max_points=args_dict.get('max_points', 1000)
    )

if __name__ == "__main__":
    main()

import pandas as pd
import matplotlib.pyplot as plt
from typing import Dict, List, Optional, Tuple
import numpy as np
import os
from utils.connection_factory import get_read_connection, release_connection

# Default path for block date mapping
DEFAULT_MAPPING_CSV = 'block_date_mapping.csv'

def load_and_prepare_data_from_db(start_block: int = None, end_block: int = None, 
                                 chunk_size: int = 10000) -> pd.DataFrame:
    """
    Load transaction data from the database and prepare it for analysis.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        chunk_size: Number of blocks to process in each chunk
    
    Returns:
        DataFrame with block statistics
    """
    conn = get_read_connection()
    
    try:
        # Build query conditions
        conditions = []
        params = []
        
        if start_block is not None:
            conditions.append("block_number >= %s")
            params.append(start_block)
        
        if end_block is not None:
            conditions.append("block_number <= %s")
            params.append(end_block)
        
        where_clause = " AND ".join(conditions)
        if where_clause:
            where_clause = "WHERE " + where_clause
        
        # Get all blocks in the range
        cursor = conn.cursor()
        cursor.execute(f"SELECT DISTINCT block_number FROM tx_analysis {where_clause} ORDER BY block_number", params)
        blocks = [row[0] for row in cursor.fetchall()]
        
        if not blocks:
            print("No blocks found in the specified range.")
            return pd.DataFrame()
        
        print(f"Found {len(blocks):,} blocks in the specified range.")
        
        # Process in chunks to avoid memory issues
        block_stats = []
        
        for i in range(0, len(blocks), chunk_size):
            chunk_blocks = blocks[i:i+chunk_size]
            min_block = min(chunk_blocks)
            max_block = max(chunk_blocks)
            
            print(f"Processing blocks {min_block:,} to {max_block:,} ({len(chunk_blocks):,} blocks)...")
            
            # Get total transactions per block
            cursor.execute(f"""
                SELECT block_number, COUNT(*) as tx_count, 
                       SUM(gas_used) as gas_used, 
                       SUM(base_fee_paid + priority_fee_paid) as fees_paid
                FROM tx_analysis
                WHERE block_number BETWEEN %s AND %s
                GROUP BY block_number
                ORDER BY block_number
            """, (min_block, max_block))
            
            total_stats = {}
            for row in cursor.fetchall():
                block_num, tx_count, gas_used, fees_paid = row
                total_stats[block_num] = {
                    'total_tx': tx_count,
                    'total_gas': gas_used or 0,  # Handle NULL
                    'total_fees': fees_paid or 0  # Handle NULL
                }
            
            # Get bot transactions per block
            cursor.execute(f"""
                SELECT block_number, COUNT(*) as tx_count, 
                       SUM(gas_used) as gas_used, 
                       SUM(base_fee_paid + priority_fee_paid) as fees_paid
                FROM tx_analysis
                WHERE block_number BETWEEN %s AND %s AND is_spam = 1
                GROUP BY block_number
                ORDER BY block_number
            """, (min_block, max_block))
            
            bot_stats = {}
            for row in cursor.fetchall():
                block_num, tx_count, gas_used, fees_paid = row
                bot_stats[block_num] = {
                    'bot_tx': tx_count,
                    'bot_gas': gas_used or 0,  # Handle NULL
                    'bot_fees': fees_paid or 0  # Handle NULL
                }
            
            # Combine the stats
            for block_num in total_stats:
                stats = {
                    'block_number': block_num,
                    'total_tx': total_stats[block_num]['total_tx'],
                    'total_gas': total_stats[block_num]['total_gas'],
                    'total_fees': total_stats[block_num]['total_fees'],
                    'bot_tx': bot_stats.get(block_num, {}).get('bot_tx', 0),
                    'bot_gas': bot_stats.get(block_num, {}).get('bot_gas', 0),
                    'bot_fees': bot_stats.get(block_num, {}).get('bot_fees', 0)
                }
                block_stats.append(stats)
        
        # Convert to DataFrame
        df = pd.DataFrame(block_stats)
        
        if df.empty:
            return df
        
        # Set block_number as index
        df = df.set_index('block_number')
        
        # Calculate percentages, handling zero denominators
        df['bot_tx_percentage'] = (df['bot_tx'] / df['total_tx']) * 100
        df['bot_gas_percentage'] = (df['bot_gas'] / df['total_gas']) * 100
        
        # For fee percentage, skip blocks with zero total fees
        df['bot_fee_percentage'] = 0.0  # Default value
        mask = df['total_fees'] > 0  # Only calculate for blocks with non-zero fees
        df.loc[mask, 'bot_fee_percentage'] = (df.loc[mask, 'bot_fees'] / df.loc[mask, 'total_fees']) * 100
        
        # Add debugging info
        zero_total_tx = (df['total_tx'] == 0).sum()
        zero_total_gas = (df['total_gas'] == 0).sum()
        zero_total_fees = (df['total_fees'] == 0).sum()
        
        print("\nData preparation diagnostics:")
        print(f"Total blocks loaded: {len(df)}")
        print(f"Zero values - Total TX: {zero_total_tx}, Total Gas: {zero_total_gas}, Total Fees: {zero_total_fees}")
        print(f"Blocks with zero fees will show 0% for bot fee percentage instead of NaN")
        
        if zero_total_fees > 0:
            print(f"Found {zero_total_fees} blocks with zero total fees (these will show as 0% bot fee)")
        
        return df
    
    finally:
        release_connection(conn)

def filter_deposit_blocks(df: pd.DataFrame) -> pd.DataFrame:
    """Filter out deposit-only blocks from a dataframe."""
    # Identify deposit-only blocks
    block_tx_counts = df.groupby('block_number').size()
    single_tx_blocks = block_tx_counts[block_tx_counts == 1].index
    
    # Among single-tx blocks, check if the transaction is to the deposit contract
    deposit_contract = '0x4200000000000000000000000000000000000015'
    deposit_only_blocks = []
    
    for block in single_tx_blocks:
        block_txs = df[df['block_number'] == block]
        if all(block_txs['to_address'] == deposit_contract):
            deposit_only_blocks.append(block)
    
    # Filter out deposit-only blocks
    return df[~df['block_number'].isin(deposit_only_blocks)]

def calculate_block_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate statistics for each block."""
    # Group by block number
    block_stats = df.groupby('block_number').agg({
        'is_spam': ['count', lambda x: x.sum()],  # Total txs and bot txs
        'gas_used': ['sum', lambda x: x[df['is_spam']].sum()],  # Total gas and bot gas
        'total_fee': ['sum', lambda x: x[df['is_spam']].sum()]  # Total fees and bot fees
    })
    
    # Flatten column names
    block_stats.columns = [
        'total_txs', 'bot_txs',
        'total_gas', 'bot_gas',
        'total_fees', 'bot_fees'
    ]
    
    # Calculate percentages
    block_stats['bot_tx_percentage'] = (block_stats['bot_txs'] / block_stats['total_txs']) * 100
    block_stats['bot_gas_percentage'] = (block_stats['bot_gas'] / block_stats['total_gas']) * 100
    block_stats['bot_fee_percentage'] = (block_stats['bot_fees'] / block_stats['total_fees']) * 100
    
    return block_stats

def plot_block_stats(block_stats: pd.DataFrame,
                    output_path: str = 'block_stats.png',
                    window: int = 10,
                    title_suffix: str = "",
                    max_points: int = 1000,
                    date: str = None):
    """
    Create a single visualization of block statistics with moving averages,
    downsampling if needed. Plots three lines (Transaction %, Gas %, Fee %)
    on one set of axes, all percentages on a [0,100] range.
    """
    # Calculate moving averages
    ma_tx = block_stats['bot_tx_percentage'].rolling(window=window, center=True).mean()
    ma_gas = block_stats['bot_gas_percentage'].rolling(window=window, center=True).mean()
    ma_fee = block_stats['bot_fee_percentage'].rolling(window=window, center=True).mean()
    
    # Get the actual min and max block numbers for reference
    min_block = block_stats.index.min()
    max_block = block_stats.index.max()
    
    # Downsample if there are too many points
    num_points = len(block_stats)
    if num_points > max_points:
        print(f"Downsampling from {num_points} to {max_points} points for plotting...")
        step = num_points // max_points
        indices = range(0, num_points, step)
        
        # Create downsampled series
        ma_tx = ma_tx.iloc[indices]
        ma_gas = ma_gas.iloc[indices]
        ma_fee = ma_fee.iloc[indices]
        
        # Get block numbers for x-axis labels
        block_numbers = [block_stats.index[i] for i in indices]
    else:
        block_numbers = block_stats.index
    
    # Set up a clean, minimal style
    plt.rcParams.update({
        'figure.facecolor': 'white',
        'axes.facecolor': 'white',
        'axes.grid': False,
        'axes.edgecolor': 'black',
        'axes.linewidth': 1.0,
        'font.size': 10,
        'lines.linewidth': 2.0,
    })
    
    fig, ax = plt.subplots(1, 1, figsize=(10, 6))
    
    # Convert index to numeric for plotting
    x = range(len(ma_tx))
    
    # Plot all three lines on the same axes
    # ax.plot(x, ma_tx, label='Bot Transaction %', color='#ff7f0e', alpha=0.8) # orange
    ax.plot(x, ma_gas, label='Bot Gas %', color='#d62728', alpha=0.8) # red
    ax.plot(x, ma_fee, label='Bot Fee %', color='#aec7e8', alpha=0.8) # blue
    
    # Title and axes
    ax.set_title(f'Bot Activity Over Time{title_suffix}', pad=10, fontsize=13, fontweight='bold')
    ax.set_ylabel('Percentage (%)')
    ax.set_ylim(0, 100)
    
    # Add a light grid
    ax.grid(True, which='both', linestyle='--', alpha=0.2)
    
    # Create a legend
    ax.legend(frameon=False)
    
    # Label the x-axis
    ax.set_xlabel('Block Number')
    
    # Create ticks/labels for a few key points along the x-axis
    if len(x) > 0:
        # Choose how many x-ticks to show (e.g., up to 5)
        num_ticks = min(5, len(x))
        
        if num_ticks >= 2:
            tick_indices = [0]  # first point
            
            if num_ticks > 2:
                middle_ticks = [
                    int(i * (len(x) - 1) / (num_ticks - 1)) 
                    for i in range(1, num_ticks - 1)
                ]
                tick_indices.extend(middle_ticks)
            
            tick_indices.append(len(x) - 1)  # last point
            
            block_labels = []
            for i in tick_indices:
                if i == 0:
                    block_labels.append(str(min_block))
                elif i == len(x) - 1:
                    block_labels.append(str(max_block))
                else:
                    block_labels.append(str(block_numbers[i]))
            
            ax.set_xticks([i for i in tick_indices])
            ax.set_xticklabels(block_labels, rotation=45)
    
    # Add a note about the window size
    fig.text(0.02, 0.01, f"Moving average window: {window} blocks", fontsize=8, color='gray')
    # Add a note about the actual block range
    fig.text(0.98, 0.01, f"Block range: {min_block} - {max_block}", fontsize=8, color='gray', ha='right')
    
    plt.tight_layout()
    print(f"Saving plot to {output_path}...")
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    # Optionally open the saved image file
    # open_image(output_path)


def print_summary_stats(block_stats: pd.DataFrame, date: str = None):
    """Print summary statistics for the block data."""
    print("\nOverall Statistics:")
    print("--------------------------------------------------")
    
    # Check if we have data
    if block_stats.empty:
        print("No data available.")
        return
    
    # Get date string if provided
    date_str = f" for {date}" if date else ""
    
    # Calculate overall statistics
    total_txs = block_stats['total_tx'].sum()  # Changed from 'total_txs' to 'total_tx'
    total_gas = block_stats['total_gas'].sum()
    total_fees = block_stats['total_fees'].sum()
    
    bot_txs = block_stats['bot_tx'].sum()  # May need to change this too if it's also misnamed
    bot_gas = block_stats['bot_gas'].sum()
    bot_fees = block_stats['bot_fees'].sum()
    
    # Calculate percentages
    bot_tx_pct = (bot_txs / total_txs) * 100 if total_txs > 0 else 0
    bot_gas_pct = (bot_gas / total_gas) * 100 if total_gas > 0 else 0
    bot_fee_pct = (bot_fees / total_fees) * 100 if total_fees > 0 else 0
    
    # Print statistics
    print(f"Total Blocks{date_str}: {len(block_stats):,}")
    print(f"Total Transactions: {total_txs:,}")
    print(f"Total Gas Used: {total_gas:,}")
    print(f"Total Fees Paid: {total_fees:.4f} ETH")
    print()
    print(f"Bot Transactions: {bot_txs:,} ({bot_tx_pct:.2f}%)")
    print(f"Bot Gas Used: {bot_gas:,} ({bot_gas_pct:.2f}%)")
    print(f"Bot Fees Paid: {bot_fees:.4f} ETH ({bot_fee_pct:.2f}%)")

def ensure_block_date_mapping(start_block: int, end_block: int, mapping_csv: str = DEFAULT_MAPPING_CSV) -> pd.DataFrame:
    """
    Ensures that a block date mapping exists and covers the requested block range.
    If the mapping doesn't exist or doesn't cover the full range, it will be created or extended.
    
    Args:
        start_block: Start block number
        end_block: End block number
        mapping_csv: Path to the mapping CSV file
        
    Returns:
        DataFrame containing the block date mapping
    """
    from utils.block_date_mapper import load_block_date_mapping, generate_block_date_mapping
    
    # Check if mapping file exists
    if not os.path.exists(mapping_csv):
        print(f"Block date mapping file not found. Generating mapping for blocks {start_block} to {end_block}...")
        generate_block_date_mapping(
            start_block=start_block,
            end_block=end_block,
            output_path=mapping_csv
        )
        return load_block_date_mapping(mapping_csv)
    
    # Load existing mapping
    mapping_df = load_block_date_mapping(mapping_csv)
    
    if mapping_df.empty:
        print(f"Existing mapping is empty. Generating new mapping for blocks {start_block} to {end_block}...")
        generate_block_date_mapping(
            start_block=start_block,
            end_block=end_block,
            output_path=mapping_csv
        )
        return load_block_date_mapping(mapping_csv)
    
    # Check if the mapping covers our range
    min_block = mapping_df['first_block'].min()
    max_block = mapping_df['last_block'].max()
    
    # If our range is fully covered, return the mapping
    if start_block >= min_block and end_block <= max_block:
        print(f"Using existing block date mapping (covers blocks {min_block} to {max_block})")
        return mapping_df
    
    # If we need to extend the mapping
    print(f"Existing mapping covers blocks {min_block} to {max_block}, but requested range is {start_block} to {end_block}")
    
    # Determine which parts need to be extended
    new_start = min(start_block, min_block)
    new_end = max(end_block, max_block)
    
    if new_start < min_block:
        print(f"Extending mapping to include earlier blocks ({new_start} to {min_block-1})...")
    
    if new_end > max_block:
        print(f"Extending mapping to include later blocks ({max_block+1} to {new_end})...")
    
    # Generate new mapping for the extended range
    temp_csv = f"{mapping_csv}.temp"
    generate_block_date_mapping(
        start_block=new_start,
        end_block=new_end,
        output_path=temp_csv
    )
    
    # Load the new mapping
    new_mapping_df = load_block_date_mapping(temp_csv)
    
    # Merge the mappings (keep the old data where it exists, add the new data)
    merged_mapping = pd.concat([mapping_df, new_mapping_df])
    merged_mapping = merged_mapping.drop_duplicates(subset=['date']).sort_values('date')
    
    # Save the merged mapping
    merged_mapping.to_csv(mapping_csv, index=False)
    
    # Clean up the temporary file
    if os.path.exists(temp_csv):
        os.remove(temp_csv)
    
    print(f"Updated block date mapping now covers blocks {merged_mapping['first_block'].min()} to {merged_mapping['last_block'].max()}")
    return merged_mapping

def analyze_stats(window: int = None, start_block: int = None, 
                 end_block: int = None, output_path: str = 'block_stats.png', 
                 chunk_size: int = 10000, max_plot_points: int = 1000,
                 daily: bool = False, mapping_csv: str = DEFAULT_MAPPING_CSV,
                 output_dir: str = 'daily_stats', daily_averages: bool = True):
    """
    Analyze transaction statistics and generate visualizations.
    
    Args:
        window: Window size for moving averages
        start_block: Starting block number
        end_block: Ending block number
        output_path: Path to save the output visualization
        chunk_size: Number of blocks to process in each chunk
        max_plot_points: Maximum number of points to plot
        daily: Whether to generate daily statistics
        mapping_csv: Path to block-date mapping CSV
        output_dir: Directory to save daily statistics
        daily_averages: Whether to plot daily averages instead of block-by-block data
    """
    # Generate a filename with block range if start and end blocks are provided
    if start_block is not None and end_block is not None:
        # Extract the directory and base filename
        output_dir_path = os.path.dirname(output_path)
        if not output_dir_path:
            output_dir_path = '.'
        
        # Create a new filename with block range
        base_name = 'block_stats'
        extension = '.png'
        if os.path.basename(output_path) != 'block_stats.png':
            base_name, extension = os.path.splitext(os.path.basename(output_path))
        
        output_path = os.path.join(output_dir_path, f"{base_name}_{start_block}_{end_block}{extension}")
    
    # Handle daily analysis if requested
    if daily:
        try:
            # Ensure we have block-date mapping for the requested range
            mapping_df = ensure_block_date_mapping(start_block, end_block, mapping_csv)
            
            # Filter mapping to the requested block range
            filtered_mapping = mapping_df.copy()
            if start_block is not None:
                filtered_mapping = filtered_mapping[filtered_mapping['last_block'] >= start_block]
            if end_block is not None:
                filtered_mapping = filtered_mapping[filtered_mapping['first_block'] <= end_block]
            
            if filtered_mapping.empty:
                print("No dates found in the specified block range.")
                return
            
            # For daily averages, we'll collect stats for each day
            daily_stats_list = []
            
            for _, row in filtered_mapping.iterrows():
                date = row['date']
                day_start_block = max(row['first_block'], start_block) if start_block is not None else row['first_block']
                day_end_block = min(row['last_block'], end_block) if end_block is not None else row['last_block']
                
                print(f"Loading data for {date} (blocks {day_start_block} to {day_end_block})...")
                
                # Load data for this day
                day_stats = load_and_prepare_data_from_db(day_start_block, day_end_block, chunk_size)
                
                if day_stats.empty:
                    print(f"No transaction data found for {date}.")
                    continue
                
                # Calculate daily averages
                daily_avg = {
                    'date': date,
                    'bot_tx_percentage': day_stats['bot_tx_percentage'].mean(),
                    'bot_gas_percentage': day_stats['bot_gas_percentage'].mean(),
                    'bot_fee_percentage': day_stats['bot_fee_percentage'].mean(),
                    'total_tx': day_stats['total_tx'].sum(),
                    'total_gas': day_stats['total_gas'].sum(),
                    'total_fees': day_stats['total_fees'].sum(),
                    'bot_tx': day_stats['bot_tx'].sum(),
                    'bot_gas': day_stats['bot_gas'].sum(),
                    'bot_fees': day_stats['bot_fees'].sum(),
                    'block_count': len(day_stats)
                }
                
                daily_stats_list.append(daily_avg)
                print(f"Processed {date}: Bot TX: {daily_avg['bot_tx_percentage']:.2f}%, Gas: {daily_avg['bot_gas_percentage']:.2f}%, Fees: {daily_avg['bot_fee_percentage']:.2f}%")
            
            # Convert to DataFrame and sort by date
            daily_df = pd.DataFrame(daily_stats_list)
            if daily_df.empty:
                print("No data found for any day in the specified range.")
                return
            
            daily_df = daily_df.sort_values('date')
            
            # Plot daily averages
            plot_daily_averages(daily_df, output_path)
            
            # Print overall summary
            print_daily_summary(daily_df)
            return
            
        except ImportError:
            print("Warning: block_date_mapper module not found. Falling back to regular analysis.")
    
    # Regular block-based analysis (non-daily)
    print(f"Analyzing blocks from {start_block or 'start'} to {end_block or 'end'}...")
    print(f"Output will be saved to: {output_path}")
    
    block_stats = load_and_prepare_data_from_db(start_block, end_block, chunk_size)
    
    if block_stats.empty:
        print("No transaction data found in the specified block range.")
        return
    
    # Dynamically adjust window size if not explicitly provided
    if window is None:
        print("No window size provided, automatically selecting window size...")
        # Calculate window size based on number of blocks
        # Rule of thumb: ~5% of total blocks, with min of 2 and max of 100
        num_blocks = len(block_stats)
        window = max(2, min(100, int(num_blocks * 0.05)))
        print(f"Automatically selected window size: {window} blocks")
    else:
        print(f"Window: {window}")
    
    # Update plot title if using block range
    title_suffix = ""
    if start_block is not None and end_block is not None:
        title_suffix = f" (Blocks {start_block:,} - {end_block:,})"
    elif start_block is not None:
        title_suffix = f" (From Block {start_block:,})"
    elif end_block is not None:
        title_suffix = f" (Until Block {end_block:,})"
    
    plot_block_stats(block_stats, output_path=output_path, window=window, 
                    title_suffix=title_suffix, max_points=max_plot_points)
    print_summary_stats(block_stats)

def plot_daily_averages(daily_df: pd.DataFrame, output_path: str = 'daily_averages.png'):
    """
    Plot daily average statistics.
    
    Args:
        daily_df: DataFrame containing daily statistics
        output_path: Path to save the output visualization
    """
    # Set up a clean, minimal style
    plt.rcParams.update({
        'figure.facecolor': 'white',
        'axes.facecolor': 'white',
        'axes.grid': False,
        'axes.edgecolor': 'black',
        'axes.linewidth': 1.0,
        'font.size': 10,
        'lines.linewidth': 2.0,
    })
    
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12, 10))
    
    # Convert dates to datetime for better x-axis formatting
    daily_df['date'] = pd.to_datetime(daily_df['date'])
    
    # Plot transaction percentages
    ax1.plot(daily_df['date'], daily_df['bot_tx_percentage'], 
            marker='o', linestyle='-', color='#ff7f0e', alpha=0.7)
    ax1.set_title('Daily Average Bot Transaction Percentage', pad=10)
    ax1.set_ylabel('Percentage')
    ax1.set_ylim(0, min(100, daily_df['bot_tx_percentage'].max() * 1.2))
    ax1.spines['top'].set_visible(False)
    ax1.spines['right'].set_visible(False)
    
    # Plot gas usage percentages
    ax2.plot(daily_df['date'], daily_df['bot_gas_percentage'], 
            marker='o', linestyle='-', color='#2ca02c', alpha=0.7)
    ax2.set_title('Daily Average Bot Gas Usage Percentage', pad=10)
    ax2.set_ylabel('Percentage')
    ax2.set_ylim(0, min(100, daily_df['bot_gas_percentage'].max() * 1.2))
    ax2.spines['top'].set_visible(False)
    ax2.spines['right'].set_visible(False)
    
    # Plot fee percentages
    ax3.plot(daily_df['date'], daily_df['bot_fee_percentage'], 
            marker='o', linestyle='-', color='#d62728', alpha=0.7)
    ax3.set_title('Daily Average Bot Fee Percentage', pad=10)
    ax3.set_ylabel('Percentage')
    ax3.set_xlabel('Date')
    ax3.set_ylim(0, min(100, daily_df['bot_fee_percentage'].max() * 1.2))
    ax3.spines['top'].set_visible(False)
    ax3.spines['right'].set_visible(False)
    
    # Add a light horizontal grid to all plots
    for ax in [ax1, ax2, ax3]:
        ax.grid(True, axis='y', linestyle='--', alpha=0.2)
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter('%Y-%m-%d'))
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha='right')
    
    # Add date range to the figure
    start_date = daily_df['date'].min().strftime('%Y-%m-%d')
    end_date = daily_df['date'].max().strftime('%Y-%m-%d')
    fig.text(0.98, 0.01, f"Date range: {start_date} to {end_date}", fontsize=8, color='gray', ha='right')
    
    plt.tight_layout()
    print(f"Saving daily averages plot to {output_path}...")
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    # Open the saved image file
    open_image(output_path)

def print_daily_summary(daily_df: pd.DataFrame):
    """Print summary of daily statistics."""
    print("\nDaily Statistics Summary:")
    print("--------------------------------------------------")
    
    # Check if we have data
    if daily_df.empty:
        print("No data available.")
        return
    
    # Calculate overall statistics
    total_blocks = daily_df['block_count'].sum()
    total_txs = daily_df['total_tx'].sum()
    total_gas = daily_df['total_gas'].sum()
    total_fees = daily_df['total_fees'].sum()
    
    bot_txs = daily_df['bot_tx'].sum()
    bot_gas = daily_df['bot_gas'].sum()
    bot_fees = daily_df['bot_fees'].sum()
    
    # Calculate percentages
    bot_tx_pct = (bot_txs / total_txs) * 100 if total_txs > 0 else 0
    bot_gas_pct = (bot_gas / total_gas) * 100 if total_gas > 0 else 0
    bot_fee_pct = (bot_fees / total_fees) * 100 if total_fees > 0 else 0
    
    # Print statistics
    print(f"Date Range: {daily_df['date'].min().strftime('%Y-%m-%d')} to {daily_df['date'].max().strftime('%Y-%m-%d')}")
    print(f"Total Days: {len(daily_df)}")
    print(f"Total Blocks: {total_blocks:,}")
    print(f"Total Transactions: {total_txs:,}")
    print(f"Total Gas Used: {total_gas:,}")
    print(f"Total Fees Paid: {total_fees:.4f} ETH")
    print()
    print(f"Bot Transactions: {bot_txs:,} ({bot_tx_pct:.2f}%)")
    print(f"Bot Gas Used: {bot_gas:,} ({bot_gas_pct:.2f}%)")
    print(f"Bot Fees Paid: {bot_fees:.4f} ETH ({bot_fee_pct:.2f}%)")
    print()
    
    # Print daily averages
    print("Daily Averages:")
    print(f"Bot Transaction %: {daily_df['bot_tx_percentage'].mean():.2f}%")
    print(f"Bot Gas Usage %: {daily_df['bot_gas_percentage'].mean():.2f}%")
    print(f"Bot Fee %: {daily_df['bot_fee_percentage'].mean():.2f}%")

def open_image(image_path: str):
    """
    Open an image file with the default system viewer.
    
    Args:
        image_path: Path to the image file
    """
    import platform
    import subprocess
    
    try:
        # Check if the file exists
        if not os.path.exists(image_path):
            print(f"Warning: Cannot open image - file not found: {image_path}")
            return
            
        # Open the image with the default application based on the operating system
        system = platform.system()
        
        if system == 'Darwin':  # macOS
            subprocess.call(('open', image_path))
        elif system == 'Windows':
            os.startfile(image_path)
        else:  # Linux and other Unix-like systems
            subprocess.call(('xdg-open', image_path))
            
        print(f"Opened image: {image_path}")
    except Exception as e:
        print(f"Error opening image: {e}") 
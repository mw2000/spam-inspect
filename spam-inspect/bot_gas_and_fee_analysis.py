import os
import json
import zlib
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict, Tuple, Optional
import psycopg2
from psycopg2.extras import execute_values

# Import necessary utilities from your existing codebase
from utils.connection_factory import get_read_connection, get_write_connection, release_connection
from utils.logger import setup_logger

# Set up logger
logger = setup_logger('bot_metrics_chart')

def decompress_data(data: bytes) -> str:
    """Decompress BYTEA to JSON string"""
    return zlib.decompress(data).decode()

def analyze_bot_metrics(start_block: int = None, end_block: int = None, 
                        output_path: str = 'bot_metrics_chart.png',
                        window: int = 50, max_points: int = 1000):
    """
    Create a comprehensive chart showing base fee, bot gas usage, and bot fees.
    
    Args:
        start_block: Optional starting block number
        end_block: Optional ending block number
        output_path: Path to save the output visualization
        window: Window size for moving averages
        max_points: Maximum number of points to plot
    """
    logger.info(f"Analyzing bot metrics for blocks {start_block or 'start'} to {end_block or 'end'}")
    conn = get_read_connection()
    
    try:
        # Build query conditions
        conditions = []
        params = []
        
        if start_block is not None:
            conditions.append("ta.block_number >= %s")
            params.append(start_block)
        
        if end_block is not None:
            conditions.append("ta.block_number <= %s")
            params.append(end_block)
        
        where_clause = " AND ".join(conditions)
        if where_clause:
            where_clause = "WHERE " + where_clause
        
        # First query to get block stats
        block_stats_query = f"""
            SELECT 
                ta.block_number,
                SUM(ta.gas_used) AS total_gas,
                SUM(CASE WHEN ta.is_spam = 1 THEN ta.gas_used ELSE 0 END) AS bot_gas,
                SUM(ta.base_fee_paid + ta.priority_fee_paid + ta.l1_fee) AS total_fees,
                SUM(CASE WHEN ta.is_spam = 1 THEN ta.base_fee_paid + ta.priority_fee_paid + ta.l1_fee ELSE 0 END) AS bot_fees
            FROM tx_analysis ta
            {where_clause}
            GROUP BY ta.block_number
        """
        cursor = conn.cursor()
        cursor.execute(block_stats_query, params)
        
        # Store results in a dictionary for later joining
        block_stats = {}
        for row in cursor.fetchall():
            block_num, total_gas, bot_gas, total_fees, bot_fees = row
            if total_gas and total_gas > 0:
                block_stats[block_num] = {
                    'total_gas': float(total_gas),
                    'bot_gas': float(bot_gas),
                    'total_fees': float(total_fees),
                    'bot_fees': float(bot_fees)
                }
        
        if not block_stats:
            logger.warning("No blocks with transaction data found in the specified range.")
            return
        
        # Now get block data for blocks that have stats
        block_list = list(block_stats.keys())
        placeholders = ','.join(['%s'] * len(block_list))
        
        block_data_query = f"""
            SELECT block_number, block_txs
            FROM block_data
            WHERE block_number IN ({placeholders})
        """
        cursor.execute(block_data_query, block_list)
        
        # Process results
        logger.info("Processing query results...")
        blocks = []
        for row in cursor.fetchall():
            block_num, block_txs_compressed = row
            
            # Skip if we don't have stats for this block (shouldn't happen)
            if block_num not in block_stats:
                continue
                
            # Decompress and parse block data to get base fee
            block_json = decompress_data(block_txs_compressed)
            block_data = json.loads(block_json)
            
            # Extract base fee (convert from wei to gwei)
            base_fee_wei = int(block_data.get('baseFeePerGas', '0x0'), 16)
            base_fee_gwei = base_fee_wei / 1e9
            
            # Get stats for this block
            total_gas = block_stats[block_num]['total_gas']
            bot_gas = block_stats[block_num]['bot_gas']
            total_fees = block_stats[block_num]['total_fees']
            bot_fees = block_stats[block_num]['bot_fees']
            
            blocks.append({
                'block_number': block_num,
                'base_fee_gwei': float(base_fee_gwei),
                'total_gas': float(total_gas),
                'bot_gas': float(bot_gas),
                'total_fees': float(total_fees),
                'bot_fees': float(bot_fees)
            })
        
        if not blocks:
            logger.warning("No blocks with valid data found in the specified range.")
            return
            
        # Convert to DataFrame and sort by block number
        df = pd.DataFrame(blocks)
        df = df.sort_values('block_number')
        logger.info(f"Processed {len(df)} blocks with valid data")
        
        # Calculate moving averages
        window_size = min(window, len(df) // 2) if len(df) > 2 else 1
        df['ma_base_fee'] = df['base_fee_gwei'].rolling(window=window_size, center=True).mean()
        df['ma_bot_gas'] = df['bot_gas'].rolling(window=window_size, center=True).mean()
        df['ma_bot_fees'] = df['bot_fees'].rolling(window=window_size, center=True).mean()
        
        # Downsample if needed
        if len(df) > max_points:
            logger.info(f"Downsampling from {len(df)} to {max_points} points")
            sample_step = len(df) // max_points
            df = df.iloc[::sample_step].reset_index(drop=True)
        
        # Create visualization
        logger.info("Creating visualization...")
        fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12, 12), sharex=True)
        
        # Plot base fee
        ax1.plot(df['block_number'], df['base_fee_gwei'], 'o', color='#1f77b4', alpha=0.3, markersize=3)
        ax1.plot(df['block_number'], df['ma_base_fee'], '-', color='#1f77b4', linewidth=2)
        ax1.set_ylabel('Base Fee (Gwei)', fontsize=12)
        ax1.set_title('Base Fee per Block', fontsize=12)
        ax1.grid(True, linestyle='--', alpha=0.3)
        
        # Plot bot gas
        ax2.plot(df['block_number'], df['bot_gas'], 'o', color='#ff7f0e', alpha=0.3, markersize=3)
        ax2.plot(df['block_number'], df['ma_bot_gas'], '-', color='#ff7f0e', linewidth=2)
        ax2.set_ylabel('Bot Gas Used', fontsize=12)
        ax2.set_title('Bot Gas Usage per Block', fontsize=12)
        ax2.grid(True, linestyle='--', alpha=0.3)
        
        # Plot bot fees
        ax3.plot(df['block_number'], df['bot_fees'], 'o', color='#2ca02c', alpha=0.3, markersize=3)
        ax3.plot(df['block_number'], df['ma_bot_fees'], '-', color='#2ca02c', linewidth=2)
        ax3.set_xlabel('Block Number', fontsize=12)
        ax3.set_ylabel('Bot Fees (ETH)', fontsize=12)
        ax3.set_title('Bot Fees per Block', fontsize=12)
        ax3.grid(True, linestyle='--', alpha=0.3)
        
        # Add overall title
        fig.suptitle('Bot Activity Metrics', fontsize=16, fontweight='bold', y=0.98)
        
        # Add notes
        min_block = df['block_number'].min()
        max_block = df['block_number'].max()
        fig.text(0.02, 0.01, f"Moving average window: {window_size} blocks", fontsize=8, color='gray')
        fig.text(0.98, 0.01, f"Block range: {min_block} - {max_block}", fontsize=8, color='gray', ha='right')
        
        # Calculate correlations
        corr_gas_fee = df['base_fee_gwei'].corr(df['bot_gas'])
        corr_fees_fee = df['base_fee_gwei'].corr(df['bot_fees'])
        
        # Add correlation information
        fig.text(0.5, 0.01, 
                f"Correlations - Base Fee vs Bot Gas: {corr_gas_fee:.3f} | Base Fee vs Bot Fees: {corr_fees_fee:.3f}", 
                fontsize=9, ha='center')
        
        plt.tight_layout()
        plt.subplots_adjust(top=0.95, bottom=0.08)
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        logger.info(f"Saved visualization to {output_path}")
        
        # Create a combined chart with all metrics on one plot
        create_combined_chart(df, output_path.replace('.png', '_combined.png'), window_size)
        
        # Print summary statistics
        print("\nSummary Statistics:")
        print("--------------------------------------------------")
        print(f"Average Base Fee: {df['base_fee_gwei'].mean():.5f} Gwei")
        print(f"Average Bot Gas: {df['bot_gas'].mean():.2f}")
        print(f"Average Bot Fees per Block: {df['bot_fees'].mean():.6f} ETH")
        print(f"Total Bot Fees in Range: {df['bot_fees'].sum():.6f} ETH")
        print(f"Correlation between Base Fee and Bot Gas: {corr_gas_fee:.3f}")
        print(f"Correlation between Base Fee and Bot Fees: {corr_fees_fee:.3f}")
        
    except Exception as e:
        logger.error(f"Error analyzing bot metrics: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        release_connection(conn)

def create_combined_chart(df: pd.DataFrame, output_path: str, window: int):
    """
    Create a combined chart with all three metrics on one plot with dual y-axes.
    
    Args:
        df: DataFrame containing the metrics
        output_path: Path to save the output visualization
        window: Window size used for moving averages
    """
    logger.info("Creating combined metrics chart...")
    
    try:
        # Create figure with primary and secondary y-axes
        fig, ax1 = plt.subplots(figsize=(12, 8))
        
        # Plot base fee on primary y-axis
        color1 = '#1f77b4'
        ax1.set_xlabel('Block Number', fontsize=12)
        ax1.set_ylabel('Base Fee (Gwei)', fontsize=12, color=color1)
        ax1.plot(df['block_number'], df['ma_base_fee'], color=color1, linewidth=2, label='Base Fee (Gwei)')
        ax1.tick_params(axis='y', labelcolor=color1)
        
        # Create first secondary y-axis for bot gas
        ax2 = ax1.twinx()
        color2 = '#ff7f0e'
        ax2.set_ylabel('Bot Gas Used', fontsize=12, color=color2)
        ax2.plot(df['block_number'], df['ma_bot_gas'], color=color2, linewidth=2, label='Bot Gas Used')
        ax2.tick_params(axis='y', labelcolor=color2)
        
        # Create second secondary y-axis for bot fees
        ax3 = ax1.twinx()
        # Offset the second secondary axis
        ax3.spines['right'].set_position(('outward', 60))
        color3 = '#2ca02c'
        ax3.set_ylabel('Bot Fees (ETH)', fontsize=12, color=color3)
        ax3.plot(df['block_number'], df['ma_bot_fees'], color=color3, linewidth=2, label='Bot Fees (ETH)')
        ax3.tick_params(axis='y', labelcolor=color3)
        
        # Add title
        plt.title('Combined Bot Metrics Over Time', fontsize=14, fontweight='bold')
        
        # Add grid
        ax1.grid(True, linestyle='--', alpha=0.3)
        
        # Add legend
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        lines3, labels3 = ax3.get_legend_handles_labels()
        ax1.legend(lines1 + lines2 + lines3, labels1 + labels2 + labels3, loc='upper left')
        
        # Add notes
        min_block = df['block_number'].min()
        max_block = df['block_number'].max()
        fig.text(0.02, 0.01, f"Moving average window: {window} blocks", fontsize=8, color='gray')
        fig.text(0.98, 0.01, f"Block range: {min_block} - {max_block}", fontsize=8, color='gray', ha='right')
        
        plt.tight_layout()
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        logger.info(f"Saved combined chart to {output_path}")
    except Exception as e:
        logger.error(f"Error creating combined chart: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Analyze bot metrics in relation to base fees')
    parser.add_argument('--start', type=int, help='Starting block number')
    parser.add_argument('--end', type=int, help='Ending block number')
    parser.add_argument('--window', type=int, default=50, help='Window size for moving averages')
    parser.add_argument('--output', type=str, default='bot_metrics_chart.png', help='Output file path')
    
    args = parser.parse_args()
    
    # Create output directory if it doesn't exist
    output_dir = os.path.dirname(args.output)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # Run analysis
    analyze_bot_metrics(
        start_block=args.start,
        end_block=args.end,
        window=args.window,
        output_path=args.output
    )
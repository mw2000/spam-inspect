

# Database Schema Documentation

# Database Schema Summary for spam-inspect

This document summarizes the database tables used in the spam-inspect project, based on the data_handler.py file.

## Table: block_data

Stores blockchain block data with compression for efficient storage.

| Column | Type | Description |
|--------|------|-------------|
| block_number | BIGINT | Primary key - The blockchain block number |
| traces | BYTEA | Compressed JSON data of transaction traces in the block |
| receipts | BYTEA | Compressed JSON data of transaction receipts in the block |
| block_txs | BYTEA | Compressed JSON data of the block and its transactions |

## Table: tx_analysis

Stores analysis results for transactions, including spam classification.

| Column | Type | Description |
|--------|------|-------------|
| tx_hash | TEXT | Primary key - Transaction hash identifier |
| block_number | BIGINT | Block number containing this transaction (foreign key to block_data) |
| is_spam | INTEGER | Boolean flag (0/1) indicating if transaction is classified as spam |
| gas_used | BIGINT | Amount of gas used by the transaction |
| base_fee_paid | REAL | Base fee paid for the transaction (in ETH) |
| priority_fee_paid | REAL | Priority fee paid for the transaction (in ETH) |
| l1_fee | REAL | Layer 1 fee paid for the transaction (for L2 chains) |
| from_address | TEXT | Sender address of the transaction |
| to_address | TEXT | Recipient address of the transaction |

## Indexes

The following indexes are created to optimize query performance:

| Index Name | Table | Columns | Purpose |
|------------|-------|---------|---------|
| idx_block_number | block_data | block_number | Optimize lookups by block number |
| idx_tx_block_number | tx_analysis | block_number | Optimize transaction lookups by block |
| idx_tx_is_spam | tx_analysis | is_spam | Optimize filtering by spam status |
| idx_tx_analysis_spam_block | tx_analysis | is_spam, block_number | Optimize filtering spam by block |
| idx_tx_analysis_to_address | tx_analysis | to_address | Optimize lookups by recipient address |

## Data Handling for block_data

The system uses zlib compression to efficiently store large JSON data in the database. Key functions include:

- `compress_data()`: Compresses JSON strings to BYTEA format
- `decompress_data()`: Decompresses BYTEA data back to JSON strings
- `store_block_data()`: Stores block data with compression
- `find_block_data()`: Retrieves and decompresses block data
- `store_tx_analysis()`: Stores transaction analysis results
- `get_tx_analysis()`: Retrieves transaction analysis results with filtering options

This schema design allows for efficient storage and retrieval of blockchain data while supporting spam transaction analysis.


## Table: `block_da`

This table stores block-level data availability (DA) metrics, providing a comprehensive view of how transactions collectively impact block compression.

| Column | Type | Description |
|--------|------|-------------|
| `block_number` | BIGINT | Primary key. The Ethereum block number. |
| `all_tx_da_size` | INTEGER | The total compressed size (in bytes) of all transactions in the block when compressed together. This represents the baseline compressed block size. |
| `total_individual_da_size` | INTEGER | The sum of individually compressed transaction sizes (in bytes). This is always larger than `all_tx_da_size` because individual compression cannot benefit from redundancies across transactions. |
| `collective_impact` | INTEGER | The total impact (in bytes) of all spam transactions when removed together from the block. Calculated as the difference between the full block compressed size and the compressed size with all spam transactions removed. |
| `created_at` | TIMESTAMP WITH TIME ZONE | When this record was created or last updated. |

## Table: `tx_da_impacts`

This table stores transaction-level data availability metrics, focusing on the impact of individual transactions on block compression.

| Column | Type | Description |
|--------|------|-------------|
| `block_number` | BIGINT | The Ethereum block number containing this transaction. |
| `tx_hash` | VARCHAR(66) | The transaction hash, serving as a unique identifier. |
| `differential_impact` | INTEGER | The lower bound estimate of this transaction's DA impact (in bytes). Calculated by measuring the difference in compressed block size when this transaction is removed from the block. |
| `individual_impact` | INTEGER | The upper bound estimate of this transaction's DA impact (in bytes). Calculated by compressing this transaction individually. |
| `original_size` | INTEGER | The original uncompressed size of the transaction in bytes. |

## Understanding the Metrics

### Block-Level Metrics

- **Compression Efficiency**: The ratio between `all_tx_da_size` and the sum of uncompressed transaction sizes indicates how efficiently the block compresses.
- **Compression Synergy**: The difference between `total_individual_da_size` and `all_tx_da_size` shows the benefits gained from compressing transactions together.
- **Collective Spam Impact**: The `collective_impact` shows how much block space could be saved if all spam transactions were removed.

### Transaction-Level Metrics

- **Impact Bounds**: Each transaction's DA impact is bounded:
  - Lower bound (`differential_impact`): The minimum DA cost when transactions are batched optimally
  - Upper bound (`individual_impact`): The maximum DA cost when the transaction is processed independently
- **Impact Ratio**: The ratio between `differential_impact` and `original_size` indicates compression efficiency for this specific transaction.

### Use Cases

1. **Protocol Design**: Understand how different transaction types affect data availability requirements.
2. **Fee Mechanism Design**: Develop fee structures that accurately price DA costs.
3. **Spam Analysis**: Identify transactions that consume disproportionate DA resources relative to their gas usage or fee payment.
4. **Block Construction Optimization**: Determine optimal transaction ordering and batching for maximum compression.

### Implementation Notes

- The `differential_impact` is always less than or equal to `individual_impact` due to compression synergies.
- The sum of all `differential_impact` values in a block will exceed the actual block compressed size due to overlapping redundancies.
- The `collective_impact` provides a more accurate measure of total spam impact than summing individual impacts.

This schema design allows for comprehensive analysis of both individual transaction impacts and collective block-level effects on data availability.

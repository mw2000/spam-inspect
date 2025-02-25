## WRITE A SCRIPT THAT SUMMARIZES THE BOTS IN THE CSV
## PULL FROM bot_transactions.csv and count the number of transactions per bot (using the to address)
## THEN PRINT OUT THE BOTS AND THE NUMBER OF TRANSACTIONS IN DESCENDING ORDER OF NUMBER OF TRANSACTIONS

import pandas as pd

# Read the CSV file
df = pd.read_csv('./bot_transactions/bot_transactions.csv')

# Count transactions per bot address
bot_counts = df['To'].value_counts()

# Create a new dataframe for the summary
summary_df = pd.DataFrame({
    'bot_address': bot_counts.index,
    'number_of_transactions': bot_counts.values,
    'basescan_link': [f'https://basescan.org/address/{addr}' for addr in bot_counts.index]
})

# Save to CSV
summary_df.to_csv('bots.csv', index=False)

# Print results
print("\nBot Transaction Summary")
print("======================")
for bot_address, count in bot_counts.items():
    print(f"\nBot Address: {bot_address}")
    print(f"Transaction Count: {count}")
    print(f"Basescan Link: https://basescan.org/address/{bot_address}")

# Print overall statistics
print("\nOverall Statistics")
print("=================")
print(f"Total Unique Bots: {len(bot_counts)}")
print(f"Total Bot Transactions: {bot_counts.sum()}")
print(f"Average Transactions per Bot: {bot_counts.mean():.2f}")
print(f"Max Transactions by Single Bot: {bot_counts.max()}")



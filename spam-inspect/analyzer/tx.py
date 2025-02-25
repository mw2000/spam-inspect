#!/usr/bin/env python3
import json
import requests
import argparse
from web3 import Web3
from typing import List
from utils.types import Trace
from utils.config import load_config
from analyzer.classifier.classifier import TransactionClassifier

def get_transaction_trace(tx_hash: str, rpc_url: str) -> List[Trace]:
    """
    Get the trace for a single transaction.
    Returns a list of Trace objects representing the transaction trace.
    """
    trace_request = {
        "jsonrpc": "2.0",
        "method": "trace_transaction",
        "params": [tx_hash],
        "id": 1
    }
    
    headers = {'Content-Type': 'application/json'}
    response = requests.post(rpc_url, headers=headers, data=json.dumps(trace_request))
    response.raise_for_status()
    result = response.json().get("result", [])
    return [Trace(**trace) for trace in result]

def analyze_transaction(tx_hash: str, rpc_url: str) -> None:
    """
    Analyze a specific transaction by its hash: prints basic transaction info,
    iterates over its trace entries, and then applies classification.
    """
    w3 = Web3(Web3.HTTPProvider(rpc_url))

    if not w3.is_connected():
        print("Error: Unable to connect to RPC endpoint")
        return
    try:
        # Get transaction data
        tx = w3.eth.get_transaction(tx_hash)
        print(f"\nAnalyzing Transaction: {tx_hash}")
        print(f"From: {tx['from']}")
        print(f"To: {tx['to']}")
        print(f"Value: {w3.from_wei(tx['value'], 'ether')} ETH")
        print(f"Gas Price: {w3.from_wei(tx['gasPrice'], 'gwei')} Gwei")
        print(f"Gas Limit: {tx['gas']}")
        
        # Get and print trace details
        traces = get_transaction_trace(tx_hash, rpc_url)
        print("\nTransaction Trace:")
        print(f"Number of traces: {len(traces)}")
        
        total_gas_used = 0
        for trace in traces:
            # print(f"Trace: {trace}")
            # if trace.traceAddress == []:
            trace_json = json.loads(trace.model_dump_json())
            print(f"Trace JSON: {json.dumps(trace_json, indent=4)}")
            
        print(f"\nTotal Gas Used Across All Traces: {total_gas_used}")
        
        # Classify the transaction based on trace analysis.
        classifier = TransactionClassifier(threshold=4)
        classification_result = classifier.classify_transaction(traces)
        print("\n--- Classification Result ---")
        print("Function Call Counts:")
        for func, count in classification_result["counts"].items():
            print(f"  {func}: {count}")
        print(f"Final Classification: {classification_result}")
        
    except Exception as e:
        print(f"Error analyzing transaction: {str(e)}")

def main():
    parser = argparse.ArgumentParser(description="Analyze and classify an Ethereum transaction")
    parser.add_argument("tx_hash", help="Transaction hash to analyze")
    args = parser.parse_args()

    config = load_config()
    rpc_url = config['non_prod_rpc']

    analyze_transaction(args.tx_hash, rpc_url)

if __name__ == "__main__":
    main()

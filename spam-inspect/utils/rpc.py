import requests
import json
from typing import List
from utils.types import Block, Receipt, Trace

def get_block_receipts(block_number: int, RPC_URL: str) -> List[Receipt]:
    """
    Get all receipts for a block using eth_getBlockReceipts RPC method.
    Returns a list of Receipt objects representing all receipts in the block.
    """
    receipts_request = {
        "jsonrpc": "2.0",
        "method": "eth_getBlockReceipts",
        "params": [hex(block_number)],
        "id": 1
    }

    headers = {'Content-Type': 'application/json'}
    response = requests.post(RPC_URL, headers=headers, data=json.dumps(receipts_request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
        
    return [Receipt(**receipt) for receipt in result]
    

def get_transaction_trace(tx_hash: str, RPC_URL: str) -> List[Trace]:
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
    response = requests.post(RPC_URL, headers=headers, data=json.dumps(trace_request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
        
    return [Trace(**trace) for trace in result]

def get_block_traces(block_number: int, RPC_URL: str) -> List[Trace]:
    """
    Get all traces for a block using trace_block RPC method.
    Returns a list of Trace objects representing all traces in the block.
    """
    trace_request = {
        "jsonrpc": "2.0",
        "method": "trace_block",
        "params": [hex(block_number)],  # Block number needs to be in hex
        "id": 1
    }
    
    headers = {'Content-Type': 'application/json'}
    response = requests.post(RPC_URL, headers=headers, data=json.dumps(trace_request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
    
    return [Trace(**trace) for trace in result]

def get_block_with_txs(block_number: int, RPC_URL: str):
    """
    Get all traces for a block using trace_block RPC method.
    Returns a list of Trace objects representing all traces in the block.
    """
    request = {
        "jsonrpc": "2.0",
        "method": "eth_getBlockByNumber",
        "params": [hex(block_number), True],
        "id": 1
    }

    headers = {'Content-Type': 'application/json'}
    response = requests.post(RPC_URL, headers=headers, data=json.dumps(request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
        
    return Block(**result)

def check_rpc_error(response_json: dict):
    if 'error' in response_json:
        raise Exception(f"RPC Error: {response_json['error']['message']}")
    
    if response_json.get("result") is None:
        raise Exception("Invalid response: 'result' field missing")
    return response_json.get("result")
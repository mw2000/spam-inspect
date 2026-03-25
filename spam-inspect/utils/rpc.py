import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import json
import time
from typing import List
from utils.types import Block, Receipt, Trace


def _make_session() -> requests.Session:
    """Create a requests Session with retry/backoff for transient errors."""
    session = requests.Session()
    retry = Retry(
        total=5,
        backoff_factor=1,  # 1s, 2s, 4s, 8s, 16s
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["POST"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_maxsize=20)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


_session = _make_session()

# Mapping from callTracer type names to Parity trace types
_CALLTRACE_TYPE_MAP = {
    "CALL": "call",
    "STATICCALL": "call",
    "DELEGATECALL": "delegateCall",
    "CALLCODE": "call",
    "CREATE": "create",
    "CREATE2": "create",
    "SELFDESTRUCT": "suicide",
}

# Mapping from callTracer type names to Parity action callType values
_CALLTRACE_CALLTYPE_MAP = {
    "CALL": "call",
    "STATICCALL": "staticcall",
    "DELEGATECALL": "delegatecall",
    "CALLCODE": "callcode",
}


def _flatten_debug_call_trace(call: dict, tx_hash: str, block_number: int,
                               tx_position: int, trace_address: List[int] | None = None) -> List[dict]:
    """
    Recursively flatten a nested callTracer result into a list of
    Parity-style trace dicts that can be parsed as Trace objects.
    """
    if trace_address is None:
        trace_address = []

    call_type_raw = call.get("type", "CALL")
    parity_type = _CALLTRACE_TYPE_MAP.get(call_type_raw, "call")
    subcalls = call.get("calls", [])

    # Build the action dict (Parity format)
    if parity_type in ("call", "delegateCall"):
        action = {
            "from": call.get("from", ""),
            "to": call.get("to", ""),
            "input": call.get("input", "0x"),
            "gas": call.get("gas", "0x0"),
            "value": call.get("value", "0x0"),
            "callType": _CALLTRACE_CALLTYPE_MAP.get(call_type_raw, "call"),
        }
    elif parity_type == "create":
        action = {
            "from": call.get("from", ""),
            "init": call.get("input", "0x"),
            "gas": call.get("gas", "0x0"),
            "value": call.get("value", "0x0"),
        }
    elif parity_type == "suicide":
        action = {
            "address": call.get("from", ""),
            "refundAddress": call.get("to", ""),
            "balance": call.get("value", "0x0"),
        }
    else:
        action = {"from": call.get("from", ""), "to": call.get("to", "")}

    # Build the result dict
    result = None
    if not call.get("error"):
        if parity_type == "create":
            result = {
                "gasUsed": call.get("gasUsed", "0x0"),
                "address": call.get("to", ""),
                "code": call.get("output", "0x"),
            }
        else:
            result = {
                "gasUsed": call.get("gasUsed", "0x0"),
                "output": call.get("output", "0x"),
            }

    trace_dict = {
        "action": action,
        "blockHash": "",  # Not available from debug API
        "blockNumber": block_number,
        "result": result,
        "subtraces": len(subcalls),
        "traceAddress": trace_address,
        "transactionHash": tx_hash,
        "transactionPosition": tx_position,
        "type": parity_type,
    }
    if call.get("error"):
        trace_dict["error"] = call["error"]

    # Start with this trace, then recurse into subcalls
    traces = [trace_dict]
    for i, subcall in enumerate(subcalls):
        traces.extend(
            _flatten_debug_call_trace(
                subcall, tx_hash, block_number, tx_position,
                trace_address=trace_address + [i]
            )
        )
    return traces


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
    response = _session.post(RPC_URL, headers=headers, data=json.dumps(receipts_request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
        
    return [Receipt(**receipt) for receipt in result]
    

def get_transaction_trace(tx_hash: str, RPC_URL: str) -> List[Trace]:
    """
    Get the trace for a single transaction using debug_traceTransaction.
    Returns a list of Trace objects representing the transaction trace.
    """
    trace_request = {
        "jsonrpc": "2.0",
        "method": "debug_traceTransaction",
        "params": [tx_hash, {"tracer": "callTracer"}],
        "id": 1
    }
    
    headers = {'Content-Type': 'application/json'}
    response = _session.post(RPC_URL, headers=headers, data=json.dumps(trace_request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
    
    # result is a single nested call object; flatten it
    flat_traces = _flatten_debug_call_trace(result, tx_hash, block_number=0, tx_position=0)
    return [Trace(**t) for t in flat_traces]

def get_block_traces(block_number: int, RPC_URL: str) -> List[Trace]:
    """
    Get all traces for a block using debug_traceBlockByNumber with callTracer.
    Returns a list of Trace objects representing all traces in the block.
    """
    trace_request = {
        "jsonrpc": "2.0",
        "method": "debug_traceBlockByNumber",
        "params": [hex(block_number), {"tracer": "callTracer"}],
        "id": 1
    }
    
    headers = {'Content-Type': 'application/json'}
    response = _session.post(RPC_URL, headers=headers, data=json.dumps(trace_request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
    
    # result is an array of {txHash, result} objects
    all_traces = []
    for tx_position, tx_trace in enumerate(result):
        tx_hash = tx_trace.get("txHash", "")
        call_tree = tx_trace.get("result", {})
        flat = _flatten_debug_call_trace(call_tree, tx_hash, block_number, tx_position)
        all_traces.extend(flat)
    
    return [Trace(**t) for t in all_traces]

def get_block_with_txs(block_number: int, RPC_URL: str):
    """
    Get a block with full transaction objects using eth_getBlockByNumber.
    """
    request = {
        "jsonrpc": "2.0",
        "method": "eth_getBlockByNumber",
        "params": [hex(block_number), True],
        "id": 1
    }

    headers = {'Content-Type': 'application/json'}
    response = _session.post(RPC_URL, headers=headers, data=json.dumps(request))
    response.raise_for_status()

    result = check_rpc_error(response.json())
        
    return Block(**result)

def check_rpc_error(response_json: dict):
    if 'error' in response_json:
        raise Exception(f"RPC Error: {response_json['error']['message']}")
    
    if response_json.get("result") is None:
        raise Exception("Invalid response: 'result' field missing")
    return response_json.get("result")
from flask import Flask, request, jsonify
import json
import time
import logging
from utils.data_handler import find_block_txs, find_block_receipts, fetch_and_store_block_data
from utils.connection_factory import get_read_connection, get_write_connection, release_connection, initialize_database
from utils.config import load_config

app = Flask(__name__)

# Load configuration
config = load_config()
UPSTREAM_RPC_URL = config['non_prod_rpc']

def hex_to_int(hex_str: str) -> int:
    """Convert hex string to integer, handling '0x' prefix."""
    return int(hex_str, 16) if hex_str.startswith('0x') else int(hex_str)

@app.route('/', methods=['POST'])
def proxy_request():
    start_time = time.time()
    conn = None
    try:
        request_data = request.get_json()
        method = request_data.get('method')
        
        # Get a read connection first - we'll upgrade to write if needed
        conn = get_read_connection()
        block_number = hex_to_int(request_data['params'][0])

        if method == 'eth_getBlockByNumber':
            include_txs = request_data['params'][1]
            if not include_txs:
                return jsonify({
                    "jsonrpc": "2.0",
                    "error": {
                        "code": -32601,
                        "message": "Only full transaction blocks are supported"
                    },
                    "id": request_data.get('id')
                }), 400

            block = find_block_txs(conn, block_number)
            if block:
                json_response = json.loads(block.model_dump_json(by_alias=True))
                source = "cache"
            else:
                # Need to fetch from upstream - release read connection and get write connection
                release_connection(conn)
                conn = get_write_connection()
                traces, receipts, block = fetch_and_store_block_data(block_number, UPSTREAM_RPC_URL, conn)
                json_response = json.loads(block.model_dump_json(by_alias=True))
                source = "upstream"

        else:  # eth_getBlockReceipts
            receipts = find_block_receipts(conn, block_number)
            if receipts:
                # Pre-serialize all receipts at once instead of one by one
                json_response = [json.loads(r.model_dump_json(by_alias=True)) for r in receipts]
                source = "cache"
            else:
                # Need to fetch from upstream - release read connection and get write connection
                release_connection(conn)
                conn = get_write_connection()
                traces, receipts, block = fetch_and_store_block_data(block_number, UPSTREAM_RPC_URL, conn)
                json_response = [json.loads(r.model_dump_json(by_alias=True)) for r in receipts]
                source = "upstream"

        end_time = time.time()
        elapsed_time = (end_time - start_time) * 1000

        logging.info(f"Request {method} completed in {elapsed_time:.1f}ms (source: {source})")

        return jsonify({
            "jsonrpc": "2.0",
            "result": json_response,
            "id": request_data.get('id')
        })

    except Exception as e:
        end_time = time.time()
        elapsed_time = (end_time - start_time) * 1000  # Convert to milliseconds
        logging.error(f"Request failed in {elapsed_time:.1f}ms: {str(e)}")
        
        return jsonify({
            "jsonrpc": "2.0",
            "error": {
                "code": -32603,
                "message": f"Internal error: {str(e)}"
            },
            "id": request_data.get('id', None)
        }), 500
    finally:
        # Always release the connection when done
        if conn:
            release_connection(conn)

if __name__ == '__main__':
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Disable Flask's default logger
    log = logging.getLogger('werkzeug')
    log.disabled = True
    
    # Initialize the database before starting the server
    initialize_database()
    
    app.run(host='0.0.0.0', port=8545)

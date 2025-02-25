import unittest
from unittest.mock import patch, Mock
import json
import os
import sys
from pathlib import Path

# Add the root directory to Python path
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from utils.rpc import get_block_traces
from utils.types import Trace, TraceType

class TestBlockTracesRPC(unittest.TestCase):
    def setUp(self):
        self.rpc_url = "http://test-rpc-url"
        
        # Load sample data from JSON file
        sample_file = root_dir / 'tests/utils/block_25000000_traces.json'
        with open(sample_file, 'r') as f:
            self.sample_data = json.load(f)

    @patch('requests.post')
    def test_get_block_traces_parsing(self, mock_post):
        # Setup mock response using actual sample data
        mock_response = Mock()
        mock_response.json.return_value = self.sample_data
        mock_post.return_value = mock_response

        # Call function
        traces = get_block_traces(25000000, self.rpc_url)

        self.assertEqual(len(traces), len(self.sample_data['result']))
        self.assertEqual(len(traces), 6438)

        # Test proper parsing of Trace objects
        for trace, raw_trace in zip(traces, self.sample_data['result']):
            # Verify Trace type
            self.assertIsInstance(trace, Trace)
            
            # Test basic fields
            self.assertEqual(trace.blockHash, raw_trace['blockHash'])
            self.assertEqual(trace.blockNumber, raw_trace['blockNumber'])
            self.assertEqual(trace.type, TraceType(raw_trace['type']))
            
            # Test action dictionary
            self.assertEqual(trace.action, raw_trace['action'])
            
            # Test result dictionary if present
            if 'result' in raw_trace:
                self.assertEqual(trace.result, raw_trace['result'])
            
            # Test array and numeric fields
            self.assertEqual(trace.traceAddress, raw_trace['traceAddress'])
            self.assertEqual(trace.subtraces, raw_trace['subtraces'])

            # Test optional fields
            if 'transactionHash' in raw_trace:
                self.assertEqual(trace.transactionHash, raw_trace['transactionHash'])
            if 'transactionPosition' in raw_trace:
                self.assertEqual(trace.transactionPosition, raw_trace['transactionPosition'])
            if 'error' in raw_trace:
                self.assertEqual(trace.error, raw_trace['error'])

        # Verify correct RPC call
        expected_payload = {
            "jsonrpc": "2.0",
            "method": "trace_block",
            "params": ["0x17d7840"],  # hex for 25000000
            "id": 1
        }
        mock_post.assert_called_once()
        actual_payload = json.loads(mock_post.call_args[1]['data'])
        self.assertEqual(actual_payload, expected_payload)

    @patch('requests.post')
    def test_error_handling(self, mock_post):
        # Test RPC error response
        mock_response = Mock()
        mock_response.json.return_value = {"error": {"message": "Invalid block number"}}
        mock_post.return_value = mock_response
        
        with self.assertRaises(Exception) as context:
            get_block_traces(25000000, self.rpc_url)
        self.assertEqual(str(context.exception), "RPC Error: Invalid block number")

if __name__ == '__main__':
    unittest.main() 
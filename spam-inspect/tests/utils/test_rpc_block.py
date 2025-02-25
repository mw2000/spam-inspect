import unittest
from unittest.mock import patch, Mock
import json
import os
import sys
from pathlib import Path

# Add the root directory to Python path
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from utils.rpc import get_block_with_txs
from utils.types import Block

class TestBlockRPC(unittest.TestCase):
    def setUp(self):
        self.rpc_url = "http://test-rpc-url"
        
        # Load sample data from JSON file
        sample_file = root_dir / 'tests/utils/block_25000000_with_txs.json'
        with open(sample_file, 'r') as f:
            self.sample_data = json.load(f)

    @patch('requests.post')
    def test_get_block_with_txs_parsing(self, mock_post):
        # Setup mock response using actual sample data
        mock_response = Mock()
        mock_response.json.return_value = self.sample_data
        mock_post.return_value = mock_response

        # Call function
        block = get_block_with_txs(25000000, self.rpc_url)

        # Verify Block type
        self.assertIsInstance(block, Block)
        raw_block = self.sample_data['result']

        self.assertEqual(len(block.transactions), len(raw_block['transactions']))
        self.assertEqual(len(block.transactions), 248)
        self.assertEqual(block.hash, '0x98263251ea31eed1dc38f70b4396ae241e190f842814a88097bb4e4024a96116')

        # Test basic fields
        self.assertEqual(block.hash, raw_block['hash'])
        self.assertEqual(block.number, int(raw_block['number'], 16))
        self.assertEqual(block.parentHash, raw_block['parentHash'])
        
        # Test numeric fields that should be converted from hex
        self.assertEqual(block.gasLimit, int(raw_block['gasLimit'], 16))
        self.assertEqual(block.gasUsed, int(raw_block['gasUsed'], 16))
        self.assertEqual(block.timestamp, int(raw_block['timestamp'], 16))
        self.assertEqual(block.size, int(raw_block['size'], 16))

        # Test optional fields if present
        if 'baseFeePerGas' in raw_block:
            self.assertEqual(block.baseFeePerGas, int(raw_block['baseFeePerGas'], 16))
        if 'difficulty' in raw_block:
            self.assertEqual(block.difficulty, int(raw_block['difficulty'], 16))
        if 'totalDifficulty' in raw_block:
            self.assertEqual(block.totalDifficulty, int(raw_block['totalDifficulty'], 16))

        # Test array fields
        self.assertEqual(len(block.transactions), len(raw_block['transactions']))
        self.assertEqual(len(block.uncles), len(raw_block['uncles']))

        # Test string fields
        self.assertEqual(block.extraData, raw_block['extraData'])
        self.assertEqual(block.logsBloom, raw_block['logsBloom'])
        self.assertEqual(block.miner, raw_block['miner'])
        self.assertEqual(block.mixHash, raw_block['mixHash'])
        self.assertEqual(block.nonce, raw_block['nonce'])
        self.assertEqual(block.stateRoot, raw_block['stateRoot'])
        self.assertEqual(block.receiptsRoot, raw_block['receiptsRoot'])
        self.assertEqual(block.transactionsRoot, raw_block['transactionsRoot'])

        # Verify correct RPC call
        expected_payload = {
            "jsonrpc": "2.0",
            "method": "eth_getBlockByNumber",
            "params": ["0x17d7840", True],  # hex for 25000000, includeTransactions=True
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
            get_block_with_txs(25000000, self.rpc_url)
        self.assertEqual(str(context.exception), "RPC Error: Invalid block number")

if __name__ == '__main__':
    unittest.main() 
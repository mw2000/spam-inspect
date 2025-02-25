import unittest
from unittest.mock import patch, Mock
import json
import os
from utils.rpc import (
    get_block_receipts,
    get_transaction_trace,
    get_block_traces,
    get_block_with_txs
)
from utils.types import Receipt

class TestRPCFunctions(unittest.TestCase):
    def setUp(self):
        self.rpc_url = "http://test-rpc-url"
        
        # Load sample data from JSON file
        current_dir = os.path.dirname(os.path.abspath(__file__))
        sample_file = os.path.join(current_dir, 'block_25000000_receipts.json')
        with open(sample_file, 'r') as f:
            self.sample_data = json.load(f)

    @patch('requests.post')
    def test_get_block_receipts_parsing(self, mock_post):
        # Setup mock response using actual sample data
        mock_response = Mock()
        mock_response.json.return_value = self.sample_data
        mock_post.return_value = mock_response

        # Call function
        receipts = get_block_receipts(25000000, self.rpc_url)

        # Test proper parsing of Receipt objects
        for receipt, raw_receipt in zip(receipts, self.sample_data['result']):
            # Verify Receipt type
            self.assertIsInstance(receipt, Receipt)
            
            # Test basic fields
            self.assertEqual(receipt.blockHash, raw_receipt['blockHash'])
            self.assertEqual(receipt.transactionHash, raw_receipt['transactionHash'])
            self.assertEqual(receipt.from_, raw_receipt['from'])  # Test special from_ field
            
            # Test hex to int conversions
            self.assertIsInstance(receipt.blockNumber, int)
            self.assertEqual(receipt.blockNumber, int(raw_receipt['blockNumber'], 16))
            
            self.assertIsInstance(receipt.transactionIndex, int)
            self.assertEqual(receipt.transactionIndex, int(raw_receipt['transactionIndex'], 16))
            
            self.assertIsInstance(receipt.gasUsed, int)
            self.assertEqual(receipt.gasUsed, int(raw_receipt['gasUsed'], 16))

            # Test optional fields
            if 'l1Fee' in raw_receipt:
                self.assertIsInstance(receipt.l1Fee, int)
                self.assertEqual(receipt.l1Fee, int(raw_receipt['l1Fee'], 16))

            if 'l1GasPrice' in raw_receipt:
                self.assertIsInstance(receipt.l1GasPrice, int)
                self.assertEqual(receipt.l1GasPrice, int(raw_receipt['l1GasPrice'], 16))

            # Test logs array
            self.assertEqual(len(receipt.logs), len(raw_receipt['logs']))
            for log, raw_log in zip(receipt.logs, raw_receipt['logs']):
                self.assertIsInstance(log, dict)  # Verify logs are parsed as dicts
                self.assertEqual(log['address'], raw_log['address'])
                self.assertEqual(log['topics'], raw_log['topics'])
                self.assertEqual(log['data'], raw_log['data'])

    @patch('requests.post')
    def test_receipt_type_validation(self, mock_post):
        # Test with invalid data to ensure type validation
        mock_response = Mock()
        invalid_receipt = self.sample_data['result'][0].copy()
        
        # Test with missing required field
        del invalid_receipt['blockHash']
        mock_response.json.return_value = {"result": [invalid_receipt]}
        mock_post.return_value = mock_response
        
        with self.assertRaises(Exception) as context:
            get_block_receipts(25000000, self.rpc_url)
        self.assertTrue("blockHash" in str(context.exception))

        # Test with invalid hex string
        invalid_receipt = self.sample_data['result'][0].copy()
        invalid_receipt['blockNumber'] = "not_a_hex"
        mock_response.json.return_value = {"result": [invalid_receipt]}
        
        with self.assertRaises(Exception) as context:
            get_block_receipts(25000000, self.rpc_url)
        self.assertTrue("blockNumber" in str(context.exception))

    @patch('requests.post')
    def test_error_handling(self, mock_post):
        # Test RPC error response
        mock_response = Mock()
        mock_response.json.return_value = {"error": {"message": "Invalid block number"}}
        mock_post.return_value = mock_response
        
        with self.assertRaises(Exception) as context:
            get_block_receipts(25000000, self.rpc_url)
        self.assertEqual(str(context.exception), "RPC Error: Invalid block number")

if __name__ == '__main__':
    unittest.main()
import unittest
from unittest.mock import patch, Mock
import json
import sys
from pathlib import Path

# Add the root directory to Python path
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from analyzer.block_analyzer import BlockAnalyzer
from utils.types import Trace, Receipt, Block
from utils.config import Config

class TestBlockAnalyzer(unittest.TestCase):
    def setUp(self):
        # Load sample data from JSON files
        self.load_test_data()
        
        # Initialize analyzer with test config
        test_config = {'non_prod_rpc': "http://test-rpc-url"}
        self.analyzer = BlockAnalyzer(config=test_config, quiet=True, do_not_store=True)
        self.analyzer.block_txs = Block(**self.block_data['result'])
        self.analyzer.block_receipts = [Receipt(**r) for r in self.receipts_data['result']]
        self.analyzer.tx_groups = self.analyzer.group_traces_by_transaction(Trace(**t) for t in self.traces_data['result'])
        self.analyzer._set_base_fee()

    def load_test_data(self):
        # Load traces data
        traces_file = root_dir / 'tests/utils/block_25000000_traces.json'
        with open(traces_file, 'r') as f:
            self.traces_data = json.load(f)

        # Load block with transactions data
        block_file = root_dir / 'tests/utils/block_25000000_with_txs.json'
        with open(block_file, 'r') as f:
            self.block_data = json.load(f)

        # Load receipts data
        receipts_file = root_dir / 'tests/utils/block_25000000_receipts.json'
        with open(receipts_file, 'r') as f:
            self.receipts_data = json.load(f)

    @patch('analyzer.block_analyzer.find_or_fetch_block')
    def test_analyze_block(self, mock_fetch):
        # Setup mock returns using our sample data
        mock_fetch.return_value = (
            [Trace(**t) for t in self.traces_data['result']],
            [Receipt(**r) for r in self.receipts_data['result']],
            Block(**self.block_data['result'])
        )

        # Run analysis
        results = self.analyzer.analyze_block(124)

        # Verify basic analysis results
        self.assertIsNotNone(results)
        self.assertIsInstance(results, list)

        # Verify mock was called once with correct parameters
        mock_fetch.assert_called_once_with(124, self.analyzer.rpc_url, True, True)

    def test_group_traces_by_transaction(self):
        # Convert raw traces to Trace objects
        traces = [Trace(**t) for t in self.traces_data['result']]

        self.assertEqual(len(traces), 6438)
        
        # Test grouping
        groups = self.analyzer.group_traces_by_transaction(traces)
        
        # Verify each group has the correct transaction hash
        for tx_hash, trace_group in groups.items():
            self.assertTrue(all(t.transactionHash == tx_hash for t in trace_group))

        self.assertEqual(len(groups), 248)

    @patch('requests.post')
    def test_bot_transaction_detection(self, mock_post):
        # Setup sequential mock responses for each RPC call
        mock_responses = [
            {'json.return_value': self.traces_data},
            {'json.return_value': self.receipts_data},
            {'json.return_value': self.block_data}
        ]
        mock_post.side_effect = [Mock(**response) for response in mock_responses]

        # Run analysis
        results = self.analyzer.analyze_block(123)
        
        # Verify bot detection
        bot_txs = [r for r in results if r.is_spam]
        self.assertEqual(len(bot_txs), 73)

    def test_analyze_single_transaction(self):
        # Get a sample transaction
        sample_tx = self.block_data['result']['transactions'][12]
        tx_hash = sample_tx['hash']
        tx_group = self.analyzer.tx_groups[tx_hash]
        traces = [t for t in tx_group if t.transactionHash == tx_hash]

        results = self.analyzer._analyze_single_transaction(tx_hash, traces)
        
        # Verify overall result
        self.assertEqual(results.is_spam, False)
        self.assertEqual(results.gas_used, 26297)
        self.assertEqual(results.tx_hash, '0xc965cba5957379ddba814d833759ab34b262eb3ce46692a74a271c0ab4e8a15a')
        

        self.assertEqual(results.from_address, '0x00000000045491743680acc70cf6eef30f27caef')
        self.assertEqual(results.to_address, '0x4c508fbd8514fe2eb9b62cfe644fe14a2cae1078')
        
        # Verify fee details (using assertAlmostEqual for floating point comparisons)
        self.assertAlmostEqual(results.fee_details.base_fee_paid, 5.30219600077e-07, places=18)
        self.assertAlmostEqual(results.fee_details.priority_fee_paid, 2.186357430665e-06, places=18)
        self.assertAlmostEqual(results.fee_details.l1_fee, 7.23776379812e-07, places=18)

    
    def test_get_tx_type(self):
        # Get sample transactions of different types
        eip1559_tx = self.block_data['result']['transactions'][12]  # Known EIP-1559 tx
        
        # Test EIP-1559 transaction type
        tx_type = self.analyzer._get_tx_type(eip1559_tx)
        self.assertEqual(tx_type, 2, "Should identify EIP-1559 transaction (type 2)")
        
        # Test legacy transaction if available
        legacy_tx = next(
            (tx for tx in self.block_data['result']['transactions'] 
             if tx['type'] == '0x0'), None
        )
        if legacy_tx:
            tx_type = self.analyzer._get_tx_type(legacy_tx)
            self.assertEqual(tx_type, 0, "Should identify legacy transaction (type 0)")

        deposit_tx = next(
            (tx for tx in self.block_data['result']['transactions'] 
             if tx['type'] == '0x7e'), None
        )
        if deposit_tx:
            tx_type = self.analyzer._get_tx_type(deposit_tx)
            self.assertEqual(tx_type, 126, "Should identify deposit transaction (type 126)")

    def test_get_tx(self):
        # Get a sample transaction
        sample_tx = self.block_data['result']['transactions'][12]
        tx_hash = sample_tx['hash']
        
        # Setup analyzer with block data
        self.analyzer.block_txs = Block(**self.block_data['result'])
        
        # Test getting transaction
        retrieved_tx = self.analyzer._get_tx(tx_hash)
        self.assertEqual(retrieved_tx['hash'], tx_hash)
        
        # Test getting non-existent transaction
        with self.assertRaises(ValueError):
            self.analyzer._get_tx('0x0000000000000000000000000000000000000000000000000000000000000000')

    def test_get_gas_price(self):
        # Get sample transactions
        eip1559_tx = self.block_data['result']['transactions'][12]
        
        # Setup analyzer
        self.analyzer.block_txs = Block(**self.block_data['result'])
        
        # Test EIP-1559 gas price calculation
        gas_price = self.analyzer._get_gas_price(eip1559_tx)
        self.assertIsInstance(gas_price, int)
        self.assertTrue(gas_price > 0)
        self.assertEqual(gas_price, 103303686)
        self.assertEqual(int(eip1559_tx['maxFeePerGas'], 16), 103303686)
        self.assertEqual(int(eip1559_tx['maxPriorityFeePerGas'], 16), 83221301)
        
    def test_get_l1_fee(self):
        # Get a sample receipt
        sample_receipt = self.receipts_data['result'][12]  # Using same index for consistency
        receipt = Receipt(**sample_receipt)
        
        # Test L1 fee extraction
        l1_fee = self.analyzer._get_l1_fee(receipt)
        self.assertIsInstance(l1_fee, float)
        self.assertEqual(l1_fee, 0.000000723776379812)

    def test_create_eip1559_tx_fees(self):
        # Setup
        self.analyzer.block_txs = Block(**self.block_data['result'])
        self.analyzer._set_base_fee()
        tx = self.analyzer.block_txs.transactions[12]
        receipt = Receipt(**self.receipts_data['result'][12])
        
        # Get raw values
        base_fee_per_gas = self.analyzer.block_base_fee
        gas_used = receipt.gasUsed
        l1_fee = self.analyzer._get_l1_fee(receipt)
        
        fees = self.analyzer._create_eip1559_tx_fees(tx, base_fee_per_gas, gas_used, l1_fee)

        # Verify results
        self.assertAlmostEqual(fees.base_fee_paid, 0.000000530, places=9)
        self.assertAlmostEqual(fees.priority_fee_paid, 0.000002186, places=9)
        self.assertAlmostEqual(fees.l1_fee, 0.000000724, places=9)
        self.assertAlmostEqual(fees.total_fee, 0.000003440353410554, places=6)

    def test_create_legacy_tx_fees(self):
        self.analyzer.block_txs = Block(**self.block_data['result'])
        legacy_tx = self.analyzer.block_txs.transactions[1]
        
        if legacy_tx:
            receipt = Receipt(**self.receipts_data['result'][1])
            gas_used = receipt.gasUsed
            gas_price = int(legacy_tx['gasPrice'], 16)
            l1_fee = self.analyzer._get_l1_fee(receipt)
            
            # Calculate fees
            fees = self.analyzer._create_legacy_tx_fees(legacy_tx, gas_price, gas_used, l1_fee)
            
            # Verify fee components
            self.assertEqual(fees.base_fee_paid, 0)
            self.assertAlmostEqual(fees.priority_fee_paid, 0.000139, places=5)
            self.assertAlmostEqual(fees.l1_fee, 0.000001, places=6)
        else:
            print("\nNo legacy transactions found in test data")

    def test_create_zero_fees(self):
        # Test zero fee creation
        fees = self.analyzer._create_zero_fees_tx_fees()
        
        # Verify all components are zero
        self.assertEqual(fees.base_fee_paid, 0)
        self.assertEqual(fees.priority_fee_paid, 0)
        self.assertEqual(fees.l1_fee, 0)
        self.assertEqual(fees.total_fee, 0)

    def test_process_trace(self):
        # Get a real trace from our test data
        sample_trace = Trace(**self.traces_data['result'][0])
        
        # Test successful trace processing
        call_info = self.analyzer._process_trace(sample_trace)
        
        # Verify CallInfo fields
        self.assertEqual(call_info.selector, sample_trace.action['input'][:10].lower())
        self.assertEqual(call_info.selector, "0x440a5e20")
        self.assertEqual(call_info.to, sample_trace.action['to'])
        self.assertEqual(call_info.to, "0x4200000000000000000000000000000000000015")
        self.assertEqual(call_info.from_, sample_trace.action['from'])
        self.assertEqual(call_info.from_, "0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001")
    
        # Test non-call trace
        non_call_trace = Trace(**{
            "type": "create",
            "action": {
                "from": "0x123",
                "init": "0x0"
            },
            "result": {
                "address": "0x456",
                "code": "0x0",
                "gasUsed": "0x0"
            },
            "blockHash": "0x0000000000000000000000000000000000000000000000000000000000000000",
            "blockNumber": 123,
            "transactionHash": "0x0000000000000000000000000000000000000000000000000000000000000000",
            "transactionPosition": 0,
            "subtraces": 0,
            "traceAddress": []
        })
        self.assertIsNone(self.analyzer._process_trace(non_call_trace))
        
        # Test trace with short input
        short_input_trace = Trace(**{
            "type": "call",
            "action": {
                "from": "0x123",
                "to": "0x456",
                "input": "0x12345"
            },
                        "result": {
                "address": "0x456",
                "code": "0x0",
                "gasUsed": "0x0"
            },
            "blockHash": "0x0000000000000000000000000000000000000000000000000000000000000000",
            "blockNumber": 123,
            "transactionHash": "0x0000000000000000000000000000000000000000000000000000000000000000",
            "transactionPosition": 0,
            "subtraces": 0,
            "traceAddress": []
        })
        self.assertIsNone(self.analyzer._process_trace(short_input_trace))
        

if __name__ == '__main__':
    unittest.main()
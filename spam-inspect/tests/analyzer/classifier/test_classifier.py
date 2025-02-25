import unittest
import sys
from pathlib import Path
from typing import List

# Add the root directory to Python path
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from analyzer.classifier.classifier import TransactionClassifier
from utils.types import Trace, TraceType

class TestTransactionClassifier(unittest.TestCase):
    def setUp(self):
        self.classifier = TransactionClassifier()
        
        ## Input is rebalance() selector
        self.normal_trace = Trace(**{
            "action": {
                "callType": "delegatecall",
                "from": "0xABC",
                "gas": "0x392e",
                "input": "0xf4993018", # rebalance() selector
                "to": "0x123",
                "value": "0x0"
            },
            "blockHash": "0x715e9d4e9f36acd88ac80b4b2336f0d8ab441c1f6577a04f10c5a70a05d89a8e",
            "blockNumber": 26510000,
            "result": {
                "gasUsed": "0x19dc",
                "output": "0x000000000000000000000000000000000000000000019758716a62480ff2f288000000000000000000000000000000000000000000000011110b2c4592b061ca0000000000000000000000000000000000000000000000000000000067b35dc5"
            },
            "subtraces": 0,
            "traceAddress": [],
            "transactionHash": "0xa3a0780fbd170ee3ba9df88cc4deca0a7a20f0fa8e3f4140cdc7675d836bf7aa",
            "transactionPosition": 12,
            "type": "call",
            "error": ""
        })
        
        ## Input is getReserves() selector
        self.bot_trace = Trace(**{
            "action": {
                "callType": "delegatecall",
                "from": "0xBOT",
                "gas": "0x392e",
                "input": "0x0902f1ac", # getReserves() selector
                "to": "0x987",
                "value": "0x0"
            },
            "blockHash": "0x715e9d4e9f36acd88ac80b4b2336f0d8ab441c1f6577a04f10c5a70a05d89a8e",
            "blockNumber": 26510000,
            "result": {
                "gasUsed": "0x19dc",
                "output": "0x000000000000000000000000000000000000000000019758716a62480ff2f288000000000000000000000000000000000000000000000011110b2c4592b061ca0000000000000000000000000000000000000000000000000000000067b35dc5"
            },
            "subtraces": 0,
            "traceAddress": [],
            "transactionHash": "0xa3a0780fbd170ee3ba9df88cc4deca0a7a20f0fa8e3f4140cdc7675d836bf7aa",
            "transactionPosition": 12,
            "type": "call",
            "error": ""
        })

    def test_classify_normal_transaction(self):
        traces = [self.normal_trace]
        result = self.classifier.classify_transaction(traces)
        
        self.assertEqual(result.is_spam, False)
        self.assertEqual(result.from_address, '0xABC')
        self.assertEqual(result.to_address, '0x123')
        self.assertEqual(result.counts['slot0'], 0)
        self.assertEqual(result.counts['getReserves'], 0)
        self.assertEqual(self.normal_trace.type, TraceType.call)

    def test_classify_bot_transaction(self):
        # Create multiple traces with the same selector to exceed threshold
        traces = [self.bot_trace] * 5  # 5 calls to slot0
        result = self.classifier.classify_transaction(traces)
        
        self.assertEqual(result.is_spam, True)
        self.assertEqual(result.from_address, '0xBOT')
        self.assertEqual(result.to_address, '0x987')
        self.assertEqual(result.counts['getReserves'], 5)

    def test_mixed_transaction_with_non_bot_selector(self):
        # Even with many bot-like calls, presence of a single non-bot selector should mark as normal
        traces = [self.normal_trace] + [self.bot_trace] * 10
        result = self.classifier.classify_transaction(traces)
        
        self.assertEqual(result.is_spam, False)
        self.assertEqual(result.counts['getReserves'], 10)

    def test_contract_creation(self):
        create_trace = Trace(**{
            'type': 'create',
            'action': {
                'from': '0xdef',
                'init': '0x...'
            },
            'traceAddress': [],
            'blockHash': '0x789',
            'blockNumber': '123456',
            'result': {
                'gasUsed': '0x19dc',
                'output': '0x000000000000000000000000000000000000000000019758716a62480ff2f288000000000000000000000000000000000000000000000011110b2c4592b061ca0000000000000000000000000000000000000000000000000000000067b35dc5'
            },
            'subtraces': 0,
            'transactionHash': "0xtxHash",
            "transactionPosition": 12
        })
        
        result = self.classifier.classify_transaction([create_trace])
        self.assertEqual(result.from_address, '0xdef')
        self.assertEqual(result.to_address, 'contract_creation')
        self.assertEqual(result.is_spam, False)
        self.assertEqual(create_trace.type, TraceType.create)

    def test_threshold_boundary(self):
        # Test exactly at threshold (should be normal)
        traces = [self.bot_trace] * 4  # default threshold is 4
        result = self.classifier.classify_transaction(traces)
        self.assertEqual(result.is_spam, False)
        
        # Test one over threshold (should be bot)
        traces = [self.bot_trace] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertEqual(result.is_spam, True)

    def test_custom_threshold(self):
        classifier = TransactionClassifier(threshold=2)
        traces = [self.bot_trace] * 3
        result = classifier.classify_transaction(traces)
        self.assertEqual(result.is_spam, True)

    def test_empty_traces(self):
        result = self.classifier.classify_transaction([])
        self.assertEqual(result.is_spam, False)
        self.assertEqual(result.from_address, None)
        self.assertEqual(result.to_address, None)

if __name__ == '__main__':
    unittest.main()

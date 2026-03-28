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
        self.normal_trace = Trace(
            **{
                "action": {
                    "callType": "delegatecall",
                    "from": "0xABC",
                    "gas": "0x392e",
                    "input": "0xf4993018",  # rebalance() selector
                    "to": "0x123",
                    "value": "0x0",
                },
                "blockHash": "0x715e9d4e9f36acd88ac80b4b2336f0d8ab441c1f6577a04f10c5a70a05d89a8e",
                "blockNumber": 26510000,
                "result": {
                    "gasUsed": "0x19dc",
                    "output": "0x000000000000000000000000000000000000000000019758716a62480ff2f288000000000000000000000000000000000000000000000011110b2c4592b061ca0000000000000000000000000000000000000000000000000000000067b35dc5",
                },
                "subtraces": 0,
                "traceAddress": [],
                "transactionHash": "0xa3a0780fbd170ee3ba9df88cc4deca0a7a20f0fa8e3f4140cdc7675d836bf7aa",
                "transactionPosition": 12,
                "type": "call",
                "error": "",
            }
        )

        ## Input is getReserves() selector
        self.bot_trace = Trace(
            **{
                "action": {
                    "callType": "delegatecall",
                    "from": "0xBOT",
                    "gas": "0x392e",
                    "input": "0x0902f1ac",  # getReserves() selector
                    "to": "0x987",
                    "value": "0x0",
                },
                "blockHash": "0x715e9d4e9f36acd88ac80b4b2336f0d8ab441c1f6577a04f10c5a70a05d89a8e",
                "blockNumber": 26510000,
                "result": {
                    "gasUsed": "0x19dc",
                    "output": "0x000000000000000000000000000000000000000000019758716a62480ff2f288000000000000000000000000000000000000000000000011110b2c4592b061ca0000000000000000000000000000000000000000000000000000000067b35dc5",
                },
                "subtraces": 0,
                "traceAddress": [],
                "transactionHash": "0xa3a0780fbd170ee3ba9df88cc4deca0a7a20f0fa8e3f4140cdc7675d836bf7aa",
                "transactionPosition": 12,
                "type": "call",
                "error": "",
            }
        )

    def test_classify_normal_transaction(self):
        traces = [self.normal_trace]
        result = self.classifier.classify_transaction(traces)

        self.assertEqual(result.is_spam, False)
        self.assertEqual(result.from_address, "0xABC")
        self.assertEqual(result.to_address, "0x123")
        self.assertEqual(result.counts["slot0"], 0)
        self.assertEqual(result.counts["getReserves"], 0)
        self.assertEqual(self.normal_trace.type, TraceType.call)

    def test_classify_bot_transaction(self):
        # Create multiple traces with the same selector to exceed threshold
        traces = [self.bot_trace] * 5  # 5 calls to slot0
        result = self.classifier.classify_transaction(traces)

        self.assertEqual(result.is_spam, True)
        self.assertEqual(result.from_address, "0xBOT")
        self.assertEqual(result.to_address, "0x987")
        self.assertEqual(result.counts["getReserves"], 5)

    def test_mixed_transaction_with_non_bot_selector(self):
        # Even with many bot-like calls, presence of a single non-bot selector should mark as normal
        traces = [self.normal_trace] + [self.bot_trace] * 10
        result = self.classifier.classify_transaction(traces)

        self.assertEqual(result.is_spam, False)
        self.assertEqual(result.counts["getReserves"], 10)

    def test_contract_creation(self):
        create_trace = Trace(
            **{
                "type": "create",
                "action": {"from": "0xdef", "init": "0x..."},
                "traceAddress": [],
                "blockHash": "0x789",
                "blockNumber": "123456",
                "result": {
                    "gasUsed": "0x19dc",
                    "output": "0x000000000000000000000000000000000000000000019758716a62480ff2f288000000000000000000000000000000000000000000000011110b2c4592b061ca0000000000000000000000000000000000000000000000000000000067b35dc5",
                },
                "subtraces": 0,
                "transactionHash": "0xtxHash",
                "transactionPosition": 12,
            }
        )

        result = self.classifier.classify_transaction([create_trace])
        self.assertEqual(result.from_address, "0xdef")
        self.assertEqual(result.to_address, "contract_creation")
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

    def _make_trace(
        self, selector: str, from_addr: str = "0xBOT", to_addr: str = "0x987"
    ) -> Trace:
        """Helper to create a call trace with a given 4-byte selector."""
        return Trace(
            **{
                "action": {
                    "callType": "staticcall",
                    "from": from_addr,
                    "gas": "0x392e",
                    "input": selector,
                    "to": to_addr,
                    "value": "0x0",
                },
                "blockHash": "0x715e9d4e9f36acd88ac80b4b2336f0d8ab441c1f6577a04f10c5a70a05d89a8e",
                "blockNumber": 26510000,
                "result": {"gasUsed": "0x19dc", "output": "0x00"},
                "subtraces": 0,
                "traceAddress": [],
                "transactionHash": "0xabc123",
                "transactionPosition": 1,
                "type": "call",
                "error": "",
            }
        )

    # --- Aerodrome / Velodrome / Solidly (dominant on Base) ---

    def test_aerodrome_getAmountOut_spam(self):
        traces = [self._make_trace("0xf140a35a")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["getAmountOut"], 5)

    def test_aerodrome_stable_spam(self):
        traces = [self._make_trace("0x22be3de1")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["stable"], 5)

    def test_aerodrome_reserve0_spam(self):
        traces = [self._make_trace("0x443cb4bc")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["reserve0"], 5)

    def test_aerodrome_reserve1_spam(self):
        traces = [self._make_trace("0x5a76f25e")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["reserve1"], 5)

    def test_aerodrome_metadata_spam(self):
        traces = [self._make_trace("0x392f37e9")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["metadata"], 5)

    # --- Curve ---

    def test_curve_get_dy_spam(self):
        traces = [self._make_trace("0x5e0d443f")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["get_dy"], 5)

    def test_curve_get_virtual_price_spam(self):
        traces = [self._make_trace("0xbb7b8b80")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["get_virtual_price"], 5)

    def test_curve_coins_spam(self):
        traces = [self._make_trace("0xc6610657")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["coins"], 5)

    # --- Balancer ---

    def test_balancer_getPoolId_spam(self):
        traces = [self._make_trace("0x38fff2d0")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["getPoolId"], 5)

    def test_balancer_getRate_spam(self):
        traces = [self._make_trace("0x679aefce")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["getRate"], 5)

    def test_balancer_getSwapFeePercentage_spam(self):
        traces = [self._make_trace("0x55c67628")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["getSwapFeePercentage"], 5)

    # --- Uniswap V3 new selectors ---

    def test_v3_fee_spam(self):
        traces = [self._make_trace("0xddca3f43")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["fee"], 5)

    def test_v3_observe_spam(self):
        traces = [self._make_trace("0x883bdbfd")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["observe"], 5)

    def test_v3_ticks_spam(self):
        traces = [self._make_trace("0xf30dba93")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["ticks"], 5)

    # --- Uniswap V2 new selectors ---

    def test_v2_factory_spam(self):
        traces = [self._make_trace("0xc45a0155")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["factory"], 5)

    def test_v2_price0CumulativeLast_spam(self):
        traces = [self._make_trace("0x5909c0d5")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["price0CumulativeLast"], 5)

    # --- Combined threshold ---

    def test_combined_threshold_catches_spread_calls(self):
        """16 total spam calls spread across selectors — caught by combined threshold."""
        traces = (
            [self._make_trace("0x3850c7bd")] * 4  # slot0 (V3)
            + [self._make_trace("0xf140a35a")] * 4  # getAmountOut (Aerodrome)
            + [self._make_trace("0x5e0d443f")] * 4  # get_dy (Curve)
            + [self._make_trace("0x38fff2d0")] * 4  # getPoolId (Balancer)
        )
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)  # 16 total > combined_threshold=8

    def test_combined_threshold_under(self):
        """1 call total — under combined_threshold, not spam."""
        traces = [self._make_trace("0x3850c7bd")]  # 1x slot0
        result = self.classifier.classify_transaction(traces)
        self.assertFalse(result.is_spam)

    def test_combined_threshold_boundary(self):
        """Exactly at combined_threshold=8 — not spam (must exceed, not equal)."""
        classifier = TransactionClassifier(combined_threshold=8)
        # 8 calls across 2 selectors: sum == 8, not > 8
        traces = (
            [self._make_trace("0x3850c7bd")] * 4  # slot0
            + [self._make_trace("0x0902f1ac")] * 4  # getReserves
        )
        result = classifier.classify_transaction(traces)
        self.assertFalse(result.is_spam)

        # 9 calls: sum == 9 > 8 → spam
        traces.append(self._make_trace("0xddca3f43"))  # +1 fee
        result = classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)

    def test_custom_combined_threshold(self):
        """Custom combined_threshold=2 catches 3 calls spread across selectors."""
        classifier = TransactionClassifier(combined_threshold=2)
        traces = (
            [self._make_trace("0x3850c7bd")] * 1  # slot0
            + [self._make_trace("0x0902f1ac")] * 1  # getReserves
            + [self._make_trace("0xddca3f43")] * 1  # fee
        )
        result = classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)  # 3 > 2

    # --- Chainlink oracle selectors ---

    def test_chainlink_latestAnswer_spam(self):
        """2x latestAnswer calls — caught by combined_threshold=1 default."""
        classifier = TransactionClassifier(combined_threshold=1)
        traces = [self._make_trace("0x50d25bcd")] * 2  # latestAnswer
        result = classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["latestAnswer"], 2)

    def test_chainlink_latestRoundData_spam(self):
        traces = [self._make_trace("0xfeaf968c")] * 5  # latestRoundData
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["latestRoundData"], 5)

    def test_chainlink_latestTimestamp_spam(self):
        traces = [self._make_trace("0x8205bf6a")] * 5
        result = self.classifier.classify_transaction(traces)
        self.assertTrue(result.is_spam)
        self.assertEqual(result.counts["latestTimestamp"], 5)

    def test_chainlink_single_call_not_spam(self):
        """A single oracle call is legitimate, not spam."""
        traces = [self._make_trace("0x50d25bcd")]  # 1x latestAnswer
        result = self.classifier.classify_transaction(traces)
        self.assertFalse(result.is_spam)

    # --- Exclusion still works with new selectors ---

    def test_exclusion_overrides_new_selectors(self):
        """A single transferFrom should still clear any new-selector spam."""
        not_spam_trace = self._make_trace("0x23b872dd")  # transferFrom
        traces = [not_spam_trace] + [
            self._make_trace("0xf140a35a")
        ] * 10  # 10x getAmountOut
        result = self.classifier.classify_transaction(traces)
        self.assertFalse(result.is_spam)
        self.assertEqual(result.counts["getAmountOut"], 10)

    # --- All new selector keys exist in counts ---

    def test_all_new_selectors_in_counts(self):
        """Verify all new function names appear as keys in the counts dict."""
        result = self.classifier.classify_transaction([])
        expected_names = [
            # V3
            "slot0",
            "liquidity",
            "tickSpacing",
            "tickBitmap",
            "fee",
            "ticks",
            "observe",
            "observations",
            "feeGrowthGlobal0X128",
            "feeGrowthGlobal1X128",
            "positions",
            # V2
            "getReserves",
            "token0",
            "token1",
            "factory",
            "price0CumulativeLast",
            "price1CumulativeLast",
            "kLast",
            # Aerodrome
            "getAmountOut",
            "stable",
            "reserve0",
            "reserve1",
            "observationLength",
            "lastObservation",
            "metadata",
            "currentCumulativePrices",
            # Curve
            "get_dy",
            "get_virtual_price",
            "balances",
            "coins",
            "A",
            "get_dy_underlying",
            # Balancer
            "getPoolId",
            "getRate",
            "getSwapFeePercentage",
            "getNormalizedWeights",
            "getInvariant",
            # Chainlink
            "latestAnswer",
            "latestRoundData",
            "getRoundData",
            "latestTimestamp",
            "latestRound",
        ]
        for name in expected_names:
            self.assertIn(name, result.counts, f"Missing selector name: {name}")
            self.assertEqual(result.counts[name], 0)


if __name__ == "__main__":
    unittest.main()

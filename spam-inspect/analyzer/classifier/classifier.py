import json
from dataclasses import dataclass
from typing import List, Dict, Tuple
from utils.types import Trace, TraceType


@dataclass(frozen=True)
class ClassificationResult:
    counts: Dict[str, int]
    is_spam: bool
    from_address: str
    to_address: str


class TransactionClassifier:
    def __init__(
        self,
        function_selectors: Dict[str, str] = None,
        threshold: int = 4,
        combined_threshold: int = 8,
    ):
        self.function_selectors = function_selectors or {
            # Uniswap V3 pool state queries
            "0x3850c7bd": "slot0",
            "0x1a686502": "liquidity",
            "0xd0c93a7c": "tickSpacing",
            "0x5339c296": "tickBitmap",
            "0xddca3f43": "fee",
            "0xf30dba93": "ticks",
            "0x883bdbfd": "observe",
            "0x252c09d7": "observations",
            "0xf3058399": "feeGrowthGlobal0X128",
            "0x46141319": "feeGrowthGlobal1X128",
            "0x514ea4bf": "positions",
            # Uniswap V2 / common pair queries
            "0x0902f1ac": "getReserves",
            "0x0dfe1681": "token0",
            "0xd21220a7": "token1",
            "0xc45a0155": "factory",
            "0x5909c0d5": "price0CumulativeLast",
            "0x5a3d5493": "price1CumulativeLast",
            "0x7464fc3d": "kLast",
            # Aerodrome / Velodrome / Solidly (dominant on Base)
            "0xf140a35a": "getAmountOut",
            "0x22be3de1": "stable",
            "0x443cb4bc": "reserve0",
            "0x5a76f25e": "reserve1",
            "0xebeb31db": "observationLength",
            "0x8a7b8cf2": "lastObservation",
            "0x392f37e9": "metadata",
            "0x1df8c717": "currentCumulativePrices",
            # Curve pool queries
            "0x5e0d443f": "get_dy",
            "0xbb7b8b80": "get_virtual_price",
            "0x4903b0d1": "balances",
            "0xc6610657": "coins",
            "0xf446c1d0": "A",
            "0x07211ef7": "get_dy_underlying",
            # Balancer pool queries
            "0x38fff2d0": "getPoolId",
            "0x679aefce": "getRate",
            "0x55c67628": "getSwapFeePercentage",
            "0xf89f27ed": "getNormalizedWeights",
            "0xc0ff1a15": "getInvariant",
            # Chainlink oracle queries
            "0x50d25bcd": "latestAnswer",
            "0xfeaf968c": "latestRoundData",
            "0x9a6fc8f5": "getRoundData",
            "0x8205bf6a": "latestTimestamp",
            "0x668a0f02": "latestRound",
        }
        self.known_not_bot_selectors = {
            "0xf4993018": "rebalance",
            "0xb5007d1f": "mint",
            "0x23b872dd": "transferFrom",
            "0x42842e0e": "safeTransferFrom",
            "0xb88d4fde": "safeTransferFrom",
            "0xa9059cbb": "transfer",
        }
        self.threshold = threshold
        self.combined_threshold = combined_threshold

    def _count_selectors(self, traces: List[Trace]) -> Tuple[Dict[str, int], bool]:
        """
        Count known function selectors in the traces and detect if any non‐bot
        selectors are present.
        Returns a tuple: (counts, has_non_bot_selector)
        """
        counts = {name: 0 for name in self.function_selectors.values()}
        has_not_spam_selectors = False

        for trace in traces:
            if trace.type != TraceType.call:
                continue

            input_data = trace.action.get("input", "").lower()[:10]
            if not input_data:
                continue

            # Check for known non-spam selector; if found, mark flag
            for selector in self.known_not_bot_selectors:
                if input_data.startswith(selector):
                    has_not_spam_selectors = True
                    break  # No need to check further for this trace

            # Count our target function selectors
            for selector, func_name in self.function_selectors.items():
                if input_data.startswith(selector):
                    counts[func_name] += 1

        return counts, has_not_spam_selectors

    def _is_spam(self, counts: Dict[str, int], has_not_spam_selector: bool) -> bool:
        """
        Returns True if there are no known non-bot selectors present AND either:
        1. Any single function's count exceeds the per-selector threshold, OR
        2. The total count across all tracked selectors exceeds the combined threshold.
        """
        if has_not_spam_selector:
            return False
        any_single_over = any(count > self.threshold for count in counts.values())
        total_over = sum(counts.values()) > self.combined_threshold
        return any_single_over or total_over

    def get_to_and_from(self, traces: List[Trace]) -> tuple[str, str]:
        """
        Extract 'to' and 'from' addresses from the root trace of a transaction.

        Args:
            traces: List of transaction traces

        Returns:
            tuple[str, str]: A tuple containing (from_address, to_address)
            If no root trace is found, returns (None, None)
        """
        root_trace = self._get_root_trace(traces)
        if not root_trace:
            return None, None

        from_address = root_trace.action.get("from")
        to_address = (
            "contract_creation"
            if root_trace.type == "create"
            else root_trace.action.get("to")
        )

        return from_address, to_address

    def _get_root_trace(self, traces: List[Trace]) -> Trace:
        """
        Finds the "root" trace, where the tx began. This is the trace with no traceAddress
        """
        return next((t for t in traces if t.traceAddress == []), None)

    def classify_transaction(self, traces: List[Trace]) -> ClassificationResult:
        """Returns transaction classification with counts and, for bots, to/from addresses."""
        counts, has_not_spam_selector = self._count_selectors(traces)
        is_spam = self._is_spam(counts, has_not_spam_selector)

        from_address, to_address = self.get_to_and_from(traces)

        return ClassificationResult(
            from_address=from_address,
            to_address=to_address,
            is_spam=is_spam,
            counts=counts,
        )

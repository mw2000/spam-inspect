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
    def __init__(self, function_selectors: Dict[str, str] = None, threshold: int = 4):
        self.function_selectors = function_selectors or {
            "0x3850c7bd": "slot0",
            "0x0902f1ac": "getReserves",
            "0x1a686502": "liquidity",
            "0xd0c93a7c": "tickSpacing",
            "0x0dfe1681": "token0",
            "0xd21220a7": "token1",
            "0x0000399c": "knownBot0399c",
            "0x00003a9c": "knownBot03a9c",
            "0x0000032e": "knownBot0032e",
            "0x5339c296": "tickBitmap",
        }
        self.known_not_bot_selectors = {
            "0xf4993018": "rebalance",
            "0xb5007d1f": "mint",
            "0x23b872dd": "transferFrom",
            "0x42842e0e": "safeTransferFrom",
            "0xb88d4fde": "safeTransferFrom",
        }
        self.other_selectors = {
            "0x70a08231": "balanceOf",
            "0x095ea7b3": "approve",
            "0x150b7a02": "onERC721Received",
            "0x6352211e": "ownerOf",
            "0xb6b55f25": "deposit",
            "0x": "creation",
            "0x1703e5f9": "isAlive"
            
        }
        self.threshold = threshold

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

            input_data = trace.action.get('input', '').lower()[:10]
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
        Returns True if any function's count exceeds the threshold
        AND there are no known non-bot selectors present.
        """
        return (not has_not_spam_selector) and any(count > self.threshold for count in counts.values())
    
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
        to_address = ("contract_creation" 
                   if root_trace.type == "create" 
                   else root_trace.action.get("to"))
        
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
            counts=counts
        )

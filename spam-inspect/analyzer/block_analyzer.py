from web3 import Web3
from analyzer.classifier.classifier import ClassificationResult, TransactionClassifier
from typing import List, Optional
from utils.config import Config
from utils.data_handler import find_or_fetch_block
from utils.types import CallInfo, Trace, TraceType, Receipt, TransactionFees, AnalysisResult
from utils.logger import setup_logger

logger = setup_logger('block_analyzer')

class BlockAnalyzer:
    def __init__(self, config: Optional[Config] = None, save: bool = False, quiet: bool = False, do_not_store: bool = False):
        """
        Initialize the BlockAnalyzer.

        Args:
            config: Configuration object
            save: Whether to save results
            quiet: Whether to suppress output
            do_not_store: Whether to not store the block in the database
        """
        self.rpc_url = config['non_prod_rpc']
        self.config = config or Config()
        self.classifier = TransactionClassifier(threshold=4)
        self.logger = setup_logger('block_analyzer')
        self.save = save
        self.quiet = quiet
        self.do_not_store = do_not_store

    def analyze_block(self, block_number: int, config: Config = None) -> List[AnalysisResult]:
        """
        Analyze all transactions in a specific block: prints block info and
        analyzes each transaction in the block, counting normal vs bot transactions.
        
        Args:
            block_number: Block number to analyze
            RPC_URL: RPC endpoint URL
            quiet: Whether to suppress output
            save: Whether to save results
            config: Configuration object
        
        Returns:
            List[AnalysisResult]: List of bot transactions found in the block
        """
        try:
            block_traces, self.block_receipts, self.block_txs = find_or_fetch_block(block_number, self.rpc_url, self.quiet, self.do_not_store)
            self._set_base_fee()

            self.tx_groups = self.group_traces_by_transaction(block_traces)

            if not self.quiet:
                self.logger.info(f"--- Block {block_number} Analysis ---")
                self.logger.info(f"Block has {len(block_traces)} traces grouped into {len(self.tx_groups)} transactions")
            analyses = self._analyze_transactions()
            
            if not self.quiet:   
                self._print_block_summary(analyses)
                
            if self.save:
                self._save_bot_txs(analyses, block_number)
            return analyses

        except Exception as e:
            self.logger.error(f"Error analyzing block: {str(e)}")
            return []
        
    def _print_block_summary(self, analyses: List[AnalysisResult]):
        """
        Print a summary of block analysis statistics.

        Args:
            analyses: List of AnalysisResult objects
        """
        bot_count = sum(1 for analysis in analyses if analysis.is_spam)
        tx_groups_len = len(self.tx_groups)
        total_gas_used = sum(analysis.gas_used for analysis in analyses)
        bot_gas_used = sum(analysis.gas_used for analysis in analyses if analysis.is_spam)
        total_fees = [analysis.fee_details for analysis in analyses]
        bot_fees = [analysis.fee_details for analysis in analyses if analysis.is_spam]
        
        logger.info(f"Bot Txs Percentage: {(bot_count/tx_groups_len)*100:.2f}% ({bot_count} / {tx_groups_len})")
        logger.info(f"Bot Gas Percentage: {(bot_gas_used/total_gas_used)*100:.2f}% ({bot_gas_used:,} / {total_gas_used:,})")
        
        # Calculate total fees
        total_all_fees = sum(fee.total_fee for fee in total_fees)
        bot_all_fees = sum(fee.total_fee for fee in bot_fees)
        if total_all_fees > 0 and len(bot_fees) > 0:
            logger.info(f"Bot Fee Percentage: {(bot_all_fees/total_all_fees)*100:.2f}% ({bot_all_fees:.6f} / {total_all_fees:.6f})")
        else:
            logger.info("Bot Fee Percentage: 0.00% (0/{total_all_fees})")
        pass

    def _save_bot_txs(self, analyses: List[AnalysisResult], block_number: int):
        """
        Saves all transactions to a CSV file, including both bot and normal transactions.
        
        Args:
            analyses: List of AnalysisResult objects
            block_number: Current block number
            config: Config object containing output file path
        """
        import csv
        import os

        os.makedirs('data', exist_ok=True)
        csv_file = os.path.join('data', self.config['output_file'])
        
        file_exists = os.path.isfile(csv_file)
        
        with open(csv_file, 'a', newline='') as f:
            writer = csv.writer(f)
            
            if not file_exists:
                writer.writerow([
                    'block_number', 'tx_hash', 'is_spam', 'gas_used',
                    'base_fee_paid', 'priority_fee_paid', 'l1_fee',
                    'from', 'to'
                ])
            
            for analysis in analyses:
                row_dict = analysis.to_dict()
                writer.writerow([
                    block_number,
                    row_dict['tx_hash'],
                    row_dict['is_spam'],
                    row_dict['gas_used'],
                    row_dict['base_fee_paid'],
                    row_dict['priority_fee_paid'],
                    row_dict['l1_fee'],
                    row_dict['from'],
                    row_dict['to']
                ])

    def group_traces_by_transaction(self, traces: List[Trace]) -> dict[str, List[Trace]]:
        """
        Groups a flat list of traces (from trace_block) by their transaction hash.
        Only traces with a non-null transactionHash are included.

        Args:
            traces: List of Trace objects

        Returns:
            Dictionary containing the transaction hash as the key and a list of Trace objects as the value
        """
        tx_groups = {}
        for trace in traces:
            tx_hash = trace.transactionHash
            if tx_hash:  # Only include traces that are part of a transaction
                if tx_hash not in tx_groups:
                    tx_groups[tx_hash] = []
                tx_groups[tx_hash].append(trace)
        return tx_groups 

    def _analyze_transactions(self) -> List[AnalysisResult]:
        """
        Analyze each transaction group and return a list of AnalysisResult objects.

        Returns:
            List of AnalysisResult objects containing the analysis results
        """
        results = []
        for tx_hash, traces in self.tx_groups.items():
            try:
                analysis = self._analyze_single_transaction(tx_hash, traces)
                results.append(analysis)
            except Exception as e:
                self.logger.error(f"Error analyzing transaction {tx_hash}: {str(e)}")
        return results


    def _analyze_single_transaction(self, tx_hash: str, traces: List[Trace]) -> AnalysisResult:
        """
        Analyze a single transaction and return an AnalysisResult object.

        Args:
            tx_hash: Hash of the transaction
            traces: List of traces for the transaction

        Returns:
            AnalysisResult object containing the analysis results
        """
        ## Classify the transaction. Is it a bot or not?
        classification_result = self.classifier.classify_transaction(traces)

        ## Get the transaction receipt and gas used.
        tx_receipt = self._get_tx_receipt(tx_hash)
        gas_used = tx_receipt.gasUsed

        ## Calculate the transaction fee.
        fee_details = self._get_tx_fee(tx_hash, gas_used)

        return AnalysisResult(
            tx_hash=tx_hash,
            is_spam=classification_result.is_spam,
            gas_used=gas_used,
            from_address=classification_result.from_address,
            to_address=classification_result.to_address,
            fee_details=fee_details,
            unknown_calls=self._get_unknown_calls(traces),
            selector_counts=classification_result.counts,
        )
    
    def _get_tx_receipt(self, tx_hash: str) -> Receipt:
        """
        Get the transaction receipt for a given transaction hash.

        Args:
            tx_hash: Hash of the transaction

        Returns:
            Receipt object containing the transaction data
        """
        receipt = next((r for r in self.block_receipts if r.transactionHash == tx_hash), None)
        if not receipt:
            raise ValueError(f"Receipt not found for transaction {tx_hash}")
        return receipt
    
    def _get_unknown_calls(self, traces: List[Trace]) -> List[CallInfo]:
        """
        Extracts unknown function calls from transaction traces.
        
        Args:
            traces: List of traces to analyze
            classifier: TransactionClassifier instance containing known selectors
        
        Returns:
            List of CallInfo objects containing unknown call information
        """
        unknown_calls = []
        for trace in traces:
            call_info = self._process_trace(trace)
            if call_info and self._is_unknown_selector(call_info.selector):
                if not self._is_duplicate_call(call_info, unknown_calls):
                    unknown_calls.append(call_info)
        return unknown_calls
            
    def _process_trace(self, trace: Trace) -> Optional[CallInfo]:
        """
        Process a trace and return a list of unknown call information.

        Args:
            trace: Trace object to process

        Returns:
            List of CallInfo objects containing unknown call information
        """
        try:
            if not (trace.type == TraceType.call and
                    'input' in trace.action and 
                    'to' in trace.action):
                return None
            input_data = trace.action['input'].lower()
            if len(input_data) < 10:
                return None
            
            return CallInfo(
                selector=input_data[0:10],
                to=trace.action['to'],
                from_=trace.action['from']
            )
                    
        except Exception as e:
            logger.error(f"Error processing trace: {str(e)}")
            return None
    
    def _is_unknown_selector(self, selector: str) -> bool:
        """
        Check if the selector is an unknown function selector.

        Returns:
            Boolean: True if the selector is an unknown function selector, False otherwise.
        """
        return (selector not in self.classifier.function_selectors and 
            selector not in self.classifier.other_selectors)
    
    def _is_duplicate_call(self, call_info: CallInfo, unknown_calls: List[CallInfo]) -> bool:
        """
        Check if the call is a duplicate of any existing unknown call.

        Args:
            call_info: CallInfo object to check
            unknown_calls: List of existing unknown calls

        Returns:
            Boolean: True if the call is a duplicate, False otherwise.
        """
        return any(
            c.selector == call_info.selector and 
                c.to == call_info.to and 
                c.from_ == call_info.from_ 
                for c in unknown_calls
        )

    def _get_tx_fee(self, tx_hash: str, gas_used: int) -> TransactionFees:
        """
        Calculate the transaction fee including both L1 and L2 components.
        L2 Fee = gas_used * gas_price
        L1 Fee = from receipt
        Total Fee = L1 Fee + L2 Fee

        Args:
            tx_hash: Hash of the transaction
            gas_used: Gas used by the transaction

        Returns:
            TransactionFees object containing the transaction fees
        """
        tx = self._get_tx(tx_hash)
        tx_type = self._get_tx_type(tx)
        
        # Special case for type 0x7e (no fees)
        if tx_type == 126:  # 0x7e in decimal
            return self._create_zero_fees_tx_fees()
        
        # Find matching receipt
        receipt = self._get_tx_receipt(tx_hash)
        
        # Get the gas price and L1 fee.
        gas_price = self._get_gas_price(tx)
        l1_fee = self._get_l1_fee(receipt)
        
        # Alert about unexpected transaction types
        # TODO: Remove this once we're confident in the types. Blob txs?
        self._alert_on_unexpected_tx_type(tx_type, tx)

        if tx_type == 2:
            return self._create_eip1559_tx_fees(tx, gas_price, gas_used, l1_fee)
        else: 
            return self._create_legacy_tx_fees(tx, gas_price, gas_used, l1_fee)

    def _set_base_fee(self):
        """
        Set the base fee for the block, which is used in getting tx fees later
        """
        if self.block_txs.baseFeePerGas is None:
            self.block_base_fee = 0
            
        self.block_base_fee = self.block_txs.baseFeePerGas

    def _get_tx(self, tx_hash: str) -> dict:
        """
        Get the transaction from the block.

        Args:
            tx_hash: Hash of the transaction

        Returns:
            Dictionary containing the transaction data
        """
        tx = next((tx for tx in self.block_txs.transactions if tx['hash'] == tx_hash), None)
        if tx is None:
            raise ValueError(f"Transaction {tx_hash} not found in block")
        return tx
    
    def _get_tx_type(self, tx: dict) -> int:
        """
        Get the type of the transaction.

        Args:
            tx: Dictionary containing the transaction data

        Returns:
            Integer representing the transaction type
        """
        return int(tx['type'], 16)
    
    def _create_zero_fees_tx_fees(self) -> TransactionFees:
        """
        Create a TransactionFees object with zero fees for when we have deposit txs.

        Returns:
            TransactionFees object with zero fees
        """
        return TransactionFees(
            base_fee_paid=0,
            priority_fee_paid=0,
            l1_fee=0
        )
    
    def _get_gas_price(self, tx: dict) -> int:
        """
        Get the gas price of the transaction.

        Args:
            tx: Dictionary containing the transaction data

        Returns:
            Integer representing the gas price
        """
        return int(tx['gasPrice'], 16)
    
    def _get_l1_fee(self, receipt: Receipt) -> float:
        """
        Get the L1 fee of the transaction.

        Args:
            receipt: Receipt object containing the transaction data

        Returns:
            Float representing the L1 fee
        """
        return float(receipt.l1Fee) / 1e18 if hasattr(receipt, 'l1Fee') else 0
    
    def _create_eip1559_tx_fees(self, tx: dict, gas_price: int, gas_used: int, l1_fee: float) -> TransactionFees:
        """
        Calculate the transaction fees for an EIP-1559 transaction.

        Args:
            tx: Dictionary containing the transaction data
            gas_price: Integer representing the gas price
            gas_used: Integer representing the gas used
            l1_fee: Float representing the L1 fee

        Returns:
            TransactionFees object containing the transaction fees
        """
        # Calculate the effective gas price:
        # This is the lesser of max_fee_per_gas or (base_fee + max_priority_fee)
        max_priority_fee_per_gas = int(tx['maxPriorityFeePerGas'], 16)
        max_fee_per_gas = int(tx['maxFeePerGas'], 16)
        effective_gas_price = min(max_fee_per_gas, self.block_base_fee + max_priority_fee_per_gas)
        
        # The base fee is always paid fully, per gas used.
        base_fee_paid = gas_used * self.block_base_fee
        
        # The priority fee paid is whatever extra is paid beyond the base fee.
        priority_fee_paid = gas_used * (effective_gas_price - self.block_base_fee)
        
        return TransactionFees(
            base_fee_paid= base_fee_paid / 1e18,
            priority_fee_paid= priority_fee_paid / 1e18,
            l1_fee=l1_fee
        )

    def _create_legacy_tx_fees(self, tx: dict, gas_price: int, gas_used: int, l1_fee: float) -> TransactionFees:
        """
        Calculate the transaction fees for a legacy transaction.

        Args:
            tx: Dictionary containing the transaction data
            gas_price: Integer representing the gas price
            gas_used: Integer representing the gas used
            l1_fee: Float representing the L1 fee

        Returns:
            TransactionFees object containing the transaction fees
        """
        return TransactionFees(
            base_fee_paid=0,
            priority_fee_paid=(gas_price * gas_used) / 1e18,
            l1_fee=l1_fee
        )
    
    def _alert_on_unexpected_tx_type(self, tx_type: int, tx: dict):
        """
        Alert on unexpected transaction types. 
        TO-DO: Remove this once we're confident in the types. Blob txs?

        Args:
            tx_type: Integer representing the transaction type
            tx: Dictionary containing the transaction data
        """
        if tx_type not in [0, 1, 2, 126]:
            logger.warning(f"\n⚠️ UNUSUAL TRANSACTION TYPE DETECTED ⚠️")
            logger.warning(f"Type: {tx_type}")
            logger.warning(f"Raw tx data: {tx}")
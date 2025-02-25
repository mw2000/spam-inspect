from typing import Optional, List, Dict, Any
from utils.utils import CamelModel
from enum import Enum
from pydantic import validator, Field, BaseModel
from dataclasses import dataclass
from utils.utils import hex_to_int

### TRACE TYPES
class TraceType(str, Enum):
    call = "call"
    create = "create"
    delegate_call = "delegateCall"
    reward = "reward"
    suicide = "suicide"

    def __str__(self):
        return self.value

    def json(self):
        return self.value

class Trace(CamelModel):
    action: dict
    blockHash: str
    blockNumber: int
    result: Optional[dict]
    subtraces: int
    traceAddress: List[int]
    transactionHash: Optional[str]
    transactionPosition: Optional[int]
    type: TraceType
    error: Optional[str] = None


### RECEIPT TYPES
class Receipt(CamelModel):
    blockHash: str
    blockNumber: int
    contractAddress: Optional[str]
    cumulativeGasUsed: int
    effectiveGasPrice: int
    from_: str = Field(alias="from")
    gasUsed: int
    l1BaseFeeScalar: Optional[int] = None
    l1BlobBaseFee: Optional[int] = None
    l1BlobBaseFeeScalar: Optional[int] = None
    l1Fee: Optional[int] = None
    l1GasPrice: Optional[int] = None
    l1GasUsed: Optional[int] = None
    logs: List[dict]
    logsBloom: str
    status: str
    to: Optional[str]
    transactionHash: str
    transactionIndex: int
    type: str

    class Config:
        json_encoders = {
            int: lambda v: hex(v)  # Convert integers to hex strings when serializing
        }

    @validator(
        "blockNumber",
        "transactionIndex",
        "gasUsed",
        "effectiveGasPrice",
        "cumulativeGasUsed",
        "l1BaseFeeScalar",
        "l1BlobBaseFee",
        "l1BlobBaseFeeScalar",
        "l1Fee",
        "l1GasPrice",
        "l1GasUsed",
        pre=True,
    )
    def maybe_hex_to_int(cls, v):
        if isinstance(v, str):
            return hex_to_int(v)
        return v

### BLOCK TYPES
class Block(CamelModel):
    number: int
    difficulty: Optional[int] = None
    extraData: str
    gasLimit: int
    gasUsed: int
    hash: str
    logsBloom: str
    miner: str
    mixHash: str
    nonce: str
    parentHash: str
    receiptsRoot: str
    sha3Uncles: str
    size: int
    stateRoot: str
    timestamp: int
    totalDifficulty: Optional[int] = None
    transactions: List[dict]
    transactionsRoot: str
    uncles: List[str]
    baseFeePerGas: Optional[int] = None
    blobGasUsed: Optional[int] = None
    excessBlobGas: Optional[int] = None
    parentBeaconBlockRoot: Optional[str] = None

    class Config:
        json_encoders = {
            int: lambda v: hex(v)  # Convert integers to hex strings when serializing
        }

    @validator(
        "number", "difficulty", "gasLimit", "gasUsed",
        "size", "timestamp", "totalDifficulty", "baseFeePerGas",
        "blobGasUsed", "excessBlobGas",
        pre=True
    )
    def hex_to_int(cls, v):
        if isinstance(v, str):
            return hex_to_int(v)
        return v


### BLOCK ANALYZER TYPES ###
class TransactionFees(CamelModel):
    """
    Structured type for transaction fee information.
    All fee values are in ETH.
    Total fee can be calculated as: base_fee_paid + priority_fee_paid + l1_fee
    """
    base_fee_paid: float
    priority_fee_paid: float
    l1_fee: float

    @validator('base_fee_paid', 'priority_fee_paid', 'l1_fee')
    def validate_fee(cls, v):
        """Ensure fee values are non-negative"""
        if v < 0:
            raise ValueError("Fee values must be non-negative")
        return v

    @property
    def total_fee(self) -> float:
        """Calculate total fee as sum of components"""
        return self.base_fee_paid + self.priority_fee_paid + self.l1_fee
    
    @property
    def l2_fee(self) -> float:
        """Calculate L2 fee as gas_used * gas_price"""
        return self.base_fee_paid + self.priority_fee_paid

@dataclass
class AnalysisResult:
    """
    Represents the result of analyzing a single transaction.
    
    Attributes:
        is_spam: Whether the transaction was classified as spam
        gas_used: Amount of gas used by the transaction
        tx_info: Additional transaction info for bot transactions
        result: Raw classification result
        fee_details: Breakdown of transaction fees
        tx_hash: Transaction hash
    """
    tx_hash: str
    is_spam: bool
    gas_used: int
    from_address: str
    to_address: str
    fee_details: TransactionFees
    unknown_calls: Optional[List[str]]
    selector_counts: Optional[Dict[str, int]]

    @property
    def total_fee(self) -> float:
        """Total transaction fee in ETH."""
        return self.fee_details.total_fee

    def to_dict(self) -> Dict[str, Any]:
        """Convert the analysis result to a dictionary for storage."""
        return {
            'tx_hash': self.tx_hash,
            'is_spam': self.is_spam,
            'gas_used': self.gas_used,
            'base_fee_paid': self.fee_details.base_fee_paid,
            'priority_fee_paid': self.fee_details.priority_fee_paid,
            'l1_fee': self.fee_details.l1_fee,
            'from': self.from_address,
            'to': self.to_address
        }

class CallInfo(CamelModel):
    selector: str
    to: str
    from_: str
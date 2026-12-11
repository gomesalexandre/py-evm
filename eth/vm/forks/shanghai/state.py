from typing import (
    Type,
)

from eth_utils import (
    ValidationError,
)

from eth.abc import (
    SignedTransactionAPI,
    TransactionExecutorAPI,
    WithdrawalAPI,
)
from eth.vm.forks.berlin.constants import (
    ACCESS_LIST_TRANSACTION_TYPE,
)
from eth.vm.forks.london.constants import (
    DYNAMIC_FEE_TRANSACTION_TYPE,
)

from ..paris import (
    ParisState,
)
from ..paris.state import (
    ParisTransactionExecutor,
)
from .computation import (
    ShanghaiComputation,
)

# Legacy transactions have type_id None. Types 1 and 2 are Berlin and London.
_SHANGHAI_TRANSACTION_TYPES = (
    None,
    ACCESS_LIST_TRANSACTION_TYPE,
    DYNAMIC_FEE_TRANSACTION_TYPE,
)


class ShanghaiTransactionExecutor(ParisTransactionExecutor):
    pass


class ShanghaiState(ParisState):
    computation_class = ShanghaiComputation
    transaction_executor_class: Type[
        TransactionExecutorAPI
    ] = ShanghaiTransactionExecutor

    def validate_transaction(self, transaction: SignedTransactionAPI) -> None:
        # CancunState and PragueState call this via super() with their own
        # instance. Only an actual Shanghai state rejects later transaction types.
        if (
            type(self) is ShanghaiState
            and transaction.type_id not in _SHANGHAI_TRANSACTION_TYPES
        ):
            raise ValidationError(
                f"Transaction type {transaction.type_id} is not valid on Shanghai"
            )
        super().validate_transaction(transaction)

    def apply_withdrawal(self, withdrawal: WithdrawalAPI) -> None:
        # withdrawal amount is in gwei, convert to wei
        amount_in_wei = withdrawal.amount * 10**9
        self.delta_balance(withdrawal.address, amount_in_wei)

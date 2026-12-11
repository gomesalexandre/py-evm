import pytest

from eth_utils import (
    ValidationError,
    to_wei,
)

from eth.chains.base import (
    MiningChain,
)
from eth.consensus import (
    NoProofConsensus,
)
from eth.db.atomic import (
    AtomicDB,
)
from eth.vm.forks import (
    ShanghaiVM,
)
from eth.vm.forks.cancun.transactions import (
    CancunTransactionBuilder,
)
from eth.vm.forks.shanghai.withdrawals import (
    Withdrawal,
)


@pytest.fixture
def shanghai_at_genesis(base_db, genesis_state):
    return MiningChain.configure(
        __name__="ShanghaiAt1",
        vm_configuration=((0, ShanghaiVM.configure(consensus_class=NoProofConsensus)),),
        chain_id=1337,
    ).from_genesis(
        base_db,
        {},
        genesis_state,
    )


def test_withdrawals_are_stored_in_chain_db(shanghai_at_genesis):
    chain = shanghai_at_genesis
    vm = chain.get_vm()

    chain.mine_block()  # block 1

    withdrawals = [
        Withdrawal(
            index=i, validator_index=i + 1, address=vm.state.coinbase, amount=i * 10
        )
        for i in range(5)
    ]
    assert len(withdrawals) == 5
    block_import, _, _ = chain.mine_all([], withdrawals=withdrawals)
    block2 = block_import.imported_block

    # assert coinbase balance is equal to sum of withdrawals in wei (gwei == 10**9 wei)
    assert chain.get_vm().state.get_balance(vm.state.coinbase) == sum(
        [w.amount * 10**9 for w in withdrawals]
    )

    chain.mine_block()  # block 3
    chain.mine_block()  # block 4

    retrieved_block2 = chain.get_block_by_hash(block2.hash)

    # check we've stored withdrawals appropriately and are able to retrieve them

    # retrieve block and retrieve withdrawals from block
    retrieved_withdrawals_from_retrieved_block = retrieved_block2.withdrawals

    # retrieve withdrawals from chain db
    retrieved_withdrawals_from_chain_db = chain.chaindb.get_block_withdrawals(
        block2.header
    )

    assert len(retrieved_withdrawals_from_retrieved_block) == len(withdrawals)
    assert len(retrieved_withdrawals_from_chain_db) == len(withdrawals)

    for withdrawal in retrieved_withdrawals_from_retrieved_block:
        assert withdrawal in withdrawals

    for db_withdrawal in retrieved_withdrawals_from_chain_db:
        assert db_withdrawal in withdrawals


def _shanghai_chain(funded_address):
    return MiningChain.configure(
        __name__="ShanghaiBlobCheck",
        vm_configuration=(
            (0, ShanghaiVM.configure(consensus_class=NoProofConsensus)),
        ),
        chain_id=1337,
    ).from_genesis(
        AtomicDB(),
        {"gas_limit": 3141592, "timestamp": 1501851927},
        {
            funded_address: {
                "balance": to_wei(1000, "ether"),
                "nonce": 0,
                "code": b"",
                "storage": {},
            }
        },
    )


def _type_2(vm, private_key, nonce, to):
    unsigned = vm.get_transaction_builder().new_unsigned_dynamic_fee_transaction(
        chain_id=1337,
        nonce=nonce,
        max_priority_fee_per_gas=1,
        max_fee_per_gas=10**10,
        gas=21000,
        to=to,
        value=1,
        data=b"",
        access_list=[],
    )
    return unsigned.as_signed_transaction(private_key)


def _type_3(private_key, nonce, to):
    unsigned = CancunTransactionBuilder.new_unsigned_blob_transaction(
        chain_id=1337,
        nonce=nonce,
        max_priority_fee_per_gas=1,
        max_fee_per_gas=10**10,
        gas=21000,
        to=to,
        value=1,
        data=b"",
        access_list=[],
        max_fee_per_blob_gas=10,
        blob_versioned_hashes=[b"\x01" + b"\x11" * 31],
    )
    return unsigned.as_signed_transaction(private_key)


def test_shanghai_rejects_blob_transaction(funded_address, funded_address_private_key):
    to = b"\x22" * 20
    chain = _shanghai_chain(funded_address)
    vm = chain.get_vm()
    chain.apply_transaction(_type_2(vm, funded_address_private_key, 0, to))
    assert chain.get_vm().state.get_balance(to) == 1
    assert chain.get_vm().state.get_nonce(funded_address) == 1

    with pytest.raises(ValidationError, match="not valid on Shanghai"):
        chain.apply_transaction(_type_3(funded_address_private_key, 1, to))
    assert chain.get_vm().state.get_balance(to) == 1
    assert chain.get_vm().state.get_nonce(funded_address) == 1

    fresh = _shanghai_chain(funded_address)
    with pytest.raises(ValidationError, match="not valid on Shanghai"):
        fresh.mine_all([_type_3(funded_address_private_key, 0, to)])
    head = fresh.get_canonical_head()
    assert head.block_number == 0
    assert fresh.get_vm(head).state.get_nonce(funded_address) == 0
    assert fresh.get_vm(head).state.get_balance(to) == 0

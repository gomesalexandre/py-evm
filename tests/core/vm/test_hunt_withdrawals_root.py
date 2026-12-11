import pytest

from eth.chains.base import (
    MiningChain,
)
from eth_utils import (
    ValidationError,
)
from eth.consensus import (
    NoProofConsensus,
)
from eth.constants import (
    BLANK_ROOT_HASH,
)
from eth.db.trie import (
    make_trie_root_and_nodes,
)
from eth.vm.forks import (
    ShanghaiVM,
)
from eth.vm.forks.shanghai.withdrawals import (
    Withdrawal,
)


@pytest.fixture
def shanghai_at_genesis(base_db, genesis_state):
    return MiningChain.configure(
        __name__="ShanghaiAtGenesis",
        vm_configuration=((0, ShanghaiVM.configure(consensus_class=NoProofConsensus)),),
        chain_id=1337,
    ).from_genesis(
        base_db,
        {},
        genesis_state,
    )


def _mismatched_block(chain):
    coinbase = chain.get_vm().state.coinbase

    # mine a valid empty block: no withdrawals, withdrawals_root is the empty trie hash
    block_import, _, _ = chain.mine_all([])
    valid_block = block_import.imported_block
    assert valid_block.header.withdrawals_root == BLANK_ROOT_HASH
    assert valid_block.withdrawals == ()

    # keep the header untouched and put one withdrawal in the body
    tampered_block = valid_block.copy(
        withdrawals=[
            Withdrawal(
                index=0,
                validator_index=1,
                address=coinbase,
                amount=1,
            )
        ]
    )
    assert tampered_block.header.withdrawals_root == BLANK_ROOT_HASH
    assert len(tampered_block.withdrawals) == 1
    return tampered_block


def test_shanghai_vm_validate_block_rejects_withdrawals_root_mismatch(
    shanghai_at_genesis,
):
    chain = shanghai_at_genesis
    tampered_block = _mismatched_block(chain)

    vm = chain.get_vm(tampered_block.header)
    with pytest.raises(ValidationError, match="withdrawals_root"):
        vm.validate_block(tampered_block)


def test_shanghai_vm_validate_block_accepts_matching_withdrawals_root(
    shanghai_at_genesis,
):
    chain = shanghai_at_genesis
    tampered_block = _mismatched_block(chain)
    withdrawals_root_hash, _ = make_trie_root_and_nodes(tampered_block.withdrawals)
    assert withdrawals_root_hash != BLANK_ROOT_HASH
    matching_block = tampered_block.copy(
        header=tampered_block.header.copy(withdrawals_root=withdrawals_root_hash)
    )

    vm = chain.get_vm(matching_block.header)
    vm.validate_block(matching_block)


def test_shanghai_chain_validate_block_ignores_withdrawals_root(shanghai_at_genesis):
    chain = shanghai_at_genesis
    tampered_block = _mismatched_block(chain)

    chain.validate_block(tampered_block)


def test_shanghai_persist_block_accepts_withdrawals_root_mismatch(shanghai_at_genesis):
    chain = shanghai_at_genesis
    tampered_block = _mismatched_block(chain)

    # persist_block validates via Chain.validate_block, which never looks at
    # withdrawals_root, so the mismatched block is persisted without complaint
    chain.persist_block(tampered_block, perform_validation=True)


def test_shanghai_import_block_rejects_withdrawals_root_mismatch(shanghai_at_genesis):
    chain = shanghai_at_genesis
    tampered_block = _mismatched_block(chain)

    with pytest.raises(ValidationError, match="withdrawals_root"):
        chain.import_block(tampered_block)


def test_shanghai_vm_validate_block_catches_transaction_root_mismatch(
    shanghai_at_genesis, funded_address, funded_address_private_key
):
    # control: the same shaped tamper on the transaction trie is caught
    chain = shanghai_at_genesis
    block_import, _, _ = chain.mine_all([])
    valid_block = block_import.imported_block

    vm = chain.get_vm(valid_block.header)
    tx = vm.create_unsigned_transaction(
        nonce=0,
        gas_price=10**10,
        gas=21000,
        to=funded_address,
        value=1,
        data=b"",
    ).as_signed_transaction(funded_address_private_key)
    tampered_block = valid_block.copy(transactions=[tx])

    with pytest.raises(ValidationError, match="transaction_root"):
        vm.validate_block(tampered_block)

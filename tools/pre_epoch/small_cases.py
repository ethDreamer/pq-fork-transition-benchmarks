#!/usr/bin/env python3
"""Generate small fixtures through literal pinned Heze requests/PQ upgrade; compare runner SSZ.
Run with pinned generated eth_consensus_specs modules on PYTHONPATH. Never used for timings.
"""

import argparse, hashlib, json, pathlib, subprocess
from eth_consensus_specs.heze import mainnet as h
from eth_consensus_specs.pq import mainnet as p
from ruamel.yaml import YAML

PIN = "b9bcbcc1829e2e674492847542f7e61049f62678"


def pq_data(index, revision=0):
    value = index.to_bytes(8, "little")
    return h.Bytes72(
        hashlib.shake_256(value + bytes([revision + 10])).digest(36)
        + hashlib.shake_256(value + bytes([revision + 11])).digest(36)
    )


def request(s, source, target, threshold=8192, data=None):
    h.process_validator_pq_registration_request(
        s,
        h.ValidatorPQRegistrationRequest(
            source_address=h.ExecutionAddress(
                s.validators[source].withdrawal_credentials[12:]
            ),
            source_pubkey=s.validators[source].pubkey,
            target_pubkey=s.validators[target].pubkey,
            pq_data=data if data is not None else pq_data(target),
            sweep_threshold=h.Uint16(threshold),
        ),
    )


def base():
    s = h.BeaconState.empty()
    s.slot = h.Slot(288)
    s.fork = h.Fork(
        previous_version=h.Version(bytes([6, 0, 0, 0])),
        current_version=h.Version(bytes([8, 0, 0, 0])),
        epoch=h.Epoch(9),
    )
    for i in range(64):
        v = h.Validator(
            pubkey=h.BLSPubkey(bytes([128]) + i.to_bytes(47, "little")),
            withdrawal_credentials=h.Bytes32(
                bytes([1 if i < 8 and i % 2 else 2]) + bytes(11) + (i + 1).to_bytes(20, "little")
            ),
            effective_balance=h.Gwei((32 if i < 8 else 2048) * 10**9),
            slashed=h.Boolean(False),
            activation_eligibility_epoch=h.Epoch(0),
            activation_epoch=h.Epoch(0),
            exit_epoch=h.FAR_FUTURE_EPOCH,
            withdrawable_epoch=h.FAR_FUTURE_EPOCH,
        )
        s.validators.append(v)
        s.balances.append(h.Gwei((32 if i < 8 else 2048) * 10**9))
        s.previous_epoch_participation.append(h.ParticipationFlags(0))
        s.current_epoch_participation.append(h.ParticipationFlags(0))
        s.inactivity_scores.append(h.Uint64(0))
    s.finalized_checkpoint.epoch = h.Epoch(7)
    s.current_justified_checkpoint.epoch = h.Epoch(8)
    s.previous_justified_checkpoint.epoch = h.Epoch(7)
    for i in range(64):
        request(s, i, i)
    return s


def cases():
    yield "all-self", base()
    s = base()
    for i in range(8):
        request(s, i, i, 32)
    s.balances[0] = h.Gwei(33 * 10**9)
    s.balances[1] = h.Gwei(33 * 10**9 + 1)
    s.balances[2] = h.Gwei(100 * 10**9)
    request(s, 3, 3, 0)
    request(s, 4, 4, 65535)
    yield "threshold-edges", s
    s = base()
    for i in [1, 2, 3, 4]:
        request(s, i, 0)
    yield "consolidations", s
    s = base()
    request(s, 1, 0)
    request(s, 0, 0, data=pq_data(0, 3))
    yield "stale-key", s
    s = base()
    request(s, 1, 0)
    request(s, 0, 0, 4096)
    yield "stale-threshold", s
    s = base()
    request(s, 1, 0)
    request(s, 0, 2)
    yield "one-hop-overwrite", s
    s = base()
    legacy = h.Bytes72(
        bytes(p.compute_legacy_xmss_pubkey(s.validators[7].pubkey)) + bytes(36)
    )
    request(s, 0, 0, data=legacy)
    request(s, 1, 0, data=legacy)
    yield "reserved-legacy", s
    s = base()
    s.validator_pq_registrations = h.ValidatorPQRegistrations(
        data=[
            r for r in s.validator_pq_registrations if r.validator_index not in (6, 7)
        ]
    )
    s.validators[6].slashed = h.Boolean(True)
    s.validators[6].exit_epoch = h.Epoch(12)
    s.validators[6].withdrawable_epoch = h.Epoch(20000)
    s.validators[7].exit_epoch = h.Epoch(5)
    s.validators[7].withdrawable_epoch = h.Epoch(9)
    yield "slashed-and-exited", s
    s = base()
    request(s, 1, 0)
    for public_key in [
        s.validators[0].pubkey,
        s.validators[1].pubkey,
        h.BLSPubkey(bytes([129]) + bytes(47)),
    ]:
        s.pending_deposits.append(
            h.PendingDeposit(
                pubkey=public_key,
                withdrawal_credentials=s.validators[0].withdrawal_credentials,
                amount=h.Gwei(10**9),
                signature=h.BLSSignature(bytes(96)),
                slot=h.Slot(300),
            )
        )
    s.pending_partial_withdrawals.append(
        h.PendingPartialWithdrawal(
            validator_index=h.ValidatorIndex(1),
            amount=h.Gwei(10**9),
            withdrawable_epoch=h.Epoch(11),
        )
    )
    yield "source-deposits-and-withdrawals", s
    s = base()
    s.validator_pq_registrations = h.ValidatorPQRegistrations(
        data=[r for r in s.validator_pq_registrations if r.validator_index != 6]
    )
    s.validators[6].exit_epoch = h.Epoch(12)
    s.validators[6].withdrawable_epoch = h.Epoch(300)
    s.pending_consolidations.append(
        h.PendingConsolidation(
            source_index=h.ValidatorIndex(6), target_index=h.ValidatorIndex(7)
        )
    )
    yield "ordinary-pending-consolidation", s
    s = base()
    for i in range(2):
        s.builders.append(
            h.Builder(
                pubkey=h.BLSPubkey(bytes([130 + i]) + bytes(47)),
                version=h.Uint8(0),
                execution_address=h.ExecutionAddress(bytes(20)),
                balance=h.Gwei(10**9),
                deposit_epoch=h.Epoch(1),
                withdrawable_epoch=h.FAR_FUTURE_EPOCH,
            )
        )
    s.builder_pq_registrations.append(
        h.BuilderPQRegistration(
            builder_pubkey=s.builders[0].pubkey,
            pq_data=h.Bytes36(bytes(pq_data(100))[:36]),
        )
    )
    quorum = h.get_builder_payment_quorum_threshold(s)
    for position, (index, weight) in enumerate(
        [(0, quorum), (1, quorum), (1, quorum - 1)]
    ):
        s.builder_pending_payments[position] = h.BuilderPendingPayment(
            weight=h.Gwei(weight),
            withdrawal=h.BuilderPendingWithdrawal(
                fee_recipient=h.ExecutionAddress(bytes(20)),
                amount=h.Gwei(10**9),
                builder_index=h.BuilderIndex(index),
            ),
            proposer_index=h.ValidatorIndex(0),
        )
    yield "builder-payment-quorum", s


    s = base()
    key = 42
    pubkey = h.BLSPubkey(h.bls.SkToPk(key))
    credentials = h.Bytes32(bytes([2]) + bytes(31))
    amount = h.Gwei(32 * 10**9)
    message = h.DepositMessage(pubkey=pubkey, withdrawal_credentials=credentials, amount=amount)
    signature = h.BLSSignature(h.bls.Sign(key, h.compute_signing_root(message, h.compute_domain(h.DOMAIN_DEPOSIT))))
    s.pending_deposits.append(h.PendingDeposit(pubkey=pubkey, withdrawal_credentials=credentials, amount=amount, signature=signature, slot=h.Slot(0)))
    # A second deposit for the new key must see the insertion in the indexed lookup.
    s.pending_deposits.append(h.PendingDeposit(pubkey=pubkey, withdrawal_credentials=credentials, amount=h.Gwei(10**9), signature=h.BLSSignature(), slot=h.Slot(0)))
    yield "new-validator-and-topup", s
    s = base()
    s.validator_pq_registrations = h.ValidatorPQRegistrations(data=[r for r in s.validator_pq_registrations if r.validator_index != 6])
    s.validators[6].exit_epoch = h.Epoch(8)
    s.validators[6].withdrawable_epoch = h.Epoch(10)
    s.pending_consolidations.append(h.PendingConsolidation(source_index=h.ValidatorIndex(6), target_index=h.ValidatorIndex(7)))
    request(s, 5, 7)
    yield "maturing-ordinary-and-fork-consolidation", s
    s = base()
    # Exited deposits postpone; withdrawn deposits bypass churn; unfinalized head stops.
    for index, exit_epoch, withdrawable in [(6, 8, 20), (7, 7, 8)]:
        s.validators[index].exit_epoch = h.Epoch(exit_epoch)
        s.validators[index].withdrawable_epoch = h.Epoch(withdrawable)
    for index, slot in [(6, 0), (7, 0), (0, 300), (1, 0)]:
        s.pending_deposits.append(h.PendingDeposit(pubkey=s.validators[index].pubkey, withdrawal_credentials=s.validators[index].withdrawal_credentials, amount=h.Gwei(10**9), signature=h.BLSSignature(), slot=h.Slot(slot)))
    yield "deposit-postpone-withdrawn-unfinalized", s
    s = base()
    s.validators[8].effective_balance = h.Gwei(16 * 10**9)
    s.balances[8] = h.Gwei(16 * 10**9)
    s.validators[9].activation_eligibility_epoch = h.Epoch(6)
    s.validators[9].activation_epoch = h.FAR_FUTURE_EPOCH
    s.validators[10].slashed = h.Boolean(True)
    s.validators[10].withdrawable_epoch = h.Epoch(9 + int(h.EPOCHS_PER_SLASHINGS_VECTOR) // 2)
    s.slashings[0] = h.Gwei(32 * 10**9)
    yield "ejection-activation-slashing", s

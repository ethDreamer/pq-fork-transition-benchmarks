#!/usr/bin/env python3
"""Independent serialized-field audit of the declared A/B/C input transformation.

Does not use the generator's preconsolidation function. Full SSZ roots and epoch
outputs remain the responsibility of the pinned-spec reference replay.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import mmap
from pathlib import Path
import struct
from eth_consensus_specs.heze import mainnet as h
from run_suite import SCENARIOS

VALIDATOR = struct.Struct("<48s32sQ?QQQQ")
REGISTRATION = struct.Struct("<QQ72sH")
assert VALIDATOR.size == h.Validator.get_byte_length() == 121
assert REGISTRATION.size == h.ValidatorPQRegistration.get_byte_length() == 90
FAR = 2**64 - 1


@contextmanager
def state_fields(path):
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        position, fields, variables = 0, {}, []
        for name, field in h.BeaconState.model_fields.items():
            typ = field.annotation
            if typ.is_fixed_size():
                size = typ.get_byte_length(); fields[name] = (position, position + size); position += size
            else:
                offset = struct.unpack_from("<I", data, position)[0]
                variables.append((name, offset)); position += 4
        assert variables[0][1] == position
        for i, (name, start) in enumerate(variables):
            end = variables[i + 1][1] if i + 1 < len(variables) else len(data)
            assert position <= start <= end <= len(data)
            fields[name] = (start, end)
        yield data, fields


def field_hash(data, span):
    start, end = span
    digest = hashlib.sha256()
    for pos in range(start, end, 8 * 1024 * 1024):
        digest.update(data[pos:min(end, pos + 8 * 1024 * 1024)])
    return digest.hexdigest()


def registrations(data, fields):
    start, end = fields["validator_pq_registrations"]
    assert (end - start) % REGISTRATION.size == 0
    for pos in range(start, end, REGISTRATION.size):
        yield REGISTRATION.unpack_from(data, pos)


def balance(data, fields, index):
    return struct.unpack_from("<Q", data, fields["balances"][0] + 8 * index)[0]


def validator(data, fields, index):
    return VALIDATOR.unpack_from(data, fields["validators"][0] + VALIDATOR.size * index)


def audit_group(a_folder, b_folder):
    with state_fields(a_folder / "state.ssz") as (a, af), state_fields(b_folder / "state.ssz") as (b, bf):
        assert af["validators"][1] - af["validators"][0] == bf["validators"][1] - bf["validators"][0]
        n = (af["validators"][1] - af["validators"][0]) // VALIDATOR.size
        epoch = json.loads((a_folder / "manifest.json").read_text())["pq_epoch"] - 1
        edges = {source: target for source, target, _, _ in registrations(a, af) if source != target}
        incoming = {}
        for source, target in edges.items():
            incoming[target] = incoming.get(target, 0) + balance(a, af, source)
        a_self = [(s, t, key, threshold) for s, t, key, threshold in registrations(a, af) if s == t]
        b_regs = list(registrations(b, bf))
        assert b_regs == a_self, "B must REMOVE donor registrations, never turn target keys into donor self registrations"
        assert len({bytes(key[:36]) for _, _, key, _ in b_regs}) == len(b_regs)
        total_a = total_b = 0
        for index in range(n):
            av, bv = validator(a, af, index), validator(b, bf, index)
            ab, bb = balance(a, af, index), balance(b, bf, index)
            total_a += ab; total_b += bb
            if index in edges:
                expected = list(av); expected[2] = 0; expected[6] = epoch - 1; expected[7] = epoch
                assert bv == tuple(expected) and bb == 0
                for name in ("previous_epoch_participation", "current_epoch_participation"):
                    assert b[bf[name][0] + index] == 0
                assert struct.unpack_from("<Q", b, bf["inactivity_scores"][0] + 8 * index)[0] == 0
            elif index in incoming:
                expected = list(av)
                expected[1] = b"\x02" + av[1][1:]
                expected[2] = min((ab + incoming[index]) // 10**9 * 10**9, 2048 * 10**9)
                assert bv == tuple(expected) and bb == ab + incoming[index]
            else:
                assert bv == av and bb == ab
            if index not in edges:
                for name in ("previous_epoch_participation", "current_epoch_participation"):
                    assert a[af[name][0] + index] == b[bf[name][0] + index]
                assert struct.unpack_from("<Q", a, af["inactivity_scores"][0] + 8 * index)[0] == struct.unpack_from("<Q", b, bf["inactivity_scores"][0] + 8 * index)[0]
        assert total_a == total_b
        changed = {"validators", "balances", "validator_pq_registrations", "previous_epoch_participation", "current_epoch_participation", "inactivity_scores", "state_roots", "block_roots", "latest_block_header"}
        for name in af:
            if name not in changed:
                assert field_hash(a, af[name]) == field_hash(b, bf[name]), name + " unexpected A/B difference"
        return dict(verification="Independent raw-SSZ field audit; donor removal, unique surviving keys, balances/statuses/credentials and unchanged fields checked across all validator indices", validator_count=n, selected_sources=len(edges), target_count=len(incoming), total_balance_A_gwei=total_a, total_balance_B_gwei=total_b, preserved_registry_and_indices=True, no_remaining_B_fork_transfers=True, changed_field_allowlist=sorted(changed))


def audit_seed(control_folder, variant_folder, seed):
    manifest = json.loads((variant_folder / "manifest.json").read_text())
    provenance = manifest["provenance"]
    assert provenance["seed_variant"] == seed
    epoch = manifest["pq_epoch"]
    with state_fields(control_folder / "state.ssz") as (control, cf), state_fields(variant_folder / "state.ssz") as (variant, vf):
        allowed = {"randao_mixes", "state_roots", "block_roots", "latest_block_header"}
        for name in cf:
            if name not in allowed:
                assert field_hash(control, cf[name]) == field_hash(variant, vf[name]), name
        start, end = cf["randao_mixes"]
        expected = bytearray(control[start:end])
        vector_size = len(expected) // 32
        mutations = []
        for selected_epoch in (epoch, epoch + 1):
            index = (selected_epoch - int(h.MIN_SEED_LOOKAHEAD) - 1) % vector_size
            payload = b"pq-orbit-benchmark-seed-v1" + struct.pack("<QQ", seed, selected_epoch)
            value = hashlib.sha256(payload).digest()
            expected[index * 32:(index + 1) * 32] = value
            mutations.append(dict(selected_epoch=selected_epoch, mix_index=index, value="0x" + value.hex()))
        assert variant[slice(*vf["randao_mixes"])] == expected
        assert provenance["randao_mutations"] == mutations
    return dict(
        control=control_folder.name,
        seed_variant=seed,
        changed_field_allowlist=sorted(allowed),
        randao_mutations=mutations,
        verification="Every serialized Heze field outside the declared RANDAO and derived history fields agrees with the unmodified low-participation control",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    queue_names = ("pending_deposits", "pending_partial_withdrawals", "pending_consolidations", "builders", "builder_pq_registrations", "builder_pending_payments", "builder_pending_withdrawals")
    with state_fields(args.work / "staging/staging.ssz") as (data, fields):
        staging_queues = {name: field_hash(data, fields[name]) for name in queue_names}
    for name in SCENARIOS:
        folder = args.work / "fixtures" / name
        m = json.loads((folder / "manifest.json").read_text())
        with state_fields(folder / "state.ssz") as (data, fields):
            queue_hashes = {field: field_hash(data, fields[field]) for field in queue_names}
            assert queue_hashes == staging_queues
            start, end = fields["validators"]
            n = (end - start) // VALIDATOR.size
            eligible = active = 0
            epoch = m["pq_epoch"] - 1
            for pos in range(start, end, VALIDATOR.size):
                _, credentials, _, _, _, activation, exit_epoch, _ = VALIDATOR.unpack_from(data, pos)
                eligible += exit_epoch == FAR and credentials[0] in (1, 2)
                active += activation <= epoch < exit_epoch
            assert n == m["counts"]["validator_count"] and active == m["counts"]["active_validator_count"]
            report = dict(registry_count=n, active_validator_count=active, registration_eligible_validator_count=eligible, source_queue_field_sha256=queue_hashes, source_queues_unchanged=True, schema_spec_sha=m["spec_sha"])
        (folder / "input-audit.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for group in ("moderate", "heavy"):
        a = args.work / "fixtures" / f"matrix-{group}-A"
        b = args.work / "fixtures" / f"matrix-{group}-B"
        report = audit_group(a, b)
        for folder in (a, b):
            (folder / "matrix-recipe-audit.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        print("AUDIT PASS", group, report["selected_sources"], flush=True)
    control = args.work / "fixtures" / "low-participation"
    for seed in (1, 2):
        variant = args.work / "fixtures" / f"low-participation-seed-{seed}"
        report = audit_seed(control, variant, seed)
        (variant / "seed-audit.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        print("AUDIT PASS", variant.name, flush=True)

if __name__ == "__main__":
    main()

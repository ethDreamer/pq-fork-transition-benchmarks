#!/usr/bin/env python3
"""Generate and independently replay pinned-spec pre-epoch SSZ fixture artifacts.

This is fixture/reference tooling, not a benchmark implementation. No timing
reported here is a client benchmark result.
"""
import argparse
from contextlib import nullcontext
import gc
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
from eth_consensus_specs.fulu import mainnet as f
from eth_consensus_specs.gloas import mainnet as g
from eth_consensus_specs.heze import mainnet as h
from eth_consensus_specs.pq import mainnet as p
from epoch_reference import configure, optimized, check_permutations
from indexed_pq import indexed
from small_cases import cases, pq_data
import key_only
from ruamel.yaml import YAML

PIN = "b9bcbcc1829e2e674492847542f7e61049f62678"
CONTRACT = "b31a6408f4fc698eff6d65083033113a8ca8ef88"
BENCHMARK = "pq-orbit-pr5989-b9bcbcc-pre-epoch"
SOURCE_ROOT = "0x4ea9ccebfcbc05206c482bac0b8f6d2c7d73678a032d7944534479e00f435784"
SOURCE_SHA = "47d4656898cf297da3b61e867882df5d8fbf70cd5131415a3f6271cfd5ac9c14"
RECIPE = "preconsolidation-v1"


def log(message):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), message, flush=True)


def root(s):
    return "0x" + s.hash_tree_root().hex()


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def tool_identity():
    return {file.name: sha(file.read_bytes()) for file in sorted(Path(__file__).parent.glob("*.py"))}


def bundle(folder, template, epoch):
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copytree(template / "presets", folder / "presets", dirs_exist_ok=True)
    values = YAML(typ="base").load((template / "config.yaml").read_text())
    values.update(PQ_FORK_EPOCH=str(epoch), GLOAS_FORK_EPOCH=str(epoch - 1), HEZE_FORK_EPOCH=str(epoch - 1))
    with (folder / "config.yaml").open("w") as stream:
        YAML().dump(values, stream)
    config = json.loads((template / "config.json").read_text())
    config["PQ_FORK_EPOCH"] = epoch
    write_json(folder / "config.json", config)
    configure(folder)


def counts(s):
    epoch = h.get_current_epoch(s)
    regs = s.validator_pq_registrations
    self_count = sum(r.validator_index == r.target_index for r in regs)
    return dict(validator_count=len(s.validators), registration_count=len(regs), self_registration_count=self_count,
                consolidation_registration_count=len(regs)-self_count, active_validator_count=sum(h.is_active_validator(v, epoch) for v in s.validators),
                total_validator_balance_gwei=sum(map(int, s.balances)), pending_deposit_count=len(s.pending_deposits),
                pending_consolidation_count=len(s.pending_consolidations), pending_partial_withdrawal_count=len(s.pending_partial_withdrawals))


def manifest(s, scenario, provenance):
    blob = s.encode_bytes()
    epoch = int(s.slot + 1) // int(h.SLOTS_PER_EPOCH)
    assert int(s.slot) == epoch * int(h.SLOTS_PER_EPOCH) - 1
    return blob, dict(format_version=2, artifact_role="primary_pre_epoch_input", benchmark_id=BENCHMARK,
        contract_revision=CONTRACT, spec_sha=PIN, preset="mainnet", scenario=scenario,
        boundary_id="before_heze_epoch_processing", process_slot_completed=True,
        boundary="Final-slot process_slot completed; immediately before Heze process_epoch. Run epoch once, increment slot once, then upgrade_to_pq once.",
        state_slot=int(s.slot), pq_epoch=epoch, slots_per_epoch=int(h.SLOTS_PER_EPOCH),
        pre_state_root=root(s), pre_state_sha256=sha(blob), pre_state_bytes=len(blob),
        provenance=provenance, generator_source_sha256=tool_identity(), counts=counts(s))


def to_boundary(s):
    epoch = int(h.get_current_epoch(s)) + 1
    target = epoch * int(h.SLOTS_PER_EPOCH) - 1
    h.process_slots(s, h.Slot(target))
    h.process_slot(s)
    return s


def prepare_source(args):
    bundle(args.output, args.template, 495295)
    blob = args.source.read_bytes()
    assert sha(blob) == SOURCE_SHA
    log("decode Fulu source")
    state = f.BeaconState.decode_bytes(blob)
    assert root(state) == SOURCE_ROOT and int(state.slot) == 15849408
    del blob
    log("pinned Gloas upgrade and PTC initialization")
    with optimized(g, state, log):
        state = g.upgrade_to_gloas(state)
    log("pinned Heze upgrade")
    state = h.upgrade_to_heze(state)
    blob = state.encode_bytes()
    (args.output / "staging.ssz").write_bytes(blob)
    write_json(args.output / "staging.json", dict(spec_sha=PIN, root=root(state), sha256=sha(blob), bytes=len(blob), source_root=SOURCE_ROOT, source_sha256=SOURCE_SHA, source_slot=15849408, counts=counts(state), generator_source_sha256=tool_identity()))
    log("staging saved")


def seed_registrations(s, scenario):
    eligible = [i for i, v in enumerate(s.validators) if v.exit_epoch == h.FAR_FUTURE_EPOCH and h.has_execution_withdrawal_credential(v)]
    pending_targets = {int(x.target_index) for x in s.pending_consolidations}
    if scenario.startswith("low-participation"):
        eligible = [i for i in eligible if s.validators[i].activation_epoch <= h.get_current_epoch(s) and not s.validators[i].slashed and s.validators[i].effective_balance == 32 * 10**9][:8192]
    registrations = {i: h.ValidatorPQRegistration(validator_index=h.ValidatorIndex(i), target_index=h.ValidatorIndex(i), pq_data=pq_data(i), sweep_threshold=h.Uint16((32 if h.has_eth1_withdrawal_credential(s.validators[i]) else 2048) if scenario == "all-self" else 8192)) for i in eligible}
    movable = [i for i in eligible if i not in pending_targets]
    if scenario == "consolidate":
        targets = movable[:(len(movable) + 255) // 256]
        target_set = set(targets)
        for pos, source in enumerate(i for i in movable if i not in target_set):
            target = targets[pos % len(targets)]
            registrations[source].target_index = h.ValidatorIndex(target)
            registrations[source].pq_data = registrations[target].pq_data
    elif scenario == "high-fan-in":
        target = next((i for i in eligible if i in pending_targets), eligible[0])
        for source in movable:
            if source != target:
                registrations[source].target_index = h.ValidatorIndex(target)
                registrations[source].pq_data = registrations[target].pq_data
    s.validator_pq_registrations = h.ValidatorPQRegistrations(data=list(registrations.values()))
    # All self registrations first, then nonself overwrites is a legal request
    # ordering for these entries. Max requests per payload is NOT replayed here.
    assert len({bytes(r.pq_data[:36]) for r in registrations.values() if r.validator_index == r.target_index}) == sum(r.validator_index == r.target_index for r in registrations.values())
    return registrations


def preconsolidate(s, registrations, fraction):
    protected = {int(x.source_index) for x in s.pending_consolidations} | {int(x.target_index) for x in s.pending_consolidations} | {int(x.validator_index) for x in s.pending_partial_withdrawals}
    queued_keys = {bytes(d.pubkey) for d in s.pending_deposits}
    edges = [(int(r.validator_index), int(r.target_index)) for r in registrations.values() if r.validator_index != r.target_index and int(r.validator_index) not in protected and bytes(s.validators[r.validator_index].pubkey) not in queued_keys]
    count = len(edges) * fraction // 100
    chosen = edges[:count]
    before = sum(map(int, s.balances))
    moved = 0
    epoch = int(h.get_current_epoch(s))
    for source, target in chosen:
        amount = int(s.balances[source]); moved += amount
        s.balances[target] = h.Gwei(int(s.balances[target]) + amount)
        s.balances[source] = h.Gwei(0)
        v = s.validators[source]
        v.effective_balance = h.Gwei(0)
        v.exit_epoch = h.Epoch(epoch - 1)
        v.withdrawable_epoch = h.Epoch(epoch)
        s.previous_epoch_participation[source] = h.ParticipationFlags(0)
        s.current_epoch_participation[source] = h.ParticipationFlags(0)
        s.inactivity_scores[source] = h.Uint64(0)
        del registrations[source]
    targets = {target for _, target in chosen}
    for target in targets:
        v = s.validators[target]
        v.withdrawal_credentials = h.Bytes32(h.COMPOUNDING_WITHDRAWAL_PREFIX + v.withdrawal_credentials[1:])
        v.effective_balance = h.Gwei(min(int(s.balances[target]) // 10**9 * 10**9, int(h.MAX_EFFECTIVE_BALANCE_ELECTRA)))
    s.validator_pq_registrations = h.ValidatorPQRegistrations(data=list(registrations.values()))
    assert sum(map(int, s.balances)) == before
    fanin = {}
    for _, target in chosen:
        fanin[target] = fanin.get(target, 0) + 1
    return dict(kind="preconsolidation_sensitivity", family_id=RECIPE, point_id=f"additional-{fraction:02d}", recipe_revision=RECIPE,
        parameters=dict(selected_edge_prefix_percent=fraction, original_group_size=256, selection="ascending source index, queue-protected sources excluded"),
        counts=dict(preconsolidated_sources=count, target_count=len(targets), min_fan_in=min(fanin.values(), default=0), max_fan_in=max(fanin.values(), default=0), transferred_gwei=moved, total_balance_before_gwei=before, total_balance_after_gwei=before),
        controlled_inputs=dict(source_root=SOURCE_ROOT, historical_registry_size=len(s.validators), staging_slot=int(s.slot), queues="unchanged", seed_variant=0),
        changed_inputs=dict(fields=["balances", "effective balances", "source exit/withdrawable epochs", "source participation/inactivity", "target compounding credential prefix", "removed source PQ registrations"], order="seed registrations, synthetic completed consolidations, skipped slots/process_slot, full pinned epoch, slot increment, full PQ upgrade"),
        notes="Synthetic workload sensitivity, not a reachable alternative Heze history or adoption forecast; no historical registry record removed. Modeled consolidation cost is fixture setup, outside timed transition.")


def matrix_registrations(s, group, arm):
    registrations = seed_registrations(s, "matrix")
    protected = {int(x.source_index) for x in s.pending_consolidations} | {int(x.target_index) for x in s.pending_consolidations} | {int(x.validator_index) for x in s.pending_partial_withdrawals}
    queued_keys = {bytes(d.pubkey) for d in s.pending_deposits}
    movable = [i for i in registrations if i not in protected and bytes(s.validators[i].pubkey) not in queued_keys]
    group_size, fraction = (8, 25) if group == "moderate" else (256, 100)
    targets = movable[:(len(movable) + group_size - 1) // group_size]
    target_set = set(targets)
    sources = [i for i in movable if i not in target_set]
    sources = sources[:len(sources) * fraction // 100]
    for position, source in enumerate(sources):
        target = targets[position % len(targets)]
        registrations[source].target_index = h.ValidatorIndex(target)
        registrations[source].pq_data = registrations[target].pq_data
    s.validator_pq_registrations = h.ValidatorPQRegistrations(data=list(registrations.values()))
    transformed = preconsolidate(s, registrations, 100 if arm == "B" else 0)
    return dict(kind="abc_transition_comparison", group_id=group + "-preconsolidation-v1", arm=arm,
        implementation_variant="full", common_spec_sha=PIN, key_only_baseline_spec_sha=key_only.BASELINE_PIN,
        variant_definition="full-pinned-orbit" if arm != "C" else key_only.VARIANT_ID,
        matched_input_id=group + "-B-C", recipe_revision="abc-preconsolidation-v1",
        parameters=dict(group_size=group_size, selected_safe_source_fraction_percent=fraction, selected_transfers=len(sources), source_selection="ascending safe indices after target reservation", queue_protection="ordinary consolidation sources/targets, partial withdrawals and queued deposit pubkeys excluded from source selection"),
        recipe=transformed,
        notes="A retains selected transfer requests; B applies all selected transfers in staging, removes source registrations and retains unique self registrations only. C uses exactly B input with complete key-only upgrade.")

def generate(args):
    bundle(args.output, args.template, 495295)
    blob = args.staging.read_bytes()
    staging_manifest = json.loads(args.staging.with_suffix(".json").read_text())
    assert sha(blob) == staging_manifest["sha256"]
    s = h.BeaconState.decode_bytes(blob); del blob
    assert root(s) == staging_manifest["root"]
    log("seed " + args.scenario)
    experiment = None
    if args.scenario.startswith("matrix-"):
        _, group, arm = args.scenario.split("-")
        experiment = matrix_registrations(s, group, arm)
    else:
        registrations = seed_registrations(s, args.scenario)
        if args.scenario == "all-self":
            experiment = dict(kind="abc_transition_comparison", group_id="ordinary-self-v1", arm="B", implementation_variant="full", common_spec_sha=PIN, key_only_baseline_spec_sha=key_only.BASELINE_PIN, variant_definition="full-pinned-orbit", matched_input_id="ordinary-self-B-C", recipe_revision="none", parameters=dict(selected_transfers=0), notes="Simple no-consolidation ordinary self-registration B/C control; no synthetic preconsolidation.")
    seed = int(args.scenario.rsplit("-", 1)[1]) if "-seed-" in args.scenario else 0
    mutations = []
    if seed:
        for epoch in (495295, 495296):
            index = (epoch + int(h.EPOCHS_PER_HISTORICAL_VECTOR) - int(h.MIN_SEED_LOOKAHEAD) - 1) % int(h.EPOCHS_PER_HISTORICAL_VECTOR)
            value = hashlib.sha256(b"pq-orbit-benchmark-seed-v1" + seed.to_bytes(8, "little") + epoch.to_bytes(8, "little")).digest()
            s.randao_mixes[index] = h.Bytes32(value)
            mutations.append(dict(selected_epoch=epoch, mix_index=index, value="0x" + value.hex()))
    log("advance skipped slots and final process_slot")
    to_boundary(s)
    provenance = dict(source_root=SOURCE_ROOT, source_sha256=SOURCE_SHA, source_slot=15849408, staging_root=staging_manifest["root"], staging_sha256=staging_manifest["sha256"],
        preparation="Exact pinned Fulu->Gloas->Heze upgrades at source slot; synthetic registrations before 32 skipped slots. No synthetic blocks or registration request payload history replayed. Historical roots before source retained, subsequent roots computed by pinned process_slot.",
        seed_variant=seed, randao_mutations=mutations, registration_note="Unique per-source entries equal to self-registration requests followed by matching nonself overwrites; auth/state predicates checked by generator. Saturated request volume is synthetic and not attainable within the single modeled epoch's payload limit.")
    blob, m = manifest(s, args.scenario, provenance)
    if experiment:
        m["experiment"] = experiment
    (args.output / "state.ssz").write_bytes(blob)
    write_json(args.output / "manifest.json", m)
    log("input saved " + m["pre_state_root"])


def run_epoch(s, fast=True):
    with optimized(h, s, log) if fast else nullcontext():
        h.process_epoch(s)
    s.slot = h.Slot(s.slot + 1)
    return s


def run_upgrade(s, fast=True, skip_stage=False, variant="full"):
    if variant == "key_only":
        key_only.validate_projection(s)
        with key_only.definition():
            with indexed(s, log) if fast else nullcontext():
                return key_only.upgrade(s)
    assert variant == "full"
    with indexed(s, log) if fast else nullcontext():
        original = p.process_validator_pq_registrations
        if skip_stage:
            p.process_validator_pq_registrations = lambda _: None
        try:
            return p.upgrade_to_pq(s)
        finally:
            p.process_validator_pq_registrations = original


def verify(args):
    folder = args.fixture
    configure(folder)
    m = json.loads((folder / "manifest.json").read_text())
    assert m["artifact_role"] == "primary_pre_epoch_input" and m["format_version"] == 2 and m["spec_sha"] == PIN
    blob = (folder / "state.ssz").read_bytes()
    assert sha(blob) == m["pre_state_sha256"] and len(blob) == m["pre_state_bytes"]
    s = h.BeaconState.decode_bytes(blob); del blob
    assert root(s) == m["pre_state_root"]
    assert s.fork.current_version == h.config.HEZE_FORK_VERSION
    assert int(p.config.PQ_FORK_EPOCH) == m["pq_epoch"]
    assert m["process_slot_completed"] is True and m["boundary_id"] == "before_heze_epoch_processing"
    assert int(s.slot) == m["pq_epoch"] * int(h.SLOTS_PER_EPOCH) - 1
    log("input verified; full pinned epoch")
    run_epoch(s)
    u_root = root(s)
    u_blob = s.encode_bytes()
    scratch = args.output
    scratch.mkdir(parents=True, exist_ok=True)
    (scratch / "pre-upgrade.ssz").write_bytes(u_blob)
    del u_blob
    c_evidence = None
    if m.get("experiment", {}).get("arm") == "B":
        log("verify C complete key-only from identical U")
        c_state = h.BeaconState.decode_bytes((scratch / "pre-upgrade.ssz").read_bytes())
        projection = key_only.validate_projection(c_state)
        c_post = run_upgrade(c_state, variant="key_only")
        c_candidates = p.get_attesting_candidates(c_post, p.get_current_epoch(c_post))
        c_balances = sorted(int(c_post.validators[i].effective_balance) for i in c_candidates)
        c_counts = dict(validator_count=len(c_post.validators), attesting_candidate_count=len(c_candidates), candidate_effective_balance_min_gwei=min(c_balances, default=0), candidate_effective_balance_max_gwei=max(c_balances, default=0), candidate_effective_balance_sum_gwei=sum(c_balances), candidate_effective_balance_median_gwei=c_balances[len(c_balances)//2] if c_balances else 0, remaining_valid_fork_consolidations=0, total_validator_balance_gwei=sum(map(int, c_post.balances)))
        c_evidence = dict(output_counts=c_counts, input_root=m["pre_state_root"], pre_upgrade_root=u_root, post_root=root(c_post), post_ssz_sha256=sha(c_post.encode_bytes()), projection=projection, common_spec_sha=PIN, baseline_registration_spec_sha=key_only.BASELINE_PIN, variant_definition=key_only.VARIANT_ID, variant_source_sha256=sha(Path(key_only.__file__).read_bytes()))
        del c_post, c_state
        gc.collect()
    post = run_upgrade(s)
    final_root = root(post)
    final_bytes = post.encode_bytes()
    final_sha = sha(final_bytes)
    del post, s, final_bytes
    gc.collect()
    log("full epoch+upgrade verified " + final_root)
    s = h.BeaconState.decode_bytes((scratch / "pre-upgrade.ssz").read_bytes())
    assert root(s) == u_root
    with indexed(s, log):
        valid_edges = len(p.get_consolidation_targets(s))
        p.process_validator_pq_registrations(s)
    checkpoint_root = root(s)
    checkpoint_blob = s.encode_bytes()
    checkpoint_sha = sha(checkpoint_blob)
    (scratch / "checkpoint.ssz").write_bytes(checkpoint_blob)
    checkpoint_size = len(checkpoint_blob)
    del checkpoint_blob
    # Deliberate decode to validate portable checkpoint, with no native cache assumptions.
    del s; gc.collect()
    s = h.BeaconState.decode_bytes((scratch / "checkpoint.ssz").read_bytes())
    assert root(s) == checkpoint_root
    remainder = run_upgrade(s, skip_stage=True)
    assert root(remainder) == final_root
    assert sha(remainder.encode_bytes()) == final_sha
    candidates = p.get_attesting_candidates(remainder, p.get_current_epoch(remainder))
    balances = sorted(int(remainder.validators[i].effective_balance) for i in candidates)
    output_counts = dict(validator_count=len(remainder.validators), attesting_candidate_count=len(candidates), candidate_effective_balance_min_gwei=min(balances, default=0), candidate_effective_balance_max_gwei=max(balances, default=0), candidate_effective_balance_sum_gwei=sum(balances), candidate_effective_balance_median_gwei=balances[len(balances)//2] if balances else 0, remaining_valid_fork_consolidations=valid_edges, total_validator_balance_gwei=sum(map(int, remainder.balances)))
    evidence = dict(spec_sha=PIN, verifier="Pinned Python spec full Heze epoch, slot increment, and PQ upgrade, with small-case differentially checked helper indexing/memoization", input_root=m["pre_state_root"], pre_upgrade_root=u_root, checkpoint_root=checkpoint_root, post_root=final_root, full_post_ssz_sha256=final_sha, remainder_post_ssz_sha256=final_sha, diagnostic_equivalence="Complete encoded output SHA-256 and tree root equal across full upgrade and decoded-checkpoint remainder", helper_source_sha256=tool_identity(), output_counts=output_counts)
    write_json(folder / "reference-verification.json", evidence)
    m.update(expected_pre_upgrade_root=u_root, expected_post_root=final_root, reference_verification="reference-verification.json", output_counts=output_counts)
    write_json(folder / "manifest.json", m)
    if c_evidence is not None:
        c_manifest = json.loads(json.dumps(m))
        c_manifest["expected_post_root"] = c_evidence["post_root"]
        c_manifest["reference_verification"] = "reference-key-only-verification.json"
        c_manifest["experiment"].update(arm="C", implementation_variant="key_only", variant_definition=key_only.VARIANT_ID, variant_source_sha256=c_evidence["variant_source_sha256"])
        c_manifest["output_counts"] = c_evidence["output_counts"]
        write_json(folder / "manifest-key-only.json", c_manifest)
        write_json(folder / "reference-key-only-verification.json", c_evidence)
    diagnostic = dict(format_version=1, artifact_role="registration_stage_checkpoint", benchmark_id=BENCHMARK, spec_sha=PIN, contract_revision=CONTRACT, scenario=m["scenario"], boundary_id="after_process_validator_pq_registrations", source_fixture_sha256=m["pre_state_sha256"], source_input_root=m["pre_state_root"], pre_upgrade_root=u_root, checkpoint_root=checkpoint_root, checkpoint_sha256=checkpoint_sha, checkpoint_bytes=checkpoint_size, expected_post_root=final_root, expected_post_ssz_sha256=final_sha, derivation="Pinned full epoch plus slot increment, then exact process_validator_pq_registrations; remaining_upgrade skips that stage once.", cache_note="Serialized/hashed correctness checkpoint. Decoding does not preserve native cache warmth, ownership or deferred tree work; diagnostic timing must report restoration effects.")
    write_json(scratch / "manifest.json", diagnostic)
    write_json(scratch / "reference-verification.json", evidence)
    for name in ("config.yaml", "config.json"):
        shutil.copyfile(folder / name, scratch / name)
    shutil.copytree(folder / "presets", scratch / "presets", dirs_exist_ok=True)
    log("diagnostic full-byte digest equivalence verified")


def small(args):
    check_permutations()
    key_only.check_baseline_common_helpers()
    # Cross-check staging forks with literal pinned execution on a populated
    # small Fulu state, including Gloas PTC initialization.
    from small_cases import base
    baseline = base()
    fulu = f.BeaconState.empty()
    for name, field in f.BeaconState.model_fields.items():
        if hasattr(baseline, name):
            setattr(fulu, name, field.annotation.decode_bytes(getattr(baseline, name).encode_bytes()))
    literal_gloas = g.upgrade_to_gloas(f.BeaconState.decode_bytes(fulu.encode_bytes()))
    with optimized(g, fulu):
        indexed_gloas = g.upgrade_to_gloas(f.BeaconState.decode_bytes(fulu.encode_bytes()))
    assert literal_gloas.encode_bytes() == indexed_gloas.encode_bytes(), "Gloas staging mismatch"
    assert h.upgrade_to_heze(literal_gloas).encode_bytes() == h.upgrade_to_heze(indexed_gloas).encode_bytes()
    log("PASS literal/indexed staging forks and shuffle projection")
    for name, s in cases():
        folder = args.output / name
        bundle(folder, args.template, 10)
        log("small " + name)
        to_boundary(s)
        blob, m = manifest(s, name, dict(kind="synthetic_small_correctness", registration_history="literal pinned request processor", start_slot=288, final_slot=319))
        (folder / "state.ssz").write_bytes(blob)
        literal = run_epoch(h.BeaconState.decode_bytes(blob), fast=False)
        u_bytes = literal.encode_bytes(); u_root = root(literal)
        fast = run_epoch(h.BeaconState.decode_bytes(blob), fast=True)
        assert fast.encode_bytes() == u_bytes, name + " indexed epoch mismatch"
        literal_post = run_upgrade(literal, fast=False)
        post_bytes = literal_post.encode_bytes(); post_root = root(literal_post)
        fast_post = run_upgrade(fast, fast=True)
        assert fast_post.encode_bytes() == post_bytes, name + " indexed upgrade mismatch"
        stage = h.BeaconState.decode_bytes(u_bytes)
        p.process_validator_pq_registrations(stage)
        x_bytes = stage.encode_bytes(); x_root = root(stage)
        indexed_stage = h.BeaconState.decode_bytes(u_bytes)
        with indexed(indexed_stage):
            p.process_validator_pq_registrations(indexed_stage)
        assert indexed_stage.encode_bytes() == x_bytes
        remainder = run_upgrade(h.BeaconState.decode_bytes(x_bytes), fast=False, skip_stage=True)
        assert remainder.encode_bytes() == post_bytes
        (folder / "reference-pre-upgrade.ssz").write_bytes(u_bytes)
        (folder / "reference-checkpoint.ssz").write_bytes(x_bytes)
        (folder / "reference-post.ssz").write_bytes(post_bytes)
        if all(r.validator_index == r.target_index for r in h.BeaconState.decode_bytes(blob).validator_pq_registrations):
            c_literal = run_upgrade(h.BeaconState.decode_bytes(u_bytes), fast=False, variant="key_only")
            c_fast = run_upgrade(h.BeaconState.decode_bytes(u_bytes), fast=True, variant="key_only")
            assert c_literal.encode_bytes() == c_fast.encode_bytes(), name + " indexed C mismatch"
            c_bytes = c_literal.encode_bytes()
            (folder / "reference-key-only-post.ssz").write_bytes(c_bytes)
            write_json(folder / "reference-key-only-verification.json", dict(input_root=m["pre_state_root"], pre_upgrade_root=u_root, post_root=root(c_literal), post_ssz_sha256=sha(c_bytes), variant_definition=key_only.VARIANT_ID, baseline_registration_spec_sha=key_only.BASELINE_PIN, variant_source_sha256=sha(Path(key_only.__file__).read_bytes()), verification="Complete literal/indexed key-only outputs equal; byte-identical B/C input and epoch output"))
        else:
            try:
                key_only.validate_projection(h.BeaconState.decode_bytes(blob))
            except AssertionError:
                pass
            else:
                raise AssertionError("C accepted invalid consolidation projection")
        m.update(expected_pre_upgrade_root=u_root, expected_post_root=post_root, reference_verification="reference-verification.json")
        write_json(folder / "manifest.json", m)
        if (folder / "reference-key-only-verification.json").exists():
            c_evidence = json.loads((folder / "reference-key-only-verification.json").read_text())
            c_manifest = json.loads(json.dumps(m))
            c_manifest.update(expected_post_root=c_evidence["post_root"], reference_verification="reference-key-only-verification.json", experiment=dict(kind="abc_transition_comparison", group_id="small-" + name, arm="C", implementation_variant="key_only", variant_definition=key_only.VARIANT_ID, common_spec_sha=PIN, key_only_baseline_spec_sha=key_only.BASELINE_PIN, matched_input_id="small-" + name + "-B-C"))
            write_json(folder / "manifest-key-only.json", c_manifest)
        write_json(folder / "reference-verification.json", dict(spec_sha=PIN, input_root=m["pre_state_root"], pre_upgrade_root=u_root, checkpoint_root=x_root, post_root=post_root, full_post_ssz_sha256=sha(post_bytes), checkpoint_ssz_sha256=sha(x_bytes), verification="Literal and indexed epoch, literal and indexed upgrade, literal/indexed stage, decoded diagnostic remainder all equal complete SSZ bytes", helper_source_sha256=tool_identity()))
        log("PASS " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    stage = sub.add_parser("prepare-source"); stage.add_argument("--source", type=Path, required=True); stage.add_argument("--template", type=Path, required=True); stage.add_argument("--output", type=Path, required=True)
    gen = sub.add_parser("generate"); gen.add_argument("--staging", type=Path, required=True); gen.add_argument("--template", type=Path, required=True); gen.add_argument("--output", type=Path, required=True); gen.add_argument("--scenario", required=True, choices=["all-self", "consolidate", "high-fan-in", "low-participation", "low-participation-seed-1", "low-participation-seed-2", "matrix-moderate-A", "matrix-moderate-B", "matrix-heavy-A", "matrix-heavy-B"])
    check = sub.add_parser("verify"); check.add_argument("--fixture", type=Path, required=True); check.add_argument("--output", type=Path, required=True)
    cases_parser = sub.add_parser("small"); cases_parser.add_argument("--template", type=Path, required=True); cases_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    {"prepare-source": prepare_source, "generate": generate, "verify": verify, "small": small}[args.command](args)

if __name__ == "__main__":
    main()

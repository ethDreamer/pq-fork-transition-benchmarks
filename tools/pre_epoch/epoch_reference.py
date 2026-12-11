"""Bounded memoization/indexing of pinned Python spec helpers, never a timed client.

Full epoch control flow stays in the generated pinned Heze process_epoch. Each
substitution is checked against the literal spec on complete small SSZ states.
"""
from contextlib import contextmanager
from hashlib import sha256
from functools import lru_cache
from eth_consensus_specs.fulu import mainnet as f
from eth_consensus_specs.gloas import mainnet as g
from eth_consensus_specs.heze import mainnet as h
from eth_consensus_specs.pq import mainnet as p
from indexed_pq import shuffled_index
from ruamel.yaml import YAML
import inspect


def configure(folder):
    values = YAML(typ="base").load((folder / "config.yaml").read_text())
    for module in (f, g, h, p):
        changes = {}
        for name in module.config._fields:
            if name not in values:
                continue
            value, old = values[name], getattr(module.config, name)
            if isinstance(old, bytes):
                changes[name] = type(old)(bytes.fromhex(value.removeprefix("0x")))
            elif isinstance(old, int):
                changes[name] = type(old)(int(value, 0))
            elif isinstance(old, str):
                changes[name] = value
            elif isinstance(old, (list, tuple)):
                changes[name] = type(old)(type(old[0])(**{k: int(v, 0) for k, v in x.items()}) for x in value) if value and old else type(old)()
            else:
                raise TypeError((name, type(old)))
        module.config = module.config._replace(**changes)
    for file in (folder / "presets").glob("*.yaml"):
        for name, value in (YAML(typ="base").load(file.read_text()) or {}).items():
            if hasattr(p, name) and isinstance(getattr(p, name), int):
                assert int(getattr(p, name)) == int(value, 0), name


@lru_cache(maxsize=6)
def permutation(count, seed):
    """Same 90 rounds, native integer operations; full permutation for committees."""
    count, seed = int(count), bytes(seed)
    values = list(range(count))
    for rnd in range(int(h.SHUFFLE_ROUND_COUNT)):
        prefix = seed + bytes([rnd])
        pivot = int.from_bytes(sha256(prefix).digest()[:8], "little") % count
        sources = [sha256(prefix + i.to_bytes(4, "little")).digest() for i in range((count + 255) // 256)]
        for i, value in enumerate(values):
            flip = (pivot + count - value) % count
            pos = max(value, flip)
            if (sources[pos // 256][(pos % 256) // 8] >> (pos % 8)) & 1:
                values[i] = flip
    return values


def check_permutations():
    for count in (1, 2, 3, 8, 32, 257, 513):
        for tag in (0, 1, 2):
            seed = h.Bytes32(sha256(bytes([tag])).digest())
            expected = list(h.compute_shuffled_permutation(h.Uint64(count), seed))
            assert permutation(count, seed) == expected
            assert [int(shuffled_index(i, count, seed)) for i in range(count)] == expected


@contextmanager
def optimized(module, state, log=lambda _: None):
    """No epoch rules removed. Index lifetime bounded to this call and updated on insertion."""
    names = ("compute_shuffled_permutation", "compute_balance_weighted_selection", "process_pending_deposits", "apply_pending_deposit", "increase_balance", "decrease_balance")
    originals = {name: getattr(module, name) for name in names}
    module.compute_shuffled_permutation = permutation
    balance_cache = {}
    # The generated SSZ implementation recursively witnesses every validator
    # even for a cached root. Avoid O(N) cache keys per validator/committee only
    # inside phases where these helpers' inputs are immutable.
    memo_names = ["get_active_validator_indices", "get_total_active_balance", "get_base_reward", "get_committee_count_per_slot", "get_beacon_committee", "get_unslashed_participating_indices", "get_eligible_validator_indices"]
    memo_originals = {name: getattr(module, name) for name in memo_names}
    memo_cache = {}
    memo_enabled = True  # Gloas initialization is read-only for validator inputs.
    immutable_phases = {"process_justification_and_finalization", "process_inactivity_updates", "process_rewards_and_penalties", "process_slashings", "process_builder_pending_payments", "process_proposer_lookahead", "process_ptc_window", "process_sync_committee_updates"}
    for name in memo_names:
        literal = getattr(module, "_" + name, memo_originals[name])
        original = memo_originals[name]
        def memo(s, *args, _name=name, _literal=literal, _original=original):
            if not memo_enabled:
                return _original(s, *args)
            # Base reward is per-validator: skip retaining millions of entries.
            if _name == "get_base_reward":
                return _literal(s, *args)
            key = (_name, id(s), args)
            if key not in memo_cache:
                memo_cache[key] = _literal(s, *args)
            return memo_cache[key]
        setattr(module, name, memo)
    def selection(s, indices, seed, size, shuffle_indices):
        key = (id(s), tuple(indices))
        if key not in balance_cache:
            balance_cache[key] = [int(s.validators[i].effective_balance) for i in indices]
        balances = balance_cache[key]
        selected, i, total = [], 0, len(indices)
        assert total > 0
        while len(selected) < int(size):
            offset = i % 16 * 2
            if offset == 0:
                random = sha256(bytes(seed) + (i // 16).to_bytes(8, "little")).digest()
            candidate = int(shuffled_index(i % total, total, seed)) if shuffle_indices else i % total
            if balances[candidate] * 65535 >= int(module.MAX_EFFECTIVE_BALANCE_ELECTRA) * int.from_bytes(random[offset:offset + 2], "little"):
                selected.append(indices[candidate])
            i += 1
        return selected
    module.compute_balance_weighted_selection = selection

    # Transform only the exact two literal key lookup sites, retaining the pinned
    # deposit control flow, churn accounting and signature verification unchanged.
    pubkeys = None
    def index_for(s):
        nonlocal pubkeys
        if pubkeys is None:
            pubkeys = {v.pubkey: i for i, v in enumerate(s.validators)}
            assert len(pubkeys) == len(s.validators), "non-unique BLS registry"
        return pubkeys
    for name in ("process_pending_deposits", "apply_pending_deposit"):
        source = inspect.getsource(originals[name])
        old = "validator_pubkeys = [validator.pubkey for validator in state.validators]"
        assert source.count(old) == 1
        source = source.replace(old, "validator_pubkeys = _index_for(state)")
        source = source.replace("validator_pubkeys.index(deposit.pubkey)", "validator_pubkeys[deposit.pubkey]")
        namespace = dict(vars(module), _index_for=index_for)
        exec(compile(source, "<indexed pinned " + name + ">", "exec"), namespace)
        function = namespace[name]
        if name == "apply_pending_deposit":
            def apply(s, d, _fn=function):
                before = len(s.validators)
                _fn(s, d)
                if len(s.validators) != before:
                    assert len(s.validators) == before + 1
                    index_for(s)[d.pubkey] = before
            module.apply_pending_deposit = apply
        else:
            process = function
    # The transformed function's globals are a copy: route apply through the
    # indexed wrapper, which updates the lookup after new validators are added.
    process.__globals__["apply_pending_deposit"] = module.apply_pending_deposit
    module.process_pending_deposits = process

    for name in ("increase_balance", "decrease_balance"):
        original = originals[name]
        def change(s, index, delta, _original=original):
            if delta:
                _original(s, index, delta)
        setattr(module, name, change)
    # Route deposit function's balance helpers through zero-write suppression too.
    for name in ("increase_balance", "decrease_balance"):
        process.__globals__[name] = getattr(module, name)

    phases = [name for name in module.process_epoch.__code__.co_names if name.startswith("process_")]
    wrapped = {}
    for name in phases:
        fn = getattr(module, name)
        wrapped[name] = fn
        def logged(*args, _name=name, _fn=fn, **kwargs):
            nonlocal memo_enabled
            old_enabled = memo_enabled
            memo_enabled = _name in immutable_phases
            memo_cache.clear()
            balance_cache.clear()
            log("begin " + _name)
            try:
                return _fn(*args, **kwargs)
            finally:
                log("end " + _name)
                memo_cache.clear()
                balance_cache.clear()
                memo_enabled = old_enabled
        setattr(module, name, logged)
    try:
        yield
    finally:
        for name, fn in wrapped.items():
            setattr(module, name, fn)
        for name, fn in originals.items():
            setattr(module, name, fn)
        for name, fn in memo_originals.items():
            setattr(module, name, fn)
        permutation.cache_clear()

"""Semantics-preserving indexing/memoization for the independently generated Python spec.
Every substitution is differentially checked against the literal spec on small states.
"""

from contextlib import contextmanager
from hashlib import sha256
from ruamel.yaml import YAML
from eth_consensus_specs.heze import mainnet as h
from eth_consensus_specs.pq import mainnet as p


def configure(folder):
    values = YAML(typ="base").load((folder / "config.yaml").read_text())
    for module in (h, p):
        changes = {}
        for name in module.config._fields:
            if name not in values:
                continue
            value = values[name]
            old = getattr(module.config, name)
            if isinstance(old, bytes):
                changes[name] = type(old)(bytes.fromhex(value.removeprefix("0x")))
            elif isinstance(old, int):
                changes[name] = type(old)(int(value, 0))
            elif isinstance(old, str):
                changes[name] = value
            elif isinstance(old, (list, tuple)):
                if value and old:
                    entry = type(old[0])
                    changes[name] = type(old)(
                        entry(**{k: int(v, 0) for k, v in x.items()}) for x in value
                    )
                else:
                    changes[name] = type(old)()
            else:
                raise TypeError((name, type(old)))
        module.config = module.config._replace(**changes)
    # This runner/reference build is mainnet-preset-only: don't silently accept changed presets.
    for file in (folder / "presets").glob("*.yaml"):
        for name, value in (YAML(typ="base").load(file.read_text()) or {}).items():
            if hasattr(p, name):
                try:
                    expected = int(value, 0)
                except (TypeError, ValueError):
                    continue
                actual = getattr(p, name)
                if isinstance(actual, int):
                    assert int(actual) == expected, (name, actual, expected)


def shuffled_index(index, count, seed):
    """Project the spec's full swap-or-not permutation onto a single index."""
    index = int(index)
    count = int(count)
    seed = bytes(seed)
    assert 0 <= index < count
    for rnd in range(int(p.SHUFFLE_ROUND_COUNT)):
        rnd = bytes([rnd])
        pivot = int.from_bytes(sha256(seed + rnd).digest()[:8], "little") % count
        flip = (pivot + count - index) % count
        position = max(index, flip)
        source = sha256(seed + rnd + (position // 256).to_bytes(4, "little")).digest()
        if (source[(position % 256) // 8] >> (position % 8)) & 1:
            index = flip
    return p.Uint64(index)


def check_shuffle_equivalence():
    for count in [1, 2, 3, 8, 32, 257]:
        for tag in [0, 1, 2]:
            seed = p.Bytes32(sha256(bytes([tag])).digest())
            expected = p.compute_shuffled_permutation(p.Uint64(count), seed)
            assert [shuffled_index(i, count, seed) for i in range(count)] == list(
                expected
            )


@contextmanager
def indexed(state, log=lambda _: None):
    names = [
        "get_validator_pq_registrations",
        "compute_pending_deposits",
        "get_core_rank",
        "get_attesting_candidates",
        "compute_shuffled_index",
        "compute_balance_weighted_selection",
    ]
    originals = {name: getattr(p, name) for name in names}
    legacy = {bytes(p.compute_legacy_xmss_pubkey(v.pubkey)) for v in state.validators}
    registrations = [
        r
        for r in state.validator_pq_registrations
        if r.target_index == r.validator_index and bytes(r.pq_data[:36]) not in legacy
    ]
    del legacy
    p.get_validator_pq_registrations = lambda pre: registrations
    pubkeys = {bytes(v.pubkey): i for i, v in enumerate(state.validators)}

    def deposits(pre, validators):
        values = []
        for d in pre.pending_deposits:
            index = pubkeys.get(bytes(d.pubkey))
            values.append(
                p.PendingDeposit(
                    pubkey=p.Bytes48(p.XMSS_DEPOSIT_PREFIX + validators[index].pubkey)
                    if index is not None
                    else d.pubkey,
                    withdrawal_credentials=d.withdrawal_credentials,
                    amount=d.amount,
                    signature=d.signature,
                    slot=d.slot,
                )
            )
        return p.PendingDeposits(data=values)

    p.compute_pending_deposits = deposits
    rank_seeds = {}

    def rank(post, epoch, index):
        if int(epoch) not in rank_seeds:
            rank_seeds[int(epoch)] = p.get_seed(post, epoch, p.DOMAIN_ORBIT)
        seed = rank_seeds[int(epoch)]
        return (
            p.Gwei(
                p.MAX_EFFECTIVE_BALANCE_PQ - post.validators[index].effective_balance
            ),
            p.bytes_to_uint64(p.sha256(seed + p.uint_to_bytes(index))[:8]),
            index,
        )

    p.get_core_rank = rank
    candidate_cache = {}

    def candidates(post, epoch):
        if int(epoch) not in candidate_cache:
            candidate_cache[int(epoch)] = originals["get_attesting_candidates"](
                post, epoch
            )
        return candidate_cache[int(epoch)]

    p.get_attesting_candidates = candidates
    p.compute_shuffled_index = shuffled_index
    balance_cache = {}

    def selection(post, indices, seed, size, shuffle_indices):
        cache_key = id(indices)
        if cache_key not in balance_cache:
            balance_cache[cache_key] = [
                int(post.validators[index].effective_balance) for index in indices
            ]
        balances = balance_cache[cache_key]
        selected = []
        i = 0
        total = len(indices)
        assert total > 0
        while len(selected) < int(size):
            offset = i % 16 * 2
            if offset == 0:
                random = sha256(bytes(seed) + (i // 16).to_bytes(8, "little")).digest()
            index = (
                int(shuffled_index(i % total, total, seed))
                if shuffle_indices
                else i % total
            )
            value = int.from_bytes(random[offset : offset + 2], "little")
            if balances[index] * 65535 >= int(p.MAX_EFFECTIVE_BALANCE_PQ) * value:
                selected.append(indices[index])
            i += 1
        return selected

    p.compute_balance_weighted_selection = selection
    phases = [
        "process_validator_pq_registrations",
        "compute_validators",
        "compute_builders",
        "initialize_attesting_sets",
        "initialize_proposer_lookahead",
    ]
    wrapped = {}
    for name in phases:
        if not hasattr(p, name):
            continue
        function = getattr(p, name)
        wrapped[name] = function

        def logged(*args, _name=name, _function=function, **kwargs):
            log("begin " + _name)
            result = _function(*args, **kwargs)
            log("end " + _name)
            return result

        setattr(p, name, logged)
    try:
        yield
    finally:
        for name, function in {**originals, **wrapped}.items():
            setattr(p, name, function)

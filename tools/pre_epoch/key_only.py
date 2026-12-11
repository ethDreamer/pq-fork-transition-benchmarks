"""Executable C definition: key-only registrations on the common pinned Orbit fork.

Common code: potuz/consensus-specs b9bcbcc1829e2e674492847542f7e61049f62678.
Registration semantics: ethereum/consensus-specs ba67f6b06e2bfd082f0b70688c47b55c01b75a63.
Shared input envelope: all registrations must be unique self registrations. C
ignores target_index/sweep_threshold; every other field is retained unchanged.
This is a complete upgrade from the ordinary Heze input, NOT a stage checkpoint.
"""
from contextlib import contextmanager
import inspect
import ast
import re
from pathlib import Path
from eth_consensus_specs.pq import mainnet as p

BASELINE_PIN = "ba67f6b06e2bfd082f0b70688c47b55c01b75a63"
VARIANT_ID = "orbit-key-only-v1"


def validate_projection(pre):
    sources, keys = set(), set()
    for registration in pre.validator_pq_registrations:
        assert registration.target_index == registration.validator_index, "C rejects consolidation registrations"
        assert registration.validator_index < len(pre.validators)
        assert int(registration.validator_index) not in sources, "duplicate source"
        key = bytes(registration.pq_data[:36])
        assert key not in keys, "duplicate ordinary PQ key"
        sources.add(int(registration.validator_index)); keys.add(key)
    return dict(registration_count=len(sources), distinct_pq_keys=len(keys), projection="Same Heze SSZ; drop only self target_index and sweep_threshold logically. All other fields identical.")


def registrations(pre):
    # Literal key-only filter at the baseline pin. Reserved legacy keys remain
    # filtered, exactly as in the common key migration.
    legacy_pubkeys = [p.compute_legacy_xmss_pubkey(v.pubkey) for v in pre.validators]
    return [r for r in pre.validator_pq_registrations if p.XMSSPubkey(r.pq_data[:36]) not in legacy_pubkeys]


# Compile the complete pinned upgrade body with one declared stage removed.
# This is a separate entry point: it never restores or consumes a stage-output X.
source = inspect.getsource(p.upgrade_to_pq)
removed = "    process_validator_pq_registrations(pre)\n"
assert source.count(removed) == 1
source = source.replace(removed, "")
source = source.replace("def upgrade_to_pq(", "def upgrade_to_pq_key_only(", 1)
exec(compile(source, "<orbit-key-only-v1 complete upgrade>", "exec"), p.__dict__)
upgrade = p.upgrade_to_pq_key_only


@contextmanager
def definition():
    original = p.get_validator_pq_registrations
    p.get_validator_pq_registrations = registrations
    try:
        yield
    finally:
        p.get_validator_pq_registrations = original


def check_baseline_common_helpers():
    """Prove key migration is shared; only preset/config lookup representation differs."""
    text = (Path(__file__).parent / "reference_sources/key-only-fork.md").read_text()
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    class ConfigNormalization(ast.NodeTransformer):
        def visit_Attribute(self, node):
            if isinstance(node.value, ast.Name) and node.value.id == "config" and node.attr == "UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY":
                return ast.Name(id=node.attr, ctx=ast.Load())
            return self.generic_visit(node)
    for name in ("compute_validators", "compute_builders", "compute_pending_deposits", "compute_builder_pending_withdrawals", "compute_builder_pending_payments"):
        baseline = ast.parse(next(x for x in blocks if x.startswith("def " + name + "(")))
        common = ConfigNormalization().visit(ast.parse(inspect.getsource(getattr(p, name))))
        assert ast.dump(baseline) == ast.dump(common), name + " baseline migration semantics differ"

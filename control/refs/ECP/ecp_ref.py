"""Remote-only Electra process_slashings excerpt runner. CPython 3.10+, stdlib."""
import __future__
import copy
import hashlib
import json
import os
import platform
import re
import sys
from itertools import groupby
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
EPOCH = 1_000_000
ETH = 10**9
STEP = 100_000
NEVER = 2**64 - 1
LOCK = {
    "ECP01.md": "04708c679161c77234e6e5ea2c88f404b6945574aa8d50b2956d45725a2e5c0c",
    "ECP02.md": "95519084a4689b0bbbbaa9db9fb1d6e48d6c7be83a8dd21bc82a83cf96a6254a",
    "ECP03.yaml": "458b5b0dd9e0219667ceccce27eee0a96560ee7918863c44cd79ba3f29369622",
    "ECP04.yaml": "ad30262a50a0781e711edba465911a67ebb9d1ad1b0a910e1d091af5a5283529",
    "ECP05.yaml": "98d9d23a2bb9e9b776536c1c37eb714b9f5b91f0a3bbe9c9d441b13cf4cd477a",
}
REGIONS = {
    "ECP02.md": [
        (672, 676, "is_active_validator"), (833, 837, "compute_epoch_at_slot"),
        (919, 923, "get_current_epoch"), (971, 975, "get_active_validator_indices"),
        (1046, 1052, "get_total_balance"), (1058, 1063, "get_total_active_balance"),
        (1120, 1124, "decrease_balance")
    ],
    "ECP01.md": [
        (462, 463, "is_compounding_withdrawal_credential"),
        (469, 473, "has_compounding_withdrawal_credential"),
        (533, 540, "get_max_effective_balance"),
        (834, 848, "process_slashings"), (978, 992, "process_effective_balance_updates")
    ]
}
PRESET = {
    "ECP03.yaml": {14: "HYSTERESIS_QUOTIENT", 16: "HYSTERESIS_DOWNWARD_MULTIPLIER",
                   18: "HYSTERESIS_UPWARD_MULTIPLIER", 27: "EFFECTIVE_BALANCE_INCREMENT",
                   34: "SLOTS_PER_EPOCH", 51: "EPOCHS_PER_SLASHINGS_VECTOR"},
    "ECP04.yaml": {10: "PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX"},
    "ECP05.yaml": {6: "MIN_ACTIVATION_BALANCE", 8: "MAX_EFFECTIVE_BALANCE_ELECTRA"}
}

def need(value, key):
    if not value:
        raise ValueError("ECP_" + key)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def uint(n):
    need(type(n) is int and 0 <= n <= NEVER, "UINT64")
    return n

def build():
    files, texts, fragments, params = {}, {}, {}, {}
    for name, locked in LOCK.items():
        source = (BASE / "upstream" / name).read_bytes()
        need(digest(source) == locked, "FILE_" + name)
        files[name] = locked
        texts[name] = source.decode("utf8").splitlines(keepends=True)
    for name, bindings in PRESET.items():
        for line, key in bindings.items():
            m = re.fullmatch(key + r": ([0-9]+)", texts[name][line - 1].strip())
            need(m is not None, key)
            params[key] = uint(int(m.group(1)))
    need("Bytes1('0x02')" in texts["ECP01.md"][135], "WITHDRAWAL_PREFIX")
    allowed = {"sum": sum, "min": min, "max": max, "enumerate": enumerate, "set": set}
    env = {"__builtins__": allowed, "COMPOUNDING_WITHDRAWAL_PREFIX": b"\x02", **params,
           "ValidatorIndex": uint, "Gwei": uint, "Epoch": uint, "uint64": uint}
    # Only the digest-pinned controller excerpts are executable. Inputs are integer pairs.
    for name, scopes in REGIONS.items():
        for first, last, key in scopes:
            body = "".join(texts[name][first-1:last])
            need(body.startswith("def " + key + "("), key)
            fragments[key] = digest(body.encode("utf8"))
            src = "\n" * (first - 1) + body
            exec(compile(src, name, "exec", flags=__future__.annotations.compiler_flag, dont_inherit=True), env)
    return env, params, files, fragments

def build_state(w, x):
    # 64 subjects at their midpoint. Off-cycle slashes took place two epochs earlier.
    active = [2048] * 292 + [1984]
    other = 20*w - 2048
    count = (other + 2047) // 2048
    q, r = divmod(other, count)
    outsiders = [q + (i < r) for i in range(count)]
    need(min(outsiders) >= 32 and max(outsiders) <= 2048, "OFF_CYCLE")
    validators, balances, window = [], [], [0] * 8192
    def add(effective, balance, when):
        index = len(validators)
        wd = NEVER if when is None else when + 8192
        if when is not None:
            window[when % len(window)] += effective * ETH
        validators.append(SimpleNamespace(
            slashed=when is not None, activation_epoch=1,
            exit_epoch=NEVER if when is None else EPOCH - 1024,
            withdrawable_epoch=wd, effective_balance=uint(effective * ETH),
            withdrawal_credentials=b"\x02" + (index+1).to_bytes(31, "big")))
        balances.append(uint(balance))
    for sign in (-1, 1):
        for _ in range(32):
            add(32, 32*ETH + sign*x*STEP, EPOCH-4096)
    for effective in outsiders:
        add(effective, effective*ETH, EPOCH-4098)
    for effective in active:
        add(effective, effective*ETH, None)
    return SimpleNamespace(validators=validators, balances=balances,
                           slot=32*EPOCH+31, slashings=window), outsiders

def account_groups(state):
    # Consecutive equal account records are stored once with their multiplicity.
    # String epochs preserve the unsigned 64-bit sentinel in JSON consumers.
    fields = ((v.slashed, v.activation_epoch, str(v.exit_epoch), str(v.withdrawable_epoch),
               v.effective_balance, amount, v.withdrawal_credentials[:1].hex())
              for v, amount in zip(state.validators, state.balances, strict=True))
    return [[sum(1 for _ in members), *key] for key, members in groupby(fields)]

def execute(row, spec):
    need(type(row) is list and len(row) == 2 and all(type(z) is int for z in row), "ROW")
    w, x = row
    need(200 <= w <= 11000 and 0 <= x <= 2500, "DOMAIN")
    state, others = build_state(w, x)
    original = state.balances.copy()
    effective = [v.effective_balance for v in state.validators]
    # A separate hysteresis probe checks consistency between actual and effective
    # balances. process_epoch itself updates effective balances after slashings.
    probe = copy.deepcopy(state)
    spec["process_effective_balance_updates"](probe)
    need(effective == [v.effective_balance for v in probe.validators], "HYSTERESIS")
    groups = account_groups(state)
    current = spec["get_current_epoch"](state)
    active = spec["get_total_active_balance"](state)
    window = [[k, b] for k, b in enumerate(state.slashings) if b]
    need(current == EPOCH and active == 600000*ETH, "ACTIVE")
    need(sum(state.slashings) == w*20*ETH and 3*sum(state.slashings) <= NEVER, "WINDOW")
    trace, calls = [], []
    original_decrease = spec["decrease_balance"]
    def capture(s, i, delta):
        before = s.balances[i]
        original_decrease(s, i, uint(delta))
        calls.append([i, before, delta, uint(s.balances[i])])
    spec["decrease_balance"] = capture
    try:
        for shift, marked in [(-1, True), (1, True), (0, False), (0, True)]:
            state.slot = 32*(EPOCH+shift)+31
            for v in state.validators[:64]:
                v.slashed = marked
            calls = []
            returned = spec["process_slashings"](state)
            need(returned is None, "RETURN")
            if shift or not marked:
                need(not calls and state.balances == original, "CONTROL")
            else:
                need([c[0] for c in calls] == list(range(64)), "COHORT")
                need(state.balances[64:] == original[64:], "OTHERS")
            trace.append({"epoch":spec["get_current_epoch"](state), "slot":state.slot,
                          "marked":marked, "calls":calls, "returned":returned,
                          "totalAfter":sum(state.balances[:64]), "otherAfter":sum(state.balances[64:]),
                          "groupsAfter":account_groups(state)})
    finally:
        spec["decrease_balance"] = original_decrease
    tail = state.balances[:64]
    need(len(set(tail[:32])) == len(set(tail[32:])) == 1, "GROUPS")
    values = [tail[0], tail[32], sum(tail), sum(original[:64])-sum(tail)]
    need(all(z % STEP == 0 for z in values), "SCALE")
    return {"row":row, "result":[z//STEP for z in values], "log":trace, "active":active,
            "groupsBefore":groups, "window":window, "others":others, "effective":effective[:64],
            "withdrawable":[v.withdrawable_epoch for v in state.validators[:64]]}

def main():
    need(os.environ.get("GITHUB_ACTIONS") == "true" and os.geteuid() != 0, "REMOTE_ONLY")
    need(sys.implementation.name == "cpython" and sys.version_info >= (3,10)
         and len(sys.argv) == 3, "ARGS")
    spec, params, files, fragments = build()
    # One Gwei below the lower equality threshold must change the effective balance.
    probe, _ = build_state(200, 2500)
    probe.balances[0] -= 1
    spec["process_effective_balance_updates"](probe)
    control = [v.effective_balance for v in probe.validators[:2]]
    need(control == [31*ETH, 32*ETH], "LOWER_THRESHOLD")
    rows = json.loads(Path(sys.argv[1]).read_bytes())
    need(type(rows) is list and len(rows) > 0, "INPUTS")
    output = dict(compiler="CPython " + platform.python_version(), fork="electra",
                  programs=fragments, files=files, source=digest(Path(__file__).read_bytes()),
                  setup={"preset":params, "activeEth":[[292,2048],[1,1984]], "probe":control},
                  raw=[execute(row, spec) for row in rows])
    Path(sys.argv[2]).write_text(json.dumps(output, separators=(",",":")), encoding="ascii")

if __name__ == "__main__":
    main()

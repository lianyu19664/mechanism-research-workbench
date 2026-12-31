"""Optional local projection checks, independent of admission and proof verification.

Register a reviewed adapter by family in PROJECTIONS. It must provide
generated(seed, domain), predict(input, mutation='') and a space-separated
MUTANTS string. Never import executable code based on a candidate's card.
"""
from common import C, h, load, require

PROJECTIONS = {}


def kill(adapter, rows, outputs):
    """Return one observed difference per mutation and reject surviving variants."""
    hits = []
    for mutation in adapter.MUTANTS.split():
        for i, (row, out) in enumerate(zip(rows, outputs, strict=True)):
            alt = adapter.predict(row, mutation)
            require(len(alt) == len(out), 'MUTATION_OBSERVATIONS')
            if alt != out:
                column = next(j for j, value in enumerate(alt) if value != out[j])
                hits.append([mutation, i, column, h(row), out[column], alt[column]])
                break
        else:
            raise ValueError('SURVIVING_MUTATION ' + mutation)
    return hits


def check_projections():
    """Exercise optional prediction tables without Lean, RPC or a protocol engine."""
    total_rows = total_hits = checked = 0
    for path in sorted((C / 'bindings').glob('*.json')):
        edition = load(C / 'editions' / path.name)
        adapter = PROJECTIONS.get(edition.get('family', path.stem.split('-')[0]))
        if adapter is None:
            print(f'{path.stem} skipped (no local projection)')
            continue
        domain = load(path)
        rows, _ = adapter.generated('a' * 64, domain)
        rows = list(rows)
        require(rows and adapter.MUTANTS.split(), 'EMPTY_PROJECTION')
        outputs = [adapter.predict(row) for row in rows]
        require(all(len(out) == len(domain['observations']) for out in outputs),
                f'{path.stem} observation count mismatch')
        hits = kill(adapter, rows, outputs)
        print(f'{path.stem} {len(rows)} inputs, {len(hits)} mutations detected')
        total_rows += len(rows)
        total_hits += len(hits)
        checked += 1
    print(f'{checked} local projections, {total_rows} inputs, {total_hits} mutations detected')


if __name__ == '__main__':
    check_projections()

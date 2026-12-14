# Behavior-Preserving Refactoring Patterns (Track A — 97% Default)

Apply these patterns to reduce nesting, clarify intent, and remove accidental complexity
without sacrificing readability.

## 1. Flatten Nesting with Guard Clauses

Invert failure or edge conditions and return/continue early instead of nesting the happy path.

```python
# Before (depth 4)
def process_order(order):
    if order is not None:
        if order.items:
            if order.customer.is_active:
                return charge(order)
            else:
                raise InactiveCustomerError()
        else:
            return None
    return None

# After (depth 1)
def process_order(order):
    if order is None or not order.items:
        return None
    if not order.customer.is_active:
        raise InactiveCustomerError()
    return charge(order)
```

## 2. Replace Long Condition Chains with Dispatch Tables

When branching maps discrete keys to handlers or values, prefer a dictionary/Map over
repeated `if/elif` or `switch` boilerplate.

```ts
// Before
function getFeeRate(tier: string): number {
  if (tier === 'free') return 0.05;
  if (tier === 'pro') return 0.02;
  if (tier === 'enterprise') return 0.005;
  throw new Error(`Unknown tier: ${tier}`);
}

// After
const FEE_RATES: Record<string, number> = {
  free: 0.05,
  pro: 0.02,
  enterprise: 0.005,
};

function getFeeRate(tier: string): number {
  const rate = FEE_RATES[tier];
  if (rate === undefined) throw new Error(`Unknown tier: ${tier}`);
  return rate;
}
```

## 3. Rule of Three vs. Premature Abstraction

- **Delete speculative layers**: If an interface, factory, or wrapper has only **one** concrete implementation and forwards calls unchanged, inline it.
- **Extract at three+ uses**: When three blocks share identical structure and vary only by parameters or callbacks, extract one well-named helper.
- **Avoid boolean flag arguments**: Do not merge two genuinely different behaviors into one function controlled by `isSpecial: boolean`; keep separate focused functions sharing a small private helper.

## 4. Separate Pure Computation from Side Effects

Pull calculation, validation, and formatting into pure functions while keeping network,
disk, database, and clock access at the outer boundary. Pure functions require zero mocks
to test and are trivial to optimize later if profiling ever flags them.

## 5. Simplify Boolean Expressions & Redundant Temporaries

```ts
// Before
function canPublish(user: User, doc: Doc): boolean {
  const isOwner = doc.ownerId === user.id;
  if (isOwner && !doc.archived) {
    return true;
  } else {
    return false;
  }
}

// After
function canPublish(user: User, doc: Doc): boolean {
  return doc.ownerId === user.id && !doc.archived;
}
```

## 6. Anti-Patterns — Micro-Optimizations to Avoid (or Undo)

When refactoring cold paths, **remove** premature micro-optimizations that hurt readability without profiler evidence:
- **Obscure manual index loops on tiny collections**: Prefer clear `map`/`filter`/comprehensions over `for (let i = 0, len = arr.length; i < len; ++i)` when `arr` has 10–500 items.
- **Bit-twiddling in domain logic**: Never write `x >> 1` or `(n & 1) === 0` in business code instead of `Math.floor(x / 2)` or `n % 2 === 0`.
- **Premature in-memory caching without eviction/invalidation**: Unbounded global caches leak memory and create stale-data bugs for negligible latency gains.
- **Replacing readable ORM/query builders with fragile raw SQL**: Only drop down to raw SQL when `EXPLAIN ANALYZE` or profiling proves the ORM query is a dominant bottleneck.

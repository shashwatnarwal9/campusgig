# Week 8 : The Wallet Accepted "1e3" Rupees

# Parsing Money Typed by People

## Error:

The obvious way to read the top-up amount is
`Number()`.  In Node, the conversions give:

```
"1e3"   Number: 1000   parseFloat: 1000
"0x10"  Number: 16     parseFloat: 0
"1.234" Number: 1.234  parseFloat: 1.234
"12abc" Number: NaN    parseFloat: 12
19.99*100 = 1998.9999999999998  Math.floor: 1998
```

So `1e3` would be a valid Rs 1,000, `0x10` Rs 16, and
Rs 19.99 could become 1998 paise.

## Relevant Context

``` ts
const paise = Math.floor(Number(amount) * 100);
```

The backend stores whole paise and rejects fractions, so
the browser must produce an exact integer.

## Key Observation

`Number()` understands far more syntax than a person
means when typing money, and multiplying a float by 100
inherits floating-point error.

## Solution

`src/lib/format.ts` parses the digits as text and never
goes through a float:

``` ts
export function rupeesToPaise(input: string): number | null {
  const match = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(input.trim().replace(/,/g, ''));
  if (!match) return null;
  const paise = Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'));
  return paise > 0 ? paise : null;
}
```

Tests in `wallet.test.tsx` accept `1500`, `1,500.5`,
`0.01` and ` 12.34 `, and reject `''`, `0`, `0.00`, `-5`,
`1.234`, `abc`, `1e3` and `12345678`.

**Because**

Rupees and paise are parsed as separate integers, so the
result is exact, and anything that is not a plain amount
with at most two decimals is refused before a request is
sent.

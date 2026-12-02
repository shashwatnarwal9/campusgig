# Week 12 : Checkout Would Not Open After One Failure

# Loading Razorpay Checkout Once

## Error:

With a cached loading promise and no reset, a single
failed load of `checkout.js` (for example on a flaky
connection) makes every later *Add money* click fail
with the same error, even after the network is back,
until the page is reloaded.

## Relevant Context

To keep the wallet page light, Razorpay's script is
loaded only on the first top-up, and the loading promise
is cached so it is fetched once:

``` ts
loading ??= new Promise<void>((resolve, reject) => { ... });
return loading;
```

## Key Observation

Caching a promise also caches its *rejection*.  A failed
load has to clear the cache and remove the broken script
tag so the next attempt starts fresh.

## Solution

`src/lib/razorpay.ts`:

``` ts
const script = document.createElement('script');
script.src = CHECKOUT_SRC;
script.onload = () => resolve();
script.onerror = () => {
  loading = null;
  script.remove();
  reject(new Error('checkout-unavailable'));
};
document.head.appendChild(script);
```

On the wallet page, one top-up keeps one idempotency key
across retries:

``` ts
// One key per top-up: a retry after a failed request reuses it, so the server
// can never apply the same top-up twice.
const pendingKey = useRef<string | null>(null);
```

**Because**

A successful load is reused, a failed one is forgotten,
and retrying the same top-up can never credit the wallet
twice.

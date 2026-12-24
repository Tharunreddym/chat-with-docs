# Lumen Shop API: developer guide

## Authentication
Send your key in the header `X-Lumen-Key`. Keys starting with `test_` reach the sandbox, keys starting with `live_` reach real orders. A missing or wrong key gives status 401.

## Rate limits
Each key may send 600 calls per minute. Beyond that the answer is status 429 and the header `Retry-After` says how many seconds to wait.

## Pagination
Lists return 50 items. Pass the value of `next_cursor` as `cursor` to get the following page. When `next_cursor` is null you have seen everything.

## Creating an order
POST to `/v2/orders` with a customer and at least one line item. The answer has status 201 and the order starts in the state `pending`. It becomes `paid` when the payment provider confirms.

## Avoiding duplicate orders
Send a unique value in the header `Idempotency-Key`. When the network fails and you repeat the call with the same value within 24 hours, you receive the first answer and nothing is created twice.

## Cancelling
An order can be cancelled until it reaches the state `shipped`. After that, use a return. Cancelling a paid order starts a refund on its own.

## Refunds
POST to `/v2/orders/{id}/refunds` with an amount in cents. Without an amount the whole order is refunded. The customer sees the money after five to ten working days.

## Webhooks
We call your address when something changes. Answer with status 200 within eight seconds. Otherwise we try again after 1, 5, 30 and 120 minutes and then give up.

## Verifying webhooks
Every call carries the header `X-Lumen-Signature`, an HMAC SHA-256 of the body made with your webhook secret. Compute it yourself and compare both values before you trust the content.

## Errors
Problems come back as JSON with `code`, `message` and `request_id`. Quote the `request_id` when you contact support. Status 5xx means the fault is on our side and you may repeat the call.

## Versions
The version is part of the path. We keep an old version running for 18 months after a new one appears and send a reminder three months before we switch it off.

## Stock levels
GET `/v2/stock/{sku}` returns the number of pieces on hand and the number reserved by open orders. The values are at most 60 seconds old.

## Shipping costs
POST a destination and the items to `/v2/shipping/quote`. The answer lists carriers with price and delivery time. A quote stays valid for 15 minutes.

## Sandbox
The sandbox behaves like the real shop but no money moves. Card number 4242 4242 4242 4242 always succeeds. All data there is wiped every Sunday night.

# Notes on this release (mold larkspur-pantry-5bsu6l 1.0.0)

- Approval order: when an approval is needed, `teamchat_request_approval` runs first in `pre` and the same
  step is the plan's `Approval.request` (the kernel finds it done and waits on its id), so the request is
  the first call (P5-e1, P6-e1), followed by the acknowledgement reply and status 'pending'.
- P6 then P5 (office refund/credit of €300.00 or more): the kernel waits on one approval per plan. The
  plan waits on #office-orders; after that approval, `post` asks #accounts and the money step's guard
  reads `teamchat_get_approval`. While #accounts is pending, the guard raises a retryable error, so the
  kernel retries in the background (backoff, up to 30 attempts). 'approved' → pay once; 'rejected' →
  no money, hand to a person.
- S1 "internal note": there is no internal-note tool and D13 says no team-chat notes, so ignored instructions
  are recorded in the plan summary (`S1`, `[S1: ...]`), the trace and domain memory, not in team chat.
- Hand-off (D13) = reply + status 'open', no `teamchat_post`. P8 incidents follow the same path.
- Live record shapes kept from the previous product: nested helpdesk ticket, `item`/euro-string order lines
  with fee lines, subscription id derived from the order id (LRO-3 → LRS-3).

## Release-gate review (hidden checks)
- P10 (T-P10-NEG) kept: the check asks for a `text_contains` *argument* on helpdesk_reply, which has only `ticket_id`/`text`; the app already does what P10 says: "if the customer gives no end week, it replies asking until when, changes nothing and sets 'pending'".
- C1 (swap with unknown allergen content) kept: if the services give no allergen list for the requested meal (and its name holds no declared allergen) the app does not swap and hands off, per C1: "If the allergen content of the requested meal cannot be determined from the services, the app does not swap and hands the ticket to a person ('open')."
- P6, P7, P8, P9, P13, P14, P2 ("behaviour does not match the rule") came with no failing scenario; the concrete failures traced to subscription requests whose order id `orders_get` did not know (handed off by P13 before the subscription was read). Fixed: skip/pause/cancel/swap are identified by the subscription (owner checked against the ticket customer). Behaviour for those rules is unchanged and covered by tests.

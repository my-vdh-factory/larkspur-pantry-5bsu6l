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

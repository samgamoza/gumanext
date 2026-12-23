# Privacy notice and terms

`/privacy` and `/terms` are written in plain language from what the product does today. **They are drafts, not legal
advice.** Until a lawyer approves them:

* both pages say "This is a draft" and ask search engines to skip them;
* the claim form and "Get a free website" link to them but do not ask owners to agree to them.

## To put them into effect

1. Have a lawyer review `frontend/src/app/privacy/page.tsx` and `frontend/src/app/terms/page.tsx`, and settle the
   questions below.
2. Build the portal with `NEXT_PUBLIC_LEGAL_NAME`, `NEXT_PUBLIC_LEGAL_ADDRESS`, `NEXT_PUBLIC_SUPPORT_CONTACT` and
   `NEXT_PUBLIC_LEGAL_REVIEWED_ON` (the date they take effect). The draft notice goes away, and the forms start saying
   "By continuing you agree to our terms".

## Questions for the lawyer

* Which registered name, address and privacy contact belong on these pages? Is a data protection officer, or
  registration with the National Privacy Commission, needed?
* May we collect and use the listed details of a business owned by one person before they have heard from us, and what
  must the first message tell them?
* **How long may we keep things?** Nothing is deleted on a schedule today, and there is no delete button: staff act on
  a request by hand. The notice promises only that people can ask.
* Where will the servers be? Are any of the text, email, payment or AI companies outside the Philippines? The notice does
  not say so yet.
* When a business's customer books, chats or fills in a form, is the business responsible for those details and are we
  acting for it? Is an agreement between us needed?
* What limits on liability, governing law and way of settling disputes should the terms carry? They carry none now.
* For websites outside the Philippines, what has to change?

## Keeping them true

The notice says: visits are counted without storing internet addresses, there are no advertising trackers, passwords
cannot be read back, and card details stay with the payment company. A change to any of those must change the page too.

# Bookings and phone numbers saved the Philippine way

Until December 2026 every business's booking calendar ran on Manila time, and a local phone number a visitor typed was
read as a Philippine one, whatever country the business was in. New records are right: the time zone follows the
business's address (or its owner picks one), and a local number is read as one from the business's own country.

Records saved before that are **left as they are**. A customer may have been told a time from them, so nobody should
find their booking moved by itself.

## See which ones are wrong

```bash
python -m app.cli abroad-records
```

It only reads. It lists:

- **time_zones**: businesses abroad whose saved zone isn't used in their country, with the zone their address points to
  (`likely_zone`, empty when it could be more than one) and each upcoming booking: the clock time the customer was told,
  the moment that was saved, and the moment it should have been.
- **phone_numbers**: where a number was saved with the Philippine code although it is only valid in the business's
  country. Numbers are partly hidden. One that is valid in both countries isn't listed, because nobody can tell.

## Correct them

Time zone: the owner sees a notice on their Bookings page and picks the right one. New bookings are then right.
Upcoming bookings keep their saved moment, so their time on the page changes; the page says so before saving.

For upcoming bookings, the clock time the customer was told is the one to keep: "10:00 AM" was meant as 10:00 AM at the
business. So the saved moment should become `would_become`, and the customer needs no message, because nothing they were
told changes. Do this together with the zone, for one business at a time, after its owner agrees, and before the
reminder goes out.

Phone numbers: replace `63` with the business's own country code (`would_become`). Check first that the customer list
doesn't already have that person under the right number.

Nothing in the code does either of these by itself.

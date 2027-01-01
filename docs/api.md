# The addresses of the service

The live service is at `https://seat-rush.onrender.com`, and in Docker at `http://127.0.0.1:8010`.
Both have the page `/docs`, where one can try every address. "Entry" means an entry in the
[log](decisions.md).

**This is the list of version 2.0.** [/docs](https://seat-rush.onrender.com/docs) shows what the live
service has right now. Version 1.1 had no addresses with `/orders`, none of their errors, and no
`order_id` in `/me/bookings`.

The free server sleeps after 15 minutes without a request. The first request after such a pause
takes about a minute, or gets the error 502. Then ask again.

## Reading

Nobody has to log in for these.

| Address | Answer |
|---|---|
| [/shows](https://seat-rush.onrender.com/shows) | the next 14 evenings, with the number of free seats |
| [/shows/1](https://seat-rush.onrender.com/shows/1) | one evening, by its id from the list |
| [/shows/1/seats](https://seat-rush.onrender.com/shows/1/seats) | the 200 seats of this evening: free, held or booked |
| [/health](https://seat-rush.onrender.com/health) | the process runs, and which commit |
| [/ready](https://seat-rush.onrender.com/ready) | if Postgres and Redis answer. It can be 10 seconds old |
| [/metrics](https://seat-rush.onrender.com/metrics) | how many requests there were since the last start, and how long they took |

When the service starts, it makes its tables and adds an evening for every day of the next six
months.

The seat map can be a second old: the service keeps the finished answer in its memory for that long.
It sells nothing twice, because Postgres decides about every seat. The runs that compare it with a
copy in Redis and with no copy are in [load.md](load.md). The page asks for the map again every 5
seconds.

## Accounts

`POST /auth/signup` makes an account, and `POST /auth/login` gives a token, a signed note that is
good for one hour. Both take a `name` and a `password`. `GET /me` says who is logged in. The token
travels in the header `Authorization: Bearer ...`.

Take a made-up name. The service stores the name, a hash of the password, when the account was made,
and the holds, orders and bookings of this buyer.

## Holding and booking

These need the token.

| Request | Answer |
|---|---|
| `POST /seats/{id}/hold` | The seat is held for two minutes. The answer says how many seconds are left. Who holds it already gets the same hold back, with the same end. 409 if it is taken, 410 if its evening has begun. |
| `POST /holds/{id}/confirm` with a header `Idempotency-Key` | A pretend payment, and the seat is booked. The same request with the same key pays and books only once. 410 if the hold has ended. |
| `DELETE /holds/{id}` | The hold is let go, and the seat is free at once. The same request twice does no harm. 409 if the seat is booked. |
| `GET /me/bookings` | The bookings of this buyer, the newest first. At most 200, and `more` says if there are others. Seats that were paid together have the same `order_id`. A seat that was booked alone has `null` there. |

A booking is final: nobody can give the seat back. All answers and their reasons are in the entries
19, 21, 37 and 38.

## Several seats in one order

These need the token too. An order is 1 to 6 seats of one evening. All of them are held, or none.
One payment books them all. The rules and their reasons are in entry 82.

| Request | Answer |
|---|---|
| `PUT /orders/{number}` with `{"seat_ids": [3, 4, 5]}` | All these seats are held for two minutes. Whoever asks makes the number. It is a UUID, a long number made by chance. The same request again gives the same order back, with the same end (200). So a lost answer does no harm. 409 `seats_taken` if a seat is taken, and then none is held. 410 if the evening has begun. |
| `POST /orders/{number}/confirm` with a header `Idempotency-Key` | One pretend payment, and all seats are booked. The answer names a booking for each seat. The same request with the same key pays and books only once. 410 if the order has ended. |
| `DELETE /orders/{number}` | All seats are let go, and they are free at once. The same request twice does no harm. 409 if the order is booked. |

- The seats of an order cannot be changed. Let the order go, and make a new one with a new number.
- A seat that you hold already counts as taken for a new order.
- The addresses for one seat do not see the seats of an order. So nobody can confirm or let go one
  seat of an order alone.

## The rush

`POST /rush` lets 50 pretend buyers want one seat at the same moment. It needs no login. The answer
has the result and the milliseconds of every buyer. The same function decides as for a real hold.
The buyers start inside the service, so the way through the internet is not in these times. Only one
rush runs at a time, and after it comes a pause of 10 seconds (entry 61).

## Errors

Every error has the same shape:

    {"detail": "This seat is taken.", "code": "seat_taken", "request": "54a9cd2dec63524e"}

`detail` is a sentence for people, `code` is a fixed word for a program, and `request` is the number
of the request in the log. It is also in the header `X-Request-ID` of every answer. A wrong input
also has `fields`: what is wrong and where, and never what was sent. `seats_taken` also has
`seat_ids`: the seats of this request that are taken.

If Postgres does not answer, a buyer gets 503 after some seconds. After a 503 at "confirm", send the
same request with the same key again: it says if the seat is booked.

| Code | Status | Sentence |
|---|---|---|
| `not_logged_in` | 401 | Please log in. |
| `wrong_login` | 401 | Name or password is wrong. |
| `name_taken` | 409 | This name is taken. |
| `too_many_logins` | 503 | Too many people are logging in. Try again in a moment. |
| `no_such_show` | 404 | There is no such show. |
| `no_such_seat` | 404 | There is no such seat. |
| `no_such_hold` | 404 | There is no such hold. |
| `seat_taken` | 409 | This seat is taken. |
| `no_such_order` | 404 | There is no such order. |
| `seats_taken` | 409 | Some of these seats are taken, so none is held. |
| `different_evenings` | 422 | All seats of an order must be of one evening. |
| `order_used` | 409 | This number belongs to another order. |
| `order_ended` | 410 | This order has ended. |
| `already_paid` | 409 | This order is booked already. |
| `show_has_begun` | 410 | This evening has begun. Its seats are no longer for sale. |
| `hold_ended` | 410 | This hold has ended. |
| `already_booked` | 409 | You have already booked this seat with this hold. |
| `booking_is_final` | 409 | You have booked this, and a booking is final. |
| `wrong_key` | 400 | Send a header Idempotency-Key with 1 to 100 characters. |
| `key_used` | 422 | This Idempotency-Key was used for another hold or order. |
| `payment_refused` | 402 | The payment was refused. Try again with a new Idempotency-Key. |
| `too_many_requests` | 429 | Too many requests. Try again in {seconds} seconds. |
| `rush_is_running` | 429 | A rush is already running. Try again in {seconds} seconds. |
| `rush_needs_a_pause` | 429 | The last rush has just ended. Try again in {seconds} seconds. |
| `rush_seat_is_held` | 409 | The last rush was cut off, and its seat is still held. Try again in {seconds} seconds. |
| `no_rush` | 503 | The rush is not possible right now. |
| `wrong_input` | 422 | Something in this request is missing or wrong. |
| `wrong_request` | 400 | This request cannot be read. |
| `unknown_address` | 404 | There is nothing at this address. |
| `wrong_method` | 405 | This address does not answer this kind of request. |
| `database_down` | 503 | The service cannot reach its data right now. Try again in a moment. |
| `unexpected` | 500 | Something went wrong here. It is not your fault. |

## Limits

Who asks too often gets 429 and the seconds to wait. The limit for an internet address was tested on
the live service: a laptop over the limit was refused, false address headers did not help it, and a
phone with another address still got the list (entry 34).

| What | For one buyer or one name | For one internet address | In |
|---|---|---|---|
| Signing up | | 20 | 10 minutes |
| Logging in | 10 | 30 | 1 minute |
| Holding | 20 | 120 | 1 minute |
| Confirming | 20 | 120 | 1 minute |
| Letting go | 20 | 120 | 1 minute |
| Starting a rush | | 3 | 1 minute |
| Reading | | 120 | 1 minute |

**An order counts as often as it has seats.** So with orders of 6 seats a buyer gets 3 in a minute,
and the fourth is refused. After a refusal everything of this kind is refused until the minute ends,
also an order that would still have fitted. Confirming and letting go count an order as one.

The counters lie in Redis, except those for reading. When Redis is down, the service counts in its
own memory, and holding and booking go on. For the limits an internet address is kept for at most
ten minutes, and it is not written into the log of the service. The reasons are in entry 30.
`/health` and `/ready` have no limit.

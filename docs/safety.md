# Safety basics

What is protected, and what shows it. A thing without proof is not in this table. All tests run in
CI on every push.

| What | How | Shown by |
|---|---|---|
| Passwords | Only a hash is stored: Argon2id, with 19 MiB of memory for each one. | `test_only_a_hash_with_the_chosen_settings_is_stored` in `tests/test_accounts.py` |
| Which names exist | At the login, a wrong name and a wrong password get the same answer after the same work. Signing up does tell that a name is taken. | `test_unknown_name_and_wrong_password_look_the_same` in `tests/test_accounts.py` |
| The token | It ends after one hour. A token that has ended, has no end, or is signed with another key or method is refused. | `test_only_a_good_token_gets_in` in `tests/test_accounts.py` |
| The key of the tokens | Without a key of at least 32 characters the service does not start. | `test_service_does_not_start_without_a_good_key` in `tests/test_accounts.py` |
| Inputs | Names, passwords, ids, keys and the seats of an order are checked first. An error says what is wrong and never repeats what was sent. | `test_422_never_repeats_what_was_sent` in `tests/test_accounts.py`, `test_422_does_not_repeat_a_part_of_the_address` in `tests/test_errors.py`, `test_bad_key` in `tests/test_booking.py`, `test_a_wrong_list_of_seats` in `tests/test_orders.py` |
| Guessing passwords | 10 logins a minute for one name, 30 for one internet address. | `test_every_limit` in `tests/test_limits.py` |
| Holding many seats | 20 seats a minute for one buyer, 120 for one internet address. An order counts as often as it has seats. | `test_every_seat_of_an_order_counts` and `test_every_seat_counts_for_the_address_too` in `tests/test_limits.py` |
| The address of a visitor | A forged header does not help. | `test_a_forged_header_changes_nothing` in `tests/test_limits.py`, and live in entry 34 of the [log](decisions.md) |
| Holds and orders of others | Nobody can confirm them or let them go. The answer is the same as for one that does not exist. | `test_hold_of_another_buyer_looks_like_no_hold` and `test_only_the_buyer_who_has_the_hold_can_let_it_go` in `tests/test_booking.py`, `test_the_order_of_somebody_else_looks_like_no_order` in `tests/test_orders.py` |
| One seat of an order | It cannot be confirmed or let go alone. Otherwise an order could be booked only in part. | `test_the_addresses_for_one_seat_do_not_see_an_order` in `tests/test_orders.py` |
| Bookings of others | Everybody sees only their own. The seat map names nobody. | `test_each_buyer_sees_only_their_own_bookings` in `tests/test_bookings.py`, `test_no_answer_names_a_buyer_or_a_hold` in `tests/test_shows.py` |
| Secrets | They come only from the environment. The repository has their names and no values, and git and Docker ignore `.env` files. | `test_the_example_names_every_setting_and_no_value` in `tests/test_errors.py`, [.gitignore](../.gitignore), [.dockerignore](../.dockerignore), [render.yaml](../render.yaml) |
| The seat of the rush | For real buyers it does not exist: they can neither hold it nor see it, also not in an order. Nobody can sign up or log in with the name of a pretend buyer. | `test_for_a_real_buyer_the_seat_does_not_exist` and `test_nobody_can_be_a_pretend_buyer` in `tests/test_rush.py`, `test_a_seat_that_nobody_can_order` in `tests/test_orders.py` |
| CI | It has no secrets. It can only read the repository, except for one job that brings the finished page to GitHub Pages and runs no code of ours. | [ci.yml](../.github/workflows/ci.yml) |
| The log | No name, password, token or internet address, also after an error. | `test_nothing_secret_is_in_any_line` and `test_an_unexpected_error_is_one_line_without_its_text` in `tests/test_log.py` |
| The container | The service runs as the user `seatrush`, without the rights of root. | The last lines of the [Dockerfile](../Dockerfile) |
| Other pages | A browser shows our answers only to pages at `https://vaibhavpanchal9.github.io`. These are all pages of this account at GitHub, and not only the one of this project, because such a permission has no path. | `test_another_page_can_read_none` and `test_our_page_can_read_every_answer` in `tests/test_pages.py`, [render.yaml](../render.yaml) |
| The page itself | It loads only its own files and asks only the service. No package may run a program while it is installed. | `the page may reach only itself and the service` in `web/src/screen.test.tsx`, [web/.npmrc](../web/.npmrc) |
| The login in the browser | The token, the name, the held order and an order without a clear answer lie in `sessionStorage`, for this tab only. They are removed after a 401 and after "Log out". No password is kept. | `after a 401 the token is removed`, `"Log out" lets a living hold go first` and `a guest gets an account and the seat` in `web/src/buyer.test.tsx` |

On 30 December 2026 a review looked for known holes in the pinned packages with `pip-audit` and
found none. That is true for this day only.

## What is not covered

- Nobody looks for new holes in the packages by itself.
- A token cannot be taken back. Whoever steals one can use it until its hour is over. Only a new
  `TOKEN_KEY` ends it, and that logs everybody out.
- What can read `sessionStorage`, and with it the token: every script in our page, the extensions of
  the browser, and everybody at the open tab. Also every other page at
  `https://vaibhavpanchal9.github.io` that is opened in the same tab, because the browser keeps it
  by address and not by folder. So nothing foreign may be put on this account at GitHub.
- Every guest makes an account that stays in the database.
- Somebody can use up the logins of another name with wrong passwords. Then its owner cannot log in
  during that minute.
- Many internet addresses together get around the limits. `/health` and `/ready` have no limit.
- Anybody can start a rush without a login, 3 times a minute for one address. During it and for 10
  seconds after it nobody else can start one, and a seat map can take up to three seconds.
- A few accounts can keep a whole evening blocked without paying. Orders do not make this easier,
  because every seat counts.
- Who holds an order with a number that somebody else has used learns that this number exists, and
  nothing else about it. Nobody can guess such a number: it is a UUID, made by chance.
- A forgotten password cannot be replaced, and an account cannot be deleted.
- Another page can show ours in a frame, because GitHub Pages lets us send no headers.
- Nobody from outside has tried to break in.

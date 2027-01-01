Tools for checking a change to the app (not part of the app itself)

Run them from the project folder. Once, first:  ./tools/setup.sh
  (installs pyflakes, vulture, mypy, coverage, pip-audit and ESLint into tools/.venv and
  tools/node_modules; both are left out of git, nothing else is touched)

  tools/lint.py            every code check that isn't a test: pyflakes, vulture,
                           mypy (types: a wrong argument, a None not handled, a
                           misspelt attribute), stubtest (kitecore/kitecore.pyi,
                           the Rust core's types, still matches the compiled
                           module), ESLint, node --check, and names / CSS rules /
                           element IDs / saved settings that nothing uses.
                           node --check covers browser-extension/ too
  tools/coverage_report.py which lines of app/kitechart the tests run, file by
                           file. --lines lists the ones they miss, --html
                           writes a page to data/tools/coverage/
  tools/audit.py           known security problems in the Python libraries, Rust
                           crates and chart library. Every month or two.
                           Advisories already judged harmless are listed in it,
                           with the reason, and don't fail the run
  tools/audit_reminder.sh  runs audit.py by itself once a month (a systemd user
                           timer) and shows a desktop notification: a quiet
                           "nothing new", or an urgent one listing anything
                           new. install / status / now / remove
  tools/browser_check.py   opens the main window and a popout in a real browser
                           (headless Firefox; --webkit for the app window's
                           engine): JavaScript errors, charts drawn, compared
                           with the previous run
  tools/profile.py         CPU use while logged in and live, on a fake account:
                           browser CPU, each JavaScript function's time,
                           requests per minute. Compare a run before and after
  tools/rust_bench.py      speed + output of the Rust core on real Zerodha
                           replies: `record` once (logged in), `run --save X`
                           before and after a Rust change, `compare X Y`

  e.g.  .venv/bin/python tools/lint.py

Safe to run while the app is open: browser_check and profile start their own
copy of the app's server on a spare port, with a throw-away config, a
stand-in keyring and the network blocked, so data/config.json, your keyring
and Zerodha are never touched. Only `rust_bench.py record` (and
app/tests/live_check.py) talk to Zerodha, read-only. Results are kept in
data/tools/ (never in git).

Also: app/tests/ (the automated tests, see DEVELOPMENT.md) and
app/tests/live_check.py (a read-only check against the real Zerodha).

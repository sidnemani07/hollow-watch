# Hollow Watch

Early warning for power, air and heat failures in the Hollow, plus offline
family check-ins. Built for Patriot HackFest Fall 2026 (Life Underground track).

Pure Python 3.8+ standard library. No installs.

## Problems it addresses
- Blackout and air warnings before they hit (trend fit gives minutes to failure)
- Heat creeping up in the deep levels
- Families reconnecting with no network (check-in codes pass by hand or mesh radio)

## Run the app
    python app.py          # opens the dashboard in your browser

Or double-click `Run Hollow Watch.bat` (Windows) or `run.sh` (Mac/Linux).
To turn it into a single .exe/.app, see `build_exe.md`.

The app listens on 127.0.0.1 only. It rejects foreign Host/Origin headers and
non-JSON POSTs, and validates every input, so other web pages can't drive it.
Check-ins are saved in `~/.hollow_watch/checkins.json`.

## Hosted demo (Railway)
When the `PORT` environment variable is set (Railway sets it), `app.py` runs in
hosted mode instead:

- It listens on all interfaces and accepts only the Railway domain
  (`RAILWAY_PUBLIC_DOMAIN`) plus any hosts in `PUBLIC_HOSTS` (comma-separated).
- Each visitor gets their own private, in-memory session (an HttpOnly cookie).
  Nothing is written to disk, and idle sessions are removed after 30 minutes.
- `/healthz` returns 200 for Railway's health check.

The `Dockerfile` and `railway.json` define the deploy. GitHub Actions runs the
tests on each push, and Railway deploys only commits that pass.

## Command-line tools
    python -m hollow_watch demo                       # power fails on Level 5
    python -m hollow_watch demo --level 6 --metric oxygen --rate 0.08
    python -m hollow_watch checkin add "Mum" 2
    python -m hollow_watch checkin safe "Mum"
    python -m hollow_watch checkin export             # prints a shareable code
    python -m hollow_watch checkin import <code>
    python -m unittest discover tests

The demo writes `readings.csv` (minute, level, metric, value, status, eta).

## How the detector works
Fit a least-squares line to the last 12 readings. If the slope is heading
toward the failure limit faster than that metric's noise floor, the minutes
remaining are (current - limit) / slope. Under 15 min is Imminent, under 45 is
Warning, otherwise Watch.

## Design notes
- Check-in import validates fields and ignores anything unexpected, because
  codes arrive from untrusted people.
- Replace `simulator.py` with a real sensor feed and the rest is unchanged.

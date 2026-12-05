# google-location-keeper

Keeps Google from showing your proxy exit as the wrong country ("IP 送中"). It runs a headed Chrome in Docker, pins its geolocation to a fixed place, and opens a harmless Google search every 30 minutes so Google keeps seeing a consistent location and IP from the same machine.

Run it on the VPS or machine whose IP you want Google to treat as local. Route your own Google traffic out through that IP.

## How it works

1. `Dockerfile` installs Google Chrome plus Xvfb (virtual display), so Chrome runs headed, which Google trusts more than headless.
2. `control.py daemon` talks to Chrome over the DevTools protocol (port 19229, bound to 127.0.0.1 inside the container, never published).
3. Every `INTERVAL_MINUTES` it opens a new tab with a Google search for a random topic and US state, applies a fixed geolocation (`LATITUDE`/`LONGITUDE`, optional `TIMEZONE`) to that tab with `Emulation.setGeolocationOverride`, waits for the page to load, and closes the previous tab. The DevTools session stays attached because the override ends when it closes.
4. The Compose healthcheck runs `control.py check`, which asks the current tab for its geolocation and compares it with the configured one.

Chrome 158 refuses DevTools access to extension pages, so this does not use a location extension (an earlier version did, through Location Guard).

## Usage

```sh
cp .env.example .env     # set LATITUDE / LONGITUDE to the city of your exit IP
docker compose up -d --build
docker compose logs -f
docker compose exec chrome python3 /control.py check
```

The browser profile lives in the `profile` volume. Delete the volume to reset it.

## Choosing coordinates

Use a place in the same city or state as your IP's geolocation (look it up on any IP geolocation site). The default is San Jose, CA.

## Notes

- amd64 only (the Chrome `.deb` is x86-64).
- `--no-sandbox` is required because the container drops all capabilities. The container is otherwise locked down (`cap_drop: ALL`, `no-new-privileges`, pid and memory limits).
- Chrome needs about 1 GB of RAM. A tab crash is retried three times per cycle.
- Google may still decide your region from other signals (account country, language, payment profile). This tool only keeps the IP and browser location consistent.
- It needs no Google account and stores no credentials.
- Chrome leaves stale `Singleton*` lock files in the profile volume. The entrypoint removes them, so the container can be recreated freely.

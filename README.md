# google-location-keeper

Keeps Google from showing your proxy exit as the wrong country ("IP 送中"). It runs a headed Chrome in Docker, pins its geolocation to a fixed place, and opens a harmless Google search every 30 minutes so Google keeps seeing a consistent location and IP from the same machine.

Run it on the VPS or machine whose IP you want Google to treat as local. Route your own Google traffic out through that IP.

## How it works

1. `Dockerfile` installs Google Chrome plus Xvfb (virtual display), so Chrome runs headed, which Google trusts more than headless.
2. A managed Chrome policy force-installs the [Location Guard](https://chromewebstore.google.com/detail/location-guard/hhnhplojcganfmfimkeboiipphklcbih) extension.
3. `control.py` talks to Chrome over the DevTools protocol (port 19229, bound to 127.0.0.1 inside the container, never published). On start it sets Location Guard to a fixed position (`LATITUDE`/`LONGITUDE`).
4. Every `INTERVAL_MINUTES` it opens a Google search for a random topic and US state, waits for the page to load, and closes the previous tab.
5. The Compose healthcheck runs `control.py check`, which confirms the page reports the configured coordinates.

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

# Installation

From nothing to a working viewer. Takes about ten minutes, most of it waiting for
thumbnails.

---

## 1. Prerequisites

**Python 3.11 or newer**

```bash
python3 -V
```

> Using Docker instead? Skip to **[5b](#5b-or-run-it-with-docker)** — the image brings
> Python and ffmpeg with it, so none of this section is needed.

**ffmpeg** — needed for thumbnails and for reading the speed off the video.

```bash
# macOS
brew install ffmpeg
# Debian / Ubuntu
sudo apt install ffmpeg
```

Check it:

```bash
ffmpeg -version
```

---

## 2. Install

```bash
git clone <your-fork-url> xpeng-dashcam-viewer
cd xpeng-dashcam-viewer
./setup.sh
```

`setup.sh` creates a virtual environment, installs the three Python packages, makes the
`data/` and `thumbs/` folders, and copies `config.example.json` to `config.json`. It
never overwrites an existing `config.json`.

---

## 3. Start it

```bash
./run.sh
```

Open <http://127.0.0.1:8965>. The viewer is **empty** at this point. That is expected.

To reach it from another machine on your network, edit `run.sh` and keep
`--host 0.0.0.0`. Only do that on a network you trust: there is no login.

---

## 4. Point it at your footage

Click the **gear icon** in the top right.

| Field | What to put in it |
|---|---|
| Folder with your dashcam files | The top folder of your archive, e.g. `/Volumes/MY_STICK` |
| Sub-folder for normal recordings | `XP_DCIM` on most XPENG models. Leave empty if your files are not in sub-folders. |
| Sub-folder for emergency recordings | `XP_EMER_DCIM`. Leave empty if you do not have one. |
| Time zone | Your own, e.g. `Europe/Amsterdam` or `America/New_York` |
| Main camera | The word after the time in the file name, usually `front` |

Press **Test folder**. It reports how many usable clips it can see. If it says
*"no recognisable file names"*, jump to Troubleshooting below.

Press **Save**.

### Why the time zone matters

The recording time comes from the **file name**, which has no time zone in it. The app
has to be told which zone those numbers are in. Get this wrong and every timestamp in
the app is off by a fixed number of hours, silently.

### Your folder layout does not matter

The scan walks every sub-folder. A `YYYY/MM` layout is not required. All of these work:

```
archive/XP_DCIM/2025/10/DVR_20251028112014305_front.mp4
archive/XP_DCIM/DVR_20251028112014305_front.mp4
archive/DVR_20251028112014305_front.mp4
```

---

## 4b. Or start with the demo day

If you just want to see what the app does before pointing it at your own archive:

```bash
./.venv/bin/python load_demo.py
```

This reads `demo/footage/`, creates two trips, draws a route and builds the thumbnails.
Start the viewer and pick **13 August 2026**.

Two honest notes about the demo:

- The video is blurred on purpose. You will not recognise any surroundings.
- The route is **invented** and has nothing to do with where the clips were filmed.
  Blurring also destroys the speed digits the app normally reads off the picture, so the
  demo carries its distances as stored values.

Your own footage is not affected. To go back to a clean index, delete `data/clips.db`
and run `scan.py` again.

---

## 5. Build the index

Back in a terminal, in the project folder, in this order:

```bash
./.venv/bin/python scan.py      # find the clips        (seconds)
./.venv/bin/python thumbs.py    # make the thumbnails   (slow, needs ffmpeg)
./.venv/bin/python ritten.py    # group them into trips (minutes)
```

`thumbs.py` can be interrupted and restarted — it skips whatever is already done. To do
a first batch of, say, 200 to see if it works:

```bash
./.venv/bin/python thumbs.py 200
```

Refresh the browser. Your days should now appear in the calendar.

---

## 5b. Or run it with Docker

If you would rather not install Python and ffmpeg on the host — on a NAS or a home
server, say — everything above works from a container instead.

```bash
cp config.example.json config.json     # then set "root" to /footage
# and put your own footage folder on the left of ":/footage:ro" in docker-compose.yml
docker compose up -d --build
```

Steps 2 to 4 are then replaced by the container, and the index is built with:

```bash
docker compose run --rm app python scan.py
docker compose run --rm app python thumbs.py
docker compose run --rm app python ritten.py
```

The same `thumbs.py 200` limit works: `docker compose run --rm app python thumbs.py 200`.

`config.json`, `data/` and `thumbs/` are bind-mounted from the project folder, so your
settings and index survive a rebuild, and the footage is mounted read-only. Set the
footage path in `docker-compose.yml` and keep the container's `TZ` equal to the
`timezone` in `config.json`.

---

## 6. Importing new footage from the stick

`import_from_stick.sh` moves clips off the stick into your archive, sorted into
`YYYY/MM` folders based on the file name.

It **moves** rather than copies on purpose: a full stick makes the dashcam stop
recording. A file is only removed from the stick after it exists at the destination with
exactly the same byte size.

Always do a dry run first — without `go` it changes nothing:

```bash
./import_from_stick.sh /Volumes/MY_STICK /path/to/archive
```

Then for real:

```bash
./import_from_stick.sh /Volumes/MY_STICK /path/to/archive go
```

Afterwards, re-run the three commands from step 5 to pick up the new footage.

---

## 7. Configuration file

Everything the settings screen writes ends up in `config.json`. You can also edit it by
hand. It is git-ignored, so your own paths never end up in a commit.

| Key | Meaning |
|---|---|
| `root` | Top folder of your archive |
| `folders` | Sub-folders for normal and emergency recordings |
| `timezone` | Zone the file-name timestamps are in |
| `views.primary` | Main camera name, usually `front` |
| `web.port` | Port the app listens on (default 8965) |
| `thumbs` | Thumbnail size, quality and how many to make at once |
| `trips.gap_seconds` | Gap after which a new trip starts (default 300) |
| `thuis` | Your home coordinates. Optional; used as a starting point for routes. |
| `logger` | URL of your own location logger, plus `volgorde` (which sources to prefer). Optional; see section 8. |
| `owntracks` | Built-in receiver for the OwnTracks app: `aan` (on), `gebruiker` (user), `wachtwoord` (password), `bewaar_dagen` (days to keep, 0 = all). Off by default; see section 8. |
| `photos` | Apple Photos library path (macOS only). Optional; only timestamps and coordinates are read. See section 8. |
| `herinnering` | Reminder settings. Optional; leave `ha_url` empty to disable. |

Leaving an optional section empty simply switches that feature off. Nothing breaks.

---

## 8. Routes on the map (optional)

**The dashcam files contain no GPS.** There is no setting in the XPENG menus that adds a
location to the video, and the app cannot read one from the picture. The only thing the
files tell us is *when* they were recorded. Everything else — clips, trips, thumbnails,
distance — works without a location, so you can skip this section entirely.

To draw a route, the app needs to know where the car was at those moments. It can take
that from a few places, from best to roughest:

### The simplest way: OwnTracks straight into the viewer

The viewer has a built-in receiver for [OwnTracks](https://owntracks.org), a free, open
source app for iOS and Android that reports your phone's position in the background. You
don't start anything when you drive. It is **off by default**.

1. **Switch it on** in `config.json` and pick a user name and a long password of your own:

   ```json
   "owntracks": { "aan": true, "gebruiker": "me", "wachtwoord": "<your own long password>", "bewaar_dagen": 0 }
   ```

   Restart the viewer. Without a password the receiver stores nothing.

2. **Point the app at it.** In the OwnTracks settings (the menu names differ a little
   between iOS and Android):
   - Mode: **HTTP**
   - URL: `http://<address of the viewer>:8965/owntracks`
   - Authentication: on, with the same user name and password
   - Identification / device: a short name such as `phone`
   - Leave payload encryption **off**: the viewer cannot decrypt it and ignores such
     messages.

   For a usable track while driving, use the *Move* monitoring mode. The example in
   `owntracks/rijden.otrc.example` reports every 30 seconds or 100 metres; it costs
   battery, so you may want it on only when you drive.

3. **Check that it arrives:** open `http://<address of the viewer>:8965/api/owntracks/stand`.
   It shows how many points were received and when the last one came — no positions.

From then on, **Build route** in a trip draws the measured track for trips recorded while
the app was reporting. Your phone has to be able to reach the viewer. On your home network
that is automatic. When you are away, OwnTracks queues positions it cannot deliver and
sends them later, according to its documentation; how many it keeps is not stated there,
so after a long trip open the app at home once and let it catch up.

What the viewer keeps, and what not:

- Per position only the time, latitude, longitude, accuracy and the device name. Battery,
  Wi-Fi network names, speed, regions and everything else in the message are dropped.
- Everything goes into its own file, `data/locaties.db`. Delete that file and all
  positions are gone. Set `bewaar_dagen` to, say, `365` to have older points removed
  automatically.
- There is no address that hands the positions out again; only the route drawing reads
  them, inside the viewer.
- Don't open the receiver to the internet without HTTPS in front of it (for example a
  reverse proxy) — the password travels with every message.
- If you also set `logger.url`, that external logger is used instead.

### Your own location logger: a measured route

If you already collect your positions somewhere else, the viewer can ask that service
instead. This is not an app from the App Store either: it is a service you run yourself,
that stores the positions your phone reports and hands them out again.

What it takes:

1. **An app on your phone that reports its location in the background**, so you do not
   have to start anything when you drive. Two free options that do this:
   - [OwnTracks](https://owntracks.org) (iOS and Android, open source). It sends positions
     to your own server over HTTP or MQTT. For driving, a fixed interval works better than
     its default "significant changes" mode; an example configuration is in
     `owntracks/rijden.otrc.example` (every 30 seconds or 100 metres).
   - The [Home Assistant Companion app](https://companion.home-assistant.io), if you
     already run Home Assistant. Its updates can be several minutes apart while driving,
     which is enough for start and end points but gives a coarse track.
2. **Something that stores those positions** — for example Home Assistant's history, or
   the [OwnTracks Recorder](https://github.com/owntracks/recorder).
3. **A small web endpoint** in front of that store that answers the question this app asks.
   The viewer calls:

   ```
   GET <logger.url>/api/track?van=2026-08-13T10:15:00&tot=2026-08-13T10:30:00
   ```

   `van` and `tot` (*from* and *to*) are local times in the time zone from your settings.
   It expects JSON back, points in time order:

   ```json
   {"punten": [
     {"bron": "phone", "ts": "2026-08-13T08:15:04+00:00", "lat": 52.0907, "lon": 5.1214},
     {"bron": "phone", "ts": "2026-08-13T08:15:34+00:00", "lat": 52.0929, "lon": 5.1272}
   ]}
   ```

   `bron` (*source*) names the device. If you have more than one, list them in order of
   preference in `config.json`:

   ```json
   "logger": { "url": "http://my-server:8080", "volgorde": ["phone", "car"] }
   ```

   Ready-made stores do not speak this format, so this part is a few lines of glue code
   you write yourself. If you only use OwnTracks, the built-in receiver above saves you
   that work.

With a logger set, **Build route** in a trip draws the track as a solid green line:
*measured*. To also give every trip a start and end point from the logger (useful for a
source that only reports now and then, such as a car that reports only when parked), run:

```bash
./.venv/bin/python loggerpunten.py
```

### Points you already have: a reconstructed route

Without a logger the app can still place a few known points along a trip and let a route
planner ([OSRM](https://project-osrm.org), public server) draw the most likely road between
them. That line is dashed: *reconstructed*, a plausible guess and not proof.

- **Photos.** On a Mac, the app can read the time and coordinates of the photos in your
  Apple Photos library — nothing else, and it never changes the library. A photo taken
  during a trip, or up to 20 minutes before or after it (`photos.margin_min`), becomes a
  point on the map. Set `photos.library`; **Build route** and `nieuwe_opnames.sh` pick
  the photos up.
- **Home.** Set `thuis` to your home coordinates and run `./.venv/bin/python thuis.py`
  (again after each import). Trips are then assumed to start or end at home, except in
  periods when a photo or logger point places you more than 50 km away. Such points show
  as hollow ("assumed") so you can tell them apart.
- **By hand.** `import_afgelezen.py` takes a list of times and place names (for example
  read off road signs in the video), checks each name with a geocoder and adds only what
  makes sense.

### What is sent where

- Positions from the built-in receiver or your logger stay between your phone, your
  logger and the viewer.
- To draw a road, the coordinates of the points of one trip go to the public OSRM route
  planner. Looking up a place name sends that name to OpenStreetMap's Nominatim.
- If you would rather not use those public services, leave the location sections empty:
  you then simply get no map.

---

## Troubleshooting

**"Test folder" says no recognisable file names**

The app expects a timestamp of 14 to 17 digits, then an underscore, then a camera name:

```
DVR_20251028112014305_front.mp4
    ^^^^^^^^^^^^^^^^^ ^^^^^
    20251028 11:20:14  camera
```

Check one of your own file names against that. If your model names files differently,
open an issue with an example name — the pattern lives in `store.py` and is easy to widen.

**No thumbnails**

`ffmpeg` is missing or not on your `PATH`. Run `ffmpeg -version` to confirm, then re-run
`thumbs.py`.

**Times are wrong by a fixed number of hours**

The time zone is wrong. Fix it in the settings screen, then re-run `scan.py`. Existing
rows are updated in place.

**No trips, only loose clips**

You have not run `ritten.py` yet, or your clips are far enough apart that each becomes
its own trip. Lower or raise `trips.gap_seconds` in `config.json`.

**No routes on the map**

The video files contain no location, so routes need an outside source: a location logger,
photos or a home location. All are optional and off by default; see section 8. Without
them you still get clips, trips, thumbnails and distance.

**Port already in use**

Change `web.port` in `config.json` and the port in `run.sh`.

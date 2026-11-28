# CCTV platform: Yellow Line + Parking

A multi-camera computer-vision system for any brand of IP camera. Two modules share one engine:

- **Yellow Line (Case 1, Yellow Line Guard).** You draw yellow-marking zones on any camera:
  - **1.4**: no stopping (solid line)
  - **1.10**: no parking (dashed line)
  - **1.17**: bus stop or taxi stand (zigzag)

  A car that stays longer than the Traffic Rules allow becomes a violation candidate. It comes with before/after photos, the plate, a vehicle description and the КоАП 597 fine for reference. Each candidate waits in a review queue for an operator to confirm or reject it. The legal basis is in `docs/rules-kz.md`.
- **Parking (Case 2, Smart Parking).** You draw parking spaces on any camera. The system records each car that parks. After **15 free minutes** the tariff applies, and the dashboard shows the running amount in ₸ per car. When the car leaves you get a receipt with entry and exit photos. Gate lines and plates seen on different cameras are linked into one session.

Both modules share:
- the camera registry (RTSP, MJPEG, snapshot, USB, file; ONVIF discovery; Hikvision, Dahua, Uniview and Ezviz presets)
- the photo history
- KZ plate reading (`NA` when the plate is unreadable)
- the "Car · sedan · blue" vehicle description
- CSV/XLSX plate database import
- Telegram, webhook and MQTT alerts
- roles
- the **ҚАЗ / РУС / ENG** picker
- **testing mode**: upload a video and get it back annotated, with every event synced to the playback

## Run

```bash
cd ~/hackathon-cctv                              # models live in ~/hackathon/models (MODELS_DIR)
.venv/bin/python app.py                          # desktop window (if pywebview is installed), otherwise opens the browser
.venv/bin/python app.py --headless --port 8000   # server only → http://localhost:8000
.venv/bin/python app.py --engine fake            # simulated cameras, no CV models needed (UI demo)
.venv/bin/python app.py --host 0.0.0.0           # serve other PCs on the LAN
```

On first start the console asks you to create the admin account and choose a language and modules. After that:
1. **Cameras → Add camera**: choose a preset or paste an RTSP URL, then press **Test connection**.
2. **Camera → Zones & spaces**: draw 1.4 / 1.10 / 1.17 zones and parking spaces, then press Save (Ctrl+S).
3. Watch the **video wall**. Violations show up in the **review queue**, and sessions with ₸ show up under **Parking**.
4. **Testing mode**: upload a clip, draw zones on its first frame, and pick a speed-up so a 5-minute rule shows up in a short clip.

### Setting up from scratch
- **Python 3.12** (via `uv`): `uv venv --python 3.12 .venv && uv pip install -r pyproject.toml --extra dev --extra build`
- **Models:** `python tools/export_models.py` puts YOLO11n (OpenVINO INT8), CLIP and the plate models into `models/`.
- **Console:** `cd console && npm ci && npm run build`. For dev with mock data: `npm run dev:mock`.
- **Fake RTSP cameras for demos:** `tools/fake_rtsp.sh` (mediamtx; falls back to ffmpeg MJPEG).
- **Tests:** `.venv/bin/python -m pytest tests -q` runs the engine, API and module tests (about 260).

## Layout
| Path | What |
|---|---|
| `engine/` | sources, CameraManager, fair scheduler + inference pool, detector, tracker, plates, attributes, geometry, linker, snapshots, drawing, testing runner |
| `modules/yellow_line`, `modules/parking` | the two case modules (plugin interface in `modules/base.py`) |
| `api/` | FastAPI, SQLite, auth/roles, routes, WebSocket hub, alerts, testing jobs |
| `console/` | Vue 3 + TypeScript operator console |
| `docs/` | `contracts.md` (API), `rules-kz.md` (legal basis), `parity.md` (feature checklist), `captures/` (screenshots) |
| `tools/` | model export, benchmark, fake RTSP, sample clips, `capture.py` (UI screenshots) |

## Verified on this laptop (2026-11-26)
The laptop is a Celeron N4120 with 4 cores, no AVX2, 3 GB RAM and no GPU.
- **Live camera end to end** (`parking_lot_cctv.mp4` as a camera):
  - 14 cars tracked; 4 of 4 drawn spaces detected as occupied, with grace sessions
  - one 1.4 violation after the 20 s grace, kept as a single violation even when the tracker changes the car's id
  - photos saved to history; descriptions such as "sedan · grey" and "pickup · red"
- **Three cameras at once:** every camera online, the video wall shows them all, groups work.
- **Testing mode** on the same clip at 30× speed:
  - 1.10 violations flagged at 304 s
  - 4 parking sessions closed with **100 ₸** each, which is correct: 30 scaled minutes at 200 ₸/h
  - annotated H.264 MP4 and CSV produced
- **Speed:** YOLO11n INT8 runs at about 150 ms per frame at 416 px, which is **about 6.5 detected frames per second in total**, shared fairly by all cameras. Plate reading costs about 0.3–0.6 s per read and CLIP about 0.5 s per car (once per car). A modern i5 or a small GPU gives several times more.

## Tracking robustness (2026-11-27)
An adversarial test pass found identity bugs between the tracker and the modules; they are fixed and
covered by tests (`tests/engine/test_engine_tracker.py`, `tests/modules/test_pk_identity.py`):
- a reconnected camera is processed again at once (frame numbers are global, not per connection);
- track life is measured in seconds (4 s moving, 30 s parked), so a car hidden by a bus keeps its id
  at any processing rate, and after a camera was offline a new car never inherits an old car's parking time;
- detections at 0.35–0.5 confidence start tracks (20 % of real-clip detections used to be ignored);
- a stationarity flicker or an id change on a parked car keeps one violation and one parking session;
  another car on the same spot opens a new session; exit time is the last real sighting;
- gate lines have hysteresis, gate-out prefers the exact plate, and cross-camera linking never merges two
  cars seen together on one camera, cars with different region codes, or chains of near-matches;
- testing mode stretches physical tolerances by the speed-up, so results match live behaviour.

## Known limits and next steps
- **Plates on wide 640 px views come out as `NA`.** This is expected: ALPR needs a plate camera or a close view. The operator types the plate into the review queue, and the PDF can't be confirmed without it.
- **The sample clips are generic public-domain footage.** Tune thresholds on real Ulytau/Satpayev camera footage: detector confidence (0.3), the grace periods, and the parking overlap threshold.
- **Day-2 polish:** UI critique rounds (anti-ui-slop), detector false positives on building facades in `street_traffic.mp4`, and a better replacement for `illegal_parking_street.mp4`, which is a slideshow of text slides and not useful.

## Pitch notes
- **Yellow Line:**
  - It encodes the actual ПДД РК definitions: a stop is ≤ 5 min and parking is > 5 min. The three yellow markings are 1.4, 1.10 and 1.17, with the §87(7) bus-stop rule. The fine reference is 5 MRP, or 10 MRP for a repeat within a year.
  - A human confirms every case, because a camera cannot tell when a car is dropping off passengers.
  - It works with the cameras the city already has.
- **Parking:**
  - No sensors in the asphalt: the existing CCTV *is* the sensor.
  - 15 minutes free, then a configurable tariff with day/night rates, a daily cap and subscriber/resident/disabled categories.
  - Gate cameras and space cameras are linked by plate.
  - Receipts and revenue reports in kk/ru/en.
- **Both:**
  - runs offline on a single cheap PC
  - any camera brand
  - Kazakh first, with Russian and English

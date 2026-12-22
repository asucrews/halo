# Modular packages (HALO)

## Cause of "Duplicate switch ... Startup Light Blink"

That switch lives only in `Halo-v1-Core.yaml`. It is duplicated when Core is
merged **twice**, usually because the device YAML `files:` list includes both:

- `Halo-v1.yaml` (which already pulls in Core), and
- `Halo-v1-Core.yaml` (again)

List **either** the entry file **or** the leaf packages — never both.

## Home Assistant — preferred (leaf packages once)

The LED ring uses ESPHome's native RMT driver with DMA.
The CST3530 touch driver (`components/cst3530`) lives at the repo root.
HA leaf installs must load it via `external_components` **before** the packages
block (local `path:` only works for USB builds from this folder).

```yaml
esphome:
  name: halo-v1-4d1658
  friendly_name: Halo Air Quality Sensor 4d1658
  name_add_mac_suffix: false
  min_version: 2026.7.2

external_components:
  - source: github://yashmulgaonkar/halo@main
    components: [cst3530]

ota:
  - platform: esphome
    id: ota_default

wifi:
  power_save_mode: none
  use_psram: true
  ap:
    ssid: "Halo Hotspot"

packages:
  remote_package:
    url: https://github.com/yashmulgaonkar/halo/
    ref: main
    refresh: 1d
    files:
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/base/globals.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/system/esphome_core.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/ble/ble_stub.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/airq/airq_history.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/page_rotation/page_rotation.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/Halo-v1-Core.yaml
      # Pages: list after Halo-v1-Core.yaml so AirQ stays first; device page last.
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/weather/weather_ha.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/night_mode/night_mode.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/air_ring/air_ring.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/device_page/device_page.yaml
```

Do **not** add `Halo-v1.yaml` to that `files:` list.

Use `ble_improv.yaml` instead of `ble_stub.yaml` only when you need Improv
Wi-Fi provisioning (Bluedroid can worsen LED flicker under heavy radio load).

## Local / CI

[`Halo-v1.yaml`](Halo-v1.yaml) and [`Halo-v1-dev.yaml`](Halo-v1-dev.yaml) use
sibling `!include`s from this directory and a local `external_components` path
to `components/` (cst3530) at the repo root.

```
packages/
  base/globals.yaml
  system/esphome_core.yaml
  features/ble/{ble_improv,ble_stub}.yaml
  features/airq/airq_history.yaml
  features/page_rotation/page_rotation.yaml
  features/ota/ota_channel.yaml         # optional (see above)
  features/weather/weather_ha.yaml      # weather page (+ fonts/ icon subset)
  features/night_mode/night_mode.yaml   # night dimming
  features/air_ring/air_ring.yaml       # ring follows AQI colour
  features/device_page/device_page.yaml # device page (keep last)
  features/wireguard/wireguard.yaml     # optional
```

## Pages

Tap empty screen space to go to the next page. The clock, Wi-Fi icon and logo
stay at the top of every page.

1. **AirQ** — AQI, temperature, humidity, pressure, CO2, particles, VOC.
2. **Gases** — MiCS-4514 CO, NO2, H2, methane, ethanol, ammonia, plus SEN55 NOx.
3. **Weather** (`weather_ha.yaml`) — condition icon, temperature, feels-like,
   humidity, wind, next sunrise/sunset and a 4-day forecast.
4. **Device** (`device_page.yaml`) — firmware, IP, Wi-Fi, uptime and whether
   each sensor is responding. Reachable by tapping; never auto-rotated to.

- **Auto Page Rotation** switches pages every **Auto Page Rotation Interval**
  seconds, waiting a full interval after the last tap.
- **Page Rotation: AirQ / Gases / Weather Page** take a page out of both
  rotation and tapping.

**Hold to adjust offsets:** hold the TEMP or RH row (AirQ page) or the CO, NO2
or C2H5OH row (Gases page) to open an editor with − / + buttons. Tap outside
the panel or press Done to close. These are the same offsets as the HA number
entities.

**Temperature and humidity.** The SEN55, BME280 and SCD40 all sit inside the
case and read a few degrees above the room; the BME280 and SCD40 read hotter
than the SEN55. The main **Temperature** and **Humidity** entities (and the
screen) use the SEN55 only: **Temperature Offset** (default 1.6 °C) is
subtracted; humidity is recalculated at that corrected temperature from the
water vapour the SEN55 measures, then **Humidity Offset** is applied. If the
SEN55 has no reading they are unknown and the screen shows "--". The raw
SEN55 / BME280 / SCD40 readings stay available as diagnostic entities. To calibrate against a room
sensor you trust, call the device's `calibrate_temperature` action with the
actual temperature (in the Display Temperature Unit, °F by default) and
`calibrate_humidity` with the actual %. Holding the TEMP / RH rows adjusts the
same offsets.

**MiCS-4514 readings are relative to boot.** The sensor's clean-air reference
is its first reading after warm-up. At that reference the conversion gives
CO 4.2 ppm, NO2 0.164 ppm, ethanol 1.52 ppm and ammonia 0.9 ppm; those are
subtracted, so 0 means "no change since boot" and values rise only when the
sensor reacts. H2 and methane already read 0 there. The CO / NO2 / Ethanol offsets
fine-tune on top. Restart the device in clean air to reset the reference.

### Weather

Set the initial entity in your device YAML (default `weather.forecast_home`,
used until changed in Home Assistant):

```yaml
substitutions:
  weather_entity_id: weather.forecast_home
```

You can change the entity at runtime in Home Assistant via the **Weather Entity**
config text entity (values must start with `weather.`). Saving a different
entity persists it and reboots the device to subscribe to the new entity.

To pick between preset sources from a dropdown, add a template `select` in your
device YAML that writes to `weather_entity`, and match `weather_entity_id` to
its `initial_option` so first boot subscribes to the same entity (adjust the
entity IDs to match your Home Assistant instance):

```yaml
substitutions:
  weather_entity_id: weather.example

select:
  - platform: template
    name: "Weather Source"
    id: weather_source
    icon: mdi:weather-partly-cloudy
    entity_category: "config"
    optimistic: true
    restore_value: true
    options:
      - "NWS"
      - "Met.no"
    initial_option: "NWS"
    set_action:
      - text.set:
          id: weather_entity
          value: !lambda |-
            if (x == "Met.no") return "weather.forecast_home";
            return "weather.example";
```

(`set_action` runs only when the option is changed from Home Assistant, not on
boot restore, so it will not overwrite a custom **Weather Entity** on reboot;
editing **Weather Entity** directly changes the subscribed entity without
updating the **Weather Source** label, so the preset label can remain unchanged.)

Temperatures use the **Display Temperature Unit**, whatever unit the weather
entity reports. Sunrise/sunset come from HA's `sun.sun`. The forecast is read
every 30 minutes with the `weather.get_forecasts` action (using `daily`, or
`twice_daily` folded into day high/low pairs based on the entity's
`supported_features`), so the device needs **Allow the device to perform Home
Assistant actions** turned on in the ESPHome integration (the AQI history
package already needs it).

## Night mode (`night_mode.yaml`)

**Night Mode** select: *Off*, *Sunset to Sunrise* (HA's `sun.sun`), or *Fixed
Hours* (**Night Start Hour** to **Night End Hour**). At night the backlight is
capped at **Night Backlight Level** and the LED ring at **Night Ring
Brightness**; saved levels survive a reboot and are restored in the morning
unless you changed them during the night. After a reboot, night mode waits for
a valid sun state or synced time and keeps the restored levels until then. The
display backlight also keeps its last on/off state across reboots
(`RESTORE_DEFAULT_ON`). **Night Mode Active** shows the current state.

## LED ring air quality (`air_ring.yaml`)

With **LED Ring: Air Quality Colour** on (default), the ring shows the current
AQI colour whenever it is on. It is switched on once after the startup rainbow
(and when you turn the switch on); turning the **Halo** light off keeps it
off, and turning it back on brings the AQI colour back. Pulse, Scan and
Twinkle take the AQI colour; Rainbow and Color Wipe keep their own. Turn the
switch off to choose the ring colour yourself.

## AQI history

Version 26.12.20.5 uses a new event and acknowledgment protocol. Upgrade
[the AppDaemon app and its config](../../../../../HomeAssistant/AppDaemon/apps/)
together. Drain old buffers first. Flashing or losing power clears PSRAM.

1. Copy the example once per node. Set device_filter to the hostname on DEVICE
   (without .local), and ack_service to the matching acknowledge_history action
   listed in Home Assistant. Allow Home Assistant actions for the ESPHome device.
2. Supply the Home Assistant base URL and an admin token through AppDaemon
   secrets. Use a persistent, writable SQLite path outside the apps directory.
3. Choose unique halo: statistic IDs for each node and channel, including
   statistic_id_nox for the SEN55 NOx index if desired. Old sensor.* targets
   are rejected to protect live Recorder data. Only mapped channels are saved.
   Offline hourly aggregates are separate statistics, not entity state history.
4. After a controlled disconnect, check Buffered Entries, Last Import, retries,
   dropped samples and the offline statistics. A missing importer or rejected
   batch leaves data queued. Check AppDaemon logs before resetting the node.

The halo_history_v2 event carries up to 24 timestamped samples. AppDaemon
journals samples by device, statistic and timestamp, recomputes UTC hours,
and checks Recorder readback before acknowledging. Missing values are skipped.
A batch with no mapped measurements has nothing to import. The journal keeps
at least 14 days relative to the incoming batch. Treat it as private data.

Use a native Statistics Graph card to compare live and offline hourly values.
Replace both example IDs with your own.

```yaml
type: statistics-graph
period: hour
stat_types: [mean, min, max]
entities:
  - sensor.example_aqi
  - halo:example_aqi
```

Wi-Fi and API loss no longer trigger automatic restarts. A stuck connection
may require manual recovery. Sampling needs a valid clock. Without an importer,
disable buffering if you do not want retries (30 seconds to five minutes).
A full ring replaces its oldest sample unless awaiting acknowledgment, when it
drops new samples instead. Shrinking below the backlog is deferred until a
later offline sample after draining. Diagnostic counters reset on reboot.

## OTA update channel

`ota_channel.yaml` is not included by default: its manifests point at the
upstream project's GitHub Pages builds, which would replace this firmware.
Update from the ESPHome dashboard, or point `ota_stable_manifest` /
`ota_beta_manifest` at your own published builds before including it.

Calibration: [`CALIBRATION.md`](CALIBRATION.md).

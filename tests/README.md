# WS2812 bitbang compatibility check

From the repository root, with the desired ESPHome version installed:

```sh
esphome compile tests/ws2812_bitbang.yaml
```

Run with ESPHome 2026.10.0 and 2026.11.0 to exercise the legacy and accessor
implementations respectively. ESPHome cleans generated files when the version
changes. The fixture compiles an ESP32-S3 ESP-IDF firmware with pixel, range,
effect-data, rainbow-effect, and partition access. It needs no secrets or remote
Halo packages. Compilation does not verify physical LED colors or timing.

ESPHome 2026.11 removed `AddressableLight::get_view_internal()` and the old
six-pointer `ESPColorView` constructor. The component uses
`CorrectedBufferColorAccessor` starting with that version and retains the legacy
implementation for older releases. Both paths share the same RGB offsets and
internal-RAM buffers. The timing-critical transmit routine is unchanged.

References:

- [Official migration guide](https://developers.esphome.io/blog/2026/11/18/addressable-light-now-backed-by-a-color-accessor/)
- [ESPHome 2026.11.0 accessor source](https://github.com/esphome/esphome/blob/2026.11.0/esphome/components/light/esp_color_view.h)
- [ESPHome 2026.11.0 channel layout source](https://github.com/esphome/esphome/blob/2026.11.0/esphome/components/light/channel_colors.h)

To test the fix in an existing device configuration, replace its existing
`ws2812_bitbang` external-component source with:

```yaml
external_components:
  - source:
      type: git
      url: https://github.com/asucrews/halo
      ref: fix/ws2812-bitbang-esphome-2026-11
    components: [ws2812_bitbang]
    refresh: 0s
```

Keep unrelated external-component entries. Do not leave a second source for
`ws2812_bitbang` pointing at upstream. `refresh: 0s` forces a refresh when checking
the moving test branch; it can be removed when pinning a commit or release.

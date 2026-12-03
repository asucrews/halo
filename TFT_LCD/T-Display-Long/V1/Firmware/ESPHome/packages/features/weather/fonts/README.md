# Fonts

`mdi-weather.ttf` is a subset of [Material Design Icons](https://pictogrammers.com/library/mdi/)
v7.4.47 (`materialdesignicons-webfont.ttf`, Apache License 2.0) holding only the
weather glyphs used by `../weather_ha.yaml`:

| Glyph | Codepoint |
|---|---|
| weather-cloudy … weather-sunny | U+F0590 – U+F0599 |
| weather-sunset-down / -up | U+F059B / U+F059C |
| weather-windy / -variant | U+F059D / U+F059E |
| weather-lightning-rainy / snowy-rainy | U+F067E / U+F067F |
| alert-circle-outline | U+F05D6 |

Regenerate with fontTools:

```sh
pyftsubset materialdesignicons-webfont.ttf \
  --unicodes=U+F0590-F0599,U+F059B-F059E,U+F067E,U+F067F,U+F05D6 \
  --output-file=mdi-weather.ttf
```

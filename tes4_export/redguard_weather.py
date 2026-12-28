"""Stros M'Kai's weathers: a tropical desert island's skies, on Skyrim's coastal weathers.

Redguard authors one fixed sky per map; its day blue, coral sunset and navy night set the palettes, and the
haze, showers and storms around them are designed.
See: docs/commentary/tes4_export_redguard.md#skies
"""

#: What a palette colors, in order: upper and lower sky, horizon, fog, sunlight, ambient, clouds, light off the ground.
PARTS = ('Sky', 'Low', 'Horizon', 'Fog', 'Sun', 'Ambient', 'Clouds', 'Bounce')
SUNRISE = ((84, 124, 204), (176, 164, 206), (250, 188, 164), (196, 164, 172), (244, 190, 150), (130, 126, 150),
           (252, 196, 184), (136, 112, 104))
AZURE = ((24, 96, 172), (84, 158, 208), (196, 208, 204), (150, 182, 196), (232, 208, 172), (112, 122, 128),
         (250, 248, 240), (150, 128, 96))
SUNSET = ((48, 84, 146), (124, 122, 160), (244, 160, 108), (168, 128, 118), (244, 164, 108), (112, 104, 118),
          (240, 146, 118), (124, 96, 80))
NIGHT = ((8, 16, 44), (20, 34, 72), (36, 54, 92), (18, 28, 52), (94, 124, 178), (76, 96, 134), (54, 72, 116),
         (44, 50, 64))
DUST = ((182, 156, 126), (210, 178, 140), (226, 188, 144), (214, 178, 134), (240, 204, 148), (138, 124, 102),
        (224, 200, 160), (150, 124, 88))
SHOWER = ((112, 134, 142), (138, 156, 160), (150, 164, 160), (132, 148, 148), (168, 166, 154), (112, 118, 118),
          (170, 176, 172), (110, 104, 90))
STORM = ((44, 56, 66), (62, 74, 82), (88, 96, 96), (72, 82, 86), (92, 96, 96), (74, 80, 86),
         (74, 80, 86), (66, 64, 60))
#: SkyrimClear, whose grading tints least.
CLEAR = '0000081A'
#: Image space of every night: SkyrimClear's by day, as the night ones gray the lamplight.
NIGHT_GRADING = '00012F88'
#: (name, template, weather it is graded as, chance, day palette, share of it in the dark hours, fog distance share).
WEATHERS = (
    ('', '0010A234', CLEAR, 40, AZURE, 0.0, 0.9),
    ('Cumulus', '00012F89', CLEAR, 30, AZURE, 0.0, 0.9),
    ('Dust', '0010A234', CLEAR, 12, DUST, 0.35, 0.3),
    ('Shower', '000C821F', '000C821F', 10, SHOWER, 0.5, 1.5),
    ('Storm', '000C8220', '000C8220', 8, STORM, 0.6, 1.0),
)
#: Outdoor scenes under these weathers.
SCENES = frozenset(('ISLAND',))
#: Skyrim.esm's default climate, whose sun, stars and hours the island's keeps.
DEFAULT_CLIMATE = '00000812'


def blend(clear: tuple, day: tuple, share: float) -> list:
    """The palette `share` of the way from `clear` to `day`."""
    return [tuple(round(a + (b - a) * share) for a, b in zip(one, other)) for one, other in zip(clear, day)]


def look_lines(day: tuple, share: float) -> list:
    """The `Look.<time>.<part>` keys of a weather whose murk reaches `share` into its dawn, dusk and night."""
    dark = [tuple(c // 6 for c in rgb) for rgb in day]
    times = (('Sunrise', blend(SUNRISE, day, share)), ('Day', day), ('Sunset', blend(SUNSET, day, share)),
             ('Night', blend(NIGHT, dark, share)))
    return [f'Look.{time}.{part}={",".join(map(str, rgb))}' for time, palette in times
            for part, rgb in zip(PARTS, palette)]


def export_climate(run, scene: str):
    """The scene's weathers and the climate that picks among them; its FormID, None for a scene without its own."""
    if scene not in SCENES:
        return None
    climate, listed = run.form_id(f'clmt:{scene}'), []
    for index, (name, template, grading, chance, day, share, haze) in enumerate(WEATHERS):
        weather = run.form_id(f'wthr:{scene}:{name}' if name else f'wthr:{scene}')
        run.out['WTHR'].append((weather, [f'EditorID=RG{scene}Weather{name}', f'Template=Skyrim:{template}',
                                          f'Grading=Skyrim:{grading}',
                                          f'Grading.Night=Skyrim:{NIGHT_GRADING}', f'Look.Haze={haze}'] + look_lines(day, share)))
        listed += [f'Weather[{index}].FormID={weather}', f'Weather[{index}].Chance={chance}']
    run.out['CLMT'].append((climate, [f'EditorID=RG{scene}Climate', f'Template=Skyrim:{DEFAULT_CLIMATE}',
                                      f'WeatherCount={len(WEATHERS)}'] + listed))
    return climate

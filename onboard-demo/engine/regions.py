"""Region configs for the scenario engine. Select with env FW_REGION=blacksea|northsea."""

BLACKSEA = dict(
    key="blacksea",
    sea="Чорне море", sea_gen="Чорного моря", sea_loc="над Чорним морем", navarea="BLACK SEA",
    pass_lat=43.6, pass_lon=34.6,
    bbox=dict(lon0=22.5, lon1=43.5, lat0=39.5, lat1=49.5),
    gs=[dict(name="НС Івано-Франківськ", short="Станція Івано-Франківськ", lat=48.92, lon=24.71)],
    radio=dict(name="UHF", rate_bps=9600, iq=True, text="UHF 9,6 кбіт/с для каталогу (кілобайти), S-діапазон для знімків IQ."),
    emitters=[
        dict(key="A", h=120, drift=0.015, type="spoofing", lat=44.585, lon=33.445, ptx=10.0, f_off=143.0,
             target=dict(lat=44.688, lon=33.576, name="аеродром Бельбек"), r_sea=70, r_air=380, duty=None),
        dict(key="B", h=60, drift=-0.02, type="spoofing", lat=44.705, lon=37.765, ptx=13.0, f_off=-212.0,
             target=dict(lat=44.578, lon=38.012, name="аеропорт Геленджик"), r_sea=75, r_air=400, duty=None),
        dict(key="C", h=15, drift=0.05, type="jamming", lat=43.62, lon=31.00, ptx=23.0, f_off=37.0,
             target=None, r_sea=45, r_air=300, duty=None),
        dict(key="D", h=40, drift=0.01, type="meaconing", lat=45.345, lon=36.475, ptx=3.0, f_off=-61.0,
             target=None, r_sea=55, r_air=250, duty=None),
        dict(key="E", h=180, drift=-0.025, type="spoofing", lat=43.585, lon=39.725, ptx=1.0, f_off=88.0,
             target=dict(lat=43.449, lon=39.942, name="аеропорт Адлер"), r_sea=40, r_air=150, duty=(60, 0.65)),
    ],
    explainer_key="B", explainer_name="Новоросійськ (синтетичний спуфер)",
    truth_box=None,
    lanes=[
        [(41.32, 29.2), (42.4, 28.45), (43.6, 29.0), (44.6, 29.7), (45.4, 30.25), (46.4, 30.85)],
        [(41.32, 29.2), (42.6, 28.3), (43.5, 28.85), (44.1, 28.9)],
        [(41.32, 29.2), (42.0, 31.5), (43.3, 35.0), (44.15, 37.2), (44.62, 37.85)],
        [(41.32, 29.2), (41.75, 31.6), (42.3, 34.9), (41.45, 38.0), (41.3, 40.4), (41.66, 41.55)],
        [(44.1, 28.9), (43.75, 31.4), (43.3, 35.4), (42.7, 39.0), (42.15, 41.55)],
        [(43.18, 28.1), (42.6, 31.0), (42.25, 34.0), (42.15, 35.5), (41.65, 36.6), (41.42, 36.45)],
        [(45.25, 36.65), (44.95, 37.15), (44.62, 37.85)],
        [(41.32, 29.2), (42.2, 32.0), (43.4, 33.0), (44.35, 33.3), (44.6, 33.40)],
        [(43.55, 39.66), (43.1, 40.4), (42.15, 41.55)],
    ],
    anchors=[(44.62, 37.95, 5), (45.22, 36.70, 5), (44.52, 33.30, 3), (43.50, 39.60, 3), (43.75, 31.25, 3)],
    mids=[271, 272, 264, 207, 213, 248, 352, 636, 538, 229],
    ais_t0=4 * 3600, s1_time=4 * 3600 + 10 * 60,
    s1_footprint=[(33.0, 43.2), (38.9, 43.9), (38.4, 46.4), (32.4, 45.7)],
    chip_center=(44.66, 37.9),
    sar_caption="Синтетичний фрагмент у стилі Sentinel-1 IW GRD. Білі рамки — кораблі на радарі, червоні точки — їхні позиції за AIS (на суші, в аеропорту).",
    corridors=[[(41.75, 29.2), (41.85, 41.4)], [(43.2, 28.2), (42.1, 41.5)], [(44.2, 28.8), (41.1, 39.7)], [(42.9, 27.9), (41.3, 36.4)]],
    callsigns=["THY4LK", "PGT71C", "TKJ8822", "AZU921", "ROT3QX", "THY6MA", "WZZ17T", "PGT2KD", "ELY93W", "THY1FB"],
    cities=[("Одеса", 46.48, 30.73), ("Констанца", 44.17, 28.64), ("Варна", 43.21, 27.91), ("Стамбул", 41.01, 28.98),
            ("Самсун", 41.29, 36.33), ("Трабзон", 41.0, 39.72), ("Батумі", 41.64, 41.64), ("Сочі", 43.6, 39.73),
            ("Новоросійськ", 44.72, 37.77), ("Севастополь", 44.6, 33.52), ("Керч", 45.36, 36.47),
            ("Київ", 50.45, 30.52), ("Херсон", 46.64, 32.62), ("Бухарест", 44.43, 26.1)],
    revisit_pts=[(la, lo) for la in (42.0, 43.0, 44.0, 45.0) for lo in (29.5, 31.5, 33.5, 35.5, 37.5, 39.5)],
    names=["AURORA", "BLUE HORIZON", "DELTA STAR", "KAPITAN ORLOV", "SEA PEARL", "MARIA K", "ANATOLIA", "DANUBE",
           "GOLDEN WAVE", "ODESA SPIRIT", "NORDIC LYNX", "ATLAS", "PONTUS", "CORAL BAY", "SILVER TIDE", "ISTANBUL EXPRESS",
           "VARNA TRADER", "BATUMI", "NEPTUN", "EUXINE", "ALBATROS", "ORION", "HELIOS", "MERIDIAN", "ZEFIR", "VEGA",
           "POSEIDON", "LIMAN", "KARADENIZ", "TRITON", "SIRIUS", "MAGNOLIA", "IZMIR", "CONSTANTA", "ARIADNE", "LEVANT",
           "BOREAS", "SAPPHIRE", "GRAIN FORTUNE", "STEPPE", "SOLARIS", "CALYPSO", "MARMARA", "TAURUS", "GEORGIA STAR"],
)

# North Sea: spoofer inside the box given by the team (NW 54.846107, 5.618107 / SE 54.830013, 5.646053)
NS_BOX = [(54.846107, 5.618107), (54.846107, 5.646053), (54.830013, 5.646053), (54.830013, 5.618107)]
NORTHSEA = dict(
    key="northsea",
    sea="Північне море", sea_gen="Північного моря", sea_loc="над Північним морем", navarea="NORTH SEA",
    pass_lat=54.8, pass_lon=1.3,
    bbox=dict(lon0=-7.0, lon1=13.0, lat0=50.5, lat1=59.0),
    gs=[dict(name="AWS Ground Station, Ірландія", short="AWS Ground Station", lat=53.35, lon=-6.26),
        dict(name="AWS Ground Station, Стокгольм", short="AWS Ground Station", lat=59.33, lon=18.07)],
    radio=dict(name="S-діапазон, CCSDS + SDLS", rate_bps=1_000_000, iq=False,
               text="S-діапазон через AWS Ground Station (Ірландія, Стокгольм), CCSDS + SDLS. Вниз лише каталог і телеметрія."),
    emitters=[
        dict(key="A", h=30, drift=0.015, type="spoofing", lat=54.83806, lon=5.63208, ptx=10.0, f_off=143.0,
             target=dict(lat=54.185, lon=7.913, name="аеродром Гельголанд-Дюне"), r_sea=45, r_air=380, duty=None),
    ],
    explainer_key="A", explainer_name="Північне море, заданий квадрат (синтетичний спуфер)",
    truth_box=[list(p) for p in NS_BOX],
    lanes=[
        [(51.25, 1.75), (52.0, 2.7), (52.9, 3.4), (53.7, 4.3), (54.5, 5.1), (55.3, 6.0), (56.3, 6.9), (57.3, 8.0), (57.9, 9.8)],
        [(52.05, 3.9), (52.9, 4.35), (53.55, 4.9), (53.75, 6.0), (53.95, 7.3), (54.0, 8.0)],
        [(53.65, 0.4), (54.0, 2.0), (54.6, 4.0), (55.1, 6.0), (55.45, 8.1)],
        [(56.1, -2.4), (55.8, 0.5), (55.0, 4.0), (54.4, 6.8), (54.0, 8.0)],
        [(57.15, -1.9), (56.3, 0.5), (54.8, 2.5), (53.3, 3.4), (52.05, 3.9)],
        [(55.45, 8.1), (54.9, 6.9), (54.0, 5.0), (53.55, 4.4), (52.05, 3.9)],
        [(58.8, 5.4), (56.5, 4.6), (54.8, 4.2), (52.05, 3.9)],
    ],
    anchors=[(54.90, 5.50, 5), (54.12, 7.98, 3), (54.0, 8.15, 3), (53.9, 5.9, 3), (54.8, 2.2, 3)],
    mids=[244, 211, 219, 257, 232, 248, 636, 352, 311, 245],
    ais_t0=5 * 3600 + 40 * 60, s1_time=5 * 3600 + 50 * 60,
    s1_footprint=[(4.0, 53.7), (8.4, 54.0), (7.9, 56.5), (3.4, 56.2)],
    chip_center=(54.838, 5.632),
    sar_caption="Синтетичний фрагмент у стилі Sentinel-1 IW GRD навколо заданого квадрата. Білі рамки — кораблі на радарі; їхні AIS-позиції стрибнули на Гельголанд, за ~165 км (червоні пунктири).",
    corridors=[[(51.47, -0.45), (55.62, 12.65)], [(52.31, 4.76), (59.5, 10.6)], [(57.2, -2.2), (52.31, 4.76)],
               [(55.95, -3.36), (53.63, 9.99)], [(53.35, -2.27), (55.62, 12.65)]],
    callsigns=["BAW814", "SAS1502", "KLM1143", "EZY7915", "KLM1281", "LOG401", "EWG7EF", "NAX1311", "BAW8XK", "SAS4605"],
    cities=[("Лондон", 51.51, -0.13), ("Амстердам", 52.37, 4.9), ("Роттердам", 51.92, 4.48), ("Ден-Хелдер", 52.96, 4.76),
            ("Гронінген", 53.22, 6.57), ("Бремерхафен", 53.55, 8.58), ("Гамбург", 53.55, 9.99), ("Гельголанд", 54.18, 7.88),
            ("Есб'єрг", 55.47, 8.45), ("Копенгаген", 55.68, 12.57), ("Абердин", 57.15, -2.09), ("Единбург", 55.95, -3.19),
            ("Ньюкасл", 54.98, -1.61), ("Галл", 53.74, -0.33), ("Крістіансанн", 58.15, 8.0)],
    revisit_pts=[(la, lo) for la in (53.5, 54.5, 55.5, 56.5) for lo in (2.0, 3.5, 5.0, 6.5)],
    names=["AURORA", "BLUE HORIZON", "DELTA STAR", "NORDIC LYNX", "SEA PEARL", "MARIA K", "FRISIA", "DOGGER",
           "GOLDEN WAVE", "WADDEN", "ATLAS", "CORAL BAY", "SILVER TIDE", "ELBE TRADER", "HELIOS", "NEPTUN",
           "ALBATROS", "ORION", "MERIDIAN", "ZEFIR", "VEGA", "POSEIDON", "TRITON", "SIRIUS", "MAGNOLIA", "ARIADNE",
           "BOREAS", "SAPPHIRE", "SOLARIS", "CALYPSO", "TAURUS", "JUTLAND", "SKAGEN", "HUMBER STAR", "FORTH",
           "NORTHERN LIGHT", "TEXEL", "AMELAND", "WESER", "BALTIC GATE"],
)

REGIONS = dict(blacksea=BLACKSEA, northsea=NORTHSEA)

# English variant of the North Sea scenario (same physics and random seed, English labels)
import copy as _copy
NORTHSEA_EN = _copy.deepcopy(NORTHSEA)
NORTHSEA_EN.update(
    key="northsea_en", sea="North Sea", sea_gen="North Sea", sea_loc="over the North Sea",
    gs=[dict(name="AWS Ground Station, Ireland", short="AWS Ground Station", lat=53.35, lon=-6.26),
        dict(name="AWS Ground Station, Stockholm", short="AWS Ground Station", lat=59.33, lon=18.07)],
    radio=dict(NORTHSEA["radio"], name="S-band, CCSDS + SDLS",
               text="S-band via AWS Ground Station (Ireland, Stockholm), CCSDS + SDLS. Only the catalogue and housekeeping go down."),
    explainer_name="North Sea, given square (synthetic spoofer)",
    sar_caption="Synthetic Sentinel-1 IW GRD-style chip around the given square.",
    cities=[("London", 51.51, -0.13), ("Amsterdam", 52.37, 4.9), ("Rotterdam", 51.92, 4.48), ("Den Helder", 52.96, 4.76),
            ("Groningen", 53.22, 6.57), ("Bremerhaven", 53.55, 8.58), ("Hamburg", 53.55, 9.99), ("Helgoland", 54.18, 7.88),
            ("Esbjerg", 55.47, 8.45), ("Copenhagen", 55.68, 12.57), ("Aberdeen", 57.15, -2.09), ("Edinburgh", 55.95, -3.19),
            ("Newcastle", 54.98, -1.61), ("Hull", 53.74, -0.33), ("Kristiansand", 58.15, 8.0)],
)
# Aligned with the AWS console scenario (aws-cloud/lambdas/scenarios.py, "northsea"): 9 Nov 2026, Falco event ~17:15 UTC,
# ship-borne source at the radar lead pm-1670, Falco area report = the "lead" 20 km box. We keep spoofing as the type.
NORTHSEA_EN.update(
    date=(2026, 11, 9), ltan=18.33, pass_window=(14, 21),
    ais_t0=15 * 3600 + 30 * 60, s1_time=17 * 3600 + 16 * 60,
    packet_box=[5.476093, 54.748229, 5.788067, 54.927891],
    explainer_name="North Sea, ship-borne spoofer (synthetic)",
)
NORTHSEA_EN["emitters"][0].update(lat=54.8381, lon=5.6321, h=20,
                                  target=dict(lat=52.3105, lon=4.7683, name="Amsterdam Schiphol airport"))
REGIONS["northsea_en"] = NORTHSEA_EN

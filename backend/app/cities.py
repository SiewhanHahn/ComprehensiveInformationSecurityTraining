CITIES: dict[str, str] = {
    "NANJING": "南京",
    "WUHAN": "武汉",
    "GUANGZHOU": "广州",
    "HONGKONG": "香港",
    "SHANGHAI": "上海",
    "HANGZHOU": "杭州",
    "CHANGSHA": "长沙",
    "NANCHANG": "南昌",
    "NANNING": "南宁",
    "ZHENGZHOU": "郑州",
}

DEFAULT_LIVE_CITY: str = "NANJING"

CITY_COORDS: dict[str, tuple[float, float]] = {
    "NANJING": (32.0603, 118.7969),
    "WUHAN": (30.5928, 114.3055),
    "GUANGZHOU": (23.1291, 113.2644),
    "HONGKONG": (22.3193, 114.1694),
    "SHANGHAI": (31.2304, 121.4737),
    "HANGZHOU": (30.2741, 120.1551),
    "CHANGSHA": (28.2282, 112.9388),
    "NANCHANG": (28.6829, 115.8582),
    "NANNING": (22.8170, 108.3665),
    "ZHENGZHOU": (34.7466, 113.6254),
}

# 订阅里表示「不限城市」的哨兵值；不能用 NULL，MySQL 唯一索引不把 NULL 视为相等
ALL_CITIES: str = ""

MODEL_DISPLAY: dict[str, str] = {
    "ecmwf_ifs025": "ECMWF",
    "gfs_global": "GFS",
    "icon_global": "ICON",
    "gem_global": "GEM",
}

DEFAULT_MODELS: list[str] = ["ecmwf_ifs025", "gfs_global", "icon_global", "gem_global"]

# 协议固定提前量（见 docs/data-and-method.md）：24 小时
LEAD_HOURS: int = 24

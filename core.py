"""Efektler, ayarlar ve OpenRGB donanım iş parçacığı (Qt'den bağımsız)."""
import colorsys, json, math, os, threading, time
from pathlib import Path

EFFECTS = ["Static Color", "Rainbow", "Breathing", "Color Cycle", "Wave", "Flash", "Strobe", "Custom RGB"]
PATH = Path(os.getenv("APPDATA", str(Path.home()))) / "RGBFanControl" / "settings.json"
DEFAULTS = {"on": True, "effect": "Static Color", "color": "#00AAFF", "brightness": 100, "speed": 50,
            "custom": ["#FF0055", "#00FFAA", "#3355FF"], "device": "", "tray": True}

def load(path=PATH):
    try:
        return {**DEFAULTS, **json.loads(path.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)

def save(s, path=PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(s, indent=2), encoding="utf-8")

def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))

def hsv(h):
    return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h % 1, 1, 1))

def frame(s, n, t):
    """t anındaki n LED'in renkleri."""
    if not s["on"]:
        return [(0, 0, 0)] * n
    e, base, x = s["effect"], rgb(s["color"]), t * (0.05 + s["speed"] / 100)
    pal = [rgb(c) for c in s["custom"]] or [base]
    out = []
    for i in range(n):
        c, k = base, 1.0
        if e == "Rainbow": c = hsv(x * .5 + i / n)
        elif e == "Color Cycle": c = hsv(x * .25)
        elif e == "Breathing": k = (1 - math.cos(x * math.pi)) / 2
        elif e == "Wave": k = .15 + .85 * (1 + math.sin(2 * math.pi * (i / n - x))) / 2
        elif e == "Flash": k = float(x % 1 < .5)
        elif e == "Strobe": k = float((x * 3) % 1 < .2)  # en fazla ~3 Hz (göz sağlığı)
        elif e == "Custom RGB":
            p = (i / n + x * .3) * len(pal)
            a, b, f = pal[int(p) % len(pal)], pal[(int(p) + 1) % len(pal)], p % 1
            c = tuple(u + (v - u) * f for u, v in zip(a, b))
        k *= s["brightness"] / 100
        out.append(tuple(int(v * k) for v in c))
    return out

def openrgb_factory():
    from openrgb import OpenRGBClient
    from openrgb.utils import RGBColor
    return OpenRGBClient("127.0.0.1", 6742, "RGB FAN CONTROL"), RGBColor

class Hardware(threading.Thread):
    def __init__(self, settings, factory=openrgb_factory):
        super().__init__(daemon=True)
        self.s, self.factory = settings, factory
        self.status, self.ok, self.devices = "OpenRGB aranıyor…", False, []
        self.cli = self.color = self.dev = None
        self.last, self.checked, self.test_at = None, 0, 0
        self.stop = threading.Event()

    def test(self):
        self.test_at = time.monotonic()

    def step(self):
        now = time.monotonic()
        if self.cli is None:
            self.cli, self.color = self.factory()
            self.checked = 0
        if now - self.checked > 3:  # aygıt listesi + bağlantı kontrolü
            self.cli.update()
            self.checked = now
            self.devices = [d.name for d in self.cli.devices]
        if not self.s["device"]:
            coolers = [d.name for d in self.cli.devices if getattr(d.type, "name", "") == "COOLER"]
            if len(coolers) == 1:
                self.s["device"] = coolers[0]
        dev = next((d for d in self.cli.devices if d.name == self.s["device"]), None)
        if dev is None:
            self.dev, self.ok = None, False
            self.status = ("OpenRGB bağlı, fakat desteklenen RGB aygıtı bulunamadı." if not self.devices
                           else "OpenRGB bağlı. Fanınıza ait aygıtı listeden seçin.")
            return
        n = len(dev.leds)
        if not n:
            self.ok, self.status = False, "Aygıtta LED sayısı 0. OpenRGB'de bölge boyutunu ayarlayın."
            return
        modes = {m.name.lower(): m.name for m in dev.modes}
        mode = modes.get("direct") or modes.get("static")
        if not mode:
            self.ok, self.status = False, "Bu aygıtta Direct/Static modu yok; kontrol edilemiyor."
            return
        if dev is not self.dev:
            dev.set_mode(mode)
            self.dev, self.last = dev, None
        s, direct = self.s, mode.lower() == "direct"
        testing = now - self.test_at < 4.5
        if testing:
            cols = [[(255, 0, 0), (0, 255, 0), (0, 0, 255)][int((now - self.test_at) / 1.5)]] * n
        elif not direct and s["on"] and s["effect"] != "Static Color":
            self.ok, self.status = False, "Bu aygıt Direct modu desteklemiyor: yalnızca Static Color çalışır."
            return
        else:
            cols = frame(s, n, now)
        # Static modda saniyede birden sık yazma (aygıt belleğini korur)
        if cols != self.last and (direct or testing or now - getattr(self, "sent", 0) > 1):
            dev.set_colors([self.color(*c) for c in cols])
            self.last, self.sent = cols, now
        self.ok = True
        self.status = f"Komutlar gönderiliyor: {dev.name} ({n} LED). Fanı gözle doğrulayın."

    def run(self):
        while not self.stop.is_set():
            try:
                self.step()
                delay = .05
            except ImportError:
                self.ok, self.status, delay = False, "openrgb-python kurulu değil.", 5
            except Exception as ex:
                self.cli = self.dev = None
                self.ok, self.devices, delay = False, [], 3
                self.status = f"Bağlantı yok. OpenRGB'de SDK Server'ı başlatın. ({type(ex).__name__})"
            self.stop.wait(delay)

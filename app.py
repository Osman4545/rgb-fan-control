import math, re, sys, time
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QIcon, QPixmap, QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import *
import core

STYLE = """
QWidget{background:#14171f;color:#e6e9f2;font:10pt 'Segoe UI'}
QGroupBox{background:#1b1f2a;border:1px solid #2a3040;border-radius:10px;margin-top:22px;padding:10px}
QGroupBox::title{subcontrol-origin:margin;left:6px;top:4px}
QGroupBox QWidget{background:#1b1f2a}
QPushButton,QComboBox,QLineEdit{background:#252b3a;border:1px solid #343c52;border-radius:6px;padding:7px}
QPushButton:hover,QPushButton:focus{border-color:#35d0ff}
QPushButton:checked{background:#0b6f91}
QSlider::groove:horizontal{height:4px;background:#343c52}
QSlider::handle:horizontal{background:#35d0ff;width:14px;margin:-6px 0;border-radius:7px}
"""
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

def autostart(value=None):
    if sys.platform != "win32":
        return False
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as k:
        if value is None:
            try:
                winreg.QueryValueEx(k, "RGBFanControl"); return True
            except OSError:
                return False
        if value:
            script = "" if getattr(sys, "frozen", False) else f' "{__file__}"'
            winreg.SetValueEx(k, "RGBFanControl", 0, winreg.REG_SZ, f'"{sys.executable}"{script} --tray')
        elif autostart():
            winreg.DeleteValue(k, "RGBFanControl")
    return value

class Fan(QWidget):
    def __init__(self, s):
        super().__init__()
        self.s, self.angle = s, 0.0
        self.setMinimumSize(340, 340)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = min(self.width(), self.height()) * .42
        p.translate(self.width() / 2, self.height() / 2)
        cols = [QColor(*c) for c in core.frame(self.s, 24, time.monotonic())]
        ring = QRectF(-r, -r, 2 * r, 2 * r)
        for i, c in enumerate(cols):
            p.setPen(QPen(c, 14))
            p.drawArc(ring, i * 240, 250)
        p.setPen(Qt.NoPen)
        for i in range(7):
            p.save()
            p.rotate(self.angle + i * 360 / 7)
            c = QColor(cols[i * 3]); c.setAlpha(110)
            p.setBrush(c)
            p.drawEllipse(QRectF(r * .12, -r * .17, r * .72, r * .38))
            p.restore()
        p.setBrush(QColor("#252b3a"))
        p.drawEllipse(QPointF(0, 0), r * .24, r * .24)

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = core.load()
        self.hw = core.Hardware(self.s)
        self.quitting = False
        self.setWindowTitle("RGB FAN CONTROL")
        root = QWidget(); self.setCentralWidget(root)
        main = QHBoxLayout(root)
        left, right = QVBoxLayout(), QVBoxLayout()
        main.addLayout(left, 1); main.addLayout(right)

        self.status = QLabel(); self.status.setWordWrap(True)
        self.fan = Fan(self.s)
        self.preview = QLabel(alignment=Qt.AlignCenter); self.preview.setFixedHeight(34)
        self.power = self.button("RGB açık / kapalı", lambda on: self.set("on", on))
        self.power.setCheckable(True); self.power.setChecked(self.s["on"])
        for w in (self.status, self.fan, self.preview, self.power):
            left.addWidget(w, 1 if w is self.fan else 0)

        box = self.group(right, "Donanım")
        self.devices = QComboBox()
        self.devices.textActivated.connect(lambda t: self.set("device", t))
        box.addWidget(self.devices)
        box.addWidget(self.button("Fanı test et (kırmızı, yeşil, mavi)", self.test))

        box = self.group(right, "Efekt")
        effect = QComboBox(); effect.addItems(core.EFFECTS); effect.setCurrentText(self.s["effect"])
        effect.currentTextChanged.connect(lambda t: self.set("effect", t))
        box.addWidget(effect)
        for key, name in (("brightness", "Parlaklık"), ("speed", "Animasyon hızı")):
            box.addWidget(QLabel(name))
            sl = QSlider(Qt.Horizontal); sl.setRange(0, 100); sl.setValue(self.s[key])
            sl.valueChanged.connect(lambda v, k=key: self.set(k, v))
            box.addWidget(sl)

        box = self.group(right, "Renk")
        row = QHBoxLayout(); box.addLayout(row)
        self.hex = QLineEdit(self.s["color"])
        self.hex.editingFinished.connect(lambda: self.pick(self.hex.text()))
        row.addWidget(self.hex)
        row.addWidget(self.button("Palet…", self.palette_dialog))
        presets = QHBoxLayout(); box.addLayout(presets)
        for c in ("#FF0000", "#FF7A00", "#00FF66", "#00AAFF", "#8A2BFF", "#FFFFFF"):
            presets.addWidget(self.swatch(c))
        box.addWidget(self.button("Rengi kaydet (Custom RGB listesi)", self.add_custom))
        self.saved = QHBoxLayout(); box.addLayout(self.saved)
        self.show_saved()

        box = self.group(right, "Uygulama")
        a = QCheckBox("Windows açılışında başlat"); a.setChecked(autostart()); a.toggled.connect(autostart)
        t = QCheckBox("Kapatınca sistem tepsisine küçült"); t.setChecked(self.s["tray"])
        t.toggled.connect(lambda v: self.set("tray", v))
        box.addWidget(a); box.addWidget(t)

        pm = QPixmap(64, 64); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setPen(QPen(QColor("#35d0ff"), 10)); p.drawEllipse(8, 8, 48, 48); p.end()
        self.setWindowIcon(QIcon(pm))
        self.tray = QSystemTrayIcon(QIcon(pm), self)
        menu = QMenu()
        for text, fn in (("Göster", self.reveal), ("Çıkış", self.quit)):
            act = QAction(text, self); act.triggered.connect(fn); menu.addAction(act)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: r == QSystemTrayIcon.Trigger and self.reveal())
        self.tray.show()

        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.hw.start()

    def group(self, parent, title):
        g = QGroupBox(title); g.setFixedWidth(330); parent.addWidget(g)
        return QVBoxLayout(g)

    def button(self, text, fn):
        b = QPushButton(text); b.clicked.connect(fn); return b

    def swatch(self, c):
        b = self.button("", lambda: self.pick(c))
        b.setStyleSheet(f"background:{c};min-height:14px"); b.setToolTip(c)
        return b

    def set(self, key, value):
        self.s[key] = value
        core.save(self.s)

    def pick(self, c):
        if re.fullmatch(r"#[0-9a-fA-F]{6}", c.strip()):
            self.set("color", c.strip().upper())
        self.hex.setText(self.s["color"])

    def palette_dialog(self):
        c = QColorDialog.getColor(QColor(self.s["color"]), self, "Renk seç")
        if c.isValid():
            self.pick(c.name())

    def add_custom(self):
        self.set("custom", ([c for c in self.s["custom"] if c != self.s["color"]] + [self.s["color"]])[-6:])
        self.show_saved()

    def show_saved(self):
        while self.saved.count():
            self.saved.takeAt(0).widget().deleteLater()
        for c in self.s["custom"]:
            self.saved.addWidget(self.swatch(c))

    def test(self):
        if not self.hw.ok:
            QMessageBox.warning(self, "Test yapılamıyor", self.hw.status)
            return
        self.hw.test()
        QTimer.singleShot(4800, self.ask)

    def ask(self):
        yes = QMessageBox.question(self, "Test sonucu", "Gerçek fan kırmızı, yeşil ve mavi yandı mı?")
        if yes != QMessageBox.Yes:
            QMessageBox.information(self, "Fan desteklenmiyor olabilir",
                "Seçili aygıtı ve fan kablosunu kontrol edin. Yalnızca güç alan (4 pin PWM/Molex) "
                "veya kendi kumandalı kontrolcüsü olan fanların rengi yazılımla değiştirilemez.")

    def tick(self):
        if self.isVisible():
            self.fan.angle = (self.fan.angle + 1 + self.s["speed"] / 10) % 360
            self.fan.update()
        c = QColor(*core.frame(self.s, 1, time.monotonic())[0]).name()
        self.preview.setText(f"Önizleme {c.upper()}")
        self.preview.setStyleSheet(f"background:{c};color:{'#000' if QColor(c).lightness() > 120 else '#fff'}")
        self.status.setText(("● " if self.hw.ok else "○ ") + self.hw.status)
        items = [self.devices.itemText(i) for i in range(self.devices.count())]
        if items != self.hw.devices:
            self.devices.clear(); self.devices.addItems(self.hw.devices)
        self.devices.setCurrentText(self.s["device"]) if self.s["device"] in self.hw.devices else self.devices.setCurrentIndex(-1)

    def reveal(self):
        self.showNormal(); self.activateWindow()

    def quit(self):
        self.quitting = True
        self.close()

    def closeEvent(self, e):
        core.save(self.s)
        if self.s["tray"] and not self.quitting and QSystemTrayIcon.isSystemTrayAvailable():
            e.ignore(); self.hide()
        else:
            self.hw.stop.set(); self.tray.hide(); e.accept(); QApplication.quit()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    sock = QLocalSocket(); sock.connectToServer("RGBFanControl")
    if sock.waitForConnected(200):
        sys.exit(0)  # zaten çalışıyor
    server = QLocalServer(); server.listen("RGBFanControl")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    w = Window()
    server.newConnection.connect(w.reveal)
    if "--tray" not in sys.argv:
        w.show()
    sys.exit(app.exec())

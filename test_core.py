import unittest
from types import SimpleNamespace as NS
import core

class Dev:
    name, type, leds = "Test Fan", NS(name="COOLER"), [0] * 8
    modes = [NS(name="Direct")]
    sent = None
    def set_mode(self, m): self.mode = m
    def set_colors(self, c): self.sent = c

class T(unittest.TestCase):
    def test_effects(self):
        for e in core.EFFECTS:
            f = core.frame({**core.DEFAULTS, "effect": e}, 8, 1.23)
            self.assertEqual(len(f), 8)
            self.assertTrue(all(0 <= v <= 255 for c in f for v in c))

    def test_send(self):
        dev = Dev()
        cli = NS(devices=[dev], update=lambda: None)
        h = core.Hardware(dict(core.DEFAULTS), lambda: (cli, lambda *c: c))
        h.step()
        self.assertTrue(h.ok)
        self.assertEqual(dev.sent, [(0, 170, 255)] * 8)

    def test_no_device_is_not_success(self):
        cli = NS(devices=[], update=lambda: None)
        h = core.Hardware(dict(core.DEFAULTS), lambda: (cli, None))
        h.step()
        self.assertFalse(h.ok)

if __name__ == "__main__":
    unittest.main()

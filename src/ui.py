
class MenuController:
    PAGE_DASHBOARD = 0
    PAGE_SETTINGS = 1
    PAGE_CONTROL = 2

    def __init__(self, config, actuators):
        self.config = config
        self.actuators = actuators

        self.page = self.PAGE_DASHBOARD
        self.dashboard_page = 0
        self.cursor = 0
        self.editing = False
        self.message = "READY"

        self.settings = [
            ("temp_high", 1.0),
            ("temp_low", 1.0),
            ("humidity_high", 1.0),
            ("humidity_low", 1.0),
            ("light_high", 100),
            ("light_low", 100),
            ("soil_high", 5.0),
            ("soil_low", 5.0),
            ("co2_high", 50),
            ("co2_low", 50),
            ("tvoc_high", 20),
            ("tvoc_low", 20),
            ("tilt_delta", 0.5),
            ("shake_delta", 0.5),
        ]
        self.controls = ["auto_mode", "pump", "fan", "light", "audio"]

    def handle(self, key):
        if key is None:
            return

        if self.page == self.PAGE_DASHBOARD:
            self._handle_dashboard(key)
        elif self.page == self.PAGE_SETTINGS:
            self._handle_settings(key)
        elif self.page == self.PAGE_CONTROL:
            self._handle_control(key)

    def snapshot(self):
        return {
            "page": self.page,
            "page_name": self.page_name(),
            "dashboard_page": self.dashboard_page,
            "cursor": self.cursor,
            "editing": self.editing,
            "message": self.message,
            "settings": list(self.settings),
            "controls": list(self.controls),
        }

    def page_name(self):
        if self.page == self.PAGE_DASHBOARD:
            return "ENV" if self.dashboard_page == 0 else "AIR"
        if self.page == self.PAGE_SETTINGS:
            return "SET"
        return "CTRL"

    def _handle_dashboard(self, key):
        if key == "RIGHT":
            self._goto(self.PAGE_SETTINGS)
        elif key == "LEFT":
            self._goto(self.PAGE_CONTROL)
        elif key == "UP" or key == "DOWN":
            self.dashboard_page = 1 - self.dashboard_page
            self.message = self.page_name()
        elif key == "OK":
            self.message = "CAL"

    def _handle_settings(self, key):
        name, step = self.settings[self.cursor]
        if self.editing:
            self._handle_setting_edit(key, name, step)
            return

        if key == "UP":
            self._move_cursor(-1, len(self.settings))
        elif key == "DOWN":
            self._move_cursor(1, len(self.settings))
        elif key == "OK":
            self.editing = True
            self.message = "EDIT"
        elif key == "LEFT":
            self._goto(self.PAGE_DASHBOARD)
        elif key == "RIGHT":
            self._goto(self.PAGE_CONTROL)

    def _handle_control(self, key):
        if key == "UP":
            self._move_cursor(-1, len(self.controls))
        elif key == "DOWN":
            self._move_cursor(1, len(self.controls))
        elif key == "OK":
            self._toggle_control(self.controls[self.cursor])
        elif key == "LEFT":
            self._goto(self.PAGE_SETTINGS)
        elif key == "RIGHT":
            self._goto(self.PAGE_DASHBOARD)

    def _handle_setting_edit(self, key, name, step):
        if key == "UP":
            self._adjust_setting(name, step)
        elif key == "DOWN":
            self._adjust_setting(name, -step)
        elif key == "OK":
            self.editing = False
            self.message = "SAVED"
        elif key in ("LEFT", "RIGHT"):
            self.editing = False
            self.message = "CANCEL"

    def _adjust_setting(self, name, delta):
        value = self.config.THRESHOLDS[name] + delta
        self.config.THRESHOLDS[name] = self._normalize_threshold(name, value)
        self.message = name + ("+" if delta > 0 else "-")

    def _normalize_threshold(self, name, value):
        value = self._clamp(value, *self._threshold_range(name))
        low_name, high_name = self._threshold_pair(name)
        thresholds = self.config.THRESHOLDS

        if low_name and high_name:
            if name == low_name:
                high = thresholds.get(high_name)
                if high is not None and value > high:
                    return float(high)
            elif name == high_name:
                low = thresholds.get(low_name)
                if low is not None and value < low:
                    return float(low)

        return value

    def _threshold_pair(self, name):
        pairs = (
            ("temp_low", "temp_high"),
            ("humidity_low", "humidity_high"),
            ("light_low", "light_high"),
            ("soil_low", "soil_high"),
            ("co2_low", "co2_high"),
            ("tvoc_low", "tvoc_high"),
        )
        for low_name, high_name in pairs:
            if name == low_name or name == high_name:
                return low_name, high_name
        return None, None

    def _threshold_range(self, name):
        ranges = {
            "temp_low": (-40.0, 85.0),
            "temp_high": (-40.0, 85.0),
            "humidity_low": (0.0, 100.0),
            "humidity_high": (0.0, 100.0),
            "light_low": (0.0, 4095.0),
            "light_high": (0.0, 4095.0),
            "soil_low": (0.0, 100.0),
            "soil_high": (0.0, 100.0),
            "co2_low": (0.0, 60000.0),
            "co2_high": (0.0, 60000.0),
            "tvoc_low": (0.0, 60000.0),
            "tvoc_high": (0.0, 60000.0),
            "tilt_delta": (0.0, 50.0),
            "shake_delta": (0.0, 50.0),
        }
        return ranges.get(name, (-999999.0, 999999.0))

    def _clamp(self, value, low, high):
        value = float(value)
        if value < low:
            return float(low)
        if value > high:
            return float(high)
        return value

    def _toggle_control(self, name):
        current = self.actuators.snapshot().get(name, False)
        if name in ("pump", "fan", "light"):
            next_mode = self._next_mode(current)
            self.actuators.update_manual(name, next_mode)
            self.message = name + " " + next_mode.upper()
            return

        self.actuators.update_manual(name, not current)
        self.message = name + (" ON" if not current else " OFF")

    def _move_cursor(self, delta, total):
        if total <= 0:
            self.cursor = 0
            return
        self.cursor = (self.cursor + delta) % total

    def _goto(self, page):
        self.page = page
        self.cursor = 0
        self.editing = False
        self.message = self.page_name()

    def _next_mode(self, mode):
        if mode == "auto":
            return "off"
        if mode == "off":
            return "on"
        return "auto"

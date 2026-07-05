
try:
    import time
except ImportError:
    time = None

try:
    import machine
except ImportError:
    machine = None


def ticks_ms():
    if hasattr(time, "ticks_ms"):
        return time.ticks_ms()
    return int(time.time() * 1000)


def ticks_diff(a, b):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(a, b)
    return a - b


class ButtonReader:

    def __init__(self, config):
        self.config = config
        self.adc = None
        self.enabled = bool(getattr(config, "ENABLE_BUTTONS", False))
        self.last_key = None
        self.last_event_ms = 0

    def init(self):
        if not self.enabled:
            print("Buttons disabled")
            return
        if machine is None:
            print("Buttons unavailable: machine missing")
            return
        try:
            self.adc = machine.ADC(machine.Pin(self.config.BUTTON_ADC_PIN))
            print("Buttons ready on", self.config.BUTTON_ADC_PIN)
        except Exception as exc:
            self.adc = None
            print("Buttons init failed:", repr(exc))

    def read_raw(self):
        if self.adc is None:
            return None
        raw16 = int(self.adc.read_u16())
        return (raw16 >> 4) & 0xFFF

    def classify(self, value):
        if value is None:
            return None

        idle_range = getattr(self.config, "BUTTON_IDLE_RANGE", None)
        if idle_range is not None:
            low, high = idle_range
            if low <= value <= high:
                return None

        for key, item in self.config.BUTTON_ADC_RANGES.items():
            low, high = item
            if low <= value <= high:
                return key
        return None

    def poll(self):
        value = self.read_raw()
        key = self.classify(value)
        now = ticks_ms()

        if key is None:
            self.last_key = None
            return None

        if key == self.last_key:
            if self._should_repeat(key, now):
                self.last_event_ms = now
                return key
            return None

        if ticks_diff(now, self.last_event_ms) < self.config.BUTTON_DEBOUNCE_MS:
            return None

        self.last_key = key
        self.last_event_ms = now
        return key

    def _should_repeat(self, key, now):
        repeat_ms = getattr(self.config, "BUTTON_REPEAT_MS", 0)
        return key in ("UP", "DOWN") and repeat_ms and ticks_diff(now, self.last_event_ms) >= repeat_ms

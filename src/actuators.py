
try:
    import machine
except ImportError:
    machine = None

from audio import AudioManager


class ActuatorController:

    def __init__(self, config):
        self.config = config
        self.led = None
        self.buzzer = None
        self.pump = None
        self.fan = None
        self.light = None
        self.audio = AudioManager(config)
        self.manual = {
            "auto_mode": True,
            "pump": "auto",
            "fan": "auto",
            "light": "auto",
            "audio": False,
        }
        self.state = {
            "auto_mode": True,
            "pump": False,
            "fan": False,
            "light": False,
            "audio": False,
        }
        self.release_off = set(getattr(config, "RELEASE_OFF_PINS", ()))
        self.active_low = set(getattr(config, "ACTIVE_LOW_PINS", ()))

    def init(self):
        if machine is None:
            return
        self.led = self._pin(self.config.STATUS_LED_PIN)
        self.buzzer = self._pin(self.config.BUZZER_PIN)
        self.pump = self._pin(self.config.PUMP_PIN, "pump")
        self.fan = self._pin(self.config.FAN_PIN, "fan")
        self.light = self._pin(self.config.LIGHT_PIN, "light")
        self.audio.init()

    def apply(self, alarm_state):
        level_code = int(alarm_state.get("level_code", 0))
        active = level_code > 0
        alarms = alarm_state["alarms"]

        self._write(self.led, level_code >= 2)
        self._write(self.buzzer, level_code >= 3)

        auto_mode = bool(self.manual.get("auto_mode", True))
        auto_pump = auto_mode and "SOIL_DRY" in alarms
        auto_fan = auto_mode and ("TEMP_HIGH" in alarms or "CO2_HIGH" in alarms or "TVOC_HIGH" in alarms)
        auto_light = auto_mode and "LIGHT_LOW" in alarms
        pump_on = self._resolve_output("pump", auto_pump)
        fan_on = self._resolve_output("fan", auto_fan)
        light_on = self._resolve_output("light", auto_light)
        audio_on = self.manual["audio"] and level_code > 0
        self.state["auto_mode"] = auto_mode
        self.state["pump"] = bool(pump_on)
        self.state["fan"] = bool(fan_on)
        self.state["light"] = bool(light_on)
        self.state["audio"] = bool(audio_on)

        self._set_output("pump", self.config.PUMP_PIN, pump_on)
        self._set_output("fan", self.config.FAN_PIN, fan_on)
        self._set_output("light", self.config.LIGHT_PIN, light_on)
        if audio_on:
            self.audio.alert(alarms)

    def update_manual(self, name, value):
        if name in self.manual:
            if name in ("pump", "fan", "light"):
                self.manual[name] = self._normalize_mode(value, name)
            else:
                self.manual[name] = bool(value)

    def snapshot(self):
        return dict(self.manual)

    def output_snapshot(self):
        return dict(self.state)

    def _normalize_mode(self, value, name=None):
        if isinstance(value, str):
            value = value.lower()
            if value in ("auto", "on", "off"):
                return value
        if name in ("pump", "fan", "light") and value is False:
            return "auto"
        return "on" if bool(value) else "off"

    def _resolve_output(self, name, auto_enabled):
        mode = self.manual.get(name, "auto")
        if mode == "on":
            return True
        if mode == "off":
            return False
        return bool(auto_enabled)

    def _pin(self, name, key=None):
        if not name:
            return None
        try:
            if key in self.release_off:
                return machine.Pin(name, machine.Pin.IN)
            return machine.Pin(name, machine.Pin.OUT, machine.Pin.PULL_NONE, value=self._off_value(key))
        except Exception as exc:
            print("Pin init failed {}: {}".format(name, exc))
            return None

    def _set_output(self, key, name, enabled):
        if not name:
            return
        try:
            if key in self.release_off and not enabled:
                setattr(self, key, machine.Pin(name, machine.Pin.IN))
                return
            pin = getattr(self, key)
            if pin is None or key in self.release_off:
                pin = machine.Pin(name, machine.Pin.OUT, machine.Pin.PULL_NONE)
                setattr(self, key, pin)
            pin.value(self._on_value(key) if enabled else self._off_value(key))
        except Exception as exc:
            print("Pin write failed:", exc)

    def _on_value(self, key):
        return 0 if key in self.active_low else 1

    def _off_value(self, key):
        return 1 if key in self.active_low else 0

    def _write(self, pin, enabled):
        if pin is None:
            return
        try:
            pin.value(1 if enabled else 0)
        except Exception as exc:
            print("Pin write failed:", exc)

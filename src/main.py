

import gc
import time

import config
from actuators import ActuatorController
from alarm import AlarmEngine
from alert_sms import SmsAlertManager
from alert_voice import VoiceAlertManager
from buttons import ButtonReader
from cloud import CloudClient
from display import Display
from sensors import SensorManager, ticks_ms
from ui import MenuController


def ticks_diff(a, b):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(a, b)
    return a - b


def sleep_ms(ms):
    if hasattr(time, "sleep_ms"):
        time.sleep_ms(ms)
    else:
        time.sleep(ms / 1000.0)


def collect():
    try:
        gc.collect()
    except Exception:
        pass


class SmartAgriApp:

    def __init__(self):
        self.sensors = SensorManager(config)

        self.alarm = AlarmEngine(config.THRESHOLDS)

        self.actuators = ActuatorController(config)

        self.ui = MenuController(config, self.actuators)

        self.buttons = ButtonReader(config)

        self.display = Display(config)

        self.cloud = CloudClient(config, self.handle_command)
        self.sms_alert = SmsAlertManager(config, ticks=ticks_ms)
        self.voice_alert = VoiceAlertManager(
            config,
            ticks=ticks_ms,
            tts_func=self.actuators.audio.say,
        )
        self.data = None
        self.alarm_state = {"level": "OK", "level_code": 0, "level_name": "正常", "alarms": []}

        self.last_upload = 0
        self.last_gnss_upload = -config.GNSS_UPLOAD_INTERVAL_MS
        self.last_sensor = -config.SENSOR_INTERVAL_MS
        self.last_display = -config.DISPLAY_INTERVAL_MS
        self.last_log = -config.LOG_INTERVAL_MS
        self.display_dirty = True
        self.last_display_key = None
        self.last_alarm_key = None
        self.last_alarm_event_key = None
        self.pending_cloud_sync = False
        self.pending_alarm_event = False
        self.cloud_synced_once = False

    def init(self):
        print("Boot:", config.DEVICE_ID, config.APP_VERSION)
        self.buttons.init()
        self.display.init()
        self.wait_for_start()
        self.sensors.init()
        self.actuators.init()
        self.cloud.init()
        if self.sensors.errors:
            print("Sensor init notes:", self.sensors.errors)
        collect()

    def wait_for_start(self):
        if not getattr(config, "ENABLE_START_SCREEN", True):
            return
        self.display.show_start_screen()
        if not getattr(config, "ENABLE_BUTTONS", False):
            sleep_ms(getattr(config, "START_SCREEN_MS", 1500))
            return
        if getattr(self.buttons, "adc", None) is None:
            print("Start button unavailable, continue")
            sleep_ms(getattr(config, "START_SCREEN_MS", 1500))
            return
        print("Waiting for OK to start")
        while True:
            key = self.buttons.poll()
            if key == "OK":
                print("Start confirmed")
                return
            sleep_ms(getattr(config, "BUTTON_POLL_MS", 80))

    def run(self):
        while True:
            now = ticks_ms()
            self._sample_cycle(now)
            self._ensure_bootstrap_data()
            self._handle_local_input(now)
            self.actuators.apply(self.alarm_state)
            self.voice_alert.tick()
            self._refresh_display(now)
            self._sync_cloud(now)
            self._sync_location(now)
            self._log_status(now)
            self._periodic_upload(now)
            sleep_ms(config.LOOP_INTERVAL_MS)

    def _sample_cycle(self, now):
        if ticks_diff(now, self.last_sensor) < config.SENSOR_INTERVAL_MS:
            return

        self.data = self.sensors.read()
        self.alarm_state = self.alarm.evaluate(self.data)
        self.sms_alert.maybe_send(self.alarm_state, self.data)
        self.voice_alert.maybe_trigger(self.alarm_state, self.data)
        self.last_sensor = now

        if self._alarm_key_changed(self.alarm_state):
            self.upload_state()
            self._update_alarm_event_state(self.alarm_state)
            self.last_upload = now

        if self._display_key_changed(self.data, self.alarm_state):
            self.display_dirty = True

    def _ensure_bootstrap_data(self):
        if self.data is None:
            self.data = self.sensors.read()
            self.alarm_state = self.alarm.evaluate(self.data)

    def _handle_local_input(self, now):
        key = self.buttons.poll()
        if key is None:
            return

        ui_state = self.ui.snapshot()
        self.ui.handle(key)

        if ui_state["page"] == self.ui.PAGE_DASHBOARD and key == "OK":
            if self.sensors.calibrate_acc():
                self.data = self.sensors.read()
                self.alarm_state = self.alarm.evaluate(self.data)

        self._display_key_changed(self.data, self.alarm_state)
        self.display_dirty = True
        self.last_display = now - config.DISPLAY_INTERVAL_MS

    def _refresh_display(self, now):
        if not self.display_dirty:
            return
        if ticks_diff(now, self.last_display) < config.DISPLAY_INTERVAL_MS:
            return

        self.display.show(
            self.data,
            self.alarm_state,
            self.actuators.snapshot(),
            self.ui_snapshot(),
        )
        self.last_display = now
        self.display_dirty = False

    def _sync_cloud(self, now):
        self.cloud.poll()
        if not self.cloud.connected:
            self.cloud_synced_once = False
            return

        if self.pending_cloud_sync:
            self.pending_cloud_sync = False
            self._push_cloud_snapshot(now)
            return

        if not self.cloud_synced_once:
            self.cloud.publish_state(self.build_threshold_payload())
            self.cloud_synced_once = True

        if self.pending_alarm_event:
            if self.upload_alarm_event(self.alarm_state):
                self.pending_alarm_event = False
                self.last_alarm_event_key = self._alarm_event_key(self.alarm_state)

    def _push_cloud_snapshot(self, now):
        self.cloud.publish_state(self.build_threshold_payload())
        self.upload_state()
        if self.pending_alarm_event and self.upload_alarm_event(self.alarm_state):
            self.pending_alarm_event = False
            self.last_alarm_event_key = self._alarm_event_key(self.alarm_state)
        self.last_upload = now
        self.cloud_synced_once = True

    def _sync_location(self, now):
        if (
            not getattr(config, "ENABLE_GNSS", False)
            or not self.cloud.connected
            or ticks_diff(now, self.last_gnss_upload) < config.GNSS_UPLOAD_INTERVAL_MS
        ):
            return

        if self.publish_location():
            self.last_gnss_upload = now

    def _log_status(self, now):
        if not config.ENABLE_SERIAL_LOG:
            return
        if ticks_diff(now, self.last_log) < config.LOG_INTERVAL_MS:
            return
        self.print_status(self.data, self.alarm_state)
        self.last_log = now

    def _periodic_upload(self, now):
        if ticks_diff(now, self.last_upload) >= config.UPLOAD_INTERVAL_MS:
            self.upload_state()
            self.last_upload = now

    def print_status(self, data, alarm_state):
        print(
            "T={temp}C H={hum}% L={light} Soil={soil}% CO2={co2} TVOC={tvoc} Tilt={tilt} Shake={shake} State={level} Alarms={alarms}".format(
                temp=self._fmt(data.get("temperature"), 1),
                hum=self._fmt(data.get("humidity"), 1),
                light=self._fmt(data.get("light_raw"), 0),
                soil=self._fmt(data.get("soil_percent"), 0),
                co2=self._fmt(data.get("co2_concentration", data.get("eco2")), 0),
                tvoc=self._fmt(data.get("tvoc_concentration", data.get("tvoc")), 0),
                tilt=self._fmt(data.get("acc_delta"), 2),
                shake=self._fmt(data.get("shake_delta"), 2),
                level=alarm_state["level"],
                alarms=",".join(alarm_state["alarms"]) or "none",
            )
        )

    def _display_key_changed(self, data, alarm_state):
        ui_state = self.ui.snapshot()
        outputs = self._actuator_outputs()
        key = (
            self._bucket(data.get("temperature"), config.LCD_TEMP_STEP),
            self._bucket(data.get("humidity"), config.LCD_HUM_STEP),
            self._bucket(data.get("light_raw"), config.LCD_LIGHT_STEP),
            self._bucket(data.get("acc_delta"), config.LCD_TILT_STEP),
            self._bucket(data.get("shake_delta"), config.LCD_TILT_STEP),
            self._bucket(data.get("soil_percent"), config.LCD_SOIL_STEP),
            self._bucket(data.get("co2_concentration", data.get("eco2")), config.LCD_CO2_STEP),
            self._bucket(data.get("tvoc_concentration", data.get("tvoc")), config.LCD_TVOC_STEP),
            alarm_state["level"],
            ",".join(alarm_state["alarms"]),
            ui_state["page"],
            ui_state.get("dashboard_page", 0),
            ui_state["cursor"],
            ui_state["editing"],
            tuple(outputs.get(name, False) for name in ui_state.get("controls", ())),
        )
        if key != self.last_display_key:
            self.last_display_key = key
            return True
        return False

    def _alarm_key_changed(self, alarm_state):
        key = (
            alarm_state["level"],
            ",".join(alarm_state["alarms"]),
        )
        old_key = getattr(self, "last_alarm_key", None)
        if key != old_key:
            self.last_alarm_key = key
            return True
        return False

    def _update_alarm_event_state(self, alarm_state):
        if int(alarm_state.get("level_code", 0)) > 0:
            self.pending_alarm_event = True
        else:
            self.pending_alarm_event = False
            self.last_alarm_event_key = None

    def _bucket(self, value, step):
        if value is None:
            return None
        return int(float(value) / step)

    def build_payload(self, data, alarm_state):
        if hasattr(self.actuators, "output_snapshot"):
            actuators = self.actuators.output_snapshot()
        else:
            actuators = self.actuators.snapshot()
        ids = config.TSL_IDS
        return {
            ids["temperature"]: data.get("temperature"),
            ids["humidity"]: data.get("humidity"),
            ids["light_raw"]: data.get("light_raw"),
            ids["soil_percent"]: data.get("soil_percent"),
            ids["co2_concentration"]: data.get("co2_concentration", data.get("eco2")),
            ids["tvoc_concentration"]: data.get("tvoc_concentration", data.get("tvoc")),
            ids["acc_delta"]: data.get("acc_delta"),
            ids["alarm_level"]: int(alarm_state.get("level_code", 0)),
            ids["pump"]: bool(actuators.get("pump", False)),
            ids["fan"]: bool(actuators.get("fan", False)),
            ids["fill_light"]: bool(actuators.get("light", False)),
            ids["audio"]: bool(actuators.get("audio", False)),
            ids["auto_mode"]: bool(actuators.get("auto_mode", True)),
        }

    def build_payloads(self, data, alarm_state):
        return [self.build_payload(data, alarm_state)]

    def upload_state(self):
        self.cloud.publish_state(self.build_payload(self.data, self.alarm_state))
        collect()

    def ui_snapshot(self):
        state = self.ui.snapshot()
        state["outputs"] = self._actuator_outputs()
        return state

    def _actuator_outputs(self):
        if hasattr(self.actuators, "output_snapshot"):
            outputs = self.actuators.output_snapshot()
            return {
                "auto_mode": outputs.get("auto_mode", True),
                "pump": outputs.get("pump", False),
                "fan": outputs.get("fan", False),
                "light": outputs.get("light", False),
                "audio": outputs.get("audio", False),
            }
        return self.actuators.snapshot()

    def upload_alarm_event(self, alarm_state):
        level_code = int(alarm_state.get("level_code", 0))
        if level_code <= 0:
            return True

        fields = config.ALARM_EVENT_FIELDS
        alarms = alarm_state.get("alarms", [])
        alarm_type = ",".join(alarms) or "UNKNOWN"
        message = "LEVEL_{}: {}".format(level_code, alarm_type)
        payload = {
            fields["level"]: level_code,
            fields["type"]: alarm_type,
            fields["message"]: message,
        }
        return self.cloud.publish_event(config.ALARM_EVENT_ID, payload)

    def _alarm_event_key(self, alarm_state):
        return (
            int(alarm_state.get("level_code", 0)),
            ",".join(alarm_state.get("alarms", [])),
        )

    def publish_location(self):
        if not self.cloud.connected:
            return False
        location = self.sensors.read_location()
        if location:
            return self.cloud.publish_location(location)
        return False

    def shutdown(self):
        print("Shutdown...")
        if getattr(config, "STOP_CLOUD_ON_EXIT", False):
            try:
                self.cloud.stop()
            except BaseException as exc:
                print("Cloud stop skipped:", repr(exc))
        else:
            print("Skip cloud stop")
        try:
            self.voice_alert.stop()
        except Exception as exc:
            print("Voice shutdown failed:", exc)
        try:
            self.sensors.stop()
        except Exception as exc:
            print("Sensor shutdown failed:", exc)

    def build_threshold_payload(self):
        payload = {}
        for name, value in config.THRESHOLDS.items():
            if name in config.TSL_IDS:
                payload[config.TSL_IDS[name]] = value
        return payload

    def handle_command(self, cmd):
        controls = cmd.get("controls", {})
        for name, value in controls.items():
            self.actuators.update_manual(name, value)

        thresholds = cmd.get("thresholds", {})
        changed = False
        for name, value in thresholds.items():
            if name in config.THRESHOLDS:
                value = self._to_float(value)
                if value is None:
                    print("Ignore invalid threshold:", name)
                    continue
                config.THRESHOLDS[name] = value
                changed = True

        if controls or changed:
            if changed:
                self._normalize_thresholds()
                if self.data is not None:
                    self.alarm_state = self.alarm.evaluate(self.data)
                    self._update_alarm_event_state(self.alarm_state)
            self.display_dirty = True
            self.pending_cloud_sync = True

    def _normalize_thresholds(self):
        pairs = (
            ("temp_low", "temp_high"),
            ("humidity_low", "humidity_high"),
            ("light_low", "light_high"),
            ("soil_low", "soil_high"),
            ("co2_low", "co2_high"),
            ("tvoc_low", "tvoc_high"),
        )
        for low_name, high_name in pairs:
            low = config.THRESHOLDS.get(low_name)
            high = config.THRESHOLDS.get(high_name)
            if low is not None and high is not None and float(low) > float(high):
                config.THRESHOLDS[low_name] = float(high)
                config.THRESHOLDS[high_name] = float(low)
                print("Swap threshold:", low_name, config.THRESHOLDS[low_name], high_name, config.THRESHOLDS[high_name])

    def _to_float(self, value):
        try:
            return float(value)
        except Exception:
            return None

    def _fmt(self, value, digits):
        if value is None:
            return "--"
        if digits == 0:
            return str(int(value))
        return ("{:." + str(digits) + "f}").format(value)


def main():
    app = SmartAgriApp()
    try:
        app.init()
        app.run()
    except KeyboardInterrupt:
        print("KeyboardInterrupt")
    finally:
        app.shutdown()


if __name__ == "__main__":
    main()

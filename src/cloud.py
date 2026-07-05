
class CloudClient:

    def __init__(self, config, on_command=None):
        self.config = config
        self.on_command = on_command
        self.enabled = bool(getattr(config, "ENABLE_CLOUD", False))
        self.connected = False
        self.last_data = {}
        self.reverse_ids = {}
        self.qth = None

    def _cloud_ready(self):
        return self.enabled and self.qth is not None

    def init(self):
        if not self.enabled:
            print("Quectel cloud disabled")
            return
        cfg = self.config.QUECTEL_CLOUD
        if self._missing_secret(cfg):
            print("Quectel cloud missing product_secret in config.py")
            return

        try:
            self.qth = self._load_qth()
            if self.qth is None:
                return
            self.reverse_ids = self._build_reverse_ids()
            self._configure_qth(cfg)
            self._register_callbacks()
            if self.qth.start():
                print("Quectel cloud starting")
            else:
                print("Quectel cloud start failed")
        except Exception as exc:
            print("Quectel cloud init failed:", repr(exc))

    def _missing_secret(self, cfg):
        secret = cfg.get("product_secret")
        return not secret or secret == "PUT_PRODUCT_SECRET_HERE"

    def _load_qth(self):
        try:
            import Qth
        except ImportError:
            print("Qth module unavailable. Flash firmware_05_21/firmware.elf first.")
            return None
        return Qth

    def _build_reverse_ids(self):
        reverse_ids = {}
        for name, fid in self.config.TSL_IDS.items():
            reverse_ids[fid] = name
        return reverse_ids

    def _configure_qth(self, cfg):
        self.qth.init()
        self.qth.setProductInfo(cfg["product_key"], cfg["product_secret"])
        self.qth.setDK(cfg["device_key"])
        self.qth.setServer(cfg["server"])
        self.qth.setVer(getattr(self.config, "APP_VERSION", "v1.0.0"))

    def _register_callbacks(self):
        self.qth.setEventCb(
            {
                "devEvent": self._on_dev_event,
                "recvTsl": self._on_recv_tsl,
                "readTsl": self._on_read_tsl,
            }
        )

    def poll(self):
        if not self._cloud_ready():
            self.connected = False
            return
        try:
            self.connected = bool(self.qth.state())
        except Exception:
            self.connected = False

    def publish_state(self, payload):
        if not self._cloud_ready():
            return
        try:
            if not self.qth.state():
                return
            data = self._clean_payload(payload)
            if not data:
                return

            self.last_data.update(data)
            self.qth.sendTsl(1, data)
        except Exception as exc:
            print("Qth publish failed:", repr(exc))

    def publish_event(self, event_id, payload):
        if not self._cloud_ready():
            return False
        try:
            if not self.qth.state():
                return False
            if event_id is None or not isinstance(payload, dict):
                return False

            data = {int(event_id): payload}
            ret = self.qth.sendTsl(1, data)
            print("Qth sendEvent:", data, ret)
            return ret is not False
        except Exception as exc:
            print("Qth event publish failed:", repr(exc))
            return False

    def publish_location(self, location):
        if not self._cloud_ready() or not location:
            return False
        try:
            if not self.qth.state():
                return False
            if not hasattr(self.qth, "sendOutsideLocation"):
                return False
            gpgga = self._build_gpgga(location)
            if not gpgga:
                return False
            ret = self.qth.sendOutsideLocation(gpgga)
            print("Qth sendOutsideLocation:", gpgga, ret)
            return ret is not False
        except Exception as exc:
            print("Qth location publish failed:", repr(exc))
            return False

    def stop(self):
        if self.qth is None:
            return
        try:
            self.qth.stop()
            self.connected = False
            print("Quectel cloud stopped")
        except Exception as exc:
            print("Quectel cloud stop failed:", repr(exc))

    def _on_dev_event(self, event, result):
        print("Qth dev event:{} result:{}".format(event, result))
        self.poll()

    def _on_recv_tsl(self, value):
        if self.on_command is None:
            return

        controls = {}
        thresholds = {}

        for fid, val in value.items():
            fid = self._int_id(fid)
            name = self.reverse_ids.get(fid)
            if name in ("pump", "fan", "fill_light", "audio", "auto_mode"):
                control_name = "light" if name == "fill_light" else name
                controls[control_name] = self._to_bool(val)
            elif name in self.config.THRESHOLDS:
                thresholds[name] = val

        if controls or thresholds:
            self.on_command({"controls": controls, "thresholds": thresholds})

    def _on_read_tsl(self, ids, pkg_id):
        if self.qth is None:
            return

        data = {}

        for fid in ids:
            fid = self._int_id(fid)
            if fid in self.last_data:
                data[fid] = self.last_data[fid]
                continue

            name = self.reverse_ids.get(fid)
            if name in self.config.THRESHOLDS:
                data[fid] = self.config.THRESHOLDS[name]

        try:
            self.qth.ackTsl(1, data, pkg_id)
        except Exception as exc:
            print("Qth ackTsl failed:", repr(exc))

    def _clean_payload(self, payload):
        if not isinstance(payload, dict):
            return {}

        data = {}
        for key, value in payload.items():
            if isinstance(key, int) and value is not None:
                data[key] = value
        return data

    def _int_id(self, value):
        try:
            return int(value)
        except Exception:
            return value

    def _to_bool(self, value):
        if isinstance(value, str):
            return value.lower() in ("1", "true", "on", "yes")
        return bool(value)

    def _build_gpgga(self, loc):
        try:
            lat, lat_dir = self._decimal_to_nmea(float(loc["latitude"]), True)
            lon, lon_dir = self._decimal_to_nmea(float(loc["longitude"]), False)
            utc_time = loc.get("utc_time", "")
            satellites = int(loc.get("satellites", 0))
            hdop = float(loc.get("hdop", 0))
            altitude = float(loc.get("altitude", 0))
        except Exception:
            return None

        body = (
            "$GPGGA,{},".format(utc_time)
            + "{},{},".format(lat, lat_dir)
            + "{},{},".format(lon, lon_dir)
            + "1,"
            + "{:02d},".format(satellites)
            + "{:.2f},".format(hdop)
            + "{:.1f},M,,M,,".format(altitude)
        )
        return "{}*{}".format(body, self._nmea_checksum(body))

    def _decimal_to_nmea(self, value, is_lat):
        abs_val = abs(value)
        degrees = int(abs_val)
        minutes = (abs_val - degrees) * 60.0

        if is_lat:
            direction = "N" if value >= 0 else "S"
            coord = "{:02d}{:07.4f}".format(degrees, minutes)
        else:
            direction = "E" if value >= 0 else "W"
            coord = "{:03d}{:07.4f}".format(degrees, minutes)

        return coord, direction

    def _nmea_checksum(self, sentence):
        if sentence.startswith("$"):
            sentence = sentence[1:]
        checksum = 0
        for ch in sentence:
            checksum ^= ord(ch)
        return "{:02X}".format(checksum)

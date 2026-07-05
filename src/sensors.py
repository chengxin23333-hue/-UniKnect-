

import time

try:
    import machine
except ImportError:
    machine = None

try:
    from ahtx0 import AHT20
except ImportError:
    AHT20 = None

try:
    from lis2dh12 import LIS2DH12
except ImportError:
    LIS2DH12 = None

def ticks_ms():
    if hasattr(time, "ticks_ms"):
        return time.ticks_ms()
    return int(time.time() * 1000)


def sleep_ms(ms):
    if hasattr(time, "sleep_ms"):
        time.sleep_ms(ms)
    else:
        time.sleep(ms / 1000.0)


class SensorManager:

    DATA_KEYS = (
        "temperature",
        "humidity",
        "light_raw",
        "soil_percent",
        "co2_concentration",
        "tvoc_concentration",
        "acc_delta",
        "shake_delta",
    )

    def __init__(self, config):
        self.config = config

        self.i2c = None
        self.aht20 = None
        self.imu = None
        self.ldr = None
        self.soil = None
        self.sgp30 = None
        self.gnss = None
        self.gnss_failed = False
        self.base_acc = None
        self.last_acc = None
        self.errors = []

    def init(self):
        if machine is None:
            self.errors.append("machine module missing")
            return

        self._init_i2c()
        self._init_aht20()
        self._init_imu()
        self._init_ldr()
        self._init_soil()
        self._init_sgp30()
        self.calibrate_acc()

    def _init_i2c(self):
        try:
            self.i2c = machine.I2C(self.config.I2C_ID, freq=self.config.I2C_FREQ)
            devices = self.i2c.scan()
            print("I2C devices:", [hex(addr) for addr in devices])
        except Exception as exc:
            self.errors.append("i2c init failed: {}".format(exc))
            print("I2C init failed:", exc)

    def _init_aht20(self):
        if self.i2c is None or AHT20 is None:
            self.errors.append("aht20 unavailable")
            return
        try:
            self.aht20 = AHT20(self.i2c)
            print("AHT20 ready")
        except Exception as exc:
            self.errors.append("aht20 init failed: {}".format(exc))
            print("AHT20 init failed:", exc)

    def _init_imu(self):
        if self.i2c is None or LIS2DH12 is None:
            self.errors.append("lis2dh12 unavailable")
            return
        try:
            self.imu = LIS2DH12(self.i2c)
            print("LIS2DH12 ready")
        except Exception as exc:
            self.errors.append("lis2dh12 init failed: {}".format(exc))
            print("LIS2DH12 init failed:", exc)

    def _init_ldr(self):
        self.ldr = self._init_adc("LDR", self.config.LDR_ADC_PIN, "ldr")

    def _init_soil(self):
        self.soil = self._init_adc("Soil", self.config.SOIL_ADC_PIN, "soil")

    def _init_adc(self, label, pin_name, error_key):
        if machine is None:
            return None
        try:
            adc = machine.ADC(machine.Pin(pin_name))
            print(label, "ready on", pin_name)
            return adc
        except Exception as exc:
            self.errors.append("{} init failed: {}".format(error_key, exc))
            print(label, "init failed:", exc)
            return None

    def _init_sgp30(self):
        if self.i2c is None:
            return
        try:
            self.sgp30 = SGP30(self.i2c, getattr(self.config, "SGP30_ADDR", 0x58))
            self.sgp30.init()
            print("SGP30 ready")
        except Exception as exc:
            self.sgp30 = None
            self.errors.append("sgp30 init failed: {}".format(exc))
            print("SGP30 init failed:", exc)

    def _init_gnss(self):
        if not getattr(self.config, "ENABLE_GNSS", False):
            return False
        if self.gnss is not None:
            return True
        if self.gnss_failed:
            return False
        try:
            from quectel import GNSS
        except ImportError:
            GNSS = None
        if GNSS is None:
            self.errors.append("gnss unavailable")
            print("GNSS unavailable")
            self.gnss_failed = True
            return False
        try:
            self.gnss = GNSS()
            if self.gnss.start():
                print("GNSS ready")
                return True
            self.gnss = None
            self.gnss_failed = True
            self.errors.append("gnss start failed")
            print("GNSS start failed")
        except Exception as exc:
            self.gnss = None
            self.gnss_failed = True
            self.errors.append("gnss init failed: {}".format(exc))
            print("GNSS init failed:", exc)
        return False

    def read(self):
        data = self._empty_data()
        self._read_aht20(data)
        self._read_light(data)
        self._read_soil(data)
        self._read_sgp30(data)
        self._read_imu(data)
        return data

    def _empty_data(self):
        data = {}
        for key in self.DATA_KEYS:
            data[key] = None
        return data

    def _read_aht20(self, data):
        if self.aht20 is None:
            return
        try:
            data["temperature"] = float(self.aht20.temperature)
            data["humidity"] = float(self.aht20.relative_humidity)
        except Exception as exc:
            print("AHT20 read failed:", exc)

    def _read_light(self, data):
        if self.ldr is None:
            return
        try:
            raw = self._adc12(self.ldr)
            data["light_raw"] = 4095 - raw
        except Exception as exc:
            print("LDR read failed:", exc)

    def _read_soil(self, data):
        if self.soil is None:
            return
        try:
            data["soil_percent"] = self._soil_percent(self._adc12(self.soil))
        except Exception as exc:
            print("Soil read failed:", exc)

    def _read_sgp30(self, data):
        if self.sgp30 is None:
            return
        try:
            result = self.sgp30.measure()
            if result is not None:
                data["co2_concentration"], data["tvoc_concentration"] = result
        except Exception as exc:
            print("SGP30 read failed:", exc)

    def _read_imu(self, data):
        if self.imu is None:
            return
        try:
            x, y, z = self.imu.acceleration
            data["acc_delta"], data["shake_delta"] = self._motion_values(x, y, z)
        except Exception as exc:
            print("IMU read failed:", exc)

    def _adc12(self, adc):
        raw16 = int(adc.read_u16())
        return (raw16 >> 4) & 0xFFF

    def read_location(self):
        if not self._init_gnss():
            return None
        try:
            return self.gnss.get_location()
        except Exception as exc:
            print("GNSS read failed:", exc)
            return None

    def stop(self):
        if self.gnss is None:
            return
        try:
            self.gnss.stop()
            print("GNSS stopped")
        except Exception as exc:
            print("GNSS stop failed:", exc)
        self.gnss = None

    def _acc_delta(self, x, y, z):
        if self.base_acc is None:
            self.base_acc = (float(x), float(y), float(z))
            return 0.0
        bx, by, bz = self.base_acc
        return abs(float(x) - bx) + abs(float(y) - by) + abs(float(z) - bz)

    def _motion_values(self, x, y, z):
        current = (float(x), float(y), float(z))
        tilt_delta = self._acc_delta(*current)
        if self.last_acc is None:
            shake_delta = 0.0
        else:
            lx, ly, lz = self.last_acc
            shake_delta = abs(current[0] - lx) + abs(current[1] - ly) + abs(current[2] - lz)
        self.last_acc = current
        return tilt_delta, shake_delta

    def _soil_percent(self, raw):
        dry = float(getattr(self.config, "SOIL_DRY_RAW", 4095))
        wet = float(getattr(self.config, "SOIL_WET_RAW", 1800))
        if dry == wet:
            return None
        percent = (dry - float(raw)) * 100.0 / (dry - wet)
        if percent < 0:
            return 0.0
        if percent > 100:
            return 100.0
        return percent

    def calibrate_acc(self):
        if self.imu is None:
            return False

        samples = getattr(self.config, "ACC_CALIBRATE_SAMPLES", 12)
        delay_ms = getattr(self.config, "ACC_CALIBRATE_DELAY_MS", 40)
        total_x = 0.0
        total_y = 0.0
        total_z = 0.0
        count = 0

        for _ in range(samples):
            try:
                x, y, z = self.imu.acceleration
                total_x += float(x)
                total_y += float(y)
                total_z += float(z)
                count += 1
            except Exception as exc:
                print("IMU calibrate read failed:", exc)
            sleep_ms(delay_ms)

        if count == 0:
            print("IMU calibrate failed")
            return False

        self.base_acc = (total_x / count, total_y / count, total_z / count)
        self.last_acc = self.base_acc
        print("IMU base calibrated:", self.base_acc)
        return True


class SGP30:

    IAQ_INIT = 0x2003
    MEASURE_IAQ = 0x2008

    def __init__(self, i2c, addr=0x58):
        self.i2c = i2c
        self.addr = addr

    def init(self):
        self._cmd(self.IAQ_INIT)
        sleep_ms(20)

    def measure(self):
        self._cmd(self.MEASURE_IAQ)
        sleep_ms(20)
        words = self._read_words(2)
        if words is None:
            return None
        return words[0], words[1]

    def _cmd(self, command):
        self.i2c.writeto(self.addr, bytes([(command >> 8) & 0xFF, command & 0xFF]))

    def _read_words(self, count):
        data = self.i2c.readfrom(self.addr, count * 3)
        words = []
        for index in range(count):
            msb = data[index * 3]
            lsb = data[index * 3 + 1]
            crc = data[index * 3 + 2]
            if self._crc8(bytes([msb, lsb])) != crc:
                return None
            words.append((msb << 8) | lsb)
        return words

    def _crc8(self, data):
        crc = 0xFF
        for byte in data:
            crc ^= byte
            for _ in range(8):
                if crc & 0x80:
                    crc = ((crc << 1) ^ 0x31) & 0xFF
                else:
                    crc = (crc << 1) & 0xFF
        return crc

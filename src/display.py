
try:
    import machine
except ImportError:
    machine = None

try:
    from st7735 import LCD
except ImportError:
    LCD = None

try:
    from chinese_font import CH_FONT
except ImportError:
    CH_FONT = {}


SCREEN_CHARS = 20
FONT_SIZE = 16


class Display:

    def __init__(self, config):
        self.config = config
        self.lcd = None
        self.enabled = bool(config.ENABLE_LCD)
        self.palette = None
        self.page = None
        self.cache = {}
        self.frame_dirty = False
        self.pixel = None
        self.fill_rect = None

    def init(self):
        if not self.enabled or machine is None or LCD is None:
            print("LCD disabled or unavailable")
            return
        try:
            spi = machine.SPI(
                self.config.SPI_ID,
                baudrate=self.config.SPI_BAUDRATE,
                polarity=0,
                phase=0,
            )
            self.lcd = LCD(spi, dc_pin=self.config.LCD_DC_PIN, cs_pin=self.config.LCD_CS_PIN)
            self.lcd.set_rotation(self.config.LCD_ROTATION)
            self.palette = self._build_palette()
            self.pixel = self._resolve_pixel()
            self.fill_rect = self._resolve_fill_rect()
            self._boot()
            print("LCD ready")
        except Exception as exc:
            self.lcd = None
            print("LCD init failed:", repr(exc))

    def show(self, data, alarm_state, actuators, ui_state=None):
        if self.lcd is None:
            return
        step = "start"
        try:
            if ui_state is None:
                ui_state = {"page": 0, "page_name": "环境", "dashboard_page": 0, "cursor": 0, "editing": False}

            page = ui_state["page"]
            dashboard_page = ui_state.get("dashboard_page", 0)
            shell_key = (page, dashboard_page if page == 0 else None)
            status = alarm_state["level"]
            alarms = alarm_text(alarm_state["alarms"])
            self.frame_dirty = False

            if shell_key != self.page:
                step = "shell"
                self._draw_shell(page, dashboard_page, ui_state["page_name"])

            step = "status"
            self._status(status, alarms)

            if page == 0:
                step = "dashboard"
                self._dashboard(data, dashboard_page)
            elif page == 1:
                step = "settings"
                self._settings(ui_state)
            else:
                step = "control"
                self._control(ui_state, actuators)

            if self.frame_dirty:
                self.lcd.flush()
        except Exception as exc:
            print("LCD update failed at {}: {!r}".format(step, exc))

    def show_start_screen(self):
        if self.lcd is None:
            return
        p = self.palette
        self.lcd.fill_screen(p["bg"])
        self.page = None
        self.cache = {}
        self.frame_dirty = False
        self._line(48, " 环境监测与预警系统 ", p["title"], p["bg"])
        self._line(80, "      按OK进入      ", p["muted"], p["bg"])
        self.lcd.flush()

    def _draw_shell(self, page, dashboard_page=0, page_name=""):
        p = self.palette
        self.lcd.fill_screen(p["bg"])
        self.page = (page, dashboard_page if page == 0 else None)
        self.cache = {}

        self._line(0, " 农业环境", p["title"], p["bg"])
        self._field(120, 0, 5, "Agri", p["title"], p["bg"])
        self._line(16, " " + self._page_title(page, dashboard_page, page_name), p["muted"], p["bg"])

        if page == 0:
            if dashboard_page == 0:
                self._label(32, "温度")
                self._label(48, "湿度")
                self._label(64, "光照")
                self._label(80, "土壤")
            else:
                self._label(32, "CO2")
                self._label(48, "TVOC")
                self._label(64, "倾斜")
                self._label(80, "震动")
        elif page == 1:
            self._line(32, " 阈值设置", p["title"], p["bg"])
            self._line(96, " OK编辑 上下设置", p["muted"], p["bg"])
        else:
            self._line(32, " 控制", p["title"], p["bg"])
            self._line(96, " OK开关", p["muted"], p["bg"])

    def _dashboard(self, data, dashboard_page=0):
        if dashboard_page == 0:
            self._value("temp", 32, self._fmt(data.get("temperature"), 1) + " C")
            self._value("humi", 48, self._fmt(data.get("humidity"), 1) + " %")
            self._value("light", 64, self._fmt(data.get("light_raw"), 0))
            self._value("soil", 80, self._fmt(data.get("soil_percent"), 0) + " %")
        else:
            self._value("co2", 32, self._fmt(data.get("co2_concentration", data.get("eco2")), 0) + " ppm")
            self._value("tvoc", 48, self._fmt(data.get("tvoc_concentration", data.get("tvoc")), 0) + " ppb")
            self._value("tilt", 64, self._fmt(data.get("acc_delta"), 1))
            self._value("shake", 80, self._fmt(data.get("shake_delta"), 1))

    def _settings(self, ui_state):
        key = (
            ui_state["cursor"],
            ui_state["editing"],
            tuple(self.config.THRESHOLDS.get(item[0]) for item in ui_state["settings"]),
        )
        if self.cache.get("settings") == key:
            return
        self.cache["settings"] = key
        self._menu_window(ui_state["cursor"], ui_state["settings"], self._settings_line)

    def _settings_line(self, index, item, selected, editing, y):
        name, _step = item
        value = self._fmt(self.config.THRESHOLDS[name], 1)
        self._menu_line(y, short_name(name), value, selected, editing)

    def _control(self, ui_state, actuators):
        outputs = ui_state.get("outputs", {})
        states = tuple((actuators.get(name, False), outputs.get(name, False)) for name in ui_state["controls"])
        key = (ui_state["cursor"], states)
        if self.cache.get("control") == key:
            return
        self.cache["control"] = key
        self._menu_window(ui_state["cursor"], ui_state["controls"], lambda i, name, selected, editing, y: self._control_line(name, selected, y, actuators, outputs))

    def _control_line(self, name, selected, y, actuators, outputs):
        state = self._control_state_text(name, actuators.get(name, False), outputs.get(name, False))
        self._menu_line(y, self._control_label(name), state, selected, False)

    def _menu_window(self, cursor, items, draw_line):
        start = self._window_start(cursor, len(items), 3)
        y = 48
        for index in range(start, min(start + 3, len(items))):
            draw_line(index, items[index], index == cursor, False, y)
            y += 16

    def _control_state_text(self, name, manual_state, output_state):
        if name in ("pump", "fan", "light"):
            if manual_state == "auto":
                return "自动" + ("开" if output_state else "关")
            if manual_state == "on":
                return "强制开"
            return "强制关"
        return "开" if manual_state else "关"

    def _status(self, status, alarms):
        key = (status, alarms)
        if self.cache.get("status") == key:
            return
        self.cache["status"] = key
        p = self.palette
        status_fg = p["ok"] if status == "OK" else p["warn"]
        alarm_fg = p["muted"] if status == "OK" else p["warn"]
        self._field(112, 0, 6, self._level_text(status), status_fg, p["bg"])
        self._field(0, 112, 20, " 报警 " + alarms, alarm_fg, p["bg"])

    def _label(self, y, text):
        self._field(0, y, 8, " " + text, self.palette["muted"], self.palette["bg"])

    def _value(self, name, y, text):
        text = self._fit(text, 9)
        if self.cache.get(name) == text:
            return
        self.cache[name] = text
        self._field(80, y, 9, text, self.palette["text"], self.palette["bg"])

    def _menu_line(self, y, label, value, selected, editing):
        p = self.palette
        bg = p["panel"] if selected else p["bg"]
        fg = p["text"] if selected else p["muted"]
        mark = "*" if editing else (">" if selected else " ")
        self._clear_rect(0, y, 160, 16, bg)
        self._text(0, y, mark, fg, bg)
        self._text(16, y, label, fg, bg)
        self._text(104, y, value, fg, bg)

    def _boot(self):
        p = self.palette
        self.lcd.fill_screen(p["bg"])
        self._line(48, "      农业环境      ", p["title"], p["bg"])
        self._line(72, "      Agri Node     ", p["muted"], p["bg"])
        self.lcd.flush()

    def _line(self, y, text, fg, bg):
        self._field(0, y, SCREEN_CHARS, text, fg, bg)

    def _field(self, x, y, width, text, fg, bg):
        self._clear_rect(x, y, width * 8, FONT_SIZE, bg)
        self._text(x, y, self._fit(text, width), fg, bg)

    def _text(self, x, y, text, fg, bg):
        self.frame_dirty = True
        if self.lcd is None:
            return
        text = str(text)
        if not self._has_chinese(text) or self.pixel is None:
            self.lcd.show_string(x, y, text, fg, bg, FONT_SIZE)
            return
        run = ""
        for ch in text:
            if ch in CH_FONT:
                if run:
                    self.lcd.show_string(x, y, run, fg, bg, FONT_SIZE)
                    x += 8 * len(run)
                    run = ""
                x = self._draw_chinese_char(x, y, ch, fg)
            else:
                run += ch
        if run:
            self.lcd.show_string(x, y, run, fg, bg, FONT_SIZE)

    def _fit(self, text, width):
        used = 0
        out = ""
        for ch in str(text):
            units = 2 if ch in CH_FONT else 1
            if used + units > width:
                break
            out += ch
            used += units
        return out + (" " * (width - used))

    def _fmt(self, value, digits):
        if value is None:
            return "--"
        if digits == 0:
            return str(int(value))
        return ("{:." + str(digits) + "f}").format(value)

    def _window_start(self, cursor, total, size):
        if total <= size:
            return 0
        if cursor <= 1:
            return 0
        if cursor >= total - 1:
            return total - size
        return cursor - 1

    def _page_title(self, page, dashboard_page=0, fallback=""):
        if page == 0:
            return "环境" if dashboard_page == 0 else "状态"
        if page == 1:
            return "设置"
        if page == 2:
            return "控制"
        return fallback

    def _control_label(self, name):
        names = {
            "auto_mode": "自动模式",
            "pump": "水泵",
            "fan": "风扇",
            "light": "补光灯",
            "audio": "语音报警",
        }
        return names.get(name, str(name))

    def short_name(self, name):
        return short_name(name)

    def _level_text(self, status):
        names = {
            "OK": "正常",
            "L1": "普通",
            "L2": "严重",
            "L3": "紧急",
        }
        return names.get(status, status)

    def _has_chinese(self, text):
        for ch in str(text):
            if ch in CH_FONT:
                return True
        return False

    def _draw_chinese_char(self, x, y, ch, fg):
        rows = CH_FONT.get(ch)
        if rows is None or self.pixel is None:
            return x + 8
        if self.fill_rect is not None:
            for yy in range(16):
                row = rows[yy]
                xx = 0
                while xx < 16:
                    if not (row & (1 << (15 - xx))):
                        xx += 1
                        continue
                    start = xx
                    while xx < 16 and (row & (1 << (15 - xx))):
                        xx += 1
                    self.fill_rect(x + start, y + yy, xx - start, 1, fg)
            return x + 16
        for yy in range(16):
            row = rows[yy]
            for xx in range(16):
                if row & (1 << (15 - xx)):
                    self.pixel(x + xx, y + yy, fg)
        return x + 16

    def _clear_rect(self, x, y, w, h, color):
        if self.fill_rect is not None:
            self.fill_rect(x, y, w, h, color)
            return
        if self.pixel is None:
            return
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.pixel(xx, yy, color)

    def _resolve_pixel(self):
        for name in ("pixel", "draw_pixel", "draw_point", "point", "set_pixel"):
            fn = getattr(self.lcd, name, None)
            if fn:
                return fn
        return None

    def _resolve_fill_rect(self):
        for name in ("fill_rect", "fill_rectangle", "rect"):
            fn = getattr(self.lcd, name, None)
            if fn:
                return fn
        return None

    def _build_palette(self):
        return {
            "bg": 0x0000,
            "panel": 0x1082,
            "title": 0xE71C,
            "text": 0xC638,
            "muted": 0x7BEF,
            "accent": 0x7D7C,
            "ok": 0x7E8F,
            "warn": 0xEBA0,
        }


def short_name(name):
    names = {
        "temp_high": "温度上限",
        "temp_low": "温度下限",
        "humidity_low": "湿度下限",
        "humidity_high": "湿度上限",
        "light_low": "光照下限",
        "light_high": "光照上限",
        "tilt_delta": "倾斜阈值",
        "shake_delta": "震动阈值",
        "soil_low": "土壤下限",
        "soil_high": "土壤上限",
        "co2_high": "CO2_H",
        "co2_low": "CO2_L",
        "tvoc_high": "VOC_H",
        "tvoc_low": "VOC_L",
    }
    return names.get(name, str(name)[:6])


def alarm_text(alarms):
    if not alarms:
        return "无"
    names = {
        "TEMP_HIGH": "温高",
        "TEMP_LOW": "温低",
        "HUM_HIGH": "湿高",
        "HUM_LOW": "湿低",
        "LIGHT_HIGH": "光强",
        "LIGHT_LOW": "光暗",
        "MOTION": "倾斜",
        "SHAKE": "震动",
        "SOIL_DRY": "土干",
        "SOIL_WET": "土湿",
        "CO2_HIGH": "CO2H",
        "CO2_LOW": "CO2L",
        "TVOC_HIGH": "VOC",
        "TVOC_LOW": "VOCL",
    }
    text = ",".join([names.get(item, item) for item in alarms])
    if len(text) > 13:
        return text[:12] + "+"
    return text

"""The settings shown on the convert page, one panel per kind of file. Each panel fills an Options."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QLineEdit, QSlider, QSpinBox, QVBoxLayout, QWidget)

from ..core import convert, images
from ..core.convert import Options
from ..i18n import t
from . import icons, theme
from .widgets import FlowLayout, Segmented, Toggle, field, hbox, icon_button, label, link_button


class _NoWheel(QObject):
    """Scrolling the page must not change the control that happens to be under the mouse."""

    def eventFilter(self, _, e):
        if e.type() == QEvent.Type.Wheel:
            e.ignore()
            return True
        return False


def _guard(w: QWidget) -> QWidget:
    w.installEventFilter(_NoWheel(w))
    w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    return w


def _combo(items, width: int = 130) -> QComboBox:
    """items: (data, text) pairs, or plain strings used for both."""
    c = QComboBox()
    for it in items:
        data, text = it if isinstance(it, tuple) else (it, it)
        c.addItem(text, data)
    c.setMinimumWidth(width)
    return _guard(c)


def _spin(lo, hi, value, suffix: str = "", step=1, width: int = 92, zero: str = ""):
    """zero: text shown instead of the lowest value, e.g. 'Off'."""
    s = QDoubleSpinBox() if isinstance(step, float) else QSpinBox()
    if isinstance(step, float):
        s.setDecimals(1)
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setSpecialValueText(zero)
    s.setFixedWidth(width)
    s.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return _guard(s)


class Slider(QWidget):
    """Slider with its value beside it; double-clicking the value puts the default back."""

    def __init__(self, lo: int, hi: int, value: int, suffix: str = "", width: int = 130, signed: bool = False):
        super().__init__()
        self.default, self.suffix, self.signed = value, suffix, signed
        self.slider = _guard(QSlider(Qt.Orientation.Horizontal))
        self.slider.setRange(lo, hi)
        self.slider.setFixedWidth(width)
        self.number = label("", "Muted")
        self.number.setFixedWidth(52)
        self.number.mouseDoubleClickEvent = lambda _: self.slider.setValue(self.default)
        self.slider.valueChanged.connect(self._show)
        self.slider.setValue(value)
        self._show(value)
        self.setLayout(hbox(self.slider, self.number, spacing=10))
        self.setMinimumHeight(34)

    def _show(self, v: int):
        self.number.setText(f"{'+' if self.signed and v > 0 else ''}{v}{self.suffix}")

    def value(self) -> int:
        return self.slider.value()


def _choose(combo: QComboBox, data):
    i = combo.findData(data)
    if i >= 0:
        combo.setCurrentIndex(i)


class Flow(QWidget):
    """Controls in a row that wraps when there's no room. Hidden ones leave no gap."""

    def __init__(self, *widgets: QWidget, gap: int = 14):
        super().__init__()
        lay = FlowLayout(self, gap, 14)
        for w in widgets:
            lay.addWidget(w)


class Panel(QWidget):
    """Main settings, then the rest behind 'Advanced settings'."""

    def __init__(self):
        super().__init__()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(16)
        self.more = QWidget()
        self.more_lay = QVBoxLayout(self.more)
        self.more_lay.setContentsMargins(0, 0, 0, 0)
        self.more_lay.setSpacing(16)
        self.more.hide()
        self.more_btn = link_button(t("Gelişmiş ayarlar"), self._toggle)

    def finish(self):
        """Call after the main controls are in place."""
        self.lay.addLayout(hbox(self.more_btn, None))
        self.lay.addWidget(self.more)

    def _toggle(self):
        show = self.more.isHidden()
        self.more.setVisible(show)
        self.more_btn.setText(t("Gelişmiş ayarları gizle") if show else t("Gelişmiş ayarlar"))

    def set_advanced(self, available: bool):
        self.more_btn.setVisible(available)
        if not available and not self.more.isHidden():
            self._toggle()


def _aspects(circle: bool):
    return ([("", t("Orijinal")), ("1:1", "1:1")] + ([("circle", t("Daire"))] if circle else [])
            + [(r, r) for r in images.RATIOS if r not in ("1:1", "circle")])


class _Picture:
    """Rotation, colour and watermark controls, the same for videos and images."""

    def __init__(self, circle: bool):
        self.aspect = _combo(_aspects(circle), 110)
        self.rotate = _combo([(0, t("Yok")), (90, "90°"), (180, "180°"), (270, "270°")], 90)
        self.flip = _combo([("", t("Yok")), ("h", t("Yatay")), ("v", t("Dikey")), ("hv", t("İkisi"))], 100)
        self.brightness = Slider(-100, 100, 0, signed=True)
        self.contrast = Slider(-100, 100, 0, signed=True)
        self.saturation = Slider(-100, 100, 0, signed=True)
        self.text = QLineEdit()
        self.text.setPlaceholderText(t("Yazı (boşsa eklenmez)"))
        self.text.setFixedWidth(220)
        self.pos = _combo([("br", t("Sağ alt")), ("bl", t("Sol alt")), ("tr", t("Sağ üst")), ("tl", t("Sol üst")),
                           ("cc", t("Orta"))], 110)
        self.opacity = Slider(10, 100, 70, "%")
        self.gray = Toggle(t("Siyah beyaz"))
        self.sharpen = Toggle(t("Keskinleştir"))
        self.turn = [field(t("Döndür"), self.rotate), field(t("Aynala"), self.flip)]
        self.colors = Flow(field(t("Parlaklık"), self.brightness), field(t("Kontrast"), self.contrast),
                           field(t("Canlılık"), self.saturation))
        self.mark = Flow(field(t("Filigran"), self.text), field(t("Konum"), self.pos),
                         field(t("Opaklık"), self.opacity))

    def fill(self, o: Options):
        o.aspect = self.aspect.currentData()
        o.rotate, o.flip = self.rotate.currentData(), self.flip.currentData()
        o.brightness, o.contrast = self.brightness.value(), self.contrast.value()
        o.saturation = self.saturation.value()
        o.watermark, o.watermark_pos = self.text.text(), self.pos.currentData()
        o.watermark_opacity = self.opacity.value()
        o.grayscale, o.sharpen = self.gray.isChecked(), self.sharpen.isChecked()


# ---------------------------------------------------------------- audio

AUDIO_NAMES = {"m4a": "m4a (AAC)", "alac": "m4a (ALAC)", "m4r": "m4r (iPhone)"}


class AudioPanel(Panel):
    target = "audio"

    def __init__(self):
        super().__init__()
        self.fmt = _combo([(f, AUDIO_NAMES.get(f, f)) for f in convert.AUDIO_FORMATS], 126)
        self.bitrate = _combo([(b, f"{b} kbps") for b in (320, 256, 192, 160, 128, 96, 64, 48)], 110)
        _choose(self.bitrate, 256)
        self.depth = _combo([(16, "16 bit"), (24, "24 bit"), (32, "32 bit")], 100)
        self.rate = _combo([(0, t("Orijinal"))] + [(r, f"{r / 1000:g} kHz") for r in
                           (96000, 48000, 44100, 32000, 22050, 16000, 8000)], 110)
        self.channels = _combo([(0, t("Orijinal")), (2, "Stereo"), (1, "Mono")], 110)
        self.bitrate_f = field(t("Bit hızı"), self.bitrate)
        self.depth_f = field(t("Bit derinliği"), self.depth)
        self.rate_f = field(t("Örnekleme"), self.rate)
        self.channels_f = field(t("Kanal"), self.channels)
        self.lay.addWidget(Flow(field(t("Biçim"), self.fmt), self.bitrate_f, self.depth_f, self.rate_f, self.channels_f))
        self.finish()

        self.volume = Slider(0, 300, 100, "%")
        self.speed = _spin(0.2, 8.0, 1.0, "×", 0.1, 76)
        self.pitch = _spin(-12, 12, 0, width=76)
        self.bass = Slider(-12, 12, 0, " dB", 100, signed=True)
        self.treble = Slider(-12, 12, 0, " dB", 100, signed=True)
        self.fade_in = _spin(0.0, 30.0, 0.0, " " + t("sn"), 0.5, 84, t("Yok"))
        self.fade_out = _spin(0.0, 30.0, 0.0, " " + t("sn"), 0.5, 84, t("Yok"))
        self.pitch.setToolTip(t("Yarım ses; hız değişmez"))
        self.normalize = Toggle(t("Ses düzeyini eşitle"))
        self.denoise = Toggle(t("Gürültüyü azalt"))
        self.silence = Toggle(t("Baştaki ve sondaki sessizliği at"))
        self.reverse = Toggle(t("Tersten çal"))
        self.strip = Toggle(t("Etiketleri ve kapağı sil"))
        self.more_lay.addWidget(Flow(field(t("Ses düzeyi"), self.volume), field(t("Bas"), self.bass),
                                     field(t("Tiz"), self.treble)))
        self.more_lay.addWidget(Flow(field(t("Hız"), self.speed), field(t("Perde"), self.pitch),
                                     field(t("Yavaşça başla"), self.fade_in), field(t("Yavaşça bitir"), self.fade_out)))
        self.more_lay.addWidget(Flow(self.normalize, self.denoise, self.silence, self.reverse, self.strip, gap=24))
        self.fmt.currentIndexChanged.connect(self._sync)
        self._sync()

    def _sync(self, *_):
        fmt = self.fmt.currentData()
        self.bitrate_f.setVisible(fmt not in convert.NO_BITRATE)
        self.depth_f.setVisible(fmt in convert.PCM_FORMATS)
        self.rate_f.setVisible(fmt != "amr")  # always 8 kHz mono
        self.channels_f.setVisible(fmt != "amr")

    def fill(self, o: Options):
        o.fmt = self.fmt.currentData()
        o.bitrate, o.bit_depth = self.bitrate.currentData(), self.depth.currentData()
        if o.fmt == "flac":
            o.bit_depth = min(o.bit_depth, 24)
        o.sample_rate, o.channels = self.rate.currentData(), self.channels.currentData()
        o.volume, o.speed, o.pitch = self.volume.value(), round(self.speed.value(), 2), self.pitch.value()
        o.bass, o.treble = self.bass.value(), self.treble.value()
        o.fade_in, o.fade_out = self.fade_in.value(), self.fade_out.value()
        o.normalize, o.denoise_audio = self.normalize.isChecked(), self.denoise.isChecked()
        o.trim_silence, o.reverse = self.silence.isChecked(), self.reverse.isChecked()
        o.strip_meta = self.strip.isChecked()


# ---------------------------------------------------------------- video

_PRESETS = [  # name, settings
    ("Özel", None),
    ("WhatsApp · 16 MB", dict(quality="target", mb=16, res=720)),
    ("Discord · 10 MB", dict(quality="target", mb=10, res=720)),
    ("E-posta · 20 MB", dict(quality="target", mb=20, res=720)),
    ("Reels / TikTok · 9:16", dict(quality="high", res=1080, aspect="9:16", fit="blur")),
    ("Instagram · 4:5", dict(quality="high", res=1080, aspect="4:5", fit="blur")),
    ("YouTube · 1080p", dict(quality="high", res=1080)),
    ("Küçük dosya · H.265", dict(codec="h265", quality="balanced")),
]


class VideoPanel(Panel):
    def __init__(self, audio: AudioPanel):
        super().__init__()
        self.audio = audio  # shown instead of the video settings when only the sound is wanted
        self.kind = Segmented([t("Video"), t("Ses"), "GIF", t("Kareler")])
        self.preset = _combo([(i, t(name)) for i, (name, _) in enumerate(_PRESETS)], 190)
        self.preset_f = field(t("Hazır ayar"), self.preset)
        self.lay.addLayout(hbox(field(t("Çıktı"), self.kind), self.preset_f, None, spacing=14))

        self.fmt = _combo(list(convert.VIDEO_CODECS), 90)
        self.codec = _combo([], 150)
        self.quality = _combo([("best", t("En iyi")), ("high", t("Yüksek")), ("balanced", t("Dengeli")),
                               ("small", t("Küçük dosya")), ("target", t("Hedef boyut"))], 124)
        self.quality.setCurrentIndex(1)
        self.mb = _spin(1, 100000, 10, " MB", width=100)
        self.res = _combo([(0, t("Orijinal"))] + [(r, f"{r}p") for r in (2160, 1440, 1080, 720, 480, 360, 240)], 110)
        self.res.setToolTip(t("Kaynak daha küçükse büyütülmez."))
        self.fps = _combo([(0, t("Orijinal"))] + [(f, f"{f} fps") for f in (60, 50, 30, 25, 24, 15)], 100)
        self.mb_f = field(t("En fazla"), self.mb)
        self.quality_f, self.res_f = field(t("Kalite"), self.quality), field(t("Çözünürlük"), self.res)
        self.fps_f = field(t("Kare hızı"), self.fps)
        self.main = Flow(field(t("Biçim"), self.fmt), field(t("Kodek"), self.codec), self.quality_f, self.mb_f,
                         self.res_f, self.fps_f)

        self.gif_fmt = _combo([("gif", "gif"), ("webp", "webp"), ("apng", "png (APNG)")], 120)
        self.gif_width = _combo([(0, t("Orijinal"))] + [(w, f"{w} px") for w in (240, 320, 480, 640, 800, 1080)], 110)
        _choose(self.gif_width, 480)
        self.gif_fps = _combo([(f, f"{f} fps") for f in (8, 10, 12, 15, 20, 24, 30)], 100)
        _choose(self.gif_fps, 12)
        self.gif = Flow(field(t("Biçim"), self.gif_fmt), field(t("Genişlik"), self.gif_width),
                        field(t("Kare hızı"), self.gif_fps))

        self.frame_fmt = _combo(convert.FRAME_FORMATS, 90)
        self.every = _combo([(1, t("Her saniye")), (0.5, t("Saniyede 2")), (2, t("2 saniyede bir")),
                             (5, t("5 saniyede bir")), (10, t("10 saniyede bir")), (30, t("30 saniyede bir")),
                             (60, t("Dakikada bir")), (0, t("Her kare"))], 150)
        self.frames = Flow(field(t("Biçim"), self.frame_fmt), field(t("Sıklık"), self.every))
        for w in (self.main, self.gif, self.frames, audio):
            self.lay.addWidget(w)
        self.finish()

        pic = self.pic = _Picture(circle=False)
        self.fit = _combo([("crop", t("Kırp")), ("blur", t("Bulanık kenar")), ("pad", t("Siyah kenar"))], 130)
        self.fit_f = field(t("Sığdırma"), self.fit)
        self.speed = _spin(0.2, 8.0, 1.0, "×", 0.1, 76)
        self.volume = Slider(0, 300, 100, "%")
        self.bitrate = _combo([(b, f"{b} kbps") for b in (320, 256, 192, 128, 96, 64)], 110)
        _choose(self.bitrate, 192)
        self.fade_in = _spin(0.0, 30.0, 0.0, " " + t("sn"), 0.5, 84, t("Yok"))
        self.fade_out = _spin(0.0, 30.0, 0.0, " " + t("sn"), 0.5, 84, t("Yok"))
        self.mute = Toggle(t("Sesi kaldır"))
        self.normalize = Toggle(t("Ses düzeyini eşitle"))
        self.denoise_a = Toggle(t("Seste gürültüyü azalt"))
        self.stabilize = Toggle(t("Sarsıntıyı gider"))
        self.denoise_v = Toggle(t("Görüntüde gürültüyü azalt"))
        self.deinterlace = Toggle(t("Tarama çizgilerini gider"))
        self.strip = Toggle(t("Meta verileri sil"))
        self.speed_f = field(t("Hız"), self.speed)
        self.volume_f, self.bitrate_f = field(t("Ses düzeyi"), self.volume), field(t("Ses kalitesi"), self.bitrate)
        self.fades = [field(t("Yavaşça başla"), self.fade_in), field(t("Yavaşça bitir"), self.fade_out)]
        self.more_lay.addWidget(Flow(field(t("En boy oranı"), pic.aspect), self.fit_f, *pic.turn, self.speed_f))
        self.more_lay.addWidget(Flow(self.volume_f, self.bitrate_f, *self.fades))
        self.more_lay.addWidget(pic.colors)
        self.more_lay.addWidget(pic.mark)
        self.more_lay.addWidget(Flow(self.stabilize, self.denoise_v, pic.sharpen, pic.gray, self.deinterlace, self.mute,
                                     self.normalize, self.denoise_a, self.strip, gap=24))

        self.fmt.currentIndexChanged.connect(self._on_fmt)
        self.codec.currentIndexChanged.connect(self._sync)
        self.quality.currentIndexChanged.connect(self._sync)
        pic.aspect.currentIndexChanged.connect(self._sync)
        self.kind.changed.connect(self._sync)
        self.preset.activated.connect(self._on_preset)
        self._on_fmt()

    @property
    def target(self) -> str:
        return ("video", "audio", "anim", "frames")[self.kind.index()]

    def _on_fmt(self, *_):
        fmt = self.fmt.currentData()
        self.codec.blockSignals(True)
        self.codec.clear()
        for c in convert.VIDEO_CODECS[fmt]:
            self.codec.addItem(t(convert.CODEC_NAMES[c]), c)
        self.codec.blockSignals(False)
        self._sync()

    def _on_preset(self, index: int):
        p = _PRESETS[index][1]
        if not p:
            return
        _choose(self.fmt, "mp4")
        _choose(self.codec, p.get("codec", "h264"))
        _choose(self.quality, p["quality"])
        self.mb.setValue(p.get("mb", self.mb.value()))
        _choose(self.res, p.get("res", 0))
        _choose(self.pic.aspect, p.get("aspect", ""))
        _choose(self.fit, p.get("fit", "crop"))

    def _sync(self, *_):
        target, codec = self.target, self.codec.currentData()
        video, copy = target == "video", codec == "copy"
        self.preset_f.setVisible(video)
        self.main.setVisible(video)
        self.gif.setVisible(target == "anim")
        self.frames.setVisible(target == "frames")
        self.audio.setVisible(target == "audio")
        for w in (self.quality_f, self.res_f, self.fps_f):
            w.setVisible(not copy)
        self.mb_f.setVisible(not copy and self.quality.currentData() == "target" and codec != "prores")
        self.codec.setEnabled(self.codec.count() > 1)
        self.fit_f.setVisible(bool(self.pic.aspect.currentData()))
        self.set_advanced(target != "audio" and not (video and copy))
        for w in (self.volume_f, self.bitrate_f, self.mute, self.normalize, self.denoise_a, self.strip):
            w.setVisible(video)
        for w in (self.speed_f, *self.fades):
            w.setVisible(target in ("video", "anim"))

    def fill(self, o: Options):
        target = self.target
        if target == "audio":
            return self.audio.fill(o)
        self.pic.fill(o)
        o.fit = self.fit.currentData()
        o.stabilize, o.deinterlace = self.stabilize.isChecked(), self.deinterlace.isChecked()
        o.denoise_video = self.denoise_v.isChecked()
        if target == "frames":
            o.fmt, o.every = self.frame_fmt.currentData(), self.every.currentData()
            return
        o.speed = round(self.speed.value(), 2)
        o.fade_in, o.fade_out = self.fade_in.value(), self.fade_out.value()
        if target == "anim":
            o.fmt, o.anim_width, o.fps = self.gif_fmt.currentData(), self.gif_width.currentData(), self.gif_fps.currentData()
            return
        o.fmt, o.codec, o.vquality = self.fmt.currentData(), self.codec.currentData(), self.quality.currentData()
        o.target_mb, o.resolution, o.fps = self.mb.value(), self.res.currentData(), self.fps.currentData()
        o.volume, o.bitrate, o.mute = self.volume.value(), self.bitrate.currentData(), self.mute.isChecked()
        o.normalize, o.denoise_audio = self.normalize.isChecked(), self.denoise_a.isChecked()
        o.strip_meta = self.strip.isChecked()


# ---------------------------------------------------------------- images

class ImagePanel(Panel):
    target = "image"

    def __init__(self):
        super().__init__()
        self.count = 0
        names = {"mp4": "mp4 (video)", "jp2": "jp2 (JPEG 2000)", "icns": "icns (Mac)", "png": "png"}
        self.fmt = _combo([(f, names.get(f, f)) for f in images.FORMATS], 130)
        self.quality = Slider(10, 100, 90)
        self.size = _combo([("", t("Orijinal")), *((("percent", p), f"%{p}" if t("sn") == "sn" else f"{p}%")
                            for p in (75, 50, 25, 200)),
                            *((("long", n), t("En fazla {n} px", n=n)) for n in (3840, 2560, 1920, 1280, 1024, 512, 256)),
                            (("exact", 0), t("Özel"))], 150)
        self.w = _spin(0, 20000, 0, " px", zero=t("Otomatik"))
        self.h = _spin(0, 20000, 0, " px", zero=t("Otomatik"))
        self.lock = icon_button("lock", t("Oranı koru (kapalıyken tam bu boyuta kırpılır)"))
        self.lock.setCheckable(True)
        self.lock.setChecked(True)
        self.lock.toggled.connect(self._on_lock)
        exact = QWidget()
        exact.setLayout(hbox(self.w, label("×", "Caption"), self.h, self.lock, spacing=6))
        self.max_kb = _spin(0, 100000, 0, " KB", 50, 100, t("Sınırsız"))
        self.seconds = _spin(0.1, 60.0, 3.0, " " + t("sn"), 0.5, 84)
        self.background = _combo([("white", t("Beyaz")), ("black", t("Siyah"))], 100)
        self.quality_f, self.max_f = field(t("Kalite"), self.quality), field(t("Dosya boyutu sınırı"), self.max_kb)
        self.exact_f, self.seconds_f = field(t("Özel boyut"), exact), field(t("Resim başına"), self.seconds)
        self.lossless = Toggle(t("Kayıpsız"))
        self.merge = Toggle(t("Hepsini tek dosyada birleştir"))
        self.lay.addWidget(Flow(field(t("Biçim"), self.fmt), field(t("Boyut"), self.size), self.exact_f, self.quality_f,
                                self.max_f, self.seconds_f))
        self.toggles = Flow(self.lossless, self.merge, gap=24)
        self.lay.addWidget(self.toggles)
        self.finish()

        pic = self.pic = _Picture(circle=True)
        self.blur = _spin(0, 100, 0, " px", width=84, zero=t("Yok"))
        self.enhance = Toggle(t("Otomatik iyileştir"))
        self.strip = Toggle(t("Meta verileri sil (konum, cihaz)"))
        self.more_lay.addWidget(Flow(field(t("Kırpma oranı"), pic.aspect), *pic.turn, field(t("Bulanıklık"), self.blur),
                                     field(t("Saydam alan rengi"), self.background)))
        self.more_lay.addWidget(pic.colors)
        self.more_lay.addWidget(pic.mark)
        self.more_lay.addWidget(Flow(self.enhance, pic.sharpen, pic.gray, self.strip, gap=24))
        for signal in (self.fmt.currentIndexChanged, self.size.currentIndexChanged, self.lossless.toggled,
                       self.merge.toggled):
            signal.connect(self._sync)
        self._sync()

    def set_count(self, n: int):
        self.count = n
        self._sync()

    @property
    def merging(self) -> bool:
        return self.count > 1 and self.merge.isChecked() and self.fmt.currentData() in images.MERGE

    def _on_lock(self, on: bool):
        self.lock.setIcon(icons.icon("lock" if on else "unlock", theme.TEXT_2))

    def _sync(self, *_):
        fmt = self.fmt.currentData()
        lossless = fmt == "webp" and self.lossless.isChecked()
        self.lossless.setVisible(fmt == "webp")
        self.merge.setVisible(self.count > 1 and fmt in images.MERGE)
        self.toggles.setVisible(fmt == "webp" or not self.merge.isHidden())
        self.quality_f.setVisible(fmt in images.LOSSY and not lossless)
        self.max_f.setVisible(fmt in images.SIZE_LIMIT and not lossless and not self.merging)
        self.seconds_f.setVisible(fmt == "mp4" or (self.merging and fmt in ("gif", "webp")))
        self.exact_f.setVisible((self.size.currentData() or ("",))[0] == "exact")

    def fill(self, o: Options):
        self.pic.fill(o)
        o.fmt, o.quality = self.fmt.currentData(), self.quality.value()
        o.lossless = o.fmt == "webp" and self.lossless.isChecked()
        o.max_kb = 0 if o.lossless or self.merging else self.max_kb.value()
        o.size_mode, o.size_value = self.size.currentData() or ("", 0)
        o.width, o.height, o.keep_ratio = self.w.value(), self.h.value(), self.lock.isChecked()
        o.seconds, o.background, o.blur = self.seconds.value(), self.background.currentData(), self.blur.value()
        o.auto_enhance, o.strip_meta = self.enhance.isChecked(), self.strip.isChecked()

"""DARK INFECTION 2.0 - arquivo único para Pydroid 3 (controles de toque).
No PC também funciona com teclado (WASD, E, F, Q, Shift, ESPAÇO (poder), TAB, M, ESC)."""
import json
import math
import os
import random
import wave
from array import array
from collections import deque
from functools import lru_cache
from operator import add

os.environ.setdefault("SDL_IOS_ORIENTATIONS", "LandscapeLeft LandscapeRight")
import pygame

# ==================== CONFIG ====================
WIDTH, HEIGHT, FPS = 960, 540, 40
ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_ROOT" in os.environ
TILE = 48

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# no APK, os saves ficam fora da pasta do app, que é apagada a cada atualização
DATA_DIR = os.environ.get("ANDROID_PRIVATE") or BASE_DIR
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

BLACK = (0, 0, 0)
INK = (10, 8, 11)
BLOOD = (122, 14, 22)
RED = (176, 30, 38)
GRAY = (128, 124, 130)
DARK_GRAY = (44, 42, 48)
BONE = (214, 207, 196)
AMBER = (196, 148, 84)

# velocidade, dano e sentidos da criatura por dificuldade
DIFFICULTIES = {
    "Fácil":    {"speed": 0.86, "damage": 20, "sight": 0.80},
    "Normal":   {"speed": 1.00, "damage": 30, "sight": 1.00},
    "Pesadelo": {"speed": 1.10, "damage": 45, "sight": 1.20},
}


class Settings:
    DEFAULTS = {"music": 0.6, "sfx": 0.8, "brightness": 1.0,
                "difficulty": "Normal", "shake": True, "fullscreen": False}

    def __init__(self):
        self.__dict__.update(self.DEFAULTS)
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as fh:
                for key, value in json.load(fh).items():
                    if key in self.DEFAULTS and type(value) in (type(self.DEFAULTS[key]), int):
                        setattr(self, key, value)
        except (OSError, ValueError, AttributeError):
            pass
        if self.difficulty not in DIFFICULTIES:
            self.difficulty = "Normal"

    def save(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as fh:
                json.dump({k: getattr(self, k) for k in self.DEFAULTS}, fh, indent=2)
        except OSError:
            pass  # pasta somente leitura: o jogo continua sem salvar

# ==================== TRILHA SONORA E EFEITOS ====================
# Tudo é composto e sintetizado aqui. Na primeira execução os sons são gravados
# na pasta "sons_dark_infection"; nas próximas, o jogo abre mais rápido.
# Para usar músicas suas, coloque nela um .ogg com o mesmo nome (ex.: explore.ogg).
RATE = 22050
CACHE_DIR = os.path.join(DATA_DIR, "sons_dark_infection")
BUNDLED_DIR = os.path.join(BASE_DIR, "sons_dark_infection")  # sons que vêm no APK
NOTE_CACHE = {}


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def tone(kind, midi, dur):
    """Gera (uma única vez) uma nota de um instrumento."""
    key = (kind, midi, dur)
    if key in NOTE_CACHE:
        return NOTE_CACHE[key]
    n, f, sin, exp = int(dur * RATE), hz(midi), math.sin, math.exp
    w = 2 * math.pi * f / RATE
    rng = random.Random(midi)
    if kind == "piano":
        out = [(sin(w * i) + 0.4 * sin(2 * w * i) + 0.15 * sin(3 * w * i))
               * exp(-3.0 * i / RATE) * min(1.0, i / 90) * min(1.0, (n - i) / 400) for i in range(n)]
    elif kind == "bell":
        out = [(sin(w * i) + 0.5 * sin(2.76 * w * i) * exp(-4 * i / RATE))
               * exp(-2.2 * i / RATE) * min(1.0, i / 40) * min(1.0, (n - i) / 400) for i in range(n)]
    elif kind in ("pad", "choir"):
        attack = RATE * 0.5
        vib = 0.9 if kind == "choir" else 0.0
        out = []
        for i in range(n):
            p = w * i + vib * sin(2 * math.pi * 5 * i / RATE)
            v = sin(p) + 0.7 * sin(p * 1.004) + 0.25 * sin(2 * p)
            if vib:
                v += 0.3 * sin(3 * p)
            out.append(v * 0.5 * min(1.0, i / attack, (n - i) / attack))
    elif kind == "bass":
        out = [(sin(w * i) + 0.5 * sin(2 * w * i) + 0.25 * sin(3 * w * i))
               * exp(-5 * i / RATE) * min(1.0, i / 60) for i in range(n)]
    elif kind == "kick":
        out = [sin(2 * math.pi * (45 * i / RATE + 3 * (1 - exp(-30 * i / RATE))))
               * exp(-12 * i / RATE) for i in range(n)]
    else:  # "snare" e "hat": ruído
        decay = 18 if kind == "snare" else 60
        out = [rng.uniform(-1, 1) * exp(-decay * i / RATE) for i in range(n)]
    NOTE_CACHE[key] = out = array("f", out)
    return out


def compose(seconds, events):
    """Mistura notas (instante, instrumento, nota, duração, volume) em um loop."""
    size = int(seconds * RATE)
    buf = array("f", bytes(size * 4))
    for start, kind, midi, dur, vol in events:
        note = array("f", [v * vol for v in tone(kind, midi, dur)])
        pos = int(start * RATE) % size
        while note:  # o que passa do fim volta para o começo (loop sem corte)
            chunk, note = note[:size - pos], note[size - pos:]
            buf[pos:pos + len(chunk)] = array("f", map(add, buf[pos:pos + len(chunk)], chunk))
            pos = 0
    return buf


def song_menu():
    ev = []
    for bar, (root, third) in enumerate(((45, 48), (41, 45), (38, 41), (40, 44))):
        t = bar * 4
        ev += [(t, "pad", root, 4.5, .16), (t, "pad", third + 12, 4.5, .07),
               (t, "pad", root + 19, 4.5, .06), (t, "bass", root - 12, 2.0, .18)]
    for t, m in ((0, 76), (1, 72), (2, 69), (3, 71), (4, 72), (5.5, 69), (7, 65),
                 (8, 74), (9, 69), (10, 65), (11, 69), (12, 68), (13.5, 71), (15, 64)):
        ev.append((t, "bell", m, 2.0, .13))
    return compose(16, ev)


def song_explore():
    ev = []
    for bar, chord in enumerate(((50, 57, 65), (46, 53, 62), (43, 50, 58), (45, 52, 61))):
        t = bar * 5
        ev += [(t, "pad", chord[0] - 12, 5.5, .17), (t, "pad", chord[1], 5.5, .06)]
        for i, m in enumerate((chord[0], chord[1], chord[2], chord[1] + 12)):
            ev.append((t + 0.5 + i * 0.75, "piano", m + 12, 2.0, .11))
        ev.append((t + 4, "bell", chord[2] + 25, 1.5, .03))
    return compose(20, [(t, k, m, d, v * 1.8) for t, k, m, d, v in ev])


def song_chase():
    ev = []
    for step in range(64):  # colcheias
        t = step * 0.1875
        root = (38, 38, 41, 37)[(step // 16) % 4]
        ev.append((t, "bass", root + (12 if step % 8 in (3, 6) else 0), 0.3, .24))
        ev.append((t, "hat", 60, 0.08, .07 if step % 2 else .12))
        if step % 4 == 0:
            ev.append((t, "kick", 40, 0.3, .5))
        if step % 8 == 4:
            ev.append((t, "snare", 50, 0.2, .22))
        if step % 16 == 0:
            ev += [(t, "choir", root + 36, 1.5, .07), (t, "choir", root + 37, 1.5, .06)]
    return compose(12, ev)


def song_boss():
    ev = []
    for bar, root in enumerate((38, 34, 36, 33)):
        t = bar * 3
        for m, v in ((root + 12, .12), (root + 19, .08), (root + 24, .09), (root + 27, .08)):
            ev.append((t, "choir", m, 3.2, v))
        for beat in (0, 0.75, 1.5, 1.875, 2.25):
            ev += [(t + beat, "kick", 40, 0.3, .45), (t + beat, "bass", root, 0.6, .2)]
        for i, m in enumerate((36, 39, 43, 39, 36, 43, 46, 43)):
            ev.append((t + i * 0.375, "piano", root + m, 0.6, .07))
    return compose(12, ev)


def song_victory():
    ev = [(0, "pad", 48, 8, .2), (0, "pad", 64, 8, .1), (0, "choir", 67, 8, .08)]
    for i, m in enumerate((72, 76, 79, 84, 79, 83, 86, 88)):
        ev.append((i * 0.6, "bell", m, 3.0, .14))
    return compose(9, ev)


SONGS = {"menu": song_menu, "explore": song_explore, "chase": song_chase,
         "boss": song_boss, "victory": song_victory}


def fx(seconds, func):
    rng = random.Random(3)
    return array("f", [func(i / RATE, rng) for i in range(int(seconds * RATE))])


def _sin(f, t):
    return math.sin(2 * math.pi * f * t)


EFFECTS = {
    "step": (0.1, lambda t, r: r.uniform(-.3, .3) * math.exp(-t * 45)),
    "pickup": (0.5, lambda t, r: .3 * _sin(523 if t < .1 else 784, t) * math.exp(-t * 5)),
    "paper": (0.25, lambda t, r: r.uniform(-.25, .25) * math.sin(math.pi * t / .25) ** 2),
    "click": (0.06, lambda t, r: r.uniform(-.4, .4) * math.exp(-t * 120)),
    "hit": (0.4, lambda t, r: (r.uniform(-.6, .6) + _sin(70, t) * .5) * math.exp(-t * 9)),
    "punch": (0.3, lambda t, r: (_sin(110 - 150 * t, t) * .8 + r.uniform(-.4, .4)) * math.exp(-t * 14)),
    "staff": (0.7, lambda t, r: (_sin(196, t) + _sin(587, t) + _sin(784, t)) * .25 * math.exp(-t * 5)),
    "beam": (1.6, lambda t, r: (_sin(440 + 500 * t, t) * .3 + _sin(660 + 500 * t, t) * .2
                                + r.uniform(-.15, .15)) * min(1, t * 9) * max(0, 1 - t / 1.6)),
    "sword": (1.0, lambda t, r: (_sin(1300, t) * .2 + _sin(1960, t) * .15 + r.uniform(-.5, .5)
                                 * math.exp(-t * 12)) * math.exp(-t * 4)),
    "vision": (0.8, lambda t, r: .25 * _sin(300 + 900 * t, t) * math.sin(math.pi * t / .8)),
    "door": (0.8, lambda t, r: (_sin(80 + 25 * _sin(7, t), t) * .5 + r.uniform(-.1, .1)) * max(0, 1 - t / .8)),
    "roar": (1.4, lambda t, r: ((2 * ((90 - 30 * t) * t % 1) - 1) * .4 + r.uniform(-.35, .35))
             * min(1, t * 8) * max(0, 1 - t / 1.4)),
    "heart": (0.5, lambda t, r: _sin(52, t) * math.exp(-t * 20) * .9
              + (_sin(52, t) * math.exp(-(t - .22) * 22) * .6 if t > .22 else 0)),
}


class Audio:
    def __init__(self, settings, progress):
        self.settings, self.sounds, self.music, self.levels = settings, {}, {}, {}
        if not pygame.mixer.get_init():
            return
        pygame.mixer.set_num_channels(16)
        pygame.mixer.set_reserved(len(SONGS))
        names = list(SONGS) + list(EFFECTS)
        for i, name in enumerate(names):
            progress(i / len(names))
            build = SONGS[name] if name in SONGS else (lambda n=name: fx(*EFFECTS[n]))
            self.sounds[name] = self._get(name, build)
        NOTE_CACHE.clear()
        for i, name in enumerate(SONGS):
            self.music[name] = pygame.mixer.Channel(i)
            self.levels[name] = 0.0
            self.music[name].set_volume(0)
            self.music[name].play(self.sounds[name], loops=-1)

    @staticmethod
    def _get(name, build):
        for folder, ext in ((f, e) for f in (CACHE_DIR, BUNDLED_DIR) for e in (".ogg", ".wav")):
            path = os.path.join(folder, name + ext)
            if os.path.isfile(path):
                try:
                    return pygame.mixer.Sound(path)
                except pygame.error:
                    pass
        data = array("h", [int(max(-1.0, min(1.0, v)) * 30000) for v in build()]).tobytes()
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            path = os.path.join(CACHE_DIR, name + ".wav")
            with wave.open(path + ".tmp", "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(RATE)
                out.writeframes(data)
            os.replace(path + ".tmp", path)
        except OSError:
            pass
        return pygame.mixer.Sound(buffer=data)

    def play(self, name, volume=1.0):
        sound = self.sounds.get(name)
        if sound:
            sound.set_volume(max(0.0, min(1.0, volume * self.settings.sfx)))
            sound.play()

    def update(self, dt, track):
        """Transição suave entre as músicas."""
        for name, channel in self.music.items():
            target = 1.0 if name == track else 0.0
            level = self.levels[name]
            level += (target - level) * min(1.0, dt * 1.8)
            if target and level < 0.05:  # recomeça a faixa do início
                channel.play(self.sounds[name], loops=-1)
                level = 0.05
            self.levels[name] = level
            channel.set_volume(max(0.0, min(1.0, level * self.settings.music)))


# ==================== HISTÓRIA (edite os textos aqui) ====================
CHARACTERS = {
    "Alex": {"role": "O Devoto", "power": "TERÇO", "cooldown": 22.0,
             "desc": "O terço dispara um raio azul com uma cruz. São Miguel Arcanjo golpeia a "
                     "criatura e a paralisa por 5 segundos.",
             "shirt": (60, 90, 170), "hair": (40, 26, 18)},
    "Davi": {"role": "O Vidente", "power": "ÓCULOS", "cooldown": 14.0,
             "desc": "Os óculos enxergam através das paredes e revelam a criatura, as chaves e "
                     "os objetos do rito.",
             "shirt": (70, 120, 90), "hair": (24, 18, 16)},
    "Yuri": {"role": "O Lutador", "power": "SOCO", "cooldown": 4.0,
             "desc": "Mestre em artes marciais. Um soco tira 30 de vida da criatura. Alcance "
                     "curto, recarga rápida e mais fôlego.",
             "shirt": (150, 56, 40), "hair": (20, 14, 12)},
    "Brenno": {"role": "O Guardião", "power": "BASTÃO", "cooldown": 6.0,
               "desc": "O bastão abençoado tira 30 de vida da criatura, com alcance maior que "
                       "o de um soco.",
               "shirt": (120, 92, 50), "hair": (90, 58, 30)},
}

INTRO = [
    "Alex, Davi, Yuri, Brenno e Vinícius. Amigos desde crianças. Todo dezembro, uma viagem.",
    "Este ano, Vinícius escolheu a Serra do Silêncio. Disse que sonhava com ela há meses.",
    "No fundo de uma mina havia uma pedra que batia como um coração. Ela começou a rachar.",
    "Vinícius empurrou os outros para fora e segurou a fenda sozinho. A mina se fechou.",
    "Cinco dias depois ele voltou. A voz era dele. O sorriso, não.",
    "Naquela noite, os quatro acordaram diferentes. Como se algo tivesse escolhido defendê-los.",
    "O que usa o corpo de Vinícius se chama THE DARK GOD. E vocês não vão embora sem o amigo.",
]

# (título, telas de narrativa) mostradas ao começar cada capítulo
CHAPTERS = [
    ("I - A Cabana", ["O guarda da serra sabia de alguma coisa. A cabana dele está trancada.",
                      "A chave ficou na trilha, entre o acampamento e a cabana."]),
    ("II - O Laboratório", [
        "Fitas e mapas: há quarenta anos, cientistas cavaram até a pedra.",
        "Eles a chamaram de Coração Oco. Quatro selos de obsidiana a mantinham fechada.",
        "Os pesquisadores tiraram os selos. O primeiro continua no laboratório."]),
    ("III - A Vila", [
        "O selo pulsa. Você ouve Vinícius: 'Não venham atrás de mim.'",
        "A vila dos mineiros está sem luz. O segundo selo está num cofre elétrico.",
        "Três fusíveis nas casas. Um gerador. É o que resta."]),
    ("IV - A Capela", [
        "Na escuridão da vila, um sino tocou sozinho. A capela abriu as portas.",
        "O padre deixou quatro velas apagadas. Quando arderem, o terceiro selo aparece."]),
    ("V - A Mina", [
        "Vinícius outra vez, mais fraco: 'Eu ainda estou aqui. Ele sente tudo o que eu sinto.'",
        "O último selo está onde tudo começou. Três alavancas erguem a grade da mina."]),
    ("VI - O Círculo", [
        "Quatro selos. O chão da serra inteira treme. A criatura sabe o que você vai fazer.",
        "Acenda os quatro pilares do círculo ao norte. Ele virá com tudo."]),
    ("VII - Vinícius", [
        "Os pilares ardem. A criatura se contorce e, por um instante, mostra o rosto do amigo.",
        "'Agora! Fica no centro e não solta, mesmo que eu peça!'"]),
]

ENDINGS = {
    "Alex": "Alex reza o último mistério. A luz azul envolve Vinícius, que respira como quem acorda.",
    "Davi": "Davi enxerga através da sombra e acha o amigo lá dentro. Ele segura a mão certa.",
    "Yuri": "Yuri abre a guarda pela primeira vez, abraça o amigo e não solta.",
    "Brenno": "Brenno finca o bastão no centro. A fenda se fecha, e Vinícius fica do lado de cá.",
}

FRIEND_LINES = {
    "Alex": ["Eu rezo por ele a cada hora. Procure a chave na trilha a oeste.",
             "O terço esquentou quando você abriu a cabana.",
             "A vila fica a noroeste. Não tenha medo do escuro.",
             "A capela é a nordeste. Acenda as velas com respeito.",
             "A mina... foi lá que a gente deixou ele.", "Falta pouco. Eu creio.", "Vai!"],
    "Davi": ["Meus óculos mostram coisas que não deviam existir. A chave brilha na trilha.",
             "O laboratório é a leste. A chave dele estava na cabana.",
             "Procure um fusível em cada casa.", "São quatro velas, uma em cada canto.",
             "Três alavancas. Duas perto da mina, uma na floresta.",
             "Os pilares estão em volta do círculo.", "Eu ainda vejo ele. Continua!"],
    "Yuri": ["Se ele chegar perto, não entra em pânico. Respira.",
             "Três golpes derrubam aquilo por um tempo.",
             "Cuida do fôlego. Corre só quando precisar.", "Armário também é defesa.",
             "Na mina não tem para onde fugir. Olha o mapa.", "Guarda uma bandagem para o final.",
             "Acaba essa luta!"],
    "Brenno": ["Esse bastão era do meu avô. Ele dizia que um dia ia servir.",
               "A fogueira ele não atravessa. Volta aqui se precisar.",
               "O gerador fica no sul da vila.", "Deixa a lanterna carregada.",
               "O Vini segurou aquela fenda por nós. Agora é nossa vez.",
               "Todo mundo junto, do jeito de sempre.", "Traz ele de volta."],
}

DOCUMENTS = {
    "diario": ("Diário de Vinícius", "Sonhei com a serra outra vez. Uma voz pede que eu vá. Se eu "
               "não for, ela diz que chama o Alex. Ou o Davi. Então sou eu que vou."),
    "guarda": ("Bilhete do guarda", "A chave do laboratório fica comigo. Se a coisa rondar a "
               "cabana, entre num armário. No escuro, lá dentro, ela não te encontra."),
    "relatorio": ("Relatório 17", "O hospedeiro não morre. A entidade usa o corpo como porta. "
                  "Se a porta se fechar com ele acordado, ele pode voltar."),
    "fita": ("Transcrição de fita", "Dra. Helena: retiramos o quarto selo. A pedra bateu uma vez. "
             "Todos os relógios do laboratório pararam."),
    "mineiro": ("Carta de um mineiro", "Meu irmão voltou do turno falando baixo e sorrindo. "
                "A vila inteira foi embora antes do Natal."),
    "crianca": ("Desenho infantil", "Um homem alto, todo preto, com olhos vermelhos. Ao lado, uma "
                "fogueira. Embaixo: ELE NÃO GOSTA DO FOGO."),
    "padre": ("Confissão do padre", "Não é um deus. É a fome de um mundo que já acabou. Cada selo "
              "nas mãos de alguém a deixa mais desesperada."),
    "miguel": ("Oração copiada", "Na margem, o padre escreveu: quando pedi socorro, vi asas e uma "
               "espada. A coisa ficou imóvel e eu pude correr."),
    "voz": ("Marcas na parede", "Riscado com as unhas: ALEX, DAVI, YURI, BRENNO. NÃO DEIXEM ELE "
            "SAIR DA SERRA. NEM QUE SEJA COMIGO DENTRO."),
    "ultima": ("Página final", "Os pilares enfraquecem a sombra. O amigo, no centro, faz o resto. "
               "Só quem lembra o nome dele pode chamá-lo de volta."),
}


# ==================== EFFECTS ====================
def radial_light(radius, color):
    surf = pygame.Surface((radius * 2, radius * 2))
    surf.fill((0, 0, 0))
    for i in range(32, 0, -1):
        k = (1 - (i - 1) / 32) ** 0.9
        pygame.draw.circle(surf, tuple(int(c * k) for c in color), (radius, radius), radius * i // 32)
    return surf


LQ = 4  # o mapa de luz tem 1/4 da largura e da altura da tela


class Lighting:
    CONE, REACH, RAYS = math.radians(68), 330, 22

    def __init__(self):
        size = (WIDTH // LQ, HEIGHT // LQ)
        self.map = pygame.Surface(size).convert()
        self.beam = pygame.Surface(size).convert()
        self.big = pygame.Surface((WIDTH, HEIGHT)).convert()
        self.falloff = radial_light(self.REACH // LQ, (255, 236, 200))
        self.cache = {}
        self.vignette = pygame.Surface(size).convert()
        for y in range(size[1]):
            for x in range(size[0]):
                d = math.hypot((x / size[0] - 0.5) * 2, (y / size[1] - 0.5) * 2)
                v = int(255 * (1 - 0.85 * max(0.0, min(1.0, (d - 0.5) / 0.8))))
                self.vignette.set_at((x, y), (v, v, v))

    def glow(self, radius, color):
        key = (radius, color)
        if key not in self.cache:
            self.cache[key] = radial_light(radius, color)
        return self.cache[key]

    def add(self, x, y, radius, color):
        if -radius < x < WIDTH + radius and -radius < y < HEIGHT + radius:
            r = max(2, radius // LQ)
            self.map.blit(self.glow(r, color), (int(x) // LQ - r, int(y) // LQ - r),
                          special_flags=pygame.BLEND_RGB_ADD)

    def flashlight(self, world, player, cam, strength):
        ox, oy = player.x - cam[0], player.y - cam[1]
        points = [(ox / LQ, oy / LQ)]
        for i in range(self.RAYS + 1):
            a = player.angle - self.CONE / 2 + self.CONE * i / self.RAYS
            dx, dy = math.cos(a), math.sin(a)
            dist = 0
            while dist < self.REACH and not world.solid_at(player.x + dx * dist, player.y + dy * dist):
                dist += 14
            dist = min(self.REACH, dist + 16)
            points.append(((ox + dx * dist) / LQ, (oy + dy * dist) / LQ))
        self.beam.fill((0, 0, 0))
        level = int(255 * strength)
        pygame.draw.polygon(self.beam, (level, level, level), points)
        r = self.REACH // LQ
        area = pygame.Rect(int(ox) // LQ - r, int(oy) // LQ - r, r * 2, r * 2)
        self.beam.blit(self.falloff, area.topleft, special_flags=pygame.BLEND_RGB_MULT)
        self.map.blit(self.beam, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def begin(self, brightness):
        self.map.fill((int(17 * brightness), int(15 * brightness), int(22 * brightness)))

    def apply(self, screen):
        self.map.blit(self.vignette, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        pygame.transform.scale(self.map, (WIDTH, HEIGHT), self.big)
        screen.blit(self.big, (0, 0), special_flags=pygame.BLEND_RGB_MULT)


class Atmosphere:
    def __init__(self):
        self.motes = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT),
                       random.uniform(-12, 12), random.uniform(-18, -4), 2] for _ in range(14)]

    def particles(self, screen, dt):
        for m in self.motes:
            m[0] = (m[0] + m[2] * dt) % WIDTH
            m[1] = (m[1] + m[3] * dt) % HEIGHT
            screen.fill((105, 70, 76), (int(m[0]), int(m[1]), m[4], m[4]))

    def overlay(self, screen, blood=0.0):
        if blood > 0.02:  # moldura vermelha
            size = int(34 * min(1.0, blood))
            for i, color in enumerate(((150, 0, 10), (100, 0, 8), (60, 0, 6))):
                width = max(1, size // 3)
                pygame.draw.rect(screen, color, (i * width, i * width,
                                 WIDTH - 2 * i * width, HEIGHT - 2 * i * width), width)

    @staticmethod
    def glitch(screen, power):
        """Faixas de interferência quando a entidade está perto."""
        for _ in range(int(power * 5)):
            screen.fill((60, 6, 16), (0, random.randrange(HEIGHT - 4), WIDTH, 2))


# ==================== UI ====================
class Fonts:
    def __init__(self):
        serif = "georgia,cambria,timesnewroman,dejavuserif"
        sans = "segoeui,verdana,dejavusans,arial"
        self.title = pygame.font.SysFont(serif, 76, bold=True)
        self.big = pygame.font.SysFont(serif, 40, bold=True)
        self.medium = pygame.font.SysFont(serif, 24)
        self.body = pygame.font.SysFont(sans, 18)
        self.small = pygame.font.SysFont(sans, 14)


TEXT_CACHE, PANEL_CACHE = {}, {}


def text(screen, font, value, color, pos, anchor="topleft", alpha=255):
    key = (id(font), value, color)
    img = TEXT_CACHE.get(key)
    if img is None:
        if len(TEXT_CACHE) > 300:
            TEXT_CACHE.clear()
        img = TEXT_CACHE[key] = font.render(value, True, color).convert_alpha()
    if alpha < 255:
        img = img.copy()
        img.set_alpha(max(0, int(alpha)))
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    screen.blit(img, rect)
    return rect


@lru_cache(maxsize=128)
def wrap(font, value, width):
    lines, line = [], ""
    for word in value.split():
        test = f"{line} {word}".strip()
        if font.size(test)[0] > width and line:
            lines.append(line)
            line = word
        else:
            line = test
    return lines + [line]


def panel(screen, rect, alpha=215, border=BLOOD):
    key = (rect[2], rect[3], alpha)
    surf = PANEL_CACHE.get(key)
    if surf is None:
        surf = PANEL_CACHE[key] = pygame.Surface((rect[2], rect[3])).convert()
        surf.fill(INK)
        surf.set_alpha(alpha)
    screen.blit(surf, (rect[0], rect[1]))
    pygame.draw.rect(screen, border, rect, 1)
    pygame.draw.line(screen, RED, (rect[0], rect[1]), (rect[0] + 38, rect[1]), 3)


class Menu:
    """Lista de opções controlada por mouse ou teclado, com destaque suave."""

    def __init__(self, options, top, spacing=52):
        self.options, self.top, self.spacing = options, top, spacing
        self.index = 0
        self.glow = [0.0] * len(options)

    def rect(self, i):
        return pygame.Rect(WIDTH // 2 - 190, self.top + i * self.spacing, 380, self.spacing - 8)

    def handle(self, event):
        """Devolve (índice, direção): direção 0 = confirmar, -1/1 = ajustar."""
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.index = (self.index - 1) % len(self.options)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.index = (self.index + 1) % len(self.options)
            elif event.key in (pygame.K_LEFT, pygame.K_a):
                return self.index, -1
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                return self.index, 1
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                return self.index, 0
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            for i in range(len(self.options)):
                if self.rect(i).collidepoint(event.pos):
                    self.index = i
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
                        return i, 0
        return None

    def draw(self, screen, fonts, dt, labels=None):
        for i, label in enumerate(labels or self.options):
            target = 1.0 if i == self.index else 0.0
            self.glow[i] += (target - self.glow[i]) * min(1.0, dt * 12)
            g, rect = self.glow[i], self.rect(i)
            bar = pygame.Surface(rect.size, pygame.SRCALPHA)
            bar.fill((120, 12, 22, int(30 + 120 * g)))
            screen.blit(bar, rect.topleft)
            pygame.draw.rect(screen, BLOOD if g > 0.5 else DARK_GRAY, rect, 1)
            pygame.draw.rect(screen, RED, (rect.x, rect.y, int(1 + 5 * g), rect.h))
            color = tuple(int(a + (b - a) * g) for a, b in zip(GRAY, BONE))
            text(screen, fonts.medium, label, color, (rect.centerx + 4 * g, rect.centery), "center")


def bar(screen, fonts, label, value, color, y):
    text(screen, fonts.small, label, GRAY, (26, y - 3))
    pygame.draw.rect(screen, (28, 22, 26), (112, y + 2, 160, 10))
    pygame.draw.rect(screen, color, (112, y + 2, int(1.6 * value), 10))
    pygame.draw.rect(screen, DARK_GRAY, (112, y + 2, 160, 10), 1)


# ==================== MAPA ====================
COLS, ROWS = 80, 60
GROUND, FLOOR, WALL, TREE, LOCKER = range(5)
SOLID = {WALL, TREE, LOCKER}
AREAS = {  # coluna, linha, largura, altura
    "Acampamento": (34, 46, 12, 10),
    "Cabana": (14, 40, 12, 10),
    "Laboratório": (54, 34, 20, 18),
    "Vila": (4, 16, 26, 18),
    "Capela": (54, 8, 17, 16),
    "Mina": (4, 2, 24, 12),
    "Círculo Ritual": (34, 4, 14, 14),
}
GATES = {  # portas que se abrem com o progresso
    "cabana": [(25, 44), (25, 45)],
    "lab": [(54, 42), (54, 43)],
    "cofre": [(24, 28)],
    "capela": [(61, 23), (62, 23)],
    "mina": [(20, 7), (20, 8)],
}


class Item:
    def __init__(self, uid, kind, col, row, chapter=0, key=None):
        self.uid, self.kind, self.key, self.chapter = uid, kind, key, chapter
        self.x, self.y = (col + 0.5) * TILE, (row + 0.5) * TILE
        self.taken = False


class World:
    def __init__(self):
        self.rng = random.Random(21)
        self.grid = [[GROUND] * COLS for _ in range(ROWS)]
        self.explored, self.closed = set(), {p for tiles in GATES.values() for p in tiles}
        self._build()
        self._place_objects()
        self._plant_forest()
        self.floor_surface = self._render()

    def _fill(self, col, row, w, h, value):
        for r in range(row, row + h):
            for c in range(col, col + w):
                self.grid[r][c] = value

    def _room(self, col, row, w, h, doors=()):
        self._fill(col, row, w, h, WALL)
        self._fill(col + 1, row + 1, w - 2, h - 2, FLOOR)
        for c, r in doors:
            self.grid[r][c] = FLOOR

    def _build(self):
        self._fill(0, 0, COLS, 1, TREE)
        self._fill(0, ROWS - 1, COLS, 1, TREE)
        self._fill(0, 0, 1, ROWS, TREE)
        self._fill(COLS - 1, 0, 1, ROWS, TREE)
        # cabana (entrada a leste)
        self._room(*AREAS["Cabana"], GATES["cabana"])
        self._fill(19, 41, 1, 3, WALL)
        self._fill(19, 46, 1, 3, WALL)
        # laboratório: corredor central e seis salas
        self._room(*AREAS["Laboratório"], GATES["lab"])
        for row in (40, 45):
            self._fill(55, row, 18, 1, WALL)
            for col in (58, 59, 64, 65, 70, 71):
                self.grid[row][col] = FLOOR
        for col in (61, 67):
            self._fill(col, 35, 1, 5, WALL)
            self._fill(col, 46, 1, 5, WALL)
        # vila: três casas e o cofre
        self._room(6, 17, 8, 7, [(9, 23), (10, 23)])
        self._room(18, 17, 9, 7, [(22, 23), (23, 23)])
        self._room(6, 26, 9, 7, [(14, 29), (14, 30)])
        self._room(21, 28, 7, 6, GATES["cofre"] if False else [(24, 28)])
        # capela
        self._room(*AREAS["Capela"], GATES["capela"])
        for r in (13, 16, 19):
            self._fill(57, r, 4, 1, WALL)
            self._fill(64, r, 4, 1, WALL)
        # mina: paredes em zigue-zague e câmara com grade
        self._room(4, 2, 24, 12, [(27, 10), (27, 11)])
        self._fill(23, 3, 1, 7, WALL)
        self._fill(20, 3, 1, 10, WALL)
        for c, r in GATES["mina"]:
            self.grid[r][c] = FLOOR
        self._fill(15, 6, 1, 7, WALL)
        self._fill(10, 3, 1, 7, WALL)
        for c, r in [(16, 41), (23, 48), (56, 35), (72, 50), (66, 38), (7, 18), (25, 18), (7, 31),
                     (56, 10), (68, 21), (13, 3), (24, 12)]:
            self.grid[r][c] = LOCKER

    def _place_objects(self):
        px = lambda c, r: ((c + 0.5) * TILE, (r + 0.5) * TILE)
        self.campfire, self.altar = px(40, 51), px(41, 11)
        self.generator = px(17, 31)
        self.candles = [px(56, 10), px(68, 10), px(56, 21), px(67, 21)]
        self.candles[0], self.candles[2] = px(55, 9), px(55, 21)
        self.levers = [px(26, 4), px(31, 7), px(48, 27)]
        self.pillars = [px(37, 8), px(45, 8), px(37, 14), px(45, 14)]
        spec = [  # tipo, coluna, linha, capítulo em que aparece, documento
            ("cabin_key", 29, 46, 0), ("lab_key", 16, 47, 0), ("seal", 70, 36, 1),
            ("fuse", 11, 19, 2), ("fuse", 21, 20, 2), ("fuse", 9, 28, 2),
            ("seal", 24, 31, 2), ("seal", 62, 10, 3), ("seal", 7, 8, 4),
            ("doc", 37, 49, 0, "diario"), ("doc", 17, 42, 0, "guarda"),
            ("doc", 68, 48, 1, "relatorio"), ("doc", 57, 37, 1, "fita"),
            ("doc", 12, 21, 2, "mineiro"), ("doc", 24, 19, 2, "crianca"),
            ("doc", 58, 11, 3, "padre"), ("doc", 66, 18, 3, "miguel"),
            ("doc", 18, 11, 4, "voz"), ("doc", 41, 17, 5, "ultima"),
        ]
        for c, r in [(36, 53), (22, 42), (30, 40), (60, 38), (63, 48), (71, 43), (8, 21),
                     (20, 26), (33, 30), (65, 11), (50, 12), (25, 8), (12, 11), (33, 12), (49, 16)]:
            spec.append(("bandage" if (c + r) % 2 else "battery", c, r, 0))
        self.items = [Item(i, *s) for i, s in enumerate(spec)]

    def _plant_forest(self):
        keep = [(i.x, i.y) for i in self.items] + self.levers + self.candles + self.pillars
        keep = {(int(x // TILE) + dc, int(y // TILE) + dr)
                for x, y in keep for dc in (-1, 0, 1) for dr in (-1, 0, 1)}
        for r in range(2, ROWS - 2):
            for c in range(2, COLS - 2):
                if (self.rng.random() < 0.12 and (c, r) not in keep and not any(
                        a - 2 <= c < a + w + 2 and b - 2 <= r < b + h + 2
                        for a, b, w, h in AREAS.values())):
                    self.grid[r][c] = TREE

    def open_gate(self, name):
        self.closed.difference_update(GATES[name])

    def blocked(self, c, r):
        if not (0 <= c < COLS and 0 <= r < ROWS):
            return True
        return self.grid[r][c] in SOLID or (c, r) in self.closed

    def solid_at(self, x, y):
        return self.blocked(int(x // TILE), int(y // TILE))

    def collides(self, x, y, radius):
        return (self.solid_at(x - radius, y - radius) or self.solid_at(x + radius, y - radius)
                or self.solid_at(x - radius, y + radius) or self.solid_at(x + radius, y + radius))

    def line_of_sight(self, ax, ay, bx, by):
        steps = int(math.hypot(bx - ax, by - ay) / 16) + 1
        return not any(self.solid_at(ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps)
                       for i in range(1, steps))

    def area_at(self, x, y):
        c, r = x / TILE, y / TILE
        for name, (a, b, w, h) in AREAS.items():
            if a <= c < a + w and b <= r < b + h:
                return name
        return "Floresta"

    def in_camp(self, x, y):
        return math.hypot(x - self.campfire[0], y - self.campfire[1]) < 185

    def flood(self, start, goal=None, avoid_camp=False, limit=10 ** 6):
        """Busca em largura; devolve o dicionário de pais (blocos alcançados)."""
        s = (int(start[0] // TILE), int(start[1] // TILE))
        parent, queue = {s: None}, deque([s])
        while queue and len(parent) < limit:
            cur = queue.popleft()
            if cur == goal:
                break
            for nxt in ((cur[0] + 1, cur[1]), (cur[0] - 1, cur[1]),
                        (cur[0], cur[1] + 1), (cur[0], cur[1] - 1)):
                if nxt not in parent and not self.blocked(*nxt) and not (
                        avoid_camp and self.in_camp((nxt[0] + .5) * TILE, (nxt[1] + .5) * TILE)):
                    parent[nxt] = cur
                    queue.append(nxt)
        return parent

    def find_path(self, start, goal, avoid_camp=False):
        g = (int(goal[0] // TILE), int(goal[1] // TILE))
        parent = self.flood(start, g, avoid_camp)
        if g not in parent:
            return []
        path = []
        while parent[g] is not None:
            path.append(((g[0] + .5) * TILE, (g[1] + .5) * TILE))
            g = parent[g]
        return path[::-1]

    def random_open_point(self, around, min_dist, max_dist):
        cells = [((c + .5) * TILE, (r + .5) * TILE) for c, r in self.flood(around, limit=1100)]
        good = [p for p in cells if min_dist < math.dist(p, around) < max_dist
                and math.dist(p, self.campfire) > 340]
        return self.rng.choice(good) if good else (41.5 * TILE, 25.5 * TILE)

    def reveal(self, x, y):
        c, r = int(x // TILE), int(y // TILE)
        for dr in range(-4, 5):
            for dc in range(-5, 6):
                self.explored.add((c + dc, r + dr))

    def _render(self):
        surf = pygame.Surface((COLS * TILE, ROWS * TILE))
        rng = random.Random(4)
        for r in range(ROWS):
            for c in range(COLS):
                t, x, y = self.grid[r][c], c * TILE, r * TILE
                v = rng.randrange(-6, 7)
                if t in (GROUND, TREE):
                    surf.fill((52 + v, 50 + v, 46 + v), (x, y, TILE, TILE))
                    for _ in range(4):
                        a, b = x + rng.randrange(TILE), y + rng.randrange(TILE)
                        pygame.draw.line(surf, (70, 68, 56), (a, b), (a + 2, b - 5))
                elif t == WALL:
                    surf.fill((104, 100, 106), (x, y, TILE, TILE))
                    surf.fill((58, 54, 62), (x, y + TILE - 14, TILE, 14))
                    pygame.draw.rect(surf, (30, 28, 34), (x, y, TILE, TILE), 2)
                else:
                    surf.fill((74 + v, 62 + v, 58 + v), (x, y, TILE, TILE))
                    pygame.draw.rect(surf, (48, 40, 38), (x, y, TILE, TILE), 1)
                    if rng.random() < 0.06:
                        for _ in range(7):
                            pygame.draw.circle(surf, (70, 12, 16),
                                               (x + rng.randrange(8, 40), y + rng.randrange(8, 40)),
                                               rng.randrange(2, 8))
                    if t == LOCKER:
                        pygame.draw.rect(surf, (78, 92, 96), (x + 8, y + 3, 32, 42))
                        pygame.draw.line(surf, (20, 24, 26), (x + 24, y + 3), (x + 24, y + 45), 2)
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == TREE:
                    cx, cy = c * TILE + 24, r * TILE + 24
                    pygame.draw.circle(surf, (24, 22, 20), (cx + 4, cy + 6), 23)
                    for i in range(6):
                        a = i * 1.05 + rng.random()
                        pygame.draw.line(surf, (70, 58, 48), (cx, cy),
                                         (cx + math.cos(a) * 27, cy + math.sin(a) * 27), 3)
                    pygame.draw.circle(surf, (40, 34, 30), (cx, cy), 10)
        ax, ay = self.altar
        for radius in (190, 120, 62):
            pygame.draw.circle(surf, (150, 26, 34), (int(ax), int(ay)), radius, 3)
        return surf.convert()

    @staticmethod
    def flame(screen, x, y, time, size=1.0):
        for i, color in enumerate(((200, 60, 20), (240, 130, 30), (255, 220, 120))):
            h = (26 - i * 7) * size + math.sin(time * 11 + i * 2 + x) * 3
            w = (12 - i * 3) * size
            pygame.draw.polygon(screen, color, [(x - w, y + 4), (x, y - h), (x + w, y + 4)])

    def draw(self, screen, cam, time, game):
        screen.blit(self.floor_surface, (-cam[0], -cam[1]))
        for c, r in self.closed:
            rect = (c * TILE - cam[0], r * TILE - cam[1], TILE, TILE)
            pygame.draw.rect(screen, (112, 68, 40), rect)
            for i in range(3):
                pygame.draw.line(screen, (34, 20, 10), (rect[0] + 8 + i * 16, rect[1]),
                                 (rect[0] + 8 + i * 16, rect[1] + TILE), 3)
        self.flame(screen, self.campfire[0] - cam[0], self.campfire[1] - cam[1], time)
        gx, gy = self.generator[0] - cam[0], self.generator[1] - cam[1]
        pygame.draw.rect(screen, (80, 90, 70), (gx - 20, gy - 14, 40, 30))
        pygame.draw.circle(screen, (90, 220, 90) if "power" in game.flags else (200, 40, 40),
                           (int(gx + 12), int(gy - 6)), 4)
        for i, (x, y) in enumerate(self.candles):
            x, y = x - cam[0], y - cam[1]
            pygame.draw.rect(screen, (220, 210, 190), (x - 4, y - 4, 8, 18))
            if f"candle{i}" in game.flags:
                self.flame(screen, x, y - 8, time, .5)
        for i, (x, y) in enumerate(self.levers):
            x, y = x - cam[0], y - cam[1]
            side = 12 if f"lever{i}" in game.flags else -12
            pygame.draw.rect(screen, (90, 86, 94), (x - 10, y, 20, 10))
            pygame.draw.line(screen, (200, 170, 110), (x, y + 4), (x + side, y - 16), 5)
        for i, (x, y) in enumerate(self.pillars):
            x, y = x - cam[0], y - cam[1]
            pygame.draw.rect(screen, (90, 80, 92), (x - 11, y - 8, 22, 26))
            if f"pillar{i}" in game.flags:
                self.flame(screen, x, y - 14, time)
        for item in self.items:
            if game.visible(item):
                x, y = item.x - cam[0], item.y - cam[1]
                if -30 < x < WIDTH + 30 and -30 < y < HEIGHT + 30:
                    self.draw_item(screen, item.kind, x, y + math.sin(time * 3 + item.uid) * 3)

    @staticmethod
    def draw_item(screen, kind, x, y):
        line, rect, circle = pygame.draw.line, pygame.draw.rect, pygame.draw.circle
        if kind == "doc":
            rect(screen, (214, 207, 180), (x - 8, y - 11, 16, 22))
            for i in range(4):
                line(screen, (90, 80, 70), (x - 5, y - 6 + i * 4), (x + 5, y - 6 + i * 4))
        elif kind == "seal":
            pts = [(x, y - 14), (x + 11, y), (x, y + 14), (x - 11, y)]
            pygame.draw.polygon(screen, (40, 10, 50), pts)
            pygame.draw.polygon(screen, (230, 70, 90), pts, 2)
        elif kind.endswith("key"):
            color = (220, 180, 80) if kind == "cabin_key" else (150, 200, 230)
            circle(screen, color, (int(x - 6), int(y)), 7, 3)
            line(screen, color, (x, y), (x + 14, y), 3)
            line(screen, color, (x + 11, y), (x + 11, y + 6), 3)
        elif kind == "fuse":
            rect(screen, (190, 190, 200), (x - 11, y - 5, 22, 10))
            rect(screen, (230, 160, 40), (x - 5, y - 5, 10, 10))
        elif kind == "battery":
            rect(screen, (90, 170, 90), (x - 6, y - 9, 12, 19))
            rect(screen, (200, 200, 200), (x - 3, y - 13, 6, 4))
        else:
            rect(screen, (220, 215, 210), (x - 10, y - 8, 20, 16))
            rect(screen, (170, 20, 30), (x - 2, y - 6, 4, 12))
            rect(screen, (170, 20, 30), (x - 6, y - 2, 12, 4))


# ==================== PERSONAGENS ====================
def move_with_collision(world, ent, dx, dy):
    if dx and not world.collides(ent.x + dx, ent.y, ent.radius):
        ent.x += dx
    if dy and not world.collides(ent.x, ent.y + dy, ent.radius):
        ent.y += dy


def draw_person(screen, x, y, angle, name, swing=0):
    look = CHARACTERS[name]
    fx_, fy = math.cos(angle), math.sin(angle)
    sx, sy = -fy, fx_
    skin = (190, 150, 120)
    circle = pygame.draw.circle
    pygame.draw.ellipse(screen, (12, 10, 12), (x - 16, y - 4, 32, 20))
    for side in (-1, 1):
        s = swing * side
        circle(screen, (32, 30, 36), (int(x + sx * 6 * side + fx_ * s), int(y + sy * 6 * side + fy * s)), 5)
        circle(screen, skin, (int(x + sx * 13 * side - fx_ * s), int(y + sy * 13 * side - fy * s)), 4)
    circle(screen, look["shirt"], (int(x), int(y)), 12)
    circle(screen, skin, (int(x + fx_ * 3), int(y + fy * 3)), 8)
    circle(screen, look["hair"], (int(x - fx_), int(y - fy)), 7)
    if name == "Davi":  # óculos
        for side in (-1, 1):
            circle(screen, (150, 230, 255), (int(x + fx_ * 9 + sx * 4 * side),
                                             int(y + fy * 9 + sy * 4 * side)), 3, 1)
    elif name == "Brenno":  # bastão
        pygame.draw.line(screen, (170, 120, 60), (x + sx * 14 - fx_ * 14, y + sy * 14 - fy * 14),
                         (x + sx * 14 + fx_ * 20, y + sy * 14 + fy * 20), 4)
    elif name == "Yuri":  # faixa
        pygame.draw.line(screen, (240, 240, 240), (x - fx_ * 4 - sx * 7, y - fy * 4 - sy * 7),
                         (x - fx_ * 4 + sx * 7, y - fy * 4 + sy * 7), 3)
    elif name == "Alex":  # terço
        circle(screen, (90, 170, 255), (int(x + sx * 13 + fx_ * 3), int(y + sy * 13 + fy * 3)), 3)


class Player:
    radius, WALK, RUN = 13, 138, 218

    def __init__(self, name, x, y):
        self.name, self.x, self.y = name, x, y
        self.health = self.stamina = self.battery = 100.0
        self.bandages = 1
        self.flashlight, self.hidden = True, False
        self.angle = -math.pi / 2
        self.moving = self.running = self.exhausted = False
        self.anim = self.step_timer = self.hurt = self.cooldown = self.vision = 0.0

    def update(self, dt, world, keys, audio):
        self.hurt = max(0.0, self.hurt - dt)
        self.cooldown = max(0.0, self.cooldown - dt)
        self.vision = max(0.0, self.vision - dt)
        dx = dy = 0
        if not self.hidden:
            dx = keys[pygame.K_d] - keys[pygame.K_a]
            dy = keys[pygame.K_s] - keys[pygame.K_w]
        self.moving = bool(dx or dy)
        shift = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        self.running = bool(self.moving and shift and not self.exhausted)
        if self.running:
            drain = 17 if self.name == "Yuri" else 27
            self.stamina = max(0.0, self.stamina - drain * dt)
            self.exhausted = self.stamina == 0
        else:
            self.stamina = min(100.0, self.stamina + 18 * dt)
            if self.stamina > 30:
                self.exhausted = False
        if self.moving:
            length = math.hypot(dx, dy)
            speed = self.RUN if self.running else self.WALK
            move_with_collision(world, self, dx / length * speed * dt, dy / length * speed * dt)
            self.angle = math.atan2(dy, dx)
            self.anim += dt * (13 if self.running else 8)
            self.step_timer -= dt
            if self.step_timer <= 0:
                audio.play("step", 0.8 if self.running else 0.4)
                self.step_timer = 0.27 if self.running else 0.42
        if self.flashlight:
            self.battery = max(0.0, self.battery - 0.55 * dt)
            if self.battery == 0:
                self.flashlight = False

    def damage(self, amount):
        self.health = max(0.0, self.health - amount)
        self.hurt = 0.8

    def draw(self, screen, cam):
        if not self.hidden:
            draw_person(screen, self.x - cam[0], self.y - cam[1], self.angle, self.name,
                        math.sin(self.anim) * 5 if self.moving else 0)


class Friend:
    def __init__(self, name, x, y):
        self.name, self.x, self.y = name, x, y

    def draw(self, screen, cam, player):
        angle = math.atan2(player.y - self.y, player.x - self.x)
        draw_person(screen, self.x - cam[0], self.y - cam[1], angle, self.name)


class DarkGod:
    """dormant -> patrol -> chase -> search; pode ficar paralisado ou caído."""
    radius, MAX_HP = 14, 90

    def __init__(self, difficulty):
        self.cfg = DIFFICULTIES[difficulty]
        self.x = self.y = -10000.0
        self.state, self.path, self.target = "dormant", [], (0, 0)
        self.repath = self.timer = self.cooldown = self.time = self.stun = self.down = 0.0
        self.hp, self.rage = self.MAX_HP, 0

    @property
    def active(self):
        return self.state != "dormant"

    def wake(self, world, player, delay=2.0):
        self.x, self.y = world.random_open_point((player.x, player.y), 430, 900)
        self.state, self.path, self.cooldown = "patrol", [], delay

    def hear(self, pos):
        if self.state not in ("dormant", "chase"):
            self.state, self.target, self.path, self.timer = "search", pos, [], 9.0

    def paralyze(self, seconds):
        self.stun = max(self.stun, seconds)

    def hurt(self, amount, world, source):
        """Aplica dano e empurra. Devolve True se a criatura caiu."""
        self.hp -= amount
        dx, dy = self.x - source[0], self.y - source[1]
        dist = math.hypot(dx, dy) or 1
        for _ in range(6):
            move_with_collision(world, self, dx / dist * 9, dy / dist * 9)
        if self.hp <= 0:
            self.hp, self.down = self.MAX_HP, 14.0
            self.stun = 14.0
            return True
        self.paralyze(1.5)
        return False

    def sees(self, world, player):
        if player.hidden:
            return False
        dist = math.hypot(player.x - self.x, player.y - self.y)
        reach = (290 if player.flashlight else 180) * self.cfg["sight"] + (70 if player.running else 0)
        return (dist < 60 or dist < reach) and world.line_of_sight(self.x, self.y, player.x, player.y)

    def speed(self):
        base = 150 if self.state == "chase" else 78
        return (base + self.rage * 7) * self.cfg["speed"]

    def update(self, dt, world, player, safe):
        if not self.active:
            return []
        self.time += dt
        self.cooldown = max(0.0, self.cooldown - dt)
        self.down = max(0.0, self.down - dt)
        if self.stun > 0:
            self.stun -= dt
            if self.stun <= 0:
                self.cooldown = 0.8
            return []
        events = []
        self.repath -= dt
        here = (player.x, player.y)
        if safe:
            if self.state == "chase":
                self.state, self.path = "patrol", []
        elif self.cooldown <= 0 and self.sees(world, player):
            if self.state != "chase":
                events.append("spotted")
            self.state, self.target, self.timer = "chase", here, 3.0
        elif self.state == "chase":
            self.timer -= dt
            if player.hidden or self.timer <= 0:
                self.state, self.timer, self.path = "search", 5.0, []
            else:
                self.target = here
        if self.cooldown > 0:
            return events
        if self.state == "search":
            self.timer -= dt
            if self.timer <= 0:
                self.state, self.path = "patrol", []
        direct = self.state == "chase" and world.line_of_sight(self.x, self.y, *here)
        if self.state == "patrol" and not self.path and self.repath <= 0:
            self.target = world.random_open_point(here, 120, 650)
            self.path = world.find_path((self.x, self.y), self.target, True)
            self.repath = 0.8
        elif self.state in ("chase", "search") and self.repath <= 0 and not direct:
            self.path = world.find_path((self.x, self.y), self.target, True)
            self.repath = 0.6
        goal = here if direct else self.path[0] if self.path else (self.x, self.y)
        dx, dy = goal[0] - self.x, goal[1] - self.y
        dist = math.hypot(dx, dy)
        step = self.speed() * dt
        if not direct and self.path and dist <= step + 2:
            self.path.pop(0)
        if dist > 1:
            old = self.x, self.y
            move_with_collision(world, self, dx / dist * min(step, dist), dy / dist * min(step, dist))
            if world.in_camp(self.x, self.y):
                (self.x, self.y), self.path, self.state = old, [], "patrol"
        if not player.hidden and not safe and math.hypot(player.x - self.x, player.y - self.y) < 30:
            events.append("attack")
            self.cooldown = 1.8
        return events

    def draw_body(self, screen, cam):
        if not self.active:
            return
        x, y, t = self.x - cam[0], self.y - cam[1], 0 if self.stun > 0 else self.time
        flat = 0.45 if self.down > 0 else 1.0
        for i in range(9):
            a = i * math.tau / 9 + math.sin(t * 1.3 + i) * 0.4
            mid = (x + math.cos(a) * 22, y + math.sin(a) * 22 * flat)
            a2 = a + math.sin(t * 4 + i * 2) * 0.8
            end = (mid[0] + math.cos(a2) * 18, mid[1] + math.sin(a2) * 18 * flat)
            pygame.draw.line(screen, (22, 4, 12), (x, y), mid, 6)
            pygame.draw.line(screen, (60, 8, 20), mid, end, 3)
        pygame.draw.circle(screen, (16, 4, 10), (int(x), int(y)), int(18 * max(flat, .7)))
        pygame.draw.circle(screen, (90, 10, 22), (int(x), int(y)), 9, 2)

    def draw_eyes(self, screen, cam):
        if not self.active or self.down > 0 or math.sin(self.time * 1.7) > 0.96:
            return
        x, y = self.x - cam[0], self.y - cam[1]
        color = (90, 170, 255) if self.stun > 0 else (255, 40, 40) if self.state == "chase" else (170, 24, 30)
        for side in (-1, 1):
            pygame.draw.circle(screen, color, (int(x + side * 6), int(y - 5)), 3)


# ==================== INTERFACE DO JOGO ====================
def draw_hud(screen, fonts, game):
    p, god = game.player, game.god
    panel(screen, (14, 14, 274, 106))
    low = p.health < 30 and math.sin(game.time * 9) > 0
    bar(screen, fonts, "VIDA", p.health, (255, 70, 70) if low else RED, 24)
    bar(screen, fonts, "FÔLEGO", p.stamina, BLOOD if p.exhausted else (150, 130, 90), 44)
    bar(screen, fonts, "LANTERNA", p.battery, AMBER, 64)
    text(screen, fonts.small, f"{p.name}  |  Bandagens: {p.bandages}  |  Selos: {game.seals()}/4",
         BONE, (26, 92))
    lines = wrap(fonts.small, game.objective(), 270)
    panel(screen, (WIDTH - 306, 14, 292, 36 + 19 * len(lines)))
    text(screen, fonts.small, CHAPTERS[game.chapter][0].upper(), RED, (WIDTH - 292, 22))
    for i, line in enumerate(lines):
        text(screen, fonts.small, line, BONE, (WIDTH - 292, 42 + i * 19))
    if god.active and math.hypot(god.x - p.x, god.y - p.y) < 520:
        text(screen, fonts.small, "THE DARK GOD", RED, (480, 82), "center")
        pygame.draw.rect(screen, (28, 10, 14), (390, 94, 180, 7))
        value = 0 if god.down > 0 else god.hp / god.MAX_HP
        pygame.draw.rect(screen, (90, 170, 255) if god.stun > 0 else RED, (390, 94, int(180 * value), 7))
    text(screen, fonts.medium, game.world.area_at(p.x, p.y), GRAY, (480, HEIGHT - 8), "midbottom")
    if game.message_time > 0:
        lines = wrap(fonts.body, game.message, 350)
        for i, line in enumerate(lines):
            y = HEIGHT - 76 - (len(lines) - 1 - i) * 24
            text(screen, fonts.body, line, (0, 0, 0), (406, y + 2), "center")
            text(screen, fonts.body, line, BONE, (404, y), "center")


def draw_map(screen, fonts, game):
    panel(screen, (120, 20, 720, 500), 240)
    text(screen, fonts.medium, "MAPA", BONE, (480, 42), "center")
    cell, ox, oy = 7, 480 - COLS * 7 // 2, 66
    world = game.world
    for c, r in world.explored:
        if 0 <= c < COLS and 0 <= r < ROWS:
            t = world.grid[r][c]
            color = (112, 68, 40) if (c, r) in world.closed else (120, 112, 118) if t == WALL \
                else (40, 30, 30) if t == TREE else (66, 56, 60)
            screen.fill(color, (ox + c * cell, oy + r * cell, cell, cell))
    for name, (c, r, w, h) in AREAS.items():
        text(screen, fonts.small, name, GRAY, (ox + (c + w / 2) * cell, oy + (r + h / 2) * cell), "center")
    for x, y in game.targets():
        pygame.draw.circle(screen, AMBER, (int(ox + x / TILE * cell), int(oy + y / TILE * cell)),
                           int(5 + math.sin(game.time * 5) * 2), 2)
    p = game.player
    pygame.draw.circle(screen, (90, 200, 220), (int(ox + p.x / TILE * cell), int(oy + p.y / TILE * cell)), 4)
    text(screen, fonts.small, "Azul: você · Âmbar: objetivo · toque para fechar", GRAY, (480, 505), "center")


# ==================== REGRAS E TELAS ====================
SAVE_FILE = os.path.join(DATA_DIR, "dark_infection_save.json")
FINAL_TIME = 20.0
BUTTONS = {  # nome: (x, y, raio, tecla)
    "E": (868, 420, 52, "K_e"), "CORRER": (756, 470, 44, "K_LSHIFT"),
    "PODER": (648, 476, 48, "K_SPACE"), "LUZ": (762, 366, 36, "K_f"),
    "CURA": (884, 310, 36, "K_q"), "MAPA": (380, 34, 28, "K_m"),
    "NOTAS": (480, 34, 28, "K_TAB"), "PAUSA": (580, 34, 28, "K_ESCAPE"),
}
DOC_BUTTONS = [((200, 478, 150, 48), "Anterior", "K_LEFT"),
               ((405, 478, 150, 48), "Fechar", "K_e"),
               ((610, 478, 150, 48), "Próxima", "K_RIGHT")]
NAMES = list(CHARACTERS)


def card_rect(i):
    return pygame.Rect(30 + i * 232, 108, 204, 322)


class Keys:
    def __init__(self, real, virtual):
        self.real, self.virtual = real, virtual

    def __getitem__(self, code):
        return bool(self.real[code]) or code in self.virtual


class Game:
    def __init__(self):
        pygame.mixer.pre_init(RATE, -16, 1, 1024, allowedchanges=0)
        pygame.init()
        self.settings = Settings()
        flags = pygame.SCALED | (pygame.FULLSCREEN if ANDROID or self.settings.fullscreen else 0)
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
        pygame.display.set_caption("DARK INFECTION")
        self.clock = pygame.time.Clock()
        self.fonts = Fonts()
        self.audio = Audio(self.settings, self.loading)
        self.loading(1.0)
        self.lighting, self.atmosphere = Lighting(), Atmosphere()
        self.settings_menu = Menu(["music", "sfx", "brightness", "difficulty", "shake", "back"], 140)
        self.pause_menu = Menu(["Continuar", "Configurações", "Voltar ao capítulo", "Menu principal"], 180, 58)
        self.end_menu = Menu(["Continuar", "Menu principal"], 380, 58)
        self.running, self.changed = True, False
        self.time, self.fade = 0.0, 1.0
        self.fingers, self.virtual, self.stick = {}, set(), None
        self.world = None
        self.selected = 0
        self.pages, self.page, self.chars, self.title = [], 0, 0.0, ""
        self.state = self.back_state = "menu"
        self.build_main_menu()

    def loading(self, value):
        pygame.event.pump()
        self.screen.fill(BLACK)
        font = pygame.font.SysFont(None, 34)
        img = font.render("Compondo a trilha sonora... (mais demorado na 1ª vez)", True, GRAY)
        self.screen.blit(img, img.get_rect(center=(480, 250)))
        pygame.draw.rect(self.screen, (50, 12, 18), (280, 290, 400, 10))
        pygame.draw.rect(self.screen, RED, (280, 290, int(400 * value), 10))
        pygame.display.flip()

    def build_main_menu(self):
        options = (["Continuar"] if os.path.isfile(SAVE_FILE) else []) + ["Novo jogo", "Configurações", "Sair"]
        self.main_menu = Menu(options, 262, 56)

    def set_state(self, state):
        self.state, self.fade, self.changed = state, 1.0, True
        self.fingers.clear()
        self.virtual.clear()
        self.stick = None
        self.pause_menu.index = self.end_menu.index = 0

    def say(self, message, seconds=4.5):
        self.message, self.message_time = message, seconds

    # ---------- partida e salvamento ----------
    def setup(self, name):
        self.world = World()
        cx, cy = self.world.campfire
        self.player = Player(name, cx, cy + 60)
        spots = ((cx - 90, cy - 10), (cx + 90, cy), (cx + 10, cy - 85))
        self.friends = [Friend(n, *spots[i]) for i, n in enumerate(x for x in NAMES if x != name)]
        self.god = DarkGod(self.settings.difficulty)
        self.chapter, self.flags, self.notes, self.fragments = 0, set(), [], []
        self.message, self.message_time = "", 0.0
        self.elapsed = self.ritual = self.shake = self.heart = self.effect = 0.0
        self.effect_kind, self.effect_from, self.effect_to = "", (0, 0), (0, 0)
        self.reading, self.note_index, self.respawn = None, 0, 0.0

    def new_game(self):
        self.setup(NAMES[self.selected])
        self.checkpoint()
        self.tell("DARK INFECTION", INTRO + CHAPTERS[0][1])

    def checkpoint(self):
        p = self.player
        self.save_data = {"name": p.name, "chapter": self.chapter, "x": p.x, "y": p.y,
                          "flags": sorted(self.flags), "notes": list(self.notes),
                          "taken": [i.uid for i in self.world.items if i.taken],
                          "bandages": max(1, p.bandages), "time": self.elapsed}
        try:
            with open(SAVE_FILE, "w", encoding="utf-8") as fh:
                json.dump(self.save_data, fh)
        except OSError:
            pass
        self.build_main_menu()

    def load_checkpoint(self):
        try:
            with open(SAVE_FILE, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = getattr(self, "save_data", None)
        if not data or data.get("name") not in CHARACTERS:
            return self.set_state("select")
        self.setup(data["name"])
        self.chapter, self.flags = data["chapter"], set(data["flags"])
        self.notes, self.elapsed = list(data["notes"]), data["time"]
        p = self.player
        p.x, p.y, p.bandages = data["x"], data["y"], data["bandages"]
        for item in self.world.items:
            item.taken = item.uid in data["taken"]
        for flag, gate in (("cabin", "cabana"), ("lab", "lab"), ("power", "cofre"),
                           ("chapel", "capela"), ("mine", "mina")):
            if flag in self.flags:
                self.world.open_gate(gate)
        if self.chapter > 0:
            self.god.wake(self.world, p, 6.0)
            self.god.rage = self.chapter
        self.cam = self.camera_target()
        self.set_state("play")
        self.say(f"Capítulo {CHAPTERS[self.chapter][0]}", 3)

    def tell(self, title, pages):
        self.title, self.pages, self.page, self.chars = title, pages, 0, 0.0
        self.cam = self.camera_target()
        self.set_state("story")

    def next_chapter(self):
        self.chapter += 1
        if self.chapter == 3:
            self.flags.add("chapel")
            self.world.open_gate("capela")
        self.god.rage = self.chapter
        self.player.health = min(100.0, self.player.health + 35)
        self.player.battery = 100.0
        if self.god.active:
            self.god.wake(self.world, self.player, 5.0)
        self.checkpoint()
        self.audio.play("roar")
        self.tell("Capítulo " + CHAPTERS[self.chapter][0], CHAPTERS[self.chapter][1])

    # ---------- objetivos ----------
    def seals(self):
        return sum(1 for i in self.world.items if i.kind == "seal" and i.taken)

    def count(self, prefix):
        return sum(1 for f in self.flags if f.startswith(prefix))

    def fuses(self):
        return sum(1 for i in self.world.items if i.kind == "fuse" and i.taken)

    def visible(self, item):
        if item.taken or item.chapter > self.chapter:
            return False
        if item.kind == "seal" and item.chapter == 3 and self.count("candle") < 4:
            return False
        return True

    def objective(self):
        c, f = self.chapter, self.flags
        if c == 0:
            if "cabin" not in f:
                return ("Abra a cabana a oeste." if self.has("cabin_key")
                        else "Ache a chave da cabana na trilha a oeste.")
            return "Pegue a chave do laboratório dentro da cabana."
        if c == 1:
            return "Destranque o laboratório (leste)." if "lab" not in f else "Ache o 1º selo no laboratório."
        if c == 2:
            if "power" in f:
                return "Pegue o 2º selo no cofre da vila."
            return f"Vila (noroeste): fusíveis {self.fuses()}/3. Depois ligue o gerador."
        if c == 3:
            n = self.count("candle")
            return f"Capela (nordeste): acenda as velas {n}/4." if n < 4 else "Pegue o 3º selo no altar."
        if c == 4:
            if "mine" not in f:
                return f"Ative as alavancas perto da mina {self.count('lever')}/3."
            return "Desça ao fundo da mina e pegue o último selo."
        if c == 5:
            return f"Círculo ritual (norte): acenda os pilares {self.count('pillar')}/4."
        return "Vá ao centro do círculo e segure E até o fim."

    def has(self, kind):
        return any(i.kind == kind and i.taken for i in self.world.items)

    def targets(self):
        c, f, w = self.chapter, self.flags, self.world
        items = lambda *kinds: [(i.x, i.y) for i in w.items if i.kind in kinds and self.visible(i)]
        door = lambda name: [((GATES[name][0][0] + .5) * TILE, (GATES[name][0][1] + .5) * TILE)]
        if c == 0:
            if "cabin" not in f:
                return door("cabana") if self.has("cabin_key") else items("cabin_key")
            return items("lab_key")
        if c == 1:
            return door("lab") if "lab" not in f else items("seal")
        if c == 2:
            if "power" in f:
                return items("seal")
            return items("fuse") or [w.generator]
        if c == 3:
            return [p for i, p in enumerate(w.candles) if f"candle{i}" not in f] or items("seal")
        if c == 4:
            if "mine" not in f:
                return [p for i, p in enumerate(w.levers) if f"lever{i}" not in f]
            return items("seal")
        if c == 5:
            return [p for i, p in enumerate(w.pillars) if f"pillar{i}" not in f]
        return [w.altar]

    # ---------- interação ----------
    def nearby(self):
        p, w = self.player, self.world
        near = lambda pos, d: math.hypot(pos[0] - p.x, pos[1] - p.y) < d
        if p.hidden:
            return "leave", None, "E - sair do armário"
        for f in self.friends:
            if near((f.x, f.y), 55):
                return "friend", f, f"E - falar com {f.name}"
        for item in w.items:
            if self.visible(item) and near((item.x, item.y), 44):
                return "item", item, "E - pegar"
        for name, tiles in GATES.items():
            if tiles[0] in w.closed and any(near(((c + .5) * TILE, (r + .5) * TILE), 64) for c, r in tiles):
                return "gate", name, "E - abrir"
        for kind, points, label, chapter in (("candle", w.candles, "E - acender vela", 3),
                                             ("lever", w.levers, "E - puxar alavanca", 4),
                                             ("pillar", w.pillars, "E - acender pilar", 5)):
            for i, pos in enumerate(points):
                if self.chapter == chapter and f"{kind}{i}" not in self.flags and near(pos, 55):
                    return "switch", f"{kind}{i}", label
        if "power" not in self.flags and self.chapter == 2 and near(w.generator, 60):
            return "generator", None, "E - ligar gerador"
        if self.chapter == 6 and near(w.altar, 75):
            return "altar", None, "Segure E - chamar Vinícius"
        c, r = int(p.x // TILE), int(p.y // TILE)
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            if w.grid[r + dr][c + dc] == LOCKER:
                return "locker", None, "E - esconder-se"
        return None, None, ""

    def interact(self):
        kind, obj, _ = self.nearby()
        p, w = self.player, self.world
        if kind == "leave":
            p.hidden = False
        elif kind == "locker":
            p.hidden, p.flashlight = True, False
            self.say("Prenda a respiração...", 2.5)
        elif kind == "friend":
            self.say(f"{obj.name}: {FRIEND_LINES[obj.name][self.chapter]}", 6)
        elif kind == "item":
            return self.collect(obj)
        elif kind == "gate":
            self.open_door(obj)
        elif kind == "generator":
            if self.fuses() < 3:
                return self.say(f"Faltam fusíveis ({self.fuses()}/3).")
            self.flags.add("power")
            w.open_gate("cofre")
            self.say("O gerador ronca. O cofre abriu... e ele ouviu.")
            self.audio.play("door")
            self.god.hear((p.x, p.y))
        elif kind == "switch":
            self.flags.add(obj)
            self.audio.play("door" if obj.startswith("lever") else "pickup")
            self.god.hear((p.x, p.y))
            self.say({"candle": "A vela acende.", "lever": "Um mecanismo range.",
                      "pillar": "O pilar arde!"}[obj[:-1]], 2.5)
            if self.count("lever") == 3 and "mine" not in self.flags:
                self.flags.add("mine")
                w.open_gate("mina")
                self.say("A grade da mina subiu. A entrada é pelo lado leste.")
            if self.count("candle") == 4 and obj.startswith("candle"):
                self.say("Um selo surge no altar da capela.")
            if self.count("pillar") == 4:
                return self.next_chapter()
        self.audio.play("click")

    def open_door(self, name):
        needs = {"cabana": self.has("cabin_key"), "lab": self.has("lab_key")}
        if needs.get(name):
            self.world.open_gate(name)
            self.flags.add("cabin" if name == "cabana" else name)
            self.audio.play("door")
            self.say("A porta se abre.")
            if name == "cabana" and not self.god.active:
                self.god.wake(self.world, self.player, 8.0)
                self.audio.play("roar")
                self.say("A porta range. Ao longe, um rugido responde.")
        else:
            hint = {"cabana": "Trancada. A chave deve estar na trilha.",
                    "lab": "Trancado. O guarda tinha a chave.", "cofre": "Trava elétrica. Sem energia.",
                    "capela": "As portas não se movem. Ainda não.",
                    "mina": "A grade só sobe com as três alavancas."}
            self.say(hint[name])

    def collect(self, item):
        p = self.player
        if item.kind == "battery" and p.battery > 95:
            return self.say("A lanterna já está cheia.", 2)
        item.taken = True
        self.audio.play("pickup")
        if item.kind == "doc":
            self.notes.append(item.key)
            self.note_index, self.reading = len(self.notes) - 1, item.key
            self.set_state("document")
        elif item.kind == "battery":
            p.battery = min(100.0, p.battery + 45)
            self.say("Pilhas novas.", 2)
        elif item.kind == "bandage":
            p.bandages += 1
            self.say("Bandagem guardada.", 2)
        elif item.kind == "cabin_key":
            self.say("Chave da cabana!")
        elif item.kind == "fuse":
            self.say(f"Fusível {self.fuses()}/3.", 3)
        elif item.kind in ("lab_key", "seal"):
            self.next_chapter()

    def use_bandage(self):
        p = self.player
        if p.bandages and p.health < 100:
            p.bandages -= 1
            p.health = min(100.0, p.health + 40)
            self.audio.play("pickup")
            self.say("Você enfaixa o ferimento.", 2)

    # ---------- poderes ----------
    def use_power(self):
        p, god = self.player, self.god
        if p.hidden or p.cooldown > 0:
            return
        if p.name == "Davi":
            p.vision, p.cooldown = 8.0, CHARACTERS["Davi"]["cooldown"]
            self.audio.play("vision")
            return self.say("Os óculos revelam o que as paredes escondem.", 3)
        reach = {"Alex": 390, "Yuri": 90, "Brenno": 120}[p.name]
        if (not god.active or god.down > 0 or math.hypot(god.x - p.x, god.y - p.y) > reach
                or not self.world.line_of_sight(p.x, p.y, god.x, god.y)):
            return self.say("A criatura não está ao alcance.", 1.5)
        p.cooldown = CHARACTERS[p.name]["cooldown"]
        p.angle = math.atan2(god.y - p.y, god.x - p.x)
        self.effect_kind = p.name
        self.effect_from, self.effect_to = (p.x, p.y), (god.x, god.y)
        self.shake = 0.8
        if p.name == "Alex":
            self.effect = 2.0
            god.paralyze(5.0)
            self.audio.play("beam")
            self.audio.play("sword")
            self.say("São Miguel Arcanjo, defendei-nos! A criatura está paralisada.", 4)
        else:
            self.effect = 0.45
            self.audio.play("punch" if p.name == "Yuri" else "staff")
            if god.hurt(30, self.world, (p.x, p.y)):
                self.say("A criatura caiu! Aproveite antes que se levante.", 4)
            else:
                self.say("Golpe certeiro: -30!", 2)

    def draw_power(self, cam):
        if self.effect <= 0:
            return
        screen = self.screen
        ax, ay = self.effect_from[0] - cam[0], self.effect_from[1] - cam[1]
        bx, by = self.effect_to[0] - cam[0], self.effect_to[1] - cam[1]
        line, circle = pygame.draw.line, pygame.draw.circle
        if self.effect_kind == "Alex":
            for color, width in (((20, 60, 180), 18), ((60, 150, 255), 10), ((220, 245, 255), 4)):
                line(screen, color, (ax, ay), (bx, by), width)
            mx, my = (ax + bx) / 2, (ay + by) / 2  # cruz no meio do raio
            for color, width in (((255, 200, 80), 13), ((255, 250, 225), 5)):
                line(screen, color, (mx, my - 34), (mx, my + 34), width)
                line(screen, color, (mx - 22, my - 12), (mx + 22, my - 12), width)
            # São Miguel: asas, corpo, auréola e a espadada
            x, y = bx, by - 78
            for side in (-1, 1):
                pygame.draw.polygon(screen, (205, 225, 255), [
                    (x + side * 8, y), (x + side * 68, y - 38), (x + side * 54, y - 8),
                    (x + side * 62, y + 2), (x + side * 40, y + 8), (x + side * 8, y + 22)])
            pygame.draw.polygon(screen, (90, 140, 230), [(x, y - 8), (x + 17, y + 40), (x - 17, y + 40)])
            circle(screen, (240, 205, 170), (int(x), int(y - 16)), 9)
            circle(screen, (255, 220, 110), (int(x), int(y - 30)), 13, 3)
            swing = -2.4 + min(1.0, (2.0 - self.effect) * 2.2) * 3.9
            tip = (x + math.cos(swing) * 84, y + 6 + math.sin(swing) * 84)
            line(screen, (120, 190, 255), (x, y + 6), tip, 10)
            line(screen, (255, 255, 255), (x, y + 6), tip, 4)
        else:
            color = (255, 190, 80) if self.effect_kind == "Yuri" else (255, 240, 170)
            size = int(22 + (0.45 - self.effect) * 90)
            circle(screen, color, (int(bx), int(by)), size, 4)
            for i in range(8):
                a = i * math.tau / 8
                line(screen, color, (bx + math.cos(a) * size, by + math.sin(a) * size),
                     (bx + math.cos(a) * (size + 16), by + math.sin(a) * (size + 16)), 4)
            if self.effect_kind == "Brenno":
                line(screen, color, (ax, ay), (bx, by), 8)

    def draw_vision(self, cam):
        """Óculos do Davi: paredes em contorno, objetivos e criatura visíveis."""
        p, w, god, screen = self.player, self.world, self.god, self.screen
        if p.vision <= 0:
            return
        for r in range(cam[1] // TILE, min(ROWS, (cam[1] + HEIGHT) // TILE + 1)):
            for c in range(cam[0] // TILE, min(COLS, (cam[0] + WIDTH) // TILE + 1)):
                if w.grid[r][c] in (WALL, LOCKER):
                    pygame.draw.rect(screen, (30, 100, 120),
                                     (c * TILE - cam[0], r * TILE - cam[1], TILE, TILE), 1)
        for x, y in self.targets():
            sx, sy = x - cam[0], y - cam[1]
            edge = (int(max(30, min(WIDTH - 30, sx))), int(max(80, min(HEIGHT - 80, sy))))
            pygame.draw.circle(screen, (120, 240, 255), edge, int(14 + math.sin(self.time * 6) * 4), 3)
            meters = int(math.hypot(x - p.x, y - p.y) / TILE)
            text(screen, self.fonts.small, f"{meters} m", (180, 245, 255), (edge[0], edge[1] + 28), "center")
        if god.active:
            pygame.draw.circle(screen, (255, 60, 80), (int(god.x - cam[0]), int(god.y - cam[1])), 24, 3)

    # ---------- atualização ----------
    def camera_target(self):
        p = self.player
        return (max(0, min(COLS * TILE - WIDTH, p.x - WIDTH / 2)),
                max(0, min(ROWS * TILE - HEIGHT, p.y - HEIGHT / 2)))

    def update_play(self, dt):
        p, w, god = self.player, self.world, self.god
        keys = Keys(pygame.key.get_pressed(), self.virtual)
        self.elapsed += dt
        self.message_time = max(0.0, self.message_time - dt)
        self.shake = max(0.0, self.shake - dt * 1.6)
        self.effect = max(0.0, self.effect - dt)
        p.update(dt, w, keys, self.audio)
        w.reveal(p.x, p.y)
        safe = w.in_camp(p.x, p.y)
        for event in god.update(dt, w, p, safe):
            if event == "spotted":
                self.audio.play("roar")
                self.shake = 0.6
                self.say("ELE VIU VOCÊ!", 2)
            else:
                p.damage(god.cfg["damage"])
                self.audio.play("hit")
                self.shake = 1.0
        if safe:
            p.health = min(100.0, p.health + 3 * dt)
            p.battery = min(100.0, p.battery + 4 * dt)
        near = 0.0
        if god.active:
            near = max(0.0, 1 - math.hypot(god.x - p.x, god.y - p.y) / 420)
            # se ele ficar longe demais, reaparece mais perto
            self.respawn = self.respawn + dt if math.hypot(god.x - p.x, god.y - p.y) > 1100 else 0.0
            if self.respawn > 12 and god.stun <= 0:
                god.wake(w, p)
                self.respawn = 0.0
        self.heart -= dt
        if (near > 0.2 or p.health < 30) and self.heart <= 0:
            self.audio.play("heart", 0.5 + near * 0.5)
            self.heart = 1.1 - 0.6 * near
        self.update_final(dt, keys)
        target, k = self.camera_target(), min(1.0, dt * 7)
        self.cam = (self.cam[0] + (target[0] - self.cam[0]) * k,
                    self.cam[1] + (target[1] - self.cam[1]) * k)
        if p.health <= 0 and self.state == "play":
            self.audio.play("roar")
            self.set_state("gameover")

    def update_final(self, dt, keys):
        p, w = self.player, self.world
        holding = (self.chapter == 6 and keys[pygame.K_e] and not p.hidden
                   and math.hypot(w.altar[0] - p.x, w.altar[1] - p.y) < 75)
        if not holding:
            self.ritual = max(0.0, self.ritual - dt * 0.5)
            return
        step = int(self.ritual / 4)
        self.ritual += dt
        self.god.target = (p.x, p.y)
        if int(self.ritual / 4) != step:
            lines = ["'Vinícius, sou eu!'", "A sombra grita com duas vozes.",
                     "'Lembra da primeira viagem?'", "'...eu lembro.'", "Só mais um pouco!"]
            self.say(lines[min(step, 4)], 3)
            self.audio.play("sword")
        if self.ritual >= FINAL_TIME:
            try:
                os.remove(SAVE_FILE)
            except OSError:
                pass
            self.save_data = None
            self.build_main_menu()
            self.set_state("victory")

    # ---------- eventos ----------
    def handle(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            return
        # app minimizado ou tela apagada: pausa o jogo e o som
        away = [getattr(pygame, n, -1) for n in ("APP_WILLENTERBACKGROUND", "WINDOWMINIMIZED")]
        back = [getattr(pygame, n, -1) for n in ("APP_DIDENTERFOREGROUND", "WINDOWRESTORED")]
        if event.type in away:
            if self.state == "play":
                self.set_state("pause")
            self.settings.save()
            if pygame.mixer.get_init():
                pygame.mixer.pause()
            return
        if event.type in back:
            if pygame.mixer.get_init():
                pygame.mixer.unpause()
            return
        if event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            return self.touch(event)
        if self.changed and event.type == pygame.MOUSEBUTTONDOWN:
            return
        if event.type == pygame.KEYDOWN and event.key == getattr(pygame, "K_AC_BACK", -1):
            event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
        state = self.state
        click = event.pos if event.type == pygame.MOUSEBUTTONDOWN else None
        if click and state == "map":
            return self.set_state("play")
        if click and state == "document":
            for rect, _, code in DOC_BUTTONS:
                if pygame.Rect(rect).collidepoint(click):
                    event = pygame.event.Event(pygame.KEYDOWN, key=getattr(pygame, code))
                    break
        key = event.key if event.type == pygame.KEYDOWN else None
        if state == "menu":
            choice = self.main_menu.handle(event)
            if choice and choice[1] == 0:
                label = self.main_menu.options[choice[0]]
                self.audio.play("click")
                if label == "Continuar":
                    self.load_checkpoint()
                elif label == "Novo jogo":
                    self.set_state("select")
                elif label == "Configurações":
                    self.back_state = "menu"
                    self.set_state("settings")
                else:
                    self.running = False
        elif state == "select":
            self.handle_select(key, click)
        elif state == "settings":
            if key == pygame.K_ESCAPE:
                self.set_state(self.back_state)
            else:
                choice = self.settings_menu.handle(event)
                if choice:
                    self.change_setting(self.settings_menu.options[choice[0]], choice[1])
        elif state == "story":
            if click or key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
                if key == pygame.K_ESCAPE or (self.page == len(self.pages) - 1
                                              and self.chars >= len(self.pages[self.page])):
                    self.set_state("play")
                elif self.chars < len(self.pages[self.page]):
                    self.chars = len(self.pages[self.page])
                else:
                    self.page, self.chars = self.page + 1, 0.0
        elif state == "play":
            actions = {pygame.K_e: self.interact, pygame.K_q: self.use_bandage,
                       pygame.K_SPACE: self.use_power}
            if key in actions:
                actions[key]()
            elif key == pygame.K_ESCAPE:
                self.set_state("pause")
            elif key == pygame.K_m:
                self.set_state("map")
            elif key == pygame.K_TAB:
                if self.notes:
                    self.note_index %= len(self.notes)
                    self.reading = self.notes[self.note_index]
                    self.set_state("document")
                else:
                    self.say("Nenhuma anotação ainda.", 2)
            elif key == pygame.K_f and not self.player.hidden:
                self.player.flashlight = not self.player.flashlight and self.player.battery > 0
                self.audio.play("click")
        elif state == "map" and key in (pygame.K_m, pygame.K_ESCAPE):
            self.set_state("play")
        elif state == "document":
            if key in (pygame.K_e, pygame.K_ESCAPE, pygame.K_TAB, pygame.K_RETURN):
                self.set_state("play")
            elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                step = -1 if key in (pygame.K_LEFT, pygame.K_a) else 1
                self.note_index = (self.note_index + step) % len(self.notes)
                self.reading = self.notes[self.note_index]
                self.audio.play("paper")
        elif state == "pause":
            if key == pygame.K_ESCAPE:
                return self.set_state("play")
            choice = self.pause_menu.handle(event)
            if choice and choice[1] == 0:
                if choice[0] == 0:
                    self.set_state("play")
                elif choice[0] == 1:
                    self.back_state = "pause"
                    self.set_state("settings")
                elif choice[0] == 2:
                    self.load_checkpoint()
                else:
                    self.set_state("menu")
        elif state in ("gameover", "victory"):
            choice = self.end_menu.handle(event)
            if choice and choice[1] == 0:
                if choice[0] == 1:
                    self.set_state("menu")
                elif state == "gameover":
                    self.load_checkpoint()
                else:
                    self.set_state("select")

    def handle_select(self, key, click):
        start = pygame.Rect(350, 450, 260, 54)
        if click:
            for i in range(4):
                if card_rect(i).collidepoint(click):
                    self.selected = i
                    self.audio.play("click")
            if start.collidepoint(click):
                self.new_game()
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.selected = (self.selected - 1) % 4
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.selected = (self.selected + 1) % 4
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self.new_game()
        elif key == pygame.K_ESCAPE:
            self.set_state("menu")

    def change_setting(self, name, direction):
        s, step = self.settings, direction or 1
        if name == "back":
            if direction == 0:
                self.set_state(self.back_state)
            return
        if name in ("music", "sfx"):
            value = round(getattr(s, name) + 0.1 * step, 1)
            setattr(s, name, 0.0 if direction == 0 and value > 1 else max(0.0, min(1.0, value)))
        elif name == "brightness":
            value = round(s.brightness + 0.25 * step, 2)
            s.brightness = 0.5 if direction == 0 and value > 2 else max(0.5, min(2.0, value))
        elif name == "difficulty":
            names = list(DIFFICULTIES)
            s.difficulty = names[(names.index(s.difficulty) + step) % len(names)]
            if self.world:
                self.god.cfg = DIFFICULTIES[s.difficulty]
        else:
            s.shake = not s.shake
        self.audio.play("click")
        s.save()

    # ---------- toque ----------
    def touch(self, event):
        if self.state != "play":
            return
        pos = (event.x * WIDTH, event.y * HEIGHT)
        finger = event.finger_id
        if event.type == pygame.FINGERDOWN:
            for name, (x, y, radius, code) in BUTTONS.items():
                if math.hypot(pos[0] - x, pos[1] - y) <= radius + 8:
                    self.fingers[finger] = name
                    self.virtual.add(getattr(pygame, code))
                    if name != "CORRER":
                        self.handle(pygame.event.Event(pygame.KEYDOWN, key=getattr(pygame, code)))
                    return
            if pos[0] < WIDTH * 0.45 and pos[1] > 150:
                self.fingers[finger] = "stick"
                self.stick = (pos, pos)
        elif event.type == pygame.FINGERMOTION and self.fingers.get(finger) == "stick":
            self.stick = (self.stick[0], pos)
            self.steer()
        elif event.type == pygame.FINGERUP:
            name = self.fingers.pop(finger, None)
            if name == "stick":
                self.stick = None
                self.steer()
            elif name:
                self.virtual.discard(getattr(pygame, BUTTONS[name][3]))

    def steer(self):
        for code in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d):
            self.virtual.discard(code)
        if not self.stick:
            return
        dx = self.stick[1][0] - self.stick[0][0]
        dy = self.stick[1][1] - self.stick[0][1]
        dist = math.hypot(dx, dy)
        if dist > 14:
            if abs(dx) > dist * 0.38:
                self.virtual.add(pygame.K_d if dx > 0 else pygame.K_a)
            if abs(dy) > dist * 0.38:
                self.virtual.add(pygame.K_s if dy > 0 else pygame.K_w)

    def draw_touch(self):
        screen, p = self.screen, self.player
        for name, (x, y, radius, code) in BUTTONS.items():
            held = getattr(pygame, code) in self.virtual
            color = (190, 60, 66) if held else (100, 36, 44)
            label = name
            if name == "PODER":
                label = CHARACTERS[p.name]["power"]
                color = (70, 140, 220)
                if p.cooldown > 0:
                    color, label = (70, 66, 74), str(int(p.cooldown) + 1)
            pygame.draw.circle(screen, color, (x, y), radius, 8 if held else 3)
            text(screen, self.fonts.big if name == "E" else self.fonts.small, label, BONE, (x, y), "center")
        center, knob = self.stick or ((130, 400), (130, 400))
        dx, dy = knob[0] - center[0], knob[1] - center[1]
        scale = min(1.0, 55 / (math.hypot(dx, dy) or 1))
        pygame.draw.circle(screen, (90, 84, 90), (int(center[0]), int(center[1])), 70, 3)
        pygame.draw.circle(screen, (130, 22, 30),
                           (int(center[0] + dx * scale), int(center[1] + dy * scale)), 26)

    # ---------- desenho ----------
    def draw_world(self, dt):
        p, w, god, screen = self.player, self.world, self.god, self.screen
        cam = [self.cam[0], self.cam[1]]
        if self.settings.shake and self.shake > 0 and self.state == "play":
            cam[0] += random.uniform(-7, 7) * self.shake
            cam[1] += random.uniform(-7, 7) * self.shake
        cam = (max(0, int(cam[0])), max(0, int(cam[1])))
        screen.fill(BLACK)
        w.draw(screen, cam, self.time, self)
        god.draw_body(screen, cam)
        for friend in self.friends:
            friend.draw(screen, cam, p)
        p.draw(screen, cam)

        light = self.lighting
        light.begin(self.settings.brightness)
        lamp = lambda pos, radius, color: light.add(pos[0] - cam[0], pos[1] - cam[1], radius, color)
        lamp(w.campfire, 232 + 8 * int(math.sin(self.time * 9) > 0), (255, 150, 70))
        lamp(w.altar, 170, (150, 20, 30))
        for i, pos in enumerate(w.candles):
            if f"candle{i}" in self.flags:
                lamp(pos, 120, (210, 150, 80))
        for i, pos in enumerate(w.pillars):
            if f"pillar{i}" in self.flags:
                lamp(pos, 150, (230, 120, 60))
        if "power" in self.flags:
            for tile in ((10, 20), (22, 20), (10, 29), (24, 31)):
                lamp((tile[0] * TILE, tile[1] * TILE), 150, (170, 160, 110))
        for item in w.items:
            if self.visible(item):
                lamp((item.x, item.y), 40, (150, 40, 60) if item.kind == "seal" else (90, 80, 62))
        for pos in w.levers + [w.generator]:
            lamp(pos, 52, (80, 70, 50))
        lamp((p.x, p.y), 82, (110, 102, 96))
        if p.flashlight and not p.hidden:
            weak = p.battery < 18 and random.random() < 0.18
            light.flashlight(w, p, cam, 0.25 if weak else min(1.0, 0.55 + p.battery / 100))
        if self.effect > 0 and self.effect_kind == "Alex":
            lamp(self.effect_to, 300, (90, 150, 255))
        light.apply(screen)

        god.draw_eyes(screen, cam)
        self.draw_vision(cam)
        self.draw_power(cam)
        self.atmosphere.particles(screen, dt)
        if god.active and math.hypot(god.x - p.x, god.y - p.y) < 170:
            self.atmosphere.glitch(screen, 0.6)
        blood = p.hurt + max(0.0, (35 - p.health) / 60) * (0.7 + 0.3 * math.sin(self.time * 5))
        self.atmosphere.overlay(screen, blood)
        if p.hidden:
            for y in range(0, HEIGHT, 46):
                screen.fill(BLACK, (0, y, WIDTH, 30))

    def draw_backdrop(self, dt):
        if not hasattr(self, "backdrop"):
            surf = pygame.Surface((WIDTH, HEIGHT)).convert()
            surf.fill((8, 5, 9))
            for i in range(9):
                x, y = 480 + math.sin(i * 1.7) * 420, 300 + math.cos(i) * 190
                glow = self.lighting.glow(150, (20, 3, 7) if i % 2 else (9, 8, 12))
                surf.blit(glow, (int(x) - 150, int(y) - 150), special_flags=pygame.BLEND_RGB_ADD)
            for side in (0, 1):
                for i in range(6):
                    x = i * 38 if side == 0 else WIDTH - i * 38
                    top = 90 + i * 55
                    pygame.draw.line(surf, (2, 1, 3), (x, HEIGHT), (x + math.sin(i) * 12, top), 14 - i)
                    for j in range(4):
                        y = top + 40 + j * 50
                        pygame.draw.line(surf, (2, 1, 3), (x, y), (x + (-1) ** j * 44, y - 38), 4)
            self.backdrop = surf
        self.screen.blit(self.backdrop, (0, 0))
        self.atmosphere.particles(self.screen, dt)

    def draw_select(self):
        screen, f = self.screen, self.fonts
        text(screen, f.big, "ESCOLHA QUEM VAI ENFRENTAR A ESCURIDÃO", BONE, (480, 56), "center")
        for i, name in enumerate(NAMES):
            data, rect = CHARACTERS[name], card_rect(i)
            chosen = i == self.selected
            panel(screen, tuple(rect), 235, RED if chosen else DARK_GRAY)
            if chosen:
                pygame.draw.rect(screen, RED, rect, 4)
            x = rect.x + rect.w // 2
            draw_person(screen, x, rect.y + 46, math.pi / 2, name)
            text(screen, f.medium, name, BONE, (x, rect.y + 92), "center")
            text(screen, f.small, data["role"], AMBER, (x, rect.y + 116), "center")
            for j, line in enumerate(wrap(f.small, data["desc"], rect.w - 20)):
                text(screen, f.small, line, GRAY, (x, rect.y + 146 + j * 20), "center")
        pygame.draw.rect(screen, BLOOD, (350, 450, 260, 54))
        text(screen, f.medium, f"Jogar com {NAMES[self.selected]}", BONE, (480, 477), "center")

    def draw(self, dt):
        screen, f, state = self.screen, self.fonts, self.state
        if state == "menu":
            self.draw_backdrop(dt)
            offset = random.randint(-6, 6) if random.random() < 0.025 else 3
            text(screen, f.title, "DARK INFECTION", BLOOD, (480 + offset, 138), "center")
            text(screen, f.title, "DARK INFECTION", BONE, (480, 135), "center")
            pygame.draw.line(screen, RED, (330, 190), (630, 190), 2)
            text(screen, f.small, "NINGUÉM FICA PARA TRÁS", GRAY, (480, 214), "center")
            self.main_menu.draw(screen, f, dt)
        elif state == "select":
            self.draw_backdrop(dt)
            self.draw_select()
        elif state == "settings":
            self.draw_backdrop(dt)
            s = self.settings
            text(screen, f.big, "CONFIGURAÇÕES", BONE, (480, 80), "center")
            self.settings_menu.draw(screen, f, dt, [
                f"Música: {int(s.music * 100)}%", f"Efeitos: {int(s.sfx * 100)}%",
                f"Brilho: {int(s.brightness * 100)}%", f"Dificuldade: {s.difficulty}",
                f"Tremor de tela: {'Sim' if s.shake else 'Não'}", "Voltar"])
        elif state == "story":
            self.draw_backdrop(dt)
            line = self.pages[self.page]
            self.chars = min(len(line), self.chars + dt * 45)
            text(screen, f.big, self.title, RED, (480, 110), "center")
            # quebra o texto inteiro antes, para as palavras não saltarem de linha
            shown = int(self.chars)
            for i, part in enumerate(wrap(f.medium, line, 660)):
                if shown > 0:
                    text(screen, f.medium, part[:shown], BONE, (150, 220 + i * 38))
                shown -= len(part) + 1
            text(screen, f.small, f"Toque para continuar  ({self.page + 1}/{len(self.pages)})",
                 GRAY, (480, 480), "center")
        else:
            self.draw_world(dt)
            if state == "play":
                draw_hud(screen, f, self)
                self.draw_touch()
                hint = self.nearby()[2]
                if hint:
                    text(screen, f.body, hint, AMBER, (404, HEIGHT - 46), "center")
                if self.ritual > 0:
                    pygame.draw.rect(screen, (30, 10, 14), (320, 116, 320, 12))
                    pygame.draw.rect(screen, (120, 190, 255),
                                     (320, 116, int(320 * min(1, self.ritual / FINAL_TIME)), 12))
            elif state == "map":
                draw_map(screen, f, self)
            elif state == "document":
                self.draw_document()
            elif state == "pause":
                panel(screen, (250, 80, 460, 370), 235)
                text(screen, f.big, "PAUSA", BONE, (480, 130), "center")
                self.pause_menu.draw(screen, f, dt)
            else:
                self.draw_ending(dt)
        if self.fade > 0:
            self.fade = max(0.0, self.fade - dt * 3)
            if not hasattr(self, "veil"):
                self.veil = pygame.Surface((WIDTH, HEIGHT)).convert()
            self.veil.set_alpha(int(255 * self.fade))
            screen.blit(self.veil, (0, 0))

    def draw_document(self):
        screen, f = self.screen, self.fonts
        title, body = DOCUMENTS[self.reading]
        panel(screen, (200, 70, 560, 395), 240)
        text(screen, f.medium, title, AMBER, (480, 112), "center")
        pygame.draw.line(screen, BLOOD, (260, 138), (700, 138))
        for i, line in enumerate(wrap(f.body, body, 480)):
            text(screen, f.body, line, BONE, (240, 164 + i * 30))
        text(screen, f.small, f"Nota {self.note_index + 1}/{len(self.notes)}", GRAY, (480, 440), "center")
        for rect, label, _ in DOC_BUTTONS:
            panel(screen, rect)
            text(screen, f.medium, label, BONE, pygame.Rect(rect).center, "center")

    def draw_ending(self, dt):
        screen, f = self.screen, self.fonts
        won = self.state == "victory"
        panel(screen, (0, 0, WIDTH, HEIGHT), 228)
        text(screen, f.big if won else f.title, "VINÍCIUS VOLTOU" if won else "GAME OVER",
             BONE if won else RED, (480, 120), "center")
        story = ENDINGS[self.player.name] if won else "A escuridão venceu desta vez. O capítulo está salvo."
        for i, line in enumerate(wrap(f.medium, story, 700)):
            text(screen, f.medium, line, GRAY, (480, 200 + i * 34), "center")
        if won:
            text(screen, f.body, "Os cinco descem a serra quando o sol nasce.", BONE, (480, 290), "center")
        minutes, seconds = divmod(int(self.elapsed), 60)
        text(screen, f.body, f"Tempo {minutes:02d}:{seconds:02d} · Notas {len(self.notes)}/{len(DOCUMENTS)}",
             BONE, (480, 330), "center")
        labels = ["Jogar com outro", "Menu principal"] if won else ["Continuar do capítulo", "Menu principal"]
        self.end_menu.draw(screen, f, dt, labels)

    # ---------- loop ----------
    def track(self):
        state = self.state
        if state == "victory":
            return "victory"
        if state == "gameover":
            return None
        if state in ("play", "map", "document", "pause"):
            if state == "play" and self.god.active and self.god.state == "chase" and self.god.stun <= 0:
                return "boss" if self.chapter >= 5 else "chase"
            return "boss" if self.chapter >= 5 else "explore"
        return "menu"

    def step(self, dt):
        self.time += dt
        self.changed = False
        for event in pygame.event.get():
            self.handle(event)
        if self.state == "play":
            self.update_play(dt)
        self.audio.update(dt, self.track())
        self.draw(dt)
        text(self.screen, self.fonts.small, f"FPS {int(self.clock.get_fps())}", GRAY,
             (WIDTH - 6, HEIGHT - 4), "bottomright")
        pygame.display.flip()

    def run(self):
        while self.running:
            self.step(min(0.09, self.clock.tick(FPS) / 1000))
        self.settings.save()
        pygame.quit()


if __name__ == "__main__":
    Game().run()

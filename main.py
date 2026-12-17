import tkinter as tk
from PIL import Image, ImageTk, ImageOps
import pyautogui
import pytesseract
import os, sys, re
import shutil
from math import sqrt

# ----------------------------------------------------
# CHEMINS RESSOURCES (COMPATIBLES PYINSTALLER)
# ----------------------------------------------------

def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = app_dir()
BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)


def resource_path(relative):
    external_path = os.path.join(APP_DIR, relative)
    if os.path.exists(external_path):
        return external_path

    bundled_path = os.path.join(BUNDLE_DIR, relative)
    if os.path.exists(bundled_path):
        return bundled_path

    return external_path


def runtime_path(relative):
    return os.path.join(APP_DIR, relative)


def ensure_file(path, content=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

# Dossiers internes
DEFAULT_RUNES_DIR = resource_path("runes")
RUNES_DIR = runtime_path("runes")
TESSERACT_DIR = resource_path("tesseract")
DATA_DIR = runtime_path("data")


CONFIG_DIR = os.path.join(DATA_DIR, "config")
DEBUG_DIR = os.path.join(DATA_DIR, "debug")

RUNES_FILE = os.path.join(CONFIG_DIR, "runes.txt")
GOOD_FILE = os.path.join(CONFIG_DIR, "good.txt")

# Création auto
def create_placeholder_rune(path, tier):
    colors = ["#00e357", "#008ce3", "#9000e3", "#e30039"]
    img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    pixels = img.load()
    cx = cy = 50
    radius = 38
    hex_color = colors[tier - 1].lstrip("#")
    r, g, b = tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))

    for x in range(100):
        for y in range(100):
            dist = abs(x - cx) + abs(y - cy)
            if dist <= radius:
                shade = max(0.45, 1 - dist / 95)
                pixels[x, y] = (int(r * shade), int(g * shade), int(b * shade), 255)
            elif dist <= radius + 3:
                pixels[x, y] = (220, 220, 220, 255)

    img.save(path)


def ensure_runtime_files():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(DEBUG_DIR, exist_ok=True)
    os.makedirs(RUNES_DIR, exist_ok=True)

    ensure_file(RUNES_FILE)
    ensure_file(GOOD_FILE)

    for tier in range(1, 5):
        rune_path = os.path.join(RUNES_DIR, f"rpg_rune_tier_{tier - 1}.png")
        if not os.path.exists(rune_path):
            default_path = os.path.join(DEFAULT_RUNES_DIR, f"rpg_rune_tier_{tier - 1}.png")
            if os.path.exists(default_path) and os.path.abspath(default_path) != os.path.abspath(rune_path):
                Image.open(default_path).save(rune_path)
            else:
                create_placeholder_rune(rune_path, tier)


ensure_runtime_files()

# Tesseract portable
TESSERACT_EXE = os.path.join(TESSERACT_DIR, "tesseract.exe")
if not os.path.isfile(TESSERACT_EXE):
    TESSERACT_EXE = shutil.which("tesseract")
TESSERACT_AVAILABLE = bool(TESSERACT_EXE)

if TESSERACT_AVAILABLE:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_EXE


# ----------------------------------------------------
# CONSTANTES
# ----------------------------------------------------

BASE_STATS = {"M": 1.75, "H": 0.25, "R": 0.75, "D": 0.75, "S": 1.75}
STAT_NAME = {"M": "MAX H.", "H": "REGEN.", "R": "RESIST.", "D": "DAMAGE", "S": "SPEED"}
STAT_COLOR = {"M": "#FF5555", "H": "#FFFF55", "D": "#FFAA00", "R": "#AAAAAA", "S": "#00e5ff"}

# Offsets dynamiques selon la première stat
RARITY_OFFSETS = {
    "M": (615, -278, 115, 35),   # MAX HEALTH
    "R": (615, -278, 115, 35),   # RESISTANCE
    "D": (560, -295, 115, 35),   # DAMAGE
    "H": (770, -275, 105, 35),   # HEALTH REGEN
    "S": (560, -295, 115, 35)
}

RARITY_COLORS = {
    1: (0x00, 0xE3, 0x57),  # COMMON
    2: (0x00, 0x8C, 0xE3),  # RARE
    3: (0x90, 0x00, 0xE3),  # EPIC
    4: (0xE3, 0x00, 0x39),  # LEGENDARY
}


ROWS = 3
COLS = 7
RUNES_PER_PAGE = ROWS * COLS


# ----------------------------------------------------
# CALCULS
# ----------------------------------------------------

def tier_multiplier(t):
    return 2 ** (t - 1)

def max_value(stat, tier):
    return BASE_STATS[stat] * tier_multiplier(tier)

def evaluate_stat(tier, value, stat):
    return (value / max_value(stat, tier)) * 100

def score_color(s):
    if s < 50: return "#FFFF55"
    if s < 80: return "#FFAA00"
    return "#FF5555"

def parse_rune_line(line):
    parts = line.strip().split()
    if not parts:
        return None

    try:
        tier = int(parts[0])
    except:
        return None

    stats = []
    i = 1
    while i < len(parts) - 1:
        try:
            val = float(parts[i].replace(",", "."))
            st = parts[i+1].upper()
            if st in BASE_STATS:
                stats.append((val, st))
        except:
            pass
        i += 2

    return tier, stats

def evaluate_rune(tier, stats):
    pct_list = []
    results = []
    for value, stat in stats:
        pct = evaluate_stat(tier, value, stat)
        pct_list.append(pct)
        results.append((stat, value, pct))

    if len(pct_list) == 1:
        pct_list.append(0)

    score = sum(pct_list) / 2
    return results, score

# ----------------------------------------------------
# OCR SIMPLIFIÉ
# ----------------------------------------------------

def get_rarity_offset(first_stat):
    """
    Retourne les coords DX,DY,W,H selon la stat primaire.
    Si inconnue → fallback DAMAGE (le plus standard)
    """
    return RARITY_OFFSETS.get(first_stat, (560, -295, 115, 35))

def autocorrect_stat_value(value, stat, tier):
    """
    Corrige les valeurs OCR incorrectes (ex: 79 => 0.79)
    en utilisant le maximum théorique de la stat pour ce tier.
    """
    max_val = max_value(stat, tier)

    # Si déjà OK, aucune correction
    if value <= max_val:
        return value

    corrected = value

    # Tant que la valeur est beaucoup trop grande → diviser par 10
    # Nous utilisons un facteur 1.5 pour éviter les faux positifs
    while corrected > max_val * 1.5:
        corrected /= 10

    return corrected

def color_distance(c1, c2):
    """Distance euclidienne entre 2 couleurs RGB."""
    return sqrt(
        (c1[0] - c2[0]) ** 2 +
        (c1[1] - c2[1]) ** 2 +
        (c1[2] - c2[2]) ** 2
    )


def detect_tier_from_color(img):
    """Détecte la rareté en analysant les pixels du panneau."""

    img = img.resize((60, 20))  # Réduction pour vitesse + moyennage naturel
    pixels = img.load()

    # Couleur moyenne de l’image
    r_total = g_total = b_total = 0
    total = img.width * img.height

    for x in range(img.width):
        for y in range(img.height):
            r, g, b = pixels[x, y][:3]
            r_total += r
            g_total += g
            b_total += b

    avg_color = (
        r_total // total,
        g_total // total,
        b_total // total
    )

    # Comparaison avec les couleurs officielles
    best_tier = None
    best_dist = 99999

    for tier, ref in RARITY_COLORS.items():
        d = color_distance(avg_color, ref)
        if d < best_dist:
            best_dist = d
            best_tier = tier

    return best_tier


def preprocess_rarity(img):
    big = img.resize((img.width * 2, img.height * 2), Image.NEAREST)
    return ImageOps.grayscale(big)

def preprocess_stats(img):
    big = img.resize((img.width * 2, img.height * 2), Image.BICUBIC)
    gray = ImageOps.grayscale(big)
    return ImageOps.autocontrast(gray, cutoff=1)

def ocr_image_preprocessed(img, mode="rarity"):
    if mode == "rarity":
        proc = preprocess_rarity(img)
        return pytesseract.image_to_string(proc, config="--psm 11")
    else:
        proc = preprocess_stats(img)
        return pytesseract.image_to_string(proc, config="--psm 6")

def detect_tier_from_text(txt):
    t = txt.upper().replace("\n", "")
    if "LEGEND" in t: return 4
    if "EPIC" in t: return 3
    if "RARE" in t: return 2
    if "COMMON" in t or "COMMUN" in t: return 1
    return None


# DEBUG OCR
def debug_ocr(img, name):
    path = os.path.join(DEBUG_DIR, f"{name}.png")
    img.save(path)
    print(f"[DEBUG] Saved {path}")
    text = pytesseract.image_to_string(img)
    print("OCR RESULT :", text)
    return text


# Nettoyage OCR stats
def detect_stats_from_text(text):
    text = text.upper().replace(",", ".")
    stats = []

    for line in text.split("\n"):
        l = line.strip()
        if not l.startswith("+"):
            continue

        parts = l.split()
        if len(parts) < 2:
            continue

        raw_value = parts[0].replace("+", "")
        cleaned = re.sub(r"[^0-9.]", "", raw_value)

        try:
            val = float(cleaned)
        except:
            continue

        name = " ".join(parts[1:])

        if "DAM" in name:
            s = "D"
        elif "RES" in name:
            s = "R"
        elif "MAX" in name:
            s = "M"
        elif "REG" in name:
            s = "H"
        elif "SPE" in name:
            s = "S"
        else:
            continue

        stats.append((val, s))

    return stats[:2]


# ----------------------------------------------------
# CAPTURE ÉCRAN
# ----------------------------------------------------

def capture_region(dx, dy, w, h):
    x, y = pyautogui.position()
    return pyautogui.screenshot(region=(x + dx, y + dy, w, h))


# ----------------------------------------------------
# INTERFACE
# ----------------------------------------------------

class RuneGridViewer:
    def __init__(self, root):
        self.root = root
        root.title("Rune Viewer")
        root.geometry("1200x820")
        root.config(bg="#1a1a1a")

        self.page = 0
        self.sort_desc = True
        self.mode = "grid"

        self.runes = self.load_runes()
        self.images = self.load_images()

        # Top Bar
        top = tk.Frame(root, bg="#1a1a1a")
        top.pack(fill="x")

        self.sort_btn = tk.Button(top, text="Trier par Score ↓",
                                  font=("Arial", 12, "bold"),
                                  bg="#444444", fg="white", width=18,
                                  command=self.sort_by_score)
        self.sort_btn.pack(side="left", padx=20, pady=10)

        self.test_btn = tk.Button(top, text="Tester une rune",
                                  font=("Arial", 12, "bold"),
                                  bg="#444444", fg="white", width=18,
                                  command=self.open_tester)
        self.test_btn.pack(side="left", padx=20, pady=10)

        # Grille
        self.grid_frame = tk.Frame(root, bg="#1a1a1a")
        self.grid_frame.pack(expand=True)

        self.nav_grid = tk.Frame(root, bg="#1a1a1a")
        self.nav_grid.pack(fill="x", pady=20)

        tk.Button(self.nav_grid, text="<< PAGE PRÉCÉDENTE",
                  font=("Arial", 14, "bold"),
                  bg="#333333", fg="white", width=20,
                  command=self.prev_page).pack(side="left", padx=40)

        tk.Button(self.nav_grid, text="PAGE SUIVANTE >>",
                  font=("Arial", 14, "bold"),
                  bg="#333333", fg="white", width=20,
                  command=self.next_page).pack(side="right", padx=40)

        # Zone test (cachée)
        self.test_frame = tk.Frame(root, bg="#1a1a1a")
        self.nav_test = tk.Frame(root, bg="#1a1a1a")

        self.test_initialized = False
        self.test_tier = None
        self.test_stats = []

        self.display_page()


    # ---------------------------------------------
    # CHARGEMENT
    # ---------------------------------------------
    def load_runes(self):
        lst = []
        if not os.path.exists(RUNES_FILE): return lst

        with open(RUNES_FILE, "r", encoding="utf-8") as f:
            for line in f:
                parsed = parse_rune_line(line)
                if parsed:
                    tier, stats_raw = parsed
                    results, score = evaluate_rune(tier, stats_raw)
                    lst.append((tier, results, score))
        return lst

    def load_images(self):
        imgs = []
        for i in range(4):
            path = os.path.join(RUNES_DIR, f"rpg_rune_tier_{i}.png")
            try:
                img = Image.open(path).resize((100, 100), Image.NEAREST)
            except Exception:
                create_placeholder_rune(path, i + 1)
                img = Image.open(path).resize((100, 100), Image.NEAREST)
            imgs.append(ImageTk.PhotoImage(img))
        return imgs

    # ---------------------------------------------
    # GRILLE
    # ---------------------------------------------
    def clear_grid(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()

    def create_rune_card(self, parent, tier, results, score, rune_index=None):
        frame = tk.Frame(parent, bg="#1a1a1a")

        # Image de rune
        tk.Label(frame, image=self.images[tier - 1], bg="#1a1a1a").pack()

        # Stats
        for st, val, pct in results:
            tk.Label(
                frame,
                text=f"{STAT_NAME[st]}: {val:.2f} ({pct:.0f}%)",
                fg=STAT_COLOR[st], bg="#1a1a1a",
                font=("Arial", 11, "bold")
            ).pack()

        # Score
        tk.Label(
            frame,
            text=f"{score:.1f}%",
            fg=score_color(score), bg="#1a1a1a",
            font=("Arial", 16, "bold")
        ).pack(pady=5)

        # --- Bouton SUPPRIMER ---
        if rune_index is not None:
            delete_btn = tk.Button(
                frame,
                text=" X ",
                font=("Arial", 12, "bold"),
                bg="#aa0000",
                fg="white",
                width=3,
                height=1,
                command=lambda idx=rune_index: self.delete_rune(idx)
            )
            delete_btn.pack(pady=5)

        return frame

    def display_page(self):
        if self.mode != "grid":
            return

        self.clear_grid()

        start = self.page * RUNES_PER_PAGE
        page = self.runes[start:start + RUNES_PER_PAGE]

        r = c = 0
        for i, (tier, results, score) in enumerate(page):
            global_index = start + i  # index total dans self.runes

            card = self.create_rune_card(
                self.grid_frame, tier, results, score,
                rune_index=global_index
            )
            card.grid(row=r, column=c, padx=20, pady=20)

            c += 1
            if c == COLS:
                c = 0
                r += 1

    # ---------------------------------------------
    # TRI
    # ---------------------------------------------

    def delete_rune(self, rune_index):
        """Supprime une rune du programme + du fichier runes.txt"""

        # On supprime la rune dans la liste interne
        if 0 <= rune_index < len(self.runes):
            self.runes.pop(rune_index)

        # Réécriture du fichier avec les runes restantes
        with open(RUNES_FILE, "w", encoding="utf-8") as f:
            for tier, results, score in self.runes:
                # reconstruire la ligne format :  tier val1 stat1 val2 stat2
                line = [str(tier)]
                for st, val, pct in results:
                    line.append(str(val))
                    line.append(st)
                f.write(" ".join(line) + "\n")

        # Rafraîchir la page
        self.display_page()

    def sort_by_score(self):
        self.runes.sort(key=lambda x: x[2], reverse=self.sort_desc)
        self.sort_desc = not self.sort_desc
        self.sort_btn.config(text=f"Trier par Score {'↓' if self.sort_desc else '↑'}")
        self.page = 0
        self.display_page()

    # ---------------------------------------------
    # NAVIGATION
    # ---------------------------------------------
    def next_page(self):
        if self.mode != "grid": return
        if (self.page+1) * RUNES_PER_PAGE < len(self.runes):
            self.page += 1
            self.display_page()

    def prev_page(self):
        if self.mode != "grid": return
        if self.page > 0:
            self.page -= 1
            self.display_page()


    # ---------------------------------------------
    # MODE TEST OCR
    # ---------------------------------------------

    def open_tester(self):
        if self.mode == "test":
            return self.back_to_grid()

        self.mode = "test"
        self.grid_frame.pack_forget()
        self.nav_grid.pack_forget()

        if not self.test_initialized:
            self.init_test_ui()
            self.test_initialized = True

        self.test_frame.pack(expand=True)
        self.nav_test.pack(fill="x", pady=20)
        self.test_btn.config(text="Retour")

    def back_to_grid(self):
        self.mode = "grid"
        self.test_frame.pack_forget()
        self.nav_test.pack_forget()
        self.grid_frame.pack(expand=True)
        self.nav_grid.pack(fill="x")
        self.test_btn.config(text="Tester une rune")
        self.display_page()

    def init_test_ui(self):
        lbl = tk.Label(self.test_frame, text="Clique sur 'Capturer la rune' et place la souris sur la rune (2s)",
                       fg="white", bg="#1a1a1a", font=("Arial", 13))
        lbl.pack(pady=15)

        btn = tk.Button(self.test_frame, text="Capturer la rune",
                        font=("Arial", 13, "bold"), bg="#444444",
                        fg="white", width=20, height=2,
                        command=self.start_capture)
        btn.pack()

        self.test_card_frame = tk.Frame(self.test_frame, bg="#1a1a1a")
        self.test_card_frame.pack(pady=30)

        self.test_status = tk.Label(self.test_frame, text="En attente...",
                                    fg="#00FFFF", bg="#1a1a1a", font=("Arial", 12))
        self.test_status.pack()

        tk.Button(self.nav_test, text="GARDER", font=("Arial",12,"bold"),
                  bg="#225522", fg="white", width=12,
                  command=self.keep_test_rune).pack(side="left", padx=40)

        tk.Button(self.nav_test, text="JETER", font=("Arial",12,"bold"),
                  bg="#552222", fg="white", width=12,
                  command=self.reset_test_view).pack(side="right", padx=40)

    def start_capture(self):
        self.test_status.config(text="Capture dans 2s...")
        self.root.after(2000, self.capture_rune)

    def capture_rune(self):
        if not TESSERACT_AVAILABLE:
            self.test_status.config(
                text="Tesseract introuvable.\nAjoute Tesseract au PATH ou dans le dossier tesseract."
            )
            return

        stats_img = capture_region(85, -100, 275, 60)
        stats_img.save(os.path.join(DEBUG_DIR, "capture_stats.png"))
        stats_text = ocr_image_preprocessed(stats_img, mode="stats")
        raw_stats = detect_stats_from_text(stats_text)

        # Pas de stats = impossible d'estimer l’offset de rareté
        if not raw_stats:
            self.test_status.config(
                text="Impossible de lire les stats.\nVoir debug/capture_stats.png"
            )
            return

        primary_stat = raw_stats[0][1]
        dx, dy, w, h = get_rarity_offset(primary_stat)

        rarity_img = capture_region(dx, dy, w, h)
        rarity_img.save(os.path.join(DEBUG_DIR, "capture_rarity.png"))
        rarity_text = ocr_image_preprocessed(rarity_img, mode="rarity")

        tier = detect_tier_from_text(rarity_text)

        if tier is None:
            try:
                tier = detect_tier_from_color(rarity_img)
            except:
                tier = None

        # Clean UI
        for w in self.test_card_frame.winfo_children():
            w.destroy()

        if tier is None:
            self.test_status.config(
                text="Impossible de déterminer la rareté."
            )
            return

        corrected_stats = []
        for val, st in raw_stats:
            fixed = autocorrect_stat_value(val, st, tier)
            corrected_stats.append((fixed, st))

        # Stockage final
        self.test_tier = tier
        self.test_stats = corrected_stats

        results, score = evaluate_rune(tier, corrected_stats)
        card = self.create_rune_card(self.test_card_frame, tier, results, score)
        card.pack()

        self.test_status.config(text="Rune détectée !\nRésultat ci-dessus.")

    def keep_test_rune(self):
        if self.test_tier is None or not self.test_stats:
            self.test_status.config(text="Aucune rune.")
            return

        parts = [str(self.test_tier)]
        for val, st in self.test_stats:
            parts.append(str(val))
            parts.append(st)

        with open(RUNES_FILE, "a", encoding="utf-8") as f:
            f.write(" ".join(parts) + "\n")

        results, score = evaluate_rune(self.test_tier, self.test_stats)
        self.runes.append((self.test_tier, results, score))

        self.test_status.config(text="Rune sauvegardée !")

    def reset_test_view(self):
        for w in self.test_card_frame.winfo_children():
            w.destroy()
        self.test_tier = None
        self.test_stats = []
        self.test_status.config(text="Rune jetée.")


# ----------------------------------------------------
# MAIN
# ----------------------------------------------------


if __name__ == "__main__":
    root = tk.Tk()
    app = RuneGridViewer(root)
    root.mainloop()

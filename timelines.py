#!/usr/bin/env python3
"""
Timelines - Application Qt6 (PySide6)
Gestion multi-documents par onglets (.tml), titre, import image/PDF par
glisser-déposer ou parcourir, recadrage par les coins, cases presque carrées
(gras, centré, 8 par ligne, 12 caractères max/ligne) avec bouton d'ajout
dynamique, palette couleur/nom par clic droit, Annuler/Refaire, confirmation
à la fermeture uniquement en cas de modifications, et export A4 vertical.

Dépendance requise :
    pip install PySide6

Lancement :
    python3 timelines.py
"""

import json
import math
import re
import sys
import textwrap
from pathlib import Path

try:
    from PySide6.QtCore import (
        Qt,
        QSize,
        QRect,
        QRectF,
        QMarginsF,
        QSettings,
        QPoint,
        QTimer,
        QEvent,
    )
    from PySide6.QtGui import (
        QAction,
        QIcon,
        QPixmap,
        QImage,
        QPainter,
        QPen,
        QFont,
        QFontMetrics,
        QColor,
        QDragEnterEvent,
        QDropEvent,
        QKeySequence,
        QTextOption,
        QPdfWriter,
        QPageLayout,
        QPageSize,
    )
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtWidgets import (
        QApplication,
        QMainWindow,
        QWidget,
        QVBoxLayout,
        QHBoxLayout,
        QGridLayout,
        QLineEdit,
        QPlainTextEdit,
        QLabel,
        QPushButton,
        QComboBox,
        QFileDialog,
        QColorDialog,
        QMessageBox,
        QScrollArea,
        QFrame,
        QDialog,
        QDialogButtonBox,
        QMenu,
        QTabWidget,
    )
except ImportError:
    print(
        "Erreur : PySide6 n'est pas installé.\n"
        "Installez-le avec la commande : pip install PySide6",
        file=sys.stderr,
    )
    sys.exit(1)

EXTENSIONS_AUTORISEES = {".jpg", ".jpeg", ".png", ".pdf"}
EXTENSION_PROJET = ".tml"
CASES_PAR_LIGNE = 8
MAX_CARACTERES_PAR_LIGNE = 12

# Format A4 portrait à 300 DPI (210 x 297 mm)
A4_LARGEUR_PX = 2480
A4_HAUTEUR_PX = 3508

DOSSIER_SAUVEGARDE_DEFAUT = "./images/timelines"
MAX_FICHIERS_RECENTS = 10
MAX_HISTORIQUE = 100


def couleur_texte_contraste(couleur_hex: str) -> str:
    """Retourne noir ou blanc selon la luminosité de la couleur de fond."""
    c = QColor(couleur_hex)
    if not c.isValid():
        return "#111111"
    luminance = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return "#ffffff" if luminance < 140 else "#111111"


def icone_couleur(couleur_hex: str, taille: int = 14) -> QIcon:
    """Crée une petite icône carrée remplie de la couleur donnée."""
    pixmap = QPixmap(taille, taille)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(couleur_hex))
    painter.setPen(QPen(QColor("#555555"), 1))
    painter.drawRoundedRect(1, 1, taille - 2, taille - 2, 3, 3)
    painter.end()
    return QIcon(pixmap)


def formater_lignes_max_caracteres(
    texte: str, max_chars: int = MAX_CARACTERES_PAR_LIGNE
) -> str:
    """Découpe chaque paragraphe pour limiter chaque ligne à max_chars caractères."""
    lignes_resultat: list[str] = []
    for paragraphe in texte.splitlines():
        if not paragraphe.strip():
            lignes_resultat.append("")
        else:
            lignes_resultat.extend(
                textwrap.wrap(
                    paragraphe,
                    width=max_chars,
                    break_long_words=True,
                    break_on_hyphens=False,
                )
            )
    return "\n".join(lignes_resultat)


class DialoguePreferences(QDialog):
    """Boîte de dialogue permettant de configurer le chemin de sauvegarde par défaut."""

    def __init__(self, chemin_actuel: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Préférences")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        label = QLabel("Dossier de sauvegarde par défaut :")
        layout.addWidget(label)

        ligne_chemin = QHBoxLayout()
        self.champ_dossier = QLineEdit(chemin_actuel)
        self.bouton_parcourir = QPushButton("Parcourir...")
        self.bouton_parcourir.clicked.connect(self._choisir_dossier)

        ligne_chemin.addWidget(self.champ_dossier)
        ligne_chemin.addWidget(self.bouton_parcourir)
        layout.addLayout(ligne_chemin)

        boutons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        layout.addWidget(boutons)

    def _choisir_dossier(self):
        dossier = QFileDialog.getExistingDirectory(
            self, "Choisir le dossier de sauvegarde", self.champ_dossier.text()
        )
        if dossier:
            self.champ_dossier.setText(dossier)

    def chemin_selectionne(self) -> str:
        return self.champ_dossier.text().strip() or DOSSIER_SAUVEGARDE_DEFAUT


class DialogueNouvelleCouleur(QDialog):
    """Boîte de dialogue pour associer un nom et une couleur dans le fichier."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nouvelle couleur")
        self.setMinimumWidth(340)
        self._couleur = QColor("#ffd966")

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        layout.addWidget(QLabel("Nom associé à la couleur :"))
        self.champ_nom = QLineEdit()
        self.champ_nom.setPlaceholderText("Ex. : Intro, Refrain, Pont...")
        layout.addWidget(self.champ_nom)

        ligne_couleur = QHBoxLayout()
        self.apercu_couleur = QLabel()
        self.apercu_couleur.setFixedSize(28, 28)
        self._maj_apercu()

        self.bouton_choisir = QPushButton("Choisir une couleur...")
        self.bouton_choisir.clicked.connect(self._choisir_couleur)

        ligne_couleur.addWidget(self.apercu_couleur)
        ligne_couleur.addWidget(self.bouton_choisir)
        ligne_couleur.addStretch()
        layout.addLayout(ligne_couleur)

        boutons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        boutons.accepted.connect(self._valider)
        boutons.rejected.connect(self.reject)
        layout.addWidget(boutons)

    def _maj_apercu(self):
        self.apercu_couleur.setStyleSheet(
            f"background-color: {self._couleur.name()}; "
            "border: 1px solid #666666; border-radius: 4px;"
        )

    def _choisir_couleur(self):
        couleur = QColorDialog.getColor(self._couleur, self, "Choisir une couleur")
        if couleur.isValid():
            self._couleur = couleur
            self._maj_apercu()

    def _valider(self):
        if not self.champ_nom.text().strip():
            QMessageBox.warning(
                self, "Nom manquant", "Veuillez saisir un nom pour cette couleur."
            )
            self.champ_nom.setFocus()
            return
        self.accept()

    def resultat(self) -> tuple[str, str]:
        return self.champ_nom.text().strip(), self._couleur.name()


class CanevasRecadrage(QWidget):
    """Zone interactive de recadrage avec poignées aux 4 coins et déplacement du cadre."""

    TAILLE_POIGNEE = 14
    RAYON_DETECTION = 18
    TAILLE_MIN_NORM = 0.02

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self._pixmap = pixmap
        self._sel: list[float] | None = [0.05, 0.05, 0.95, 0.95]

        self._mode: str | None = None  # "coin", "deplacer", "nouveau"
        self._coin_actif: str | None = None  # "tl", "tr", "bl", "br"
        self._coin_survole: str | None = None
        self._debut_norm: tuple[float, float] | None = None
        self._sel_depart: list[float] | None = None

        self.setMinimumSize(640, 440)
        self.setMouseTracking(True)

    def _calculer_rect_image(self) -> QRect:
        if self._pixmap.isNull():
            return QRect()
        taille = self._pixmap.size().scaled(
            self.size() - QSize(28, 28), Qt.AspectRatioMode.KeepAspectRatio
        )
        x = (self.width() - taille.width()) // 2
        y = (self.height() - taille.height()) // 2
        return QRect(x, y, taille.width(), taille.height())

    def _point_vers_norm(self, pt: QPoint, r: QRect) -> tuple[float, float]:
        nx = (pt.x() - r.left()) / max(1, r.width())
        ny = (pt.y() - r.top()) / max(1, r.height())
        return max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny))

    def _rect_selection_widget(self, r: QRect) -> QRect | None:
        if self._sel is None or r.isNull():
            return None
        x1, y1, x2, y2 = self._sel
        left = r.left() + int(round(x1 * r.width()))
        top = r.top() + int(round(y1 * r.height()))
        right = r.left() + int(round(x2 * r.width()))
        bottom = r.top() + int(round(y2 * r.height()))
        return QRect(QPoint(left, top), QPoint(right, bottom)).normalized()

    def _coin_sous_curseur(self, pt: QPoint, r: QRect) -> str | None:
        sel = self._rect_selection_widget(r)
        if sel is None:
            return None
        coins = {
            "tl": sel.topLeft(),
            "tr": sel.topRight(),
            "bl": sel.bottomLeft(),
            "br": sel.bottomRight(),
        }
        meilleur_coin = None
        meilleure_dist = self.RAYON_DETECTION + 1
        for nom, c in coins.items():
            dist = max(abs(pt.x() - c.x()), abs(pt.y() - c.y()))
            if dist <= self.RAYON_DETECTION and dist < meilleure_dist:
                meilleure_dist = dist
                meilleur_coin = nom
        return meilleur_coin

    def _maj_curseur(self, pt: QPoint):
        r = self._calculer_rect_image()
        coin = self._coin_sous_curseur(pt, r)
        if coin != self._coin_survole:
            self._coin_survole = coin
            self.update()

        if coin in ("tl", "br"):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            return
        if coin in ("tr", "bl"):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
            return

        sel = self._rect_selection_widget(r)
        if sel is not None and sel.contains(pt):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            return

        self.setCursor(Qt.CursorShape.CrossCursor)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        r = self._calculer_rect_image()
        if r.isNull():
            return

        pt = event.position().toPoint()
        coin = self._coin_sous_curseur(pt, r)
        sel = self._rect_selection_widget(r)

        if coin is not None and self._sel is not None:
            self._mode = "coin"
            self._coin_actif = coin
        elif sel is not None and sel.contains(pt) and self._sel is not None:
            self._mode = "deplacer"
            self._debut_norm = self._point_vers_norm(pt, r)
            self._sel_depart = list(self._sel)
        else:
            self._mode = "nouveau"
            nx, ny = self._point_vers_norm(pt, r)
            self._debut_norm = (nx, ny)
            self._sel = [nx, ny, nx, ny]

        self.update()

    def mouseMoveEvent(self, event):
        pt = event.position().toPoint()
        r = self._calculer_rect_image()
        if r.isNull():
            return

        if self._mode is None:
            self._maj_curseur(pt)
            return

        nx, ny = self._point_vers_norm(pt, r)

        if self._mode == "coin" and self._sel is not None and self._coin_actif:
            x1, y1, x2, y2 = self._sel
            m = self.TAILLE_MIN_NORM
            if self._coin_actif == "tl":
                x1 = min(nx, x2 - m)
                y1 = min(ny, y2 - m)
            elif self._coin_actif == "tr":
                x2 = max(nx, x1 + m)
                y1 = min(ny, y2 - m)
            elif self._coin_actif == "bl":
                x1 = min(nx, x2 - m)
                y2 = max(ny, y1 + m)
            elif self._coin_actif == "br":
                x2 = max(nx, x1 + m)
                y2 = max(ny, y1 + m)
            self._sel = [
                max(0.0, x1),
                max(0.0, y1),
                min(1.0, x2),
                min(1.0, y2),
            ]
            self.update()

        elif (
            self._mode == "deplacer"
            and self._debut_norm is not None
            and self._sel_depart is not None
        ):
            dx = nx - self._debut_norm[0]
            dy = ny - self._debut_norm[1]
            ox1, oy1, ox2, oy2 = self._sel_depart
            w = ox2 - ox1
            h = oy2 - oy1
            x1 = max(0.0, min(1.0 - w, ox1 + dx))
            y1 = max(0.0, min(1.0 - h, oy1 + dy))
            self._sel = [x1, y1, x1 + w, y1 + h]
            self.update()

        elif self._mode == "nouveau" and self._debut_norm is not None:
            sx, sy = self._debut_norm
            self._sel = [min(sx, nx), min(sy, ny), max(sx, nx), max(sy, ny)]
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._mode is not None:
            if self._sel is not None:
                x1, y1, x2, y2 = self._sel
                if (x2 - x1) < self.TAILLE_MIN_NORM or (y2 - y1) < self.TAILLE_MIN_NORM:
                    self._sel = None
            self._mode = None
            self._coin_actif = None
            self._debut_norm = None
            self._sel_depart = None
            self._maj_curseur(event.position().toPoint())
            self.update()

    def selection_normalisee(self) -> list[float] | None:
        if self._sel is None:
            return None
        x1, y1, x2, y2 = self._sel
        w = x2 - x1
        h = y2 - y1
        if w < self.TAILLE_MIN_NORM or h < self.TAILLE_MIN_NORM:
            return None
        return [x1, y1, w, h]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.fillRect(self.rect(), QColor("#222222"))

        r = self._calculer_rect_image()
        if r.isNull():
            return

        painter.drawPixmap(r, self._pixmap)

        sel = self._rect_selection_widget(r)
        if sel is not None and sel.width() >= 2 and sel.height() >= 2:
            voile = QColor(0, 0, 0, 135)
            painter.fillRect(
                QRect(r.left(), r.top(), r.width(), max(0, sel.top() - r.top())), voile
            )
            painter.fillRect(
                QRect(
                    r.left(),
                    sel.bottom() + 1,
                    r.width(),
                    max(0, r.bottom() - sel.bottom()),
                ),
                voile,
            )
            painter.fillRect(
                QRect(r.left(), sel.top(), max(0, sel.left() - r.left()), sel.height()),
                voile,
            )
            painter.fillRect(
                QRect(
                    sel.right() + 1,
                    sel.top(),
                    max(0, r.right() - sel.right()),
                    sel.height(),
                ),
                voile,
            )

            pen = QPen(QColor("#00a2ff"), 2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(sel)

            demi = self.TAILLE_POIGNEE // 2
            coins = {
                "tl": sel.topLeft(),
                "tr": sel.topRight(),
                "bl": sel.bottomLeft(),
                "br": sel.bottomRight(),
            }
            for nom, coin in coins.items():
                est_actif = nom in (self._coin_actif, self._coin_survole)
                painter.setPen(QPen(QColor("#005fa3"), 2))
                painter.setBrush(QColor("#00a2ff") if est_actif else QColor("#ffffff"))
                painter.drawRect(
                    coin.x() - demi,
                    coin.y() - demi,
                    self.TAILLE_POIGNEE,
                    self.TAILLE_POIGNEE,
                )


class DialogueRecadrage(QDialog):
    """Boîte de dialogue permettant de recadrer l'image avec ajustement par les coins."""

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Recadrer l'image")
        self.resize(820, 620)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        aide = QLabel(
            "Saisissez un coin pour ajuster le cadre, glissez à l'intérieur pour le déplacer, "
            "ou tracez un nouveau cadre à l'extérieur."
        )
        aide.setStyleSheet("color: #444444; font-size: 12px;")
        layout.addWidget(aide)

        self.canevas = CanevasRecadrage(pixmap, self)
        layout.addWidget(self.canevas, stretch=1)

        boutons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        boutons.button(QDialogButtonBox.StandardButton.Ok).setText("Recadrer")
        boutons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        boutons.accepted.connect(self._valider)
        boutons.rejected.connect(self.reject)
        layout.addWidget(boutons)

    def _valider(self):
        if self.canevas.selection_normalisee() is None:
            QMessageBox.information(
                self,
                "Aucune sélection",
                "Tracez d'abord un rectangle sur l'image pour définir le recadrage.",
            )
            return
        self.accept()

    def selection_normalisee(self) -> list[float] | None:
        return self.canevas.selection_normalisee()


class ZoneDepotMedia(QLabel):
    """Zone acceptant le glisser-déposer, l'aperçu et le recadrage d'une image ou d'un PDF."""

    def __init__(
        self,
        on_file_loaded=None,
        on_crop_requested=None,
        on_reset_crop_requested=None,
        on_clear_requested=None,
        parent=None,
    ):
        super().__init__(parent)
        self.on_file_loaded = on_file_loaded
        self.on_crop_requested = on_crop_requested
        self.on_reset_crop_requested = on_reset_crop_requested
        self.on_clear_requested = on_clear_requested

        self._pixmap_source: QPixmap | None = None
        self._pixmap_original: QPixmap | None = None
        self._rect_crop: list[float] | None = None
        self._pdf_doc = QPdfDocument(self)

        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAcceptDrops(True)
        self.setMinimumSize(420, 240)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._ouvrir_menu_contextuel)

        self._afficher_texte_initial()
        self._appliquer_style(survol=False)

    def pixmap_original(self) -> QPixmap | None:
        return self._pixmap_original

    def a_image(self) -> bool:
        return self._pixmap_source is not None and not self._pixmap_source.isNull()

    def est_recadree(self) -> bool:
        return self._rect_crop is not None

    def rect_crop(self) -> list[float] | None:
        return list(self._rect_crop) if self._rect_crop is not None else None

    def appliquer_crop_absolu(self, rect_norm: list[float] | None):
        self._rect_crop = list(rect_norm) if rect_norm is not None else None
        self._recalculer_pixmap_actif()
        self._mettre_a_jour_apercu()

    def appliquer_crop_relatif(self, rect_rel: list[float]):
        if self._rect_crop is None:
            nouveau = list(rect_rel)
        else:
            ox, oy, ow, oh = self._rect_crop
            rx, ry, rw, rh = rect_rel
            nouveau = [
                ox + rx * ow,
                oy + ry * oh,
                rw * ow,
                rh * oh,
            ]
        self.appliquer_crop_absolu(nouveau)

    def _recalculer_pixmap_actif(self):
        if self._pixmap_source is None or self._pixmap_source.isNull():
            self._pixmap_original = None
            return
        if self._rect_crop is None:
            self._pixmap_original = self._pixmap_source
            return

        x, y, w, h = self._rect_crop
        sw = self._pixmap_source.width()
        sh = self._pixmap_source.height()
        px = max(0, min(sw - 1, int(round(x * sw))))
        py = max(0, min(sh - 1, int(round(y * sh))))
        pw = max(1, min(sw - px, int(round(w * sw))))
        ph = max(1, min(sh - py, int(round(h * sh))))
        self._pixmap_original = self._pixmap_source.copy(px, py, pw, ph)

    def _ouvrir_menu_contextuel(self, pos: QPoint):
        menu = QMenu(self)

        if self.a_image():
            action_recadrer = QAction("Recadrer l'image...", menu)
            action_recadrer.triggered.connect(
                lambda: self.on_crop_requested() if self.on_crop_requested else None
            )
            menu.addAction(action_recadrer)

            if self.est_recadree():
                action_reset = QAction("Réinitialiser le recadrage", menu)
                action_reset.triggered.connect(
                    lambda: self.on_reset_crop_requested()
                    if self.on_reset_crop_requested
                    else None
                )
                menu.addAction(action_reset)

            menu.addSeparator()

            action_changer = QAction("Changer d'image...", menu)
            action_changer.triggered.connect(self.choisir_fichier)
            menu.addAction(action_changer)

            action_effacer = QAction("Effacer l'image", menu)
            action_effacer.triggered.connect(
                lambda: self.on_clear_requested() if self.on_clear_requested else None
            )
            menu.addAction(action_effacer)
        else:
            action_choisir = QAction("Choisir un fichier...", menu)
            action_choisir.triggered.connect(self.choisir_fichier)
            menu.addAction(action_choisir)

        menu.exec(self.mapToGlobal(pos))

    def _afficher_texte_initial(self):
        self.setPixmap(QPixmap())
        self.setText(
            "Glissez-déposez une image (.jpeg, .png) ou un .pdf ici\n"
            "ou cliquez pour parcourir"
        )

    def _appliquer_style(self, survol: bool):
        couleur_bordure = "#0078d7" if survol else "#888888"
        couleur_fond = "#eef6ff" if survol else "#f9f9f9"
        self.setStyleSheet(f"""
            QLabel {{
                border: 2px dashed {couleur_bordure};
                border-radius: 8px;
                background-color: {couleur_fond};
                color: #555555;
                font-size: 14px;
                padding: 12px;
            }}
        """)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls and Path(urls[0].toLocalFile()).suffix.lower() in EXTENSIONS_AUTORISEES:
                event.acceptProposedAction()
                self._appliquer_style(survol=True)
                return
        event.ignore()

    def dragLeaveEvent(self, event):
        self._appliquer_style(survol=False)

    def dropEvent(self, event: QDropEvent):
        self._appliquer_style(survol=False)
        urls = event.mimeData().urls()
        if urls:
            chemin = urls[0].toLocalFile()
            self.charger_fichier(chemin)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.choisir_fichier()

    def choisir_fichier(self):
        filtre = "Images et PDF (*.png *.jpg *.jpeg *.pdf)"
        chemin, _ = QFileDialog.getOpenFileName(
            self, "Sélectionner un fichier", "", filtre
        )
        if chemin:
            self.charger_fichier(chemin)

    def charger_fichier(
        self,
        chemin: str,
        silencieux: bool = False,
        rect_crop: list[float] | None = None,
    ) -> bool:
        path = Path(chemin)
        ext = path.suffix.lower()

        if not path.is_file() or ext not in EXTENSIONS_AUTORISEES:
            if not silencieux:
                QMessageBox.warning(
                    self,
                    "Format non supporté",
                    "Veuillez sélectionner un fichier au format .jpeg, .jpg, .png ou .pdf.",
                )
            return False

        erreur_detail = ""
        if ext == ".pdf":
            pixmap, erreur_detail = self._rendre_pdf(str(path))
        else:
            pixmap = QPixmap(str(path))

        if pixmap is None or pixmap.isNull():
            if not silencieux:
                message = f"Impossible de charger le fichier :\n{chemin}"
                if erreur_detail:
                    message += f"\n\nDétail : {erreur_detail}"
                QMessageBox.critical(self, "Erreur", message)
            return False

        self._pixmap_source = pixmap
        self._rect_crop = list(rect_crop) if rect_crop is not None else None
        self._recalculer_pixmap_actif()
        self._mettre_a_jour_apercu()

        if self.on_file_loaded:
            self.on_file_loaded(str(path))
        return True

    def reinitialiser(self):
        self._pixmap_source = None
        self._pixmap_original = None
        self._rect_crop = None
        self._pdf_doc.close()
        self._afficher_texte_initial()

    def _rendre_pdf(self, chemin: str) -> tuple[QPixmap | None, str]:
        erreur = self._pdf_doc.load(chemin)
        if erreur != QPdfDocument.Error.None_:
            return None, f"Erreur QtPdf ({erreur.name})"

        if self._pdf_doc.pageCount() == 0:
            return None, "Le document PDF ne contient aucune page."

        taille_points = self._pdf_doc.pagePointSize(0)
        taille_image = QSize(
            max(1, int(taille_points.width() * 3)),
            max(1, int(taille_points.height() * 3)),
        )
        image = self._pdf_doc.render(0, taille_image)
        if image.isNull():
            return None, "Le rendu de la première page a échoué."

        return QPixmap.fromImage(image), ""

    def _mettre_a_jour_apercu(self):
        if self._pixmap_original is None:
            return
        taille_disponible = self.size() - QSize(24, 24)
        if taille_disponible.width() <= 0 or taille_disponible.height() <= 0:
            return
        pixmap_redim = self._pixmap_original.scaled(
            taille_disponible,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(pixmap_redim)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._mettre_a_jour_apercu()


class CaseTexte(QFrame):
    """Case de texte presque carrée (gras, centré, 12 caractères max/ligne) avec menu clic droit."""

    def __init__(
        self,
        on_delete=None,
        on_insert_before=None,
        on_insert_after=None,
        get_palette=None,
        on_add_color=None,
        on_text_changed=None,
        on_color_changed=None,
        texte_initial: str = "",
        couleur_initiale: str | None = None,
        nom_couleur_initial: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.on_delete = on_delete
        self.on_insert_before = on_insert_before
        self.on_insert_after = on_insert_after
        self.get_palette = get_palette
        self.on_add_color = on_add_color
        self.on_text_changed = on_text_changed
        self.on_color_changed = on_color_changed
        self.couleur: str | None = None
        self.nom_couleur: str = ""

        self.setFixedSize(130, 125)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._ouvrir_menu_contextuel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 6)
        layout.setSpacing(2)

        barre_haut = QHBoxLayout()
        barre_haut.setContentsMargins(0, 0, 0, 0)

        self.label_compteur = QLabel("0 mot")
        self.label_compteur.setStyleSheet("color: #888888; font-size: 10px; border: none;")

        self.bouton_supprimer = QPushButton("✕")
        self.bouton_supprimer.setToolTip("Supprimer cette case")
        self.bouton_supprimer.setFixedSize(18, 18)
        self.bouton_supprimer.clicked.connect(self._supprimer)

        barre_haut.addWidget(self.label_compteur)
        barre_haut.addStretch()
        barre_haut.addWidget(self.bouton_supprimer)

        self.champ = QPlainTextEdit()
        self.champ.setPlaceholderText("Texte (~20 mots)...")
        self.champ.setUndoRedoEnabled(False)
        self.champ.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.champ.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.champ.document().setDocumentMargin(2)

        option_texte = QTextOption(Qt.AlignmentFlag.AlignCenter)
        option_texte.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.champ.document().setDefaultTextOption(option_texte)

        self._taille_police_px = self._calculer_taille_police_12_chars(largeur_utile=112)

        self.champ.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.champ.customContextMenuRequested.connect(
            lambda pos: self._ouvrir_menu_contextuel(self.champ.mapTo(self, pos))
        )

        self.label_couleur = QLabel("")
        self.label_couleur.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_couleur.setVisible(False)

        layout.addLayout(barre_haut)
        layout.addWidget(self.champ, stretch=1)
        layout.addWidget(self.label_couleur)

        if texte_initial:
            self.champ.setPlainText(texte_initial)
            self._mettre_a_jour_compteur()

        self.champ.textChanged.connect(self._sur_texte_modifie)
        self.definir_couleur(couleur_initiale, nom_couleur_initial, notifier=False)

    @staticmethod
    def _calculer_taille_police_12_chars(largeur_utile: int) -> int:
        echantillon = "A" * MAX_CARACTERES_PAR_LIGNE
        for taille in range(18, 8, -1):
            police = QFont("Monospace")
            police.setBold(True)
            police.setPixelSize(taille)
            if QFontMetrics(police).horizontalAdvance(echantillon) <= largeur_utile:
                return taille
        return 11

    def definir_couleur(
        self, couleur_hex: str | None, nom: str = "", notifier: bool = True
    ):
        change = (self.couleur != couleur_hex) or (
            self.nom_couleur != (nom if couleur_hex else "")
        )
        self.couleur = couleur_hex
        self.nom_couleur = nom if couleur_hex else ""

        fond = couleur_hex if couleur_hex else "#ffffff"
        texte = couleur_texte_contraste(fond) if couleur_hex else "#111111"
        secondaire = texte if couleur_hex else "#888888"

        self.setStyleSheet(f"""
            CaseTexte {{
                background-color: {fond};
                border: 1px solid #cccccc;
                border-radius: 6px;
            }}
        """)
        self.champ.setStyleSheet(
            f"background-color: transparent; color: {texte}; "
            f"border: none; font-family: Monospace; "
            f"font-size: {self._taille_police_px}px; font-weight: bold;"
        )
        self.label_compteur.setStyleSheet(
            f"color: {secondaire}; font-size: 10px; border: none; background: transparent;"
        )
        self.bouton_supprimer.setStyleSheet(f"""
            QPushButton {{
                border: none;
                border-radius: 3px;
                color: {secondaire};
                background: transparent;
                font-size: 10px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #ffe5e5;
                color: #cc0000;
            }}
        """)
        self.label_couleur.setStyleSheet(
            f"color: {secondaire}; font-size: 9px; font-style: italic; "
            "border: none; background: transparent;"
        )
        if self.nom_couleur:
            self.label_couleur.setText(self.nom_couleur)
            self.label_couleur.setVisible(True)
            self.setToolTip(f"Couleur : {self.nom_couleur}")
        else:
            self.label_couleur.clear()
            self.label_couleur.setVisible(False)
            self.setToolTip("")

        if notifier and change and self.on_color_changed:
            self.on_color_changed()

    def _ouvrir_menu_contextuel(self, pos: QPoint):
        menu = QMenu(self)

        palette = self.get_palette() if self.get_palette else []
        if palette:
            for item in palette:
                nom = item["nom"]
                couleur = item["couleur"]
                action = QAction(icone_couleur(couleur), nom, menu)
                action.setCheckable(True)
                action.setChecked(self.couleur == couleur and self.nom_couleur == nom)
                action.triggered.connect(
                    lambda checked=False, c=couleur, n=nom: self.definir_couleur(c, n)
                )
                menu.addAction(action)
            menu.addSeparator()

        action_nouvelle = QAction("+ Nouvelle couleur...", menu)
        action_nouvelle.triggered.connect(self._creer_nouvelle_couleur)
        menu.addAction(action_nouvelle)

        if self.couleur:
            action_retirer = QAction("Retirer la couleur", menu)
            action_retirer.triggered.connect(lambda: self.definir_couleur(None, ""))
            menu.addAction(action_retirer)

        menu.addSeparator()

        action_inserer_avant = QAction("Insérer une case avant", menu)
        action_inserer_avant.triggered.connect(self._inserer_avant)
        menu.addAction(action_inserer_avant)

        action_inserer_apres = QAction("Insérer une case après", menu)
        action_inserer_apres.triggered.connect(self._inserer_apres)
        menu.addAction(action_inserer_apres)

        menu.addSeparator()

        action_supprimer = QAction("Supprimer la case", menu)
        action_supprimer.triggered.connect(self._supprimer)
        menu.addAction(action_supprimer)

        menu.exec(self.mapToGlobal(pos))

    def _creer_nouvelle_couleur(self):
        dialogue = DialogueNouvelleCouleur(self)
        if dialogue.exec() == QDialog.DialogCode.Accepted:
            nom, couleur_hex = dialogue.resultat()
            if self.on_add_color:
                self.on_add_color(nom, couleur_hex)
            self.definir_couleur(couleur_hex, nom)

    def _sur_texte_modifie(self):
        self._mettre_a_jour_compteur()
        if self.on_text_changed:
            self.on_text_changed()

    def _mettre_a_jour_compteur(self):
        mots = len(self.champ.toPlainText().split())
        suffixe = "mot" if mots <= 1 else "mots"
        self.label_compteur.setText(f"{mots} {suffixe}")

    def _inserer_avant(self):
        if self.on_insert_before:
            self.on_insert_before(self)

    def _inserer_apres(self):
        if self.on_insert_after:
            self.on_insert_after(self)

    def _supprimer(self):
        if self.on_delete:
            self.on_delete(self)

    def texte(self) -> str:
        return self.champ.toPlainText().strip()

    def vers_dict(self) -> dict:
        return {
            "texte": self.texte(),
            "couleur": self.couleur,
            "nom_couleur": self.nom_couleur,
        }

    def vers_dict_brut(self) -> dict:
        return {
            "texte": self.champ.toPlainText(),
            "couleur": self.couleur,
            "nom_couleur": self.nom_couleur,
        }


class OngletDocument(QWidget):
    """Contenu complet d'un document Timelines dans un onglet."""

    def __init__(
        self,
        get_dossier_sauvegarde,
        on_fichier_enregistre=None,
        on_etat_change=None,
        parent=None,
    ):
        super().__init__(parent)
        self.get_dossier_sauvegarde = get_dossier_sauvegarde
        self.on_fichier_enregistre = on_fichier_enregistre
        self.on_etat_change = on_etat_change

        self.fichier_courant: str | None = None
        self.cases: list[CaseTexte] = []
        self.palette_couleurs: list[dict[str, str]] = []
        self._etat_sauvegarde: dict | None = None

        # Historique Annuler / Refaire propre à l'onglet
        self._historique: list[dict] = []
        self._index_historique: int = -1
        self._en_restauration: bool = False
        self._timer_saisie = QTimer(self)
        self._timer_saisie.setSingleShot(True)
        self._timer_saisie.setInterval(450)
        self._timer_saisie.timeout.connect(self._enregistrer_etat_historique)

        self._construire_interface()
        self.ajouter_case(enregistrer_historique=False)
        self._marquer_comme_sauvegarde()
        self._reinitialiser_historique()

    def eventFilter(self, obj, event):
        if obj is self.champ_titre and event.type() == QEvent.Type.ShortcutOverride:
            if (
                event.key() in (Qt.Key.Key_Z, Qt.Key.Key_Y)
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier
            ):
                event.ignore()
                return True
        return super().eventFilter(obj, event)

    def _construire_interface(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setSpacing(12)
        layout_principal.setContentsMargins(16, 16, 16, 16)

        # 1. Champ Titre en haut
        self.champ_titre = QLineEdit()
        self.champ_titre.setPlaceholderText("Saisissez un titre ici...")
        self.champ_titre.setStyleSheet("font-size: 16px; padding: 8px;")
        self.champ_titre.textChanged.connect(self._sur_titre_modifie)
        self.champ_titre.installEventFilter(self)
        layout_principal.addWidget(self.champ_titre)

        # 2. Zone de glisser-déposer + aperçu au centre
        self.zone_media = ZoneDepotMedia(
            on_file_loaded=self._sur_fichier_charge,
            on_crop_requested=self.recadrer_image,
            on_reset_crop_requested=self.reinitialiser_recadrage,
            on_clear_requested=self._effacer_media,
        )
        layout_principal.addWidget(self.zone_media, stretch=2)

        # 3. Barre de sélection par chemin
        layout_chemin = QHBoxLayout()
        self.champ_chemin = QLineEdit()
        self.champ_chemin.setPlaceholderText(
            "Chemin du fichier (.jpeg, .png, .pdf)..."
        )
        self.champ_chemin.setReadOnly(True)

        self.bouton_parcourir = QPushButton("Parcourir...")
        self.bouton_parcourir.clicked.connect(self.zone_media.choisir_fichier)

        self.bouton_effacer = QPushButton("Effacer")
        self.bouton_effacer.clicked.connect(self._effacer_media)
        self.bouton_effacer.setEnabled(False)

        layout_chemin.addWidget(self.champ_chemin)
        layout_chemin.addWidget(self.bouton_parcourir)
        layout_chemin.addWidget(self.bouton_effacer)
        layout_principal.addLayout(layout_chemin)

        # 4. Section des cases de texte en grille (8 par ligne)
        label_cases = QLabel(
            f"Cases de texte ({CASES_PAR_LIGNE} par ligne — clic droit pour options)"
        )
        label_cases.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout_principal.addWidget(label_cases)

        self.zone_scroll = QScrollArea()
        self.zone_scroll.setWidgetResizable(True)
        self.zone_scroll.setMinimumHeight(160)
        self.zone_scroll.setStyleSheet(
            "QScrollArea { border: 1px solid #dddddd; border-radius: 6px; }"
        )

        self.conteneur_cases = QWidget()
        self.layout_cases = QGridLayout(self.conteneur_cases)
        self.layout_cases.setContentsMargins(10, 10, 10, 10)
        self.layout_cases.setSpacing(8)
        self.layout_cases.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )

        self.bouton_ajouter_case = QPushButton("+\nAjouter une case")
        self.bouton_ajouter_case.setFixedSize(130, 125)
        self.bouton_ajouter_case.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_ajouter_case.setStyleSheet("""
            QPushButton {
                background-color: #f5f9ff;
                color: #0078d7;
                border: 2px dashed #88b8e6;
                border-radius: 6px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #e6f2ff;
                border-color: #0078d7;
            }
        """)
        self.bouton_ajouter_case.clicked.connect(lambda: self.ajouter_case())

        self.zone_scroll.setWidget(self.conteneur_cases)
        layout_principal.addWidget(self.zone_scroll, stretch=1)

        # 5. Barre d'exportation A4 en bas
        layout_export = QHBoxLayout()
        layout_export.addStretch()
        self.bouton_exporter = QPushButton("Exporter en A4 (PNG / JPEG / PDF)...")
        self.bouton_exporter.setStyleSheet("""
            QPushButton {
                background-color: #0078d7;
                color: white;
                font-weight: bold;
                font-size: 13px;
                padding: 8px 18px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005fa3;
            }
        """)
        self.bouton_exporter.clicked.connect(self.exporter_a4)
        layout_export.addWidget(self.bouton_exporter)
        layout_principal.addLayout(layout_export)

    def _notifier_etat(self):
        if self.on_etat_change:
            self.on_etat_change(self)

    def _marquer_comme_sauvegarde(self):
        self._etat_sauvegarde = self._capturer_etat()

    def est_modifie(self) -> bool:
        """Retourne True uniquement s'il y a eu des modifications depuis la dernière sauvegarde."""
        if self._etat_sauvegarde is None:
            return False
        return self._capturer_etat() != self._etat_sauvegarde

    def nom_onglet(self) -> str:
        if self.fichier_courant:
            base = Path(self.fichier_courant).name
        else:
            titre = self.champ_titre.text().strip()
            if titre:
                base = titre[:24] + ("…" if len(titre) > 24 else "")
            else:
                base = "Sans titre"
        return f"{base} *" if self.est_modifie() else base

    def peut_annuler(self) -> bool:
        return self._index_historique > 0 or self._timer_saisie.isActive()

    def peut_refaire(self) -> bool:
        return self._index_historique < len(self._historique) - 1

    # --- Recadrage ---

    def recadrer_image(self):
        pixmap = self.zone_media.pixmap_original()
        if pixmap is None or pixmap.isNull():
            return
        dialogue = DialogueRecadrage(pixmap, self)
        if dialogue.exec() == QDialog.DialogCode.Accepted:
            sel = dialogue.selection_normalisee()
            if sel is not None:
                self._valider_saisie_en_cours()
                self.zone_media.appliquer_crop_relatif(sel)
                self._enregistrer_etat_historique()

    def reinitialiser_recadrage(self):
        if not self.zone_media.est_recadree():
            return
        self._valider_saisie_en_cours()
        self.zone_media.appliquer_crop_absolu(None)
        self._enregistrer_etat_historique()

    # --- Historique Annuler / Refaire ---

    def _capturer_etat(self) -> dict:
        return {
            "titre": self.champ_titre.text(),
            "chemin_media": self.champ_chemin.text(),
            "crop": self.zone_media.rect_crop(),
            "couleurs": [dict(c) for c in self.palette_couleurs],
            "cases": [case.vers_dict_brut() for case in self.cases],
        }

    def _reinitialiser_historique(self):
        self._timer_saisie.stop()
        self._historique = [self._capturer_etat()]
        self._index_historique = 0
        self._notifier_etat()

    def _valider_saisie_en_cours(self):
        if self._timer_saisie.isActive():
            self._timer_saisie.stop()
            self._enregistrer_etat_historique()

    def _sur_titre_modifie(self):
        self._planifier_sauvegarde_historique()
        self._notifier_etat()

    def _planifier_sauvegarde_historique(self):
        if self._en_restauration:
            return
        self._timer_saisie.start()
        self._notifier_etat()

    def _enregistrer_etat_historique(self):
        if self._en_restauration:
            return
        etat = self._capturer_etat()
        if (
            0 <= self._index_historique < len(self._historique)
            and self._historique[self._index_historique] == etat
        ):
            self._notifier_etat()
            return

        self._historique = self._historique[: self._index_historique + 1]
        self._historique.append(etat)
        if len(self._historique) > MAX_HISTORIQUE:
            self._historique.pop(0)
        self._index_historique = len(self._historique) - 1
        self._notifier_etat()

    def _restaurer_etat(self, etat: dict):
        self._en_restauration = True
        self._timer_saisie.stop()
        try:
            if self.champ_titre.text() != etat["titre"]:
                self.champ_titre.setText(etat["titre"])

            self.palette_couleurs = [dict(c) for c in etat["couleurs"]]

            chemin_media = etat["chemin_media"]
            rect_crop = etat.get("crop")
            if chemin_media != self.champ_chemin.text():
                if not chemin_media:
                    self._effacer_media(enregistrer_historique=False)
                else:
                    if not self.zone_media.charger_fichier(
                        chemin_media, silencieux=True, rect_crop=rect_crop
                    ):
                        self.zone_media.reinitialiser()
                        self.champ_chemin.setText(chemin_media)
                        self.bouton_effacer.setEnabled(True)
            elif self.zone_media.a_image():
                self.zone_media.appliquer_crop_absolu(rect_crop)

            self._vider_toutes_les_cases()
            for element in etat["cases"]:
                self.ajouter_case(
                    texte_initial=element["texte"],
                    couleur_initiale=element["couleur"],
                    nom_couleur_initial=element["nom_couleur"],
                    donner_focus=False,
                    enregistrer_historique=False,
                )
            self._reorganiser_grille()
        finally:
            self._en_restauration = False
        self._notifier_etat()

    def annuler(self):
        self._valider_saisie_en_cours()
        if self._index_historique > 0:
            self._index_historique -= 1
            self._restaurer_etat(self._historique[self._index_historique])

    def refaire(self):
        if self._timer_saisie.isActive():
            self._timer_saisie.stop()
        if self._index_historique < len(self._historique) - 1:
            self._index_historique += 1
            self._restaurer_etat(self._historique[self._index_historique])

    # --- Palette couleur/nom ---

    def _obtenir_palette(self) -> list[dict[str, str]]:
        return self.palette_couleurs

    def _enregistrer_couleur_palette(self, nom: str, couleur_hex: str):
        self._valider_saisie_en_cours()
        for item in self.palette_couleurs:
            if item["nom"].lower() == nom.lower():
                item["nom"] = nom
                item["couleur"] = couleur_hex
                return
        self.palette_couleurs.append({"nom": nom, "couleur": couleur_hex})

    def _sur_couleur_case_modifiee(self):
        self._valider_saisie_en_cours()
        self._enregistrer_etat_historique()

    # --- Chargement / Sauvegarde ---

    def charger_depuis_fichier(self, chemin: str) -> bool:
        path = Path(chemin)
        if not path.is_file():
            QMessageBox.warning(
                self,
                "Fichier introuvable",
                f"Le fichier n'existe plus :\n{chemin}",
            )
            return False

        try:
            with open(path, "r", encoding="utf-8") as f:
                donnees = json.load(f)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Erreur de lecture",
                f"Impossible d'ouvrir le projet :\n{chemin}\n\n{exc}",
            )
            return False

        self._en_restauration = True
        try:
            self.champ_titre.setText(donnees.get("titre", ""))

            self.palette_couleurs = []
            for item in donnees.get("couleurs", []):
                if isinstance(item, dict) and "nom" in item and "couleur" in item:
                    self._enregistrer_couleur_palette(
                        str(item["nom"]), str(item["couleur"])
                    )

            chemin_media = donnees.get("chemin_media", "")
            rect_crop = donnees.get("crop")
            self._effacer_media(enregistrer_historique=False)
            if chemin_media:
                if not self.zone_media.charger_fichier(
                    chemin_media, silencieux=True, rect_crop=rect_crop
                ):
                    self.champ_chemin.setText(chemin_media)
                    QMessageBox.warning(
                        self,
                        "Média introuvable",
                        f"Le fichier média associé n'a pas pu être rechargé :\n{chemin_media}",
                    )

            self._vider_toutes_les_cases()
            cases_donnees = donnees.get("cases", [])
            if cases_donnees:
                for element in cases_donnees:
                    if isinstance(element, dict):
                        self.ajouter_case(
                            texte_initial=str(element.get("texte", "")),
                            couleur_initiale=element.get("couleur"),
                            nom_couleur_initial=str(element.get("nom_couleur", "")),
                            donner_focus=False,
                            enregistrer_historique=False,
                        )
                    else:
                        self.ajouter_case(
                            texte_initial=str(element),
                            donner_focus=False,
                            enregistrer_historique=False,
                        )
            else:
                self.ajouter_case(enregistrer_historique=False)

            self.fichier_courant = str(path)
            self._marquer_comme_sauvegarde()
        finally:
            self._en_restauration = False

        self._reinitialiser_historique()
        return True

    def enregistrer_projet(self) -> bool:
        if self.fichier_courant:
            return self._ecrire_projet(self.fichier_courant)
        return self.enregistrer_projet_sous()

    def enregistrer_projet_sous(self) -> bool:
        dossier = self.get_dossier_sauvegarde()
        dossier.mkdir(parents=True, exist_ok=True)

        titre_brut = self.champ_titre.text().strip() or "timeline"
        nom_defaut = re.sub(r"[^\w\- ]+", "", titre_brut).strip() or "timeline"
        chemin_defaut = str(dossier / f"{nom_defaut}{EXTENSION_PROJET}")

        chemin, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le projet sous",
            chemin_defaut,
            "Projets Timelines (*.tml)",
        )
        if not chemin:
            return False

        path = Path(chemin)
        if path.suffix.lower() != EXTENSION_PROJET:
            path = path.with_suffix(EXTENSION_PROJET)

        return self._ecrire_projet(str(path))

    def _ecrire_projet(self, chemin: str) -> bool:
        donnees = {
            "titre": self.champ_titre.text().strip(),
            "chemin_media": self.champ_chemin.text().strip(),
            "crop": self.zone_media.rect_crop(),
            "couleurs": self.palette_couleurs,
            "cases": [case.vers_dict() for case in self.cases],
        }
        try:
            path = Path(chemin)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(donnees, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Erreur de sauvegarde",
                f"Impossible d'enregistrer le projet :\n{chemin}\n\n{exc}",
            )
            return False

        self.fichier_courant = str(path)
        self._marquer_comme_sauvegarde()
        if self.on_fichier_enregistre:
            self.on_fichier_enregistre(str(path))
        self._notifier_etat()
        return True

    # --- Média ---

    def _sur_fichier_charge(self, chemin: str):
        if not self._en_restauration:
            self._valider_saisie_en_cours()
        self.champ_chemin.setText(chemin)
        self.bouton_effacer.setEnabled(True)
        if not self._en_restauration:
            self._enregistrer_etat_historique()
        else:
            self._notifier_etat()

    def _effacer_media(self, enregistrer_historique: bool = True):
        if enregistrer_historique and not self._en_restauration:
            self._valider_saisie_en_cours()
        self.zone_media.reinitialiser()
        self.champ_chemin.clear()
        self.bouton_effacer.setEnabled(False)
        if enregistrer_historique and not self._en_restauration:
            self._enregistrer_etat_historique()
        else:
            self._notifier_etat()

    # --- Cases de texte ---

    def ajouter_case(
        self,
        texte_initial: str = "",
        couleur_initiale: str | None = None,
        nom_couleur_initial: str = "",
        donner_focus: bool = True,
        index: int | None = None,
        enregistrer_historique: bool = True,
    ):
        if enregistrer_historique and not self._en_restauration:
            self._valider_saisie_en_cours()

        case = CaseTexte(
            on_delete=self.supprimer_case,
            on_insert_before=self.inserer_case_avant,
            on_insert_after=self.inserer_case_apres,
            get_palette=self._obtenir_palette,
            on_add_color=self._enregistrer_couleur_palette,
            on_text_changed=self._planifier_sauvegarde_historique,
            on_color_changed=self._sur_couleur_case_modifiee,
            texte_initial=texte_initial,
            couleur_initiale=couleur_initiale,
            nom_couleur_initial=nom_couleur_initial,
        )
        if index is None or index >= len(self.cases):
            self.cases.append(case)
        else:
            self.cases.insert(max(0, index), case)

        self._reorganiser_grille()
        if donner_focus:
            case.champ.setFocus()
        if enregistrer_historique and not self._en_restauration:
            self._enregistrer_etat_historique()

    def inserer_case_avant(self, case: CaseTexte):
        if case in self.cases:
            idx = self.cases.index(case)
            self.ajouter_case(index=idx)

    def inserer_case_apres(self, case: CaseTexte):
        if case in self.cases:
            idx = self.cases.index(case)
            self.ajouter_case(index=idx + 1)

    def supprimer_case(self, case: CaseTexte):
        self._valider_saisie_en_cours()
        if case in self.cases:
            self.cases.remove(case)
        self.layout_cases.removeWidget(case)
        case.deleteLater()
        self._reorganiser_grille()
        self._enregistrer_etat_historique()

    def _vider_toutes_les_cases(self):
        for case in self.cases:
            self.layout_cases.removeWidget(case)
            case.deleteLater()
        self.cases.clear()

    def _reorganiser_grille(self):
        self.layout_cases.removeWidget(self.bouton_ajouter_case)
        for case in self.cases:
            self.layout_cases.removeWidget(case)

        for index, case in enumerate(self.cases):
            ligne = index // CASES_PAR_LIGNE
            colonne = index % CASES_PAR_LIGNE
            self.layout_cases.addWidget(case, ligne, colonne)

        idx_bouton = len(self.cases)
        self.layout_cases.addWidget(
            self.bouton_ajouter_case,
            idx_bouton // CASES_PAR_LIGNE,
            idx_bouton % CASES_PAR_LIGNE,
        )

    # --- Exportation A4 vertical (PDF, PNG, JPEG) ---

    def exporter_a4(self):
        dossier = self.get_dossier_sauvegarde()
        dossier.mkdir(parents=True, exist_ok=True)

        titre_brut = self.champ_titre.text().strip() or "timeline"
        nom_defaut = re.sub(r"[^\w\- ]+", "", titre_brut).strip() or "timeline"

        filtres_ext = [
            ("Document PDF (*.pdf)", "pdf"),
            ("Image PNG (*.png)", "png"),
            ("Image JPEG (*.jpg *.jpeg)", "jpg"),
        ]
        correspondance_ext = dict(filtres_ext)

        dialogue = QFileDialog(self, "Exporter en A4 vertical", str(dossier))
        dialogue.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialogue.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialogue.setNameFilters([f for f, _ in filtres_ext])
        dialogue.setDefaultSuffix("pdf")
        dialogue.selectFile(f"{nom_defaut}.pdf")

        def appliquer_extension(filtre: str):
            nouvelle_ext = correspondance_ext.get(filtre)
            if not nouvelle_ext:
                if "PNG" in filtre:
                    nouvelle_ext = "png"
                elif "JPEG" in filtre:
                    nouvelle_ext = "jpg"
                else:
                    nouvelle_ext = "pdf"

            dialogue.setDefaultSuffix(nouvelle_ext)

            champ_nom = dialogue.findChild(QLineEdit, "fileNameEdit")
            if champ_nom is None:
                champs = dialogue.findChildren(QLineEdit)
                champ_nom = champs[0] if champs else None

            if champ_nom is not None:
                texte_actuel = champ_nom.text().strip()
                if not texte_actuel:
                    nouveau_nom = f"{nom_defaut}.{nouvelle_ext}"
                else:
                    p = Path(texte_actuel)
                    if p.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg"}:
                        nouveau_nom = str(p.with_suffix(f".{nouvelle_ext}"))
                    else:
                        nouveau_nom = f"{texte_actuel}.{nouvelle_ext}"
                champ_nom.setText(nouveau_nom)

        def sur_changement_filtre(filtre: str):
            QTimer.singleShot(0, lambda f=filtre: appliquer_extension(f))

        dialogue.filterSelected.connect(sur_changement_filtre)
        combo_type = dialogue.findChild(QComboBox, "fileTypeCombo")
        if combo_type is not None:
            combo_type.currentTextChanged.connect(sur_changement_filtre)

        if dialogue.exec() != QDialog.DialogCode.Accepted:
            return

        fichiers = dialogue.selectedFiles()
        if not fichiers:
            return

        filtre_choisi = dialogue.selectedNameFilter()
        ext_attendue = "." + correspondance_ext.get(filtre_choisi, "pdf")
        path = Path(fichiers[0])
        ext = path.suffix.lower()

        if ext not in {".pdf", ".png", ".jpg", ".jpeg"}:
            path = path.with_suffix(ext_attendue)
            ext = ext_attendue

        if ext == ".pdf":
            succes = self._exporter_pdf(str(path))
        elif ext == ".png":
            succes = self._exporter_image(str(path), "PNG")
        else:
            succes = self._exporter_image(str(path), "JPEG")

        if succes:
            QMessageBox.information(
                self,
                "Exportation réussie",
                f"Le fichier A4 a été exporté avec succès :\n{path}",
            )
        else:
            QMessageBox.critical(
                self,
                "Erreur d'exportation",
                f"Impossible d'enregistrer le fichier :\n{path}",
            )

    def _exporter_pdf(self, chemin: str) -> bool:
        writer = QPdfWriter(chemin)
        writer.setPageLayout(
            QPageLayout(
                QPageSize(QPageSize.PageSizeId.A4),
                QPageLayout.Orientation.Portrait,
                QMarginsF(0, 0, 0, 0),
            )
        )
        writer.setResolution(300)

        painter = QPainter()
        if not painter.begin(writer):
            return False
        try:
            self._dessiner_page_a4(painter, writer.width(), writer.height())
        finally:
            painter.end()
        return True

    def _exporter_image(self, chemin: str, fmt: str) -> bool:
        image = QImage(A4_LARGEUR_PX, A4_HAUTEUR_PX, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.white)

        painter = QPainter(image)
        try:
            self._dessiner_page_a4(painter, A4_LARGEUR_PX, A4_HAUTEUR_PX)
        finally:
            painter.end()

        qualite = 95 if fmt == "JPEG" else -1
        return image.save(chemin, fmt, qualite)

    def _dessiner_page_a4(self, painter: QPainter, largeur: int, hauteur: int):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        painter.fillRect(0, 0, largeur, hauteur, Qt.GlobalColor.white)

        marge = int(largeur * 0.045)
        largeur_utile = largeur - 2 * marge
        espacement_section = int(hauteur * 0.022)
        y_courant = marge

        titre = self.champ_titre.text().strip()
        if titre:
            police_titre = QFont("Sans Serif")
            police_titre.setPixelSize(int(largeur * 0.028))
            police_titre.setBold(True)
            painter.setFont(police_titre)
            painter.setPen(QColor("#111111"))

            rect_mesure = QRectF(marge, y_courant, largeur_utile, hauteur * 0.15)
            flags_titre = Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap
            rect_titre = painter.boundingRect(rect_mesure, flags_titre, titre)
            painter.drawText(
                QRectF(marge, y_courant, largeur_utile, rect_titre.height() + 10),
                flags_titre,
                titre,
            )
            y_courant += int(rect_titre.height()) + espacement_section

        nb_cases = len(self.cases)
        nb_lignes = math.ceil(nb_cases / CASES_PAR_LIGNE) if nb_cases > 0 else 0

        espacement_case = int(largeur_utile * 0.01)
        case_w = (largeur_utile - (CASES_PAR_LIGNE - 1) * espacement_case) / CASES_PAR_LIGNE
        case_h = case_w * 0.96

        hauteur_grille = (
            nb_lignes * case_h + max(0, nb_lignes - 1) * espacement_case
            if nb_lignes > 0
            else 0
        )

        pixmap = self.zone_media.pixmap_original()
        if pixmap is not None and not pixmap.isNull():
            hauteur_dispo_media = (
                hauteur - marge - y_courant - (hauteur_grille + espacement_section if nb_lignes > 0 else 0)
            )
            if hauteur_dispo_media < hauteur * 0.25 and nb_lignes > 0:
                hauteur_dispo_media = hauteur * 0.25
                hauteur_max_grille = hauteur - marge - y_courant - hauteur_dispo_media - espacement_section
                if hauteur_max_grille > 0:
                    case_h = (hauteur_max_grille - max(0, nb_lignes - 1) * espacement_case) / nb_lignes
                    hauteur_grille = hauteur_max_grille

            if hauteur_dispo_media > 20:
                pixmap_redim = pixmap.scaled(
                    int(largeur_utile),
                    int(hauteur_dispo_media),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                x_img = marge + (largeur_utile - pixmap_redim.width()) / 2
                y_img = y_courant + (hauteur_dispo_media - pixmap_redim.height()) / 2
                painter.drawPixmap(int(x_img), int(y_img), pixmap_redim)
                y_courant += int(hauteur_dispo_media) + espacement_section

        if nb_cases > 0:
            pen_bordure = QPen(QColor("#555555"))
            pen_bordure.setWidth(max(2, int(largeur * 0.0012)))
            rayon = case_w * 0.05
            padding = case_w * 0.06
            taille_police_base = max(12, int(case_w * 0.12))

            for index, case in enumerate(self.cases):
                ligne = index // CASES_PAR_LIGNE
                colonne = index % CASES_PAR_LIGNE

                x = marge + colonne * (case_w + espacement_case)
                y = y_courant + ligne * (case_h + espacement_case)
                rect_case = QRectF(x, y, case_w, case_h)

                fond = case.couleur if case.couleur else "#ffffff"
                couleur_texte = couleur_texte_contraste(fond) if case.couleur else "#111111"

                painter.setPen(pen_bordure)
                painter.setBrush(QColor(fond))
                painter.drawRoundedRect(rect_case, rayon, rayon)

                texte = case.texte()
                if texte:
                    texte_decoupe = formater_lignes_max_caracteres(
                        texte, MAX_CARACTERES_PAR_LIGNE
                    )
                    rect_texte = rect_case.adjusted(padding, padding, -padding, -padding)
                    police_case = self._adapter_police_case(
                        texte_decoupe, rect_texte, taille_police_base
                    )
                    painter.setFont(police_case)
                    painter.setPen(QColor(couleur_texte))
                    painter.drawText(
                        rect_texte,
                        Qt.AlignmentFlag.AlignCenter,
                        texte_decoupe,
                    )

    @staticmethod
    def _adapter_police_case(texte: str, rect: QRectF, taille_max: int) -> QFont:
        police = QFont("Monospace")
        police.setBold(True)
        flags = Qt.AlignmentFlag.AlignCenter
        rect_int = rect.toRect()
        echantillon = "A" * MAX_CARACTERES_PAR_LIGNE

        for taille in range(taille_max, 9, -1):
            police.setPixelSize(taille)
            metriques = QFontMetrics(police)
            if metriques.horizontalAdvance(echantillon) > rect_int.width():
                continue
            boite = metriques.boundingRect(rect_int, flags, texte)
            if boite.height() <= rect_int.height() and boite.width() <= rect_int.width():
                return police

        police.setPixelSize(10)
        return police


class FenetrePrincipale(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("TimelinesApp", "Timelines")
        self.resize(1180, 820)

        self._construire_menus()

        self.onglets = QTabWidget()
        self.onglets.setTabsClosable(True)
        self.onglets.setMovable(True)
        self.onglets.tabCloseRequested.connect(self._fermer_onglet_par_index)
        self.onglets.currentChanged.connect(self._sur_changement_onglet)
        self.setCentralWidget(self.onglets)

        # Crée un premier onglet vierge au lancement (sans pop-up)
        self._creer_onglet()

    # --- Accès à l'onglet actif ---

    def _onglet_actif(self) -> OngletDocument | None:
        w = self.onglets.currentWidget()
        return w if isinstance(w, OngletDocument) else None

    def _creer_onglet(self) -> OngletDocument:
        onglet = OngletDocument(
            get_dossier_sauvegarde=self.dossier_sauvegarde,
            on_fichier_enregistre=self._ajouter_fichier_recent,
            on_etat_change=self._sur_etat_onglet_change,
            parent=self,
        )
        idx = self.onglets.addTab(onglet, onglet.nom_onglet())
        self.onglets.setCurrentIndex(idx)
        self._synchroniser_interface()
        return onglet

    def _sur_etat_onglet_change(self, onglet: OngletDocument):
        idx = self.onglets.indexOf(onglet)
        if idx != -1:
            self.onglets.setTabText(idx, onglet.nom_onglet())
            self.onglets.setTabToolTip(idx, onglet.fichier_courant or "Nouveau document")
        if onglet is self._onglet_actif():
            self._synchroniser_interface()

    def _sur_changement_onglet(self, _index: int):
        self._synchroniser_interface()

    def _synchroniser_interface(self):
        onglet = self._onglet_actif()
        if onglet is None:
            self.setWindowTitle("Timelines")
            self.action_annuler.setEnabled(False)
            self.action_refaire.setEnabled(False)
            self.action_recadrer.setEnabled(False)
            self.action_reinitialiser_recadrage.setEnabled(False)
            return

        self.setWindowTitle(f"Timelines - {onglet.nom_onglet()}")
        self.action_annuler.setEnabled(onglet.peut_annuler())
        self.action_refaire.setEnabled(onglet.peut_refaire())
        a_img = onglet.zone_media.a_image()
        self.action_recadrer.setEnabled(a_img)
        self.action_reinitialiser_recadrage.setEnabled(
            a_img and onglet.zone_media.est_recadree()
        )

    # --- Fermeture d'onglets et de la fenêtre ---

    def _confirmer_fermeture_onglet(self, onglet: OngletDocument) -> bool:
        """Demande confirmation uniquement si l'onglet a été modifié depuis sa dernière sauvegarde."""
        if not onglet.est_modifie():
            return True

        idx = self.onglets.indexOf(onglet)
        if idx != -1:
            self.onglets.setCurrentIndex(idx)

        nom_propre = onglet.nom_onglet().removesuffix(" *")
        boite = QMessageBox(self)
        boite.setWindowTitle("Fermer l'onglet")
        boite.setIcon(QMessageBox.Icon.Question)
        boite.setText(
            f"Le document « {nom_propre} » contient des modifications non sauvegardées."
        )
        boite.setInformativeText("Voulez-vous sauvegarder avant de fermer cet onglet ?")

        btn_sauvegarder = boite.addButton(
            "Sauvegarder", QMessageBox.ButtonRole.AcceptRole
        )
        btn_fermer = boite.addButton(
            "Quitter sans sauvegarder", QMessageBox.ButtonRole.DestructiveRole
        )
        boite.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        boite.setDefaultButton(btn_sauvegarder)
        boite.exec()

        clic = boite.clickedButton()
        if clic is btn_sauvegarder:
            return onglet.enregistrer_projet()
        return clic is btn_fermer

    def _fermer_onglet_par_index(self, index: int):
        onglet = self.onglets.widget(index)
        if not isinstance(onglet, OngletDocument):
            return
        if not self._confirmer_fermeture_onglet(onglet):
            return
        self.onglets.removeTab(index)
        onglet.deleteLater()

        # Si tous les onglets sont fermés, on quitte l'application
        if self.onglets.count() == 0:
            self.close()
        else:
            self._synchroniser_interface()

    def _fermer_tous_les_onglets(self) -> bool:
        """Ferme tous les onglets ouverts avec confirmation si modifiés. Retourne False si annulé."""
        for i in range(self.onglets.count()):
            onglet = self.onglets.widget(i)
            if isinstance(onglet, OngletDocument) and not self._confirmer_fermeture_onglet(onglet):
                return False

        while self.onglets.count() > 0:
            w = self.onglets.widget(0)
            self.onglets.removeTab(0)
            if w is not None:
                w.deleteLater()
        return True

    def closeEvent(self, event):
        """Demande confirmation uniquement s'il y a des onglets modifiés non sauvegardés."""
        onglets_modifies = [
            self.onglets.widget(i)
            for i in range(self.onglets.count())
            if isinstance(self.onglets.widget(i), OngletDocument)
            and self.onglets.widget(i).est_modifie()
        ]
        if not onglets_modifies:
            event.accept()
            return

        boite = QMessageBox(self)
        boite.setWindowTitle("Quitter Timelines")
        boite.setIcon(QMessageBox.Icon.Question)
        if len(onglets_modifies) == 1:
            nom_propre = onglets_modifies[0].nom_onglet().removesuffix(" *")
            boite.setText(
                f"Le document « {nom_propre} » contient des modifications non sauvegardées."
            )
        else:
            boite.setText(
                f"{len(onglets_modifies)} documents contiennent des modifications non sauvegardées."
            )
        boite.setInformativeText("Voulez-vous sauvegarder avant de quitter ?")

        btn_sauvegarder = boite.addButton(
            "Sauvegarder", QMessageBox.ButtonRole.AcceptRole
        )
        btn_quitter = boite.addButton(
            "Quitter sans sauvegarder", QMessageBox.ButtonRole.DestructiveRole
        )
        boite.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        boite.setDefaultButton(btn_sauvegarder)
        boite.exec()

        clic = boite.clickedButton()
        if clic is btn_sauvegarder:
            for onglet in onglets_modifies:
                idx = self.onglets.indexOf(onglet)
                if idx != -1:
                    self.onglets.setCurrentIndex(idx)
                if not onglet.enregistrer_projet():
                    event.ignore()
                    return
            event.accept()
        elif clic is btn_quitter:
            event.accept()
        else:
            event.ignore()

    # --- Construction des menus ---

    def _construire_menus(self):
        # Menu Fichier
        menu_fichier = self.menuBar().addMenu("&Fichier")

        action_nouveau = QAction("&Nouveau", self)
        action_nouveau.setShortcut(QKeySequence.StandardKey.New)
        action_nouveau.triggered.connect(self.nouveau_projet)
        menu_fichier.addAction(action_nouveau)

        action_ouvrir = QAction("&Ouvrir...", self)
        action_ouvrir.setShortcut(QKeySequence.StandardKey.Open)
        action_ouvrir.triggered.connect(self.ouvrir_projet_dialogue)
        menu_fichier.addAction(action_ouvrir)

        self.menu_recents = menu_fichier.addMenu("&Récemment ouverts")
        self._mettre_a_jour_menu_recents()

        menu_fichier.addSeparator()

        action_enregistrer = QAction("&Enregistrer", self)
        action_enregistrer.setShortcut(QKeySequence.StandardKey.Save)
        action_enregistrer.triggered.connect(self.enregistrer_projet)
        menu_fichier.addAction(action_enregistrer)

        action_enregistrer_sous = QAction("Enregistrer &sous...", self)
        action_enregistrer_sous.setShortcut(QKeySequence.StandardKey.SaveAs)
        action_enregistrer_sous.triggered.connect(self.enregistrer_projet_sous)
        menu_fichier.addAction(action_enregistrer_sous)

        menu_fichier.addSeparator()

        action_exporter = QAction("Exporter en &A4...", self)
        action_exporter.setShortcut("Ctrl+E")
        action_exporter.triggered.connect(self.exporter_a4)
        menu_fichier.addAction(action_exporter)

        menu_fichier.addSeparator()

        action_preferences = QAction("&Préférences...", self)
        action_preferences.setShortcut("Ctrl+,")
        action_preferences.triggered.connect(self.ouvrir_preferences)
        menu_fichier.addAction(action_preferences)

        menu_fichier.addSeparator()

        action_quitter = QAction("&Quitter", self)
        action_quitter.setShortcut(QKeySequence.StandardKey.Quit)
        action_quitter.triggered.connect(self.close)
        menu_fichier.addAction(action_quitter)

        # Menu Édition
        menu_edition = self.menuBar().addMenu("É&dition")

        self.action_annuler = QAction("&Annuler", self)
        self.action_annuler.setShortcut(QKeySequence("Ctrl+Z"))
        self.action_annuler.setEnabled(False)
        self.action_annuler.triggered.connect(self.annuler)
        menu_edition.addAction(self.action_annuler)

        self.action_refaire = QAction("&Refaire", self)
        self.action_refaire.setShortcut(QKeySequence("Ctrl+Y"))
        self.action_refaire.setEnabled(False)
        self.action_refaire.triggered.connect(self.refaire)
        menu_edition.addAction(self.action_refaire)

        menu_edition.addSeparator()

        self.action_recadrer = QAction("&Recadrer l'image...", self)
        self.action_recadrer.setShortcut(QKeySequence("Ctrl+R"))
        self.action_recadrer.setEnabled(False)
        self.action_recadrer.triggered.connect(self.recadrer_image)
        menu_edition.addAction(self.action_recadrer)

        self.action_reinitialiser_recadrage = QAction(
            "Réinitialiser le recadrage", self
        )
        self.action_reinitialiser_recadrage.setEnabled(False)
        self.action_reinitialiser_recadrage.triggered.connect(
            self.reinitialiser_recadrage
        )
        menu_edition.addAction(self.action_reinitialiser_recadrage)

        menu_edition.addSeparator()

        action_chemin_defaut = QAction(
            "&Définir le chemin de sauvegarde par défaut...", self
        )
        action_chemin_defaut.triggered.connect(self.ouvrir_preferences)
        menu_edition.addAction(action_chemin_defaut)

    # --- Préférences et fichiers récents ---

    def dossier_sauvegarde(self) -> Path:
        chemin = self.settings.value("dossier_sauvegarde", DOSSIER_SAUVEGARDE_DEFAUT)
        return Path(str(chemin))

    def ouvrir_preferences(self):
        dialogue = DialoguePreferences(str(self.dossier_sauvegarde()), self)
        if dialogue.exec() == QDialog.DialogCode.Accepted:
            nouveau_chemin = dialogue.chemin_selectionne()
            self.settings.setValue("dossier_sauvegarde", nouveau_chemin)

    def _fichiers_recents(self) -> list[str]:
        valeur = self.settings.value("fichiers_recents", [])
        if isinstance(valeur, str):
            return [valeur] if valeur else []
        return list(valeur) if valeur else []

    def _ajouter_fichier_recent(self, chemin: str):
        chemin_abs = str(Path(chemin).resolve())
        recents = [f for f in self._fichiers_recents() if f != chemin_abs]
        recents.insert(0, chemin_abs)
        recents = recents[:MAX_FICHIERS_RECENTS]
        self.settings.setValue("fichiers_recents", recents)
        self._mettre_a_jour_menu_recents()

    def _mettre_a_jour_menu_recents(self):
        self.menu_recents.clear()
        recents = self._fichiers_recents()

        if not recents:
            action_vide = QAction("(Aucun fichier récent)", self)
            action_vide.setEnabled(False)
            self.menu_recents.addAction(action_vide)
            return

        for chemin in recents:
            action = QAction(chemin, self)
            action.triggered.connect(lambda checked=False, c=chemin: self.ouvrir_projet(c))
            self.menu_recents.addAction(action)

        self.menu_recents.addSeparator()
        action_vider = QAction("Effacer la liste", self)
        action_vider.triggered.connect(self._vider_recents)
        self.menu_recents.addAction(action_vider)

    def _vider_recents(self):
        self.settings.setValue("fichiers_recents", [])
        self._mettre_a_jour_menu_recents()

    # --- Actions Fichier / Édition déléguées aux onglets ---

    def _demander_mode_ouverture(self, titre: str, question: str) -> str | None:
        """Affiche le pop-up de choix quand au moins un onglet est déjà ouvert."""
        if self.onglets.count() == 0:
            return "ouvrir"

        boite = QMessageBox(self)
        boite.setWindowTitle(titre)
        boite.setIcon(QMessageBox.Icon.Question)
        boite.setText("Un ou plusieurs onglets sont déjà ouverts.")
        boite.setInformativeText(question)

        btn_ouvrir = boite.addButton("Ouvrir", QMessageBox.ButtonRole.AcceptRole)
        btn_fermer_ouvrir = boite.addButton(
            "Fermer les onglets précédents et Ouvrir",
            QMessageBox.ButtonRole.DestructiveRole,
        )
        boite.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        boite.setDefaultButton(btn_ouvrir)
        boite.exec()

        clic = boite.clickedButton()
        if clic is btn_fermer_ouvrir:
            return "fermer_et_ouvrir"
        if clic is btn_ouvrir:
            return "ouvrir"
        return None

    def nouveau_projet(self):
        choix = self._demander_mode_ouverture(
            "Nouveau document",
            "Comment souhaitez-vous ouvrir le nouveau document ?",
        )
        if choix is None:
            return
        if choix == "fermer_et_ouvrir":
            if not self._fermer_tous_les_onglets():
                return
        self._creer_onglet()

    def ouvrir_projet_dialogue(self):
        dossier = self.dossier_sauvegarde()
        dossier_depart = str(dossier) if dossier.exists() else ""
        chemins, _ = QFileDialog.getOpenFileNames(
            self,
            "Ouvrir un ou plusieurs projets Timelines",
            dossier_depart,
            "Projets Timelines (*.tml);;Fichiers JSON (*.json);;Tous les fichiers (*)",
        )
        if not chemins:
            return
        self.ouvrir_projets(chemins)

    def ouvrir_projet(self, chemin: str):
        self.ouvrir_projets([chemin])

    def ouvrir_projets(self, chemins: list[str]):
        if not chemins:
            return

        choix = self._demander_mode_ouverture(
            "Ouvrir un document",
            "Comment souhaitez-vous ouvrir le document ?",
        )
        if choix is None:
            return
        if choix == "fermer_et_ouvrir":
            if not self._fermer_tous_les_onglets():
                return

        for chemin in chemins:
            onglet = self._creer_onglet()
            if onglet.charger_depuis_fichier(chemin):
                self._ajouter_fichier_recent(chemin)
                self._sur_etat_onglet_change(onglet)
            else:
                idx = self.onglets.indexOf(onglet)
                if idx != -1:
                    self.onglets.removeTab(idx)
                onglet.deleteLater()

        if self.onglets.count() == 0:
            self.close()
        else:
            self._synchroniser_interface()

    def enregistrer_projet(self):
        onglet = self._onglet_actif()
        if onglet:
            onglet.enregistrer_projet()

    def enregistrer_projet_sous(self):
        onglet = self._onglet_actif()
        if onglet:
            onglet.enregistrer_projet_sous()

    def exporter_a4(self):
        onglet = self._onglet_actif()
        if onglet:
            onglet.exporter_a4()

    def annuler(self):
        onglet = self._onglet_actif()
        if onglet:
            onglet.annuler()

    def refaire(self):
        onglet = self._onglet_actif()
        if onglet:
            onglet.refaire()

    def recadrer_image(self):
        onglet = self._onglet_actif()
        if onglet:
            onglet.recadrer_image()

    def reinitialiser_recadrage(self):
        onglet = self._onglet_actif()
        if onglet:
            onglet.reinitialiser_recadrage()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Timelines")
    app.setApplicationDisplayName("Timelines")
    fenetre = FenetrePrincipale()
    fenetre.show()
    sys.exit(app.exec())

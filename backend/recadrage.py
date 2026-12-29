"""
Photos prises au téléphone : on trouve la carte grise / le permis dans la photo, puis on le remet à plat.

Une photo de téléphone (souvent 4000 x 3000 pixels) montre le document posé sur une table, un peu de
travers, avec de la perspective et parfois une ombre. Le texte n'occupe alors qu'une partie de l'image.
On cherche les 4 coins du document, on le découpe et on le redresse : l'OCR lit ensuite le document comme
s'il avait été scanné.

Sécurité (pour ne jamais abîmer un document qui fonctionne déjà) :
  - les images de moins de 1800 pixels (scans, captures, images déjà recadrées) ne sont PAS modifiées ;
  - si aucun contour fiable n'est trouvé (angles proches de 90°, côtés opposés de même longueur, forme
    d'une carte), l'image est rendue telle quelle ;
  - le cadre est agrandi de 2 % : on préfère garder un peu de fond plutôt que rogner du texte.
"""
import cv2
import numpy as np

TAILLE_MINIMALE_PHOTO = 1800   # en dessous : image déjà recadrée, on n'y touche pas
TAILLE_DOCUMENT = 1600         # le document redressé est ramené à cette taille (plus grand côté) au maximum


def _ordonner(points):
    """4 points dans l'ordre : haut-gauche, haut-droit, bas-droit, bas-gauche."""
    points = points.reshape(4, 2).astype(np.float32)
    somme, difference = points.sum(1), np.diff(points, axis=1).ravel()
    return np.float32([points[np.argmin(somme)], points[np.argmin(difference)],
                       points[np.argmax(somme)], points[np.argmax(difference)]])


def _forme_de_carte(coins):
    """Vrai si le quadrilatère ressemble à une carte photographiée : angles proches de 90°, côtés opposés proches."""
    cotes = [np.linalg.norm(coins[(i + 1) % 4] - coins[i]) for i in range(4)]
    for a, b in ((cotes[0], cotes[2]), (cotes[1], cotes[3])):
        if max(a, b) > 1.25 * min(a, b):
            return False
    for i in range(4):
        u, v = coins[i - 1] - coins[i], coins[(i + 1) % 4] - coins[i]
        cosinus = u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-6)
        if not 72 <= np.degrees(np.arccos(np.clip(cosinus, -1, 1))) <= 108:
            return False
    return True


def _cotes_sur_un_bord(coins, bords):
    """
    Part des points de chaque côté du quadrilatère qui tombent sur un vrai bord ; renvoie la plus faible.
    Un côté qui coupe le document en plein milieu (par exemple à la limite d'une ombre) ne longe aucun bord
    net : le cadre est alors refusé, ce qui évite de couper une partie du texte.
    """
    h, w = bords.shape[:2]
    parts = []
    for i in range(4):
        a, b = coins[i], coins[(i + 1) % 4]
        points = [a + (b - a) * t for t in np.linspace(0.05, 0.95, 40)]
        dedans = [(int(p[0]), int(p[1])) for p in points if 0 <= p[0] < w and 0 <= p[1] < h]
        if not dedans:
            return 0.0
        parts.append(sum(1 for x, y in dedans if bords[y, x]) / len(points))
    return min(parts)


def _masques(gris):
    """Plusieurs façons de séparer le document du fond ; on garde ensuite le meilleur contour trouvé."""
    masques = []
    lisse = cv2.medianBlur(gris, 15)  # efface la texture de la table et le texte, garde les bords du document
    for image in (gris, lisse):
        masques.append(cv2.dilate(cv2.Canny(image, 30, 100), np.ones((5, 5), np.uint8), iterations=2))
        _, seuil = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        masques += [seuil, 255 - seuil]
    # éclairage inégal (ombre, lampe) : on divise par la luminosité moyenne locale avant de seuiller
    eclairage = cv2.GaussianBlur(lisse, (0, 0), 60).astype(np.float32) + 1
    egalise = cv2.normalize(lisse.astype(np.float32) / eclairage, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    _, seuil = cv2.threshold(egalise, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return masques + [seuil, 255 - seuil]


def trouver_document(image):
    """Les 4 coins du document dans l'image (en pixels), ou None si rien de fiable n'est trouvé."""
    hauteur, largeur = image.shape[:2]
    if max(hauteur, largeur) < TAILLE_MINIMALE_PHOTO:
        return None
    echelle = 800 / max(hauteur, largeur)  # la recherche se fait sur une petite copie (rapide)
    petite = cv2.resize(image, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_AREA)
    h, w = petite.shape[:2]
    gris = cv2.GaussianBlur(cv2.cvtColor(petite, cv2.COLOR_BGR2GRAY), (5, 5), 0)

    # bords nets du document : image lissée (sans texte ni texture), élargis de quelques pixels
    bords_nets = cv2.dilate(cv2.Canny(cv2.medianBlur(gris, 15), 15, 45), np.ones((9, 9), np.uint8))
    candidats = []
    for masque in _masques(gris):
        masque = cv2.morphologyEx(masque, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
        contours, _ = cv2.findContours(masque, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:3]:
            aire = cv2.contourArea(contour)
            if not 0.12 * w * h < aire < 0.85 * w * h:
                continue  # trop petit pour être le document, ou c'est déjà presque toute l'image
            x, y, bw, bh = cv2.boundingRect(contour)
            if x <= 2 and y <= 2 and x + bw >= w - 2 and y + bh >= h - 2:
                continue  # touche les 4 bords : c'est le fond, pas un document
            perimetre = cv2.arcLength(contour, True)
            quadrilatere = None
            for precision in (0.02, 0.03, 0.05):
                approx = cv2.approxPolyDP(contour, precision * perimetre, True)
                if len(approx) == 4 and cv2.isContourConvex(approx):
                    quadrilatere = approx
                    break
            if quadrilatere is None:
                quadrilatere = cv2.boxPoints(cv2.minAreaRect(contour)).astype(np.int32)
                if aire < 0.85 * cv2.contourArea(quadrilatere):
                    continue  # forme trop irrégulière pour être une carte
            coins = _ordonner(quadrilatere)
            larg = (np.linalg.norm(coins[1] - coins[0]) + np.linalg.norm(coins[2] - coins[3])) / 2
            haut = (np.linalg.norm(coins[3] - coins[0]) + np.linalg.norm(coins[2] - coins[1])) / 2
            rapport = max(larg, haut) / max(1.0, min(larg, haut))
            if (1.15 < rapport < 2.0 and _forme_de_carte(coins)  # carte grise ~1,3-1,5 ; permis ~1,58
                    and _cotes_sur_un_bord(coins, bords_nets) >= 0.6):
                candidats.append((cv2.contourArea(coins), coins))
    if not candidats:
        return None
    coins = max(candidats, key=lambda c: c[0])[1] / echelle
    centre = coins.mean(axis=0)
    coins = centre + (coins - centre) * 1.02  # marge de 2 %
    coins[:, 0] = np.clip(coins[:, 0], 0, largeur - 1)
    coins[:, 1] = np.clip(coins[:, 1], 0, hauteur - 1)
    return coins.astype(np.float32)


def recadrer_document(image):
    """Renvoie le document découpé et redressé, ou l'image d'origine (le même objet) si rien n'est trouvé."""
    try:
        coins = trouver_document(image)
    except cv2.error:
        return image
    if coins is None:
        return image
    larg = max(np.linalg.norm(coins[1] - coins[0]), np.linalg.norm(coins[2] - coins[3]))
    haut = max(np.linalg.norm(coins[3] - coins[0]), np.linalg.norm(coins[2] - coins[1]))
    larg, haut = int(larg), int(haut)
    cible = np.float32([[0, 0], [larg - 1, 0], [larg - 1, haut - 1], [0, haut - 1]])
    transformation = cv2.getPerspectiveTransform(coins, cible)
    document = cv2.warpPerspective(image, transformation, (larg, haut), flags=cv2.INTER_CUBIC,
                                   borderMode=cv2.BORDER_REPLICATE)
    reduction = TAILLE_DOCUMENT / max(larg, haut)
    if reduction < 1:
        document = cv2.resize(document, None, fx=reduction, fy=reduction, interpolation=cv2.INTER_AREA)
    return document

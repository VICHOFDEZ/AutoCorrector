"""Preparación de imágenes para que la IA lea mejor y gaste menos (página completa, sin recortar)."""
import numpy as np
from PIL import Image, ImageFilter

LADO = 1400  # px del lado largo de cada página procesada


def procesar(ruta, lado=LADO, ruido=3, tope=45):
    """Página completa en gris, con el fondo del papel parejo y el lápiz tenue más oscuro. No recorta nada."""
    im = Image.open(ruta).convert("L")
    w, h = im.size
    escala = lado / max(w, h)
    if escala < 1:
        im = im.resize((round(w * escala), round(h * escala)), Image.LANCZOS)
    # 1) suavizado leve: el grano del escáner es ruido suelto; los trazos son líneas y sobreviven
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(0.8))).astype(float)
    # 2) fondo parejo: divide por el "papel" (desenfoque grande) → quita sombras y tono gris del escáner
    fondo = np.asarray(im.filter(ImageFilter.GaussianBlur(25))).astype(float)
    oscuro = 255 - np.clip(a / np.maximum(fondo, 1) * 255, 0, 255)
    # 3) ganancia fija: lo que es apenas más oscuro que el papel (lápiz tenue) se oscurece bastante; lo impreso
    #    y el QR quedan saturados en negro. No hay umbral duro: ningún trazo se borra, el grano queda gris claro.
    a = 1 - np.clip((oscuro - ruido) / (tope - ruido), 0, 1) ** 0.8
    return Image.fromarray((a * 255).astype(np.uint8))


def juntar(imagenes, separacion=12):
    """Pone varias páginas (ej. hoja y reverso) una al lado de la otra en una sola imagen."""
    imagenes = [i for i in imagenes if i is not None]
    if len(imagenes) == 1:
        return imagenes[0]
    alto = max(i.height for i in imagenes)
    ancho = sum(i.width for i in imagenes) + separacion * (len(imagenes) - 1)
    lienzo = Image.new("L", (ancho, alto), 255)
    x = 0
    for i in imagenes:
        lienzo.paste(i, (x, 0))
        x += i.width + separacion
    return lienzo


def guardar(im, ruta, calidad=80):
    im.save(ruta, "JPEG", quality=calidad, optimize=True)

"""
Mapa de páginas automático: arma UNA imagen chica con todas las páginas de una prueba (miniaturas numeradas).

    python mosaico.py                       → usa la prueba descargada con más páginas escritas (primera sección)
    python mosaico.py 100004 --seccion SG1  → esa prueba

Deja mosaico_<prueba>.jpg en la carpeta del proyecto. Pásasela a Claude UNA vez con este mensaje:
  "Mira mosaico_<prueba>.jpg y escribe en el perfil activo el mapa "paginas": qué páginas ocupa cada pregunta
   (incluye su reverso) y cuáles son de la hoja extra. No cambies nada más."
Elige una prueba bien contestada (con todas las preguntas) para que se vea dónde empieza y termina cada una.
"""
import argparse
import os
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

from comun.inicio import iniciar
from comun.reglas import RAIZ, config, lista_secciones, numeros_en

ANCHO_MINI = 260


def fuente(tam):
    for nombre in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nombre, tam)
        except OSError:
            pass
    return ImageFont.load_default()


def paginas_de(carpeta):
    salida = []
    for sub in ("", "posibles_vacias"):
        d = os.path.join(carpeta, sub)
        if os.path.isdir(d):
            salida += [(int(f[4:6]), os.path.join(d, f)) for f in os.listdir(d) if re.fullmatch(r"pag_\d\d\.jpg", f)]
    return sorted(salida)


def main():
    iniciar()
    ap = argparse.ArgumentParser()
    ap.add_argument("prueba", nargs="?", type=int)
    ap.add_argument("--seccion")
    args = ap.parse_args()
    secs = lista_secciones(config(), args.seccion)
    elegida = None
    for _, base, _ in secs:
        nums = numeros_en(base)
        if args.prueba:
            if args.prueba in nums:
                elegida = os.path.join(base, "pruebas", str(args.prueba))
                break
        elif nums:
            # la que tiene menos páginas apartadas como vacías = la más contestada
            def vacias(n):
                d = os.path.join(base, "pruebas", str(n), "posibles_vacias")
                return len(os.listdir(d)) if os.path.isdir(d) else 0
            elegida = os.path.join(base, "pruebas", str(min(nums, key=vacias)))
            break
    if not elegida:
        raise SystemExit("❌ No encontré la prueba. Descárgala primero con 1_descargar.py.")
    pags = paginas_de(elegida)
    if not pags:
        raise SystemExit(f"❌ {elegida} no tiene páginas pag_XX.jpg.")
    col = 6
    alto_mini = int(ANCHO_MINI * 1.3)
    filas = (len(pags) + col - 1) // col
    hoja = Image.new("L", (col * (ANCHO_MINI + 10) + 10, filas * (alto_mini + 40) + 10), 255)
    d = ImageDraw.Draw(hoja)
    f = fuente(26)
    for k, (n, ruta) in enumerate(pags):
        im = ImageOps.autocontrast(Image.open(ruta).convert("L"), cutoff=1)
        im.thumbnail((ANCHO_MINI, alto_mini))
        x, y = 10 + (k % col) * (ANCHO_MINI + 10), 10 + (k // col) * (alto_mini + 40)
        hoja.paste(im, (x, y + 34))
        d.rectangle([x, y + 34, x + im.width, y + 34 + im.height], outline=0)
        d.text((x, y), f"pág. {n}", fill=0, font=f)
    prueba = os.path.basename(elegida)
    salida = os.path.join(RAIZ, f"mosaico_{prueba}.jpg")
    hoja.save(salida, "JPEG", quality=70, optimize=True)
    print(f"✅ {os.path.basename(salida)} ({len(pags)} páginas, {os.path.getsize(salida) // 1024} KB).")
    print(f"   Pásasela a Claude: \"Mira {os.path.basename(salida)} y escribe en el perfil activo el mapa \\\"paginas\\\" "
          f"(qué páginas ocupa cada pregunta, con su reverso, y cuáles son de la hoja extra). No cambies nada más.\"")
    print("   (Tiene datos de un alumno: bórrala después, o la borra python limpiar.py --ejecutar)")


if __name__ == "__main__":
    main()
